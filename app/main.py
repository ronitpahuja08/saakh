"""Saakh server: routes only. The flow lives in flow.py."""
import io
import json
import os
import re
import secrets
import shutil
import threading
from pathlib import Path

import segno
from fastapi import Body, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app import flow, llm, loan, review, sarvam, seed, statement

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"
SOUNDBOX_DIR = ROOT / "demo" / "soundbox"
AUDIO_EXT = {".m4a", ".mp3", ".wav", ".ogg", ".webm", ".aac", ".opus"}

SID_RE = re.compile(r"^[0-9a-f]{8}$")
KEY_RE = re.compile(r"^[a-z0-9_]{1,32}$")
CLIP_KEYS = {"consent_start", "consent_send", "gap_1", "gap_2", *flow.ORDER, *(f"{k}_alt" for k in flow.ORDER)}
MAX_CLIP_BYTES = 15 * 1024 * 1024


def _resolve_data_dir() -> Path:
    env = os.environ.get("DATA_DIR", "").strip()
    if env:
        p = Path(env)
    elif os.path.isdir("/data") and os.access("/data", os.W_OK):
        p = Path("/data")
    else:
        p = ROOT / "data"
    p.mkdir(parents=True, exist_ok=True)
    return p


DATA_DIR = _resolve_data_dir()
sarvam.CACHE_DIR = DATA_DIR
SESSIONS: dict[str, dict] = {}
LOCK = threading.RLock()

app = FastAPI(title="Saakh")
app.mount("/static", StaticFiles(directory=str(STATIC), check_dir=False), name="static")
app.mount("/demo/soundbox", StaticFiles(directory=str(SOUNDBOX_DIR), check_dir=False), name="soundbox")


# --------------------------------------------------------------------------- storage

def source() -> str:
    s = os.environ.get("CROSSCHECK_SOURCE", "both").strip().lower()
    return s if s in ("soundbox", "statement", "both") else "both"


def _sdir(sid: str) -> Path:
    if not SID_RE.match(sid or ""):
        raise ValueError("bad sid")
    return DATA_DIR / sid


def _clip_path(sid: str, key: str) -> Path:
    if not KEY_RE.match(key or "") or key not in CLIP_KEYS:
        raise ValueError("bad key")
    return _sdir(sid) / f"{key}.webm"


def _settle_alt(s: dict):
    """Audio recorded at a confirm step: promote it over the slot's clip if the owner
    gave a corrected amount there, otherwise drop it. Safe to call in any order."""
    alt = s.get("flow", {}).get("alt") or {}
    for slot, what in list(alt.items()):
        try:
            src, dst = _clip_path(s["id"], f"{slot}_alt"), _clip_path(s["id"], slot)
        except ValueError:
            alt.pop(slot, None)
            continue
        if src.is_file():
            if what == "promote":
                os.replace(src, dst)
            else:
                src.unlink()
            alt.pop(slot, None)


def _refresh_clips(s: dict):
    sid = s["id"]

    def has(key):
        try:
            return _clip_path(sid, key).is_file()
        except ValueError:
            return False
    for k, sl in s["slots"].items():
        if sl.get("from_story") and not has(k) and has("story"):
            try:
                shutil.copyfile(_clip_path(sid, "story"), _clip_path(sid, k))
            except (OSError, ValueError):
                pass
        sl["has_clip"] = has(k)
    for name, key in (("start", "consent_start"), ("send", "consent_send")):
        if s["consent"].get(name):
            s["consent"][name]["has_clip"] = has(key)
    for g in s.get("gaps", []):
        g["has_clip"] = has(g.get("key", ""))
    for c in (s.get("analysis") or {}).get("checks", []):
        if c.get("followup"):
            c["followup"]["has_clip"] = has(c["followup"].get("key", ""))


def save(s: dict):
    try:
        d = _sdir(s["id"])
        d.mkdir(parents=True, exist_ok=True)
        _refresh_clips(s)
        tmp = d / "session.json.tmp"
        tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(d / "session.json")
    except (OSError, ValueError):
        pass


def get_session(sid: str) -> dict | None:
    if not SID_RE.match(sid or ""):
        return None
    with LOCK:
        s = SESSIONS.get(sid)
        if s is None:
            try:
                s = json.loads((_sdir(sid) / "session.json").read_text(encoding="utf-8"))
                if "flow" not in s:
                    return None
                s.setdefault("lang", "hi-IN")  # sessions saved before languages existed were Hindi
                SESSIONS[sid] = s
            except (OSError, ValueError):
                return None
        return s


def _err(status: int, error: str):
    return JSONResponse({"error": error}, status_code=status)


# --------------------------------------------------------------------------- pages

@app.get("/", response_class=HTMLResponse)
def index():
    p = STATIC / "index.html"
    if p.is_file():
        return FileResponse(str(p), media_type="text/html")
    return HTMLResponse("<!doctype html><meta charset=utf-8><title>Saakh</title><h1>साख</h1><p>Starting up.</p>")


@app.get("/api/status")
def status():
    return {"llm": "set" if llm.is_set() else "not set",
            "stt": "sarvam" if sarvam.enabled() else "browser",
            "tts": "sarvam" if sarvam.enabled() else "browser",
            "source": source(), "rate": loan.annual_rate(),
            "languages": flow.languages(), "default_lang": flow.DEFAULT_LANG}


# --------------------------------------------------------------------------- flow

@app.post("/api/session")
def create_session(body: dict | None = Body(default=None)):
    body = body or {}
    src = body.get("source") if body.get("source") in ("soundbox", "statement", "both") else source()
    with LOCK:
        sid = secrets.token_hex(4)
        while sid in SESSIONS or (DATA_DIR / sid).exists():
            sid = secrets.token_hex(4)
        s = flow.new_session(sid, src, flow.normalise_lang(body.get("lang")))
        SESSIONS[sid] = s
        t = flow.start_turn(s)
        save(s)
    return t


@app.post("/api/answer")
def answer(body: dict = Body(...)):
    sid = str(body.get("session_id") or "")
    s = get_session(sid)
    if s is None:
        return _err(404, "session_not_found")
    transcript = body.get("transcript") or ""
    if not isinstance(transcript, str):
        transcript = str(transcript)
    event = body.get("event") or "answer"
    if event not in ("answer", "silence", "soundbox_done"):
        event = "answer"
    with LOCK:
        en = body.get("transcript_en")
        en = en[:2000] if isinstance(en, str) else None
        t = flow.handle(s, transcript[:2000], event, en)
        _settle_alt(s)
        save(s)
    return t


@app.post("/api/soundbox")
def soundbox(body: dict = Body(...)):
    s = get_session(str(body.get("session_id") or ""))
    if s is None:
        return _err(404, "session_not_found")
    with LOCK:
        en = body.get("transcript_en")
        r = flow.soundbox_segment(s, str(body.get("transcript") or "")[:2000],
                                  en[:2000] if isinstance(en, str) else None)
        save(s)
    return r


@app.get("/api/soundbox/samples")
def soundbox_samples():
    clips = []
    if SOUNDBOX_DIR.is_dir():
        clips = [f"/demo/soundbox/{p.name}" for p in sorted(SOUNDBOX_DIR.iterdir())
                 if p.is_file() and p.suffix.lower() in AUDIO_EXT]
    return {"clips": clips}


# --------------------------------------------------------------------------- clips

@app.post("/api/clip")
def upload_clip(session_id: str = Form(...), key: str = Form(...), file: UploadFile = File(...)):
    s = get_session(session_id)
    if s is None:
        return _err(404, "session_not_found")
    try:
        path = _clip_path(session_id, key)
    except ValueError:
        return _err(400, "bad_key")
    data = file.file.read(MAX_CLIP_BYTES + 1)
    if len(data) > MAX_CLIP_BYTES:
        return _err(413, "too_large")
    with LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        _settle_alt(s)
        save(s)
    return {"ok": True}


@app.get("/clip/{sid}/{key}.webm")
def get_clip(sid: str, key: str):
    try:
        path = _clip_path(sid, key)
    except ValueError:
        return _err(404, "not_found")
    if not path.is_file():
        return _err(404, "not_found")
    return FileResponse(str(path), media_type="audio/webm")


@app.delete("/api/session/{sid}")
def delete_session(sid: str):
    if not SID_RE.match(sid or ""):
        return _err(400, "bad_session")
    with LOCK:
        SESSIONS.pop(sid, None)
        shutil.rmtree(_sdir(sid), ignore_errors=True)
    return {"ok": True}


# --------------------------------------------------------------------------- report and QR

@app.get("/report/{sid}", response_class=HTMLResponse)
def report(sid: str, request: Request):
    s = get_session(sid)
    if s is None:
        return HTMLResponse("<!doctype html><meta charset=utf-8><p>Session not found.</p>", status_code=404)
    with LOCK:
        _refresh_clips(s)
    base = str(request.base_url).rstrip("/")
    try:
        from app.report import render_report  # lazy: a broken report must not break startup
        return HTMLResponse(render_report(s, base))
    except Exception as e:  # keep the demo alive
        return HTMLResponse(f"<!doctype html><meta charset=utf-8><title>Saakh</title>"
                            f"<p>Report unavailable ({type(e).__name__}).</p>", status_code=500)


def public_base(request: Request) -> str:
    """Address a phone can open. PUBLIC_URL wins (a deployed link, or http://<laptop-wifi-ip>:8000);
    otherwise the address this page was opened on. 'localhost' only works on the laptop itself."""
    env = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")
    if env and not env.lower().startswith(("your-", "<")) and env.startswith(("http://", "https://")):
        return env
    return str(request.base_url).rstrip("/")


def _is_local(url: str) -> bool:
    host = (url.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]).lower()
    return host in ("localhost", "127.0.0.1", "0.0.0.0", "::1", "[::1]")


@app.get("/qr/{sid}.svg")
def qr(sid: str, request: Request):
    if get_session(sid) is None:
        return _err(404, "session_not_found")
    url = public_base(request) + f"/report/{sid}"
    buf = io.BytesIO()
    # Dark on WHITE with a full quiet zone: phone cameras can't read a QR on a transparent or dark background.
    segno.make(url, error="m").save(buf, kind="svg", scale=6, border=4, dark="#16213A", light="#FFFFFF")
    return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@app.get("/api/result/{sid}")
def result(sid: str, request: Request):
    """What the owner gets back: simulated offers, Business Passport, coaching, and what to say."""
    s = get_session(sid)
    if s is None:
        return _err(404, "session_not_found")
    from app import results  # lazy: results must never break the interview
    with LOCK:
        r = results.build(s)
    base = public_base(request)
    r["report_url"] = f"{base}/report/{sid}"
    r["qr_url"] = f"/qr/{sid}.svg"
    p = r["passport"]
    bits = [x for x in [p.get("shop"), f"{p['years']} years" if p.get("years") is not None else "",
                        f"about Rs {p['monthly_sales']:,} sales a month" if p.get("monthly_sales") else "",
                        f"checked against {p['statement_days']} days of bank data" if p.get("statement_days") else ""] if x]
    r["share_text"] = ("My Saakh Business Passport" + (f" ({p['name']})" if p.get("name") else "") + ": "
                       + ", ".join(bits) + ". Built by voice. File: " + r["report_url"])
    return r


@app.get("/api/qr/{sid}")
def qr_info(sid: str, request: Request):
    """Where the QR points, and whether a phone can reach it."""
    if get_session(sid) is None:
        return _err(404, "session_not_found")
    base = public_base(request)
    return {"url": base + f"/report/{sid}", "phone_reachable": not _is_local(base)}


# --------------------------------------------------------------------------- Sarvam voice proxy

@app.post("/api/stt")
def stt(file: UploadFile = File(...), session_id: str | None = Form(None), lang: str | None = Form(None),
        purpose: str | None = Form(None)):
    if not sarvam.enabled():
        return _err(503, "stt_unavailable")
    data = file.file.read(MAX_CLIP_BYTES + 1)
    if not data or len(data) > MAX_CLIP_BYTES:
        return _err(503, "stt_unavailable")
    if not lang and session_id:
        s = get_session(session_id)
        lang = s.get("lang") if s else None
    lang = lang if lang in sarvam.LANGS else flow.DEFAULT_LANG
    r = sarvam.stt(data, file.filename or "clip.webm", file.content_type or "audio/webm", lang,
                   "soundbox" if purpose == "soundbox" else "answer")
    if r is None:
        return _err(503, "stt_unavailable")
    return r


@app.post("/api/tts")
def tts(body: dict = Body(...)):
    text = str(body.get("text") or "")
    if not sarvam.enabled() or not text.strip():
        return _err(503, "tts_unavailable")
    lang = body.get("lang") if body.get("lang") in sarvam.LANGS else flow.DEFAULT_LANG
    r = sarvam.synthesize(text, DATA_DIR / "tts_cache", lang)
    if r is None:
        return _err(503, "tts_unavailable")
    audio, media = r
    return Response(audio, media_type=media, headers={"Cache-Control": "public, max-age=86400"})


# --------------------------------------------------------------------------- statement upload

@app.post("/api/statement")
def upload_statement(session_id: str = Form(...), file: UploadFile = File(...)):
    s = get_session(session_id)
    if s is None:
        return _err(404, "session_not_found")
    data = file.file.read(statement.MAX_BYTES + 1)
    if len(data) > statement.MAX_BYTES:
        return JSONResponse({"error": "bad_statement", "message": "The statement file is larger than 2 MB."}, 400)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("latin-1")
        except Exception:
            text = ""
    try:
        summary = statement.summarise_csv(text)
    except statement.StatementError as e:
        return JSONResponse({"error": "bad_statement", "message": str(e)}, 400)
    with LOCK:
        s["statement"] = {"source": "uploaded", "summary": summary}
        try:
            (_sdir(session_id) / "statement.csv").write_text(text, encoding="utf-8")
        except OSError:
            pass
        if s.get("analysis") is not None:
            flow.build_analysis(s)
        save(s)
    return {"ok": True, "summary": summary}


# --------------------------------------------------------------------------- lender side

def _app_row(s: dict) -> dict:
    sl = s.get("slots") or {}

    def val(k):
        x = sl.get(k) or {}
        return x.get("value") if x.get("status") in ("confirmed", "corrected") else None
    rv = s.get("review")
    return {"id": s["id"], "name": val("name") or "", "shop": (sl.get("shop_type_years") or {}).get("extra_text") or "",
            "loan": val("loan_need"), "created_at": s.get("created_at"), "lang": s.get("lang", "hi-IN"),
            "demo": bool(s.get("demo")),
            "review": ({k: rv.get(k) for k in ("decision", "label", "officer", "amount", "at")} if rv else None)}


def applications() -> list:
    with LOCK:
        done = [s for s in SESSIONS.values() if s.get("state") == "DONE"]
    return [_app_row(s) for s in sorted(done, key=lambda x: x.get("created_at") or "", reverse=True)]


@app.get("/api/applications")
def api_applications():
    return applications()


@app.get("/lender", response_class=HTMLResponse)
def lender(request: Request):
    apps = applications()
    try:
        from app.report import render_lender  # lazy: the report agent owns it
        return HTMLResponse(render_lender(apps))
    except Exception:
        import html
        rows = "".join(
            f"<li><a href='/report/{a['id']}'>{html.escape(str(a['name'] or a['id']))}</a> · "
            f"{html.escape(str(a['shop']))} · {loan_fmt(a['loan'])}"
            f"{' · Demo application' if a['demo'] else ''}"
            f"{' · ' + html.escape(a['review']['label']) if a['review'] else ''}</li>" for a in apps)
        return HTMLResponse(f"<!doctype html><meta charset=utf-8><title>Saakh applications</title>"
                            f"<h1>Applications</h1><ul>{rows or '<li>No applications yet.</li>'}</ul>")


def loan_fmt(v) -> str:
    from app.numbers_hi import format_inr
    return format_inr(v) if isinstance(v, (int, float)) else "-"


@app.post("/api/review/{sid}")
def post_review(sid: str, body: dict = Body(default={})):
    s = get_session(sid)
    if s is None:
        return _err(404, "session_not_found")
    if s.get("state") != "DONE":
        return JSONResponse({"error": "not_sent", "message": "This application has not been sent yet."}, 400)
    with LOCK:
        try:
            r = review.apply_review(s, body if isinstance(body, dict) else {})
        except review.ReviewError as e:
            return JSONResponse({"error": "bad_review", "message": str(e)}, 400)
        save(s)
    return {"ok": True, "review": r}


# --------------------------------------------------------------------------- startup

def _load_all():
    """Reload saved sessions (finished applications) from disk, then make sure the demo exists."""
    try:
        for d in DATA_DIR.iterdir():
            if SID_RE.match(d.name) and (d / "session.json").is_file():
                get_session(d.name)
    except OSError:
        pass
    try:
        seed.ensure(SESSIONS, save, get_session)
    except Exception:
        pass


_load_all()
