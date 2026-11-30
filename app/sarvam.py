"""Sarvam STT / TTS / translate proxy. The key stays on the server. Every function returns None on
any failure so routes can answer 503 (the browser falls back) and the flow keeps its English text."""
import base64
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

BASE = "https://api.sarvam.ai"
# Checked against docs.sarvam.ai on 2026-11-30.
DEFAULT_STT_MODEL = "saaras:v3"          # writes amounts as words ("पचास"); v4 writes digits ("50")
DEFAULT_TTS_MODEL = "bulbul:v3"          # 37 named speakers, all 11 languages
DEFAULT_TTS_SPEAKER = "ritu"             # warm female voice ("पूछूँगी"); tested in en-IN and hi-IN
TTS_CODEC = "mp3"                        # small, plays everywhere
TTS_SAMPLE_RATE = 24000
TRANSLATE_MODEL = "mayura:v1"
SOUNDBOX_STT_LANG = "hi-IN"              # sample announcements are Hindi; see report for the test

LANGS = ["en-IN", "hi-IN", "bn-IN", "ta-IN", "te-IN", "mr-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN"]
KEYTERMS = ["हज़ार", "लाख", "सौ", "रुपये", "किराया", "किस्त", "अपनी", "नकद", "बस", "प्राप्त", "पेटीएम", "फोनपे"]

CACHE_DIR: Path | None = None            # set by main.py to {DATA_DIR}
_POOL = ThreadPoolExecutor(max_workers=8)


def is_placeholder(value: str) -> bool:
    """True for the dummy values in .env.example, so a copied but unedited .env counts as 'not set'."""
    v = value.strip().lower()
    return v.startswith(("your-", "your_", "<")) or v.endswith("-here") or v in {"changeme", "placeholder", "xxx"}


def key() -> str:
    k = os.environ.get("SARVAM_API_KEY", "").strip()
    return "" if is_placeholder(k) else k


def enabled() -> bool:
    return bool(key())


def stt_model() -> str:
    return os.environ.get("SARVAM_STT_MODEL", "").strip() or DEFAULT_STT_MODEL


def tts_voice() -> tuple[str, str]:
    return (os.environ.get("SARVAM_TTS_MODEL", "").strip() or DEFAULT_TTS_MODEL,
            os.environ.get("SARVAM_TTS_SPEAKER", "").strip() or DEFAULT_TTS_SPEAKER)


def _lang(lang: str | None) -> str:
    return lang if lang in LANGS else "hi-IN"


# --------------------------------------------------------------------------- STT

def transcribe(audio: bytes, filename: str = "clip.webm", content_type: str = "audio/webm",
               language: str = "hi-IN", mode: str = "transcribe") -> str | None:
    if not enabled() or not audio:
        return None
    model = stt_model()
    data = {"model": model, "mode": mode,
            "language_code": language if (language in LANGS or language == "unknown") else "hi-IN"}
    if model.startswith("saaras:v4") and language == "hi-IN":
        data["keyterms"] = json.dumps(KEYTERMS, ensure_ascii=False)
    for attempt in range(3):  # retry on rate limits, server errors, timeouts and broken bodies
        try:
            r = httpx.post(f"{BASE}/speech-to-text", headers={"api-subscription-key": key()},
                           data=data, files={"file": (filename, audio, content_type or "audio/webm")},
                           timeout=20.0)
            if r.status_code == 200:
                t = r.json().get("transcript")
                return t.strip() if isinstance(t, str) else None
            print(f"[sarvam stt] HTTP {r.status_code} (attempt {attempt + 1}): {r.text[:200]}", flush=True)
            if r.status_code not in (408, 429, 500, 502, 503, 504):
                return None  # a bad request won't get better by retrying
        except ValueError:
            print(f"[sarvam stt] non-JSON body (attempt {attempt + 1})", flush=True)
        except Exception as e:  # timeout or network error
            print(f"[sarvam stt] {type(e).__name__} (attempt {attempt + 1})", flush=True)
        time.sleep(0.4 * (attempt + 1))
    return None


def stt(audio: bytes, filename: str = "clip.webm", content_type: str = "audio/webm",
        lang: str = "en-IN", purpose: str = "answer") -> dict | None:
    """{"transcript": as spoken, "transcript_en": English or None}, or None on failure."""
    lang = lang if lang in LANGS else "en-IN"
    if purpose == "soundbox":
        t = transcribe(audio, filename, content_type, SOUNDBOX_STT_LANG)
        return None if t is None else {"transcript": t, "transcript_en": None}
    if lang == "en-IN":
        t = transcribe(audio, filename, content_type, "en-IN")
        return None if t is None else {"transcript": t, "transcript_en": t}
    if lang == "hi-IN":
        t = transcribe(audio, filename, content_type, "hi-IN")
        return None if t is None else {"transcript": t, "transcript_en": None}
    f1 = _POOL.submit(transcribe, audio, filename, content_type, lang, "transcribe")
    f2 = _POOL.submit(transcribe, audio, filename, content_type, lang, "translate")
    native, english = f1.result(), f2.result()
    if native is None and english is None:
        return None
    return {"transcript": native if native is not None else english, "transcript_en": english}


# --------------------------------------------------------------------------- translate

def translate(text: str, target_lang: str) -> str | None:
    """English -> target language, cached on disk. None on any failure."""
    text = (text or "").strip()
    if not enabled() or not text or target_lang not in LANGS or target_lang == "en-IN":
        return None
    h = hashlib.sha256(f"{TRANSLATE_MODEL}|{target_lang}|{text}".encode()).hexdigest()[:32]
    path = (CACHE_DIR / "translate_cache" / f"{h}.txt") if CACHE_DIR else None
    try:
        if path and path.is_file():
            cached = path.read_text(encoding="utf-8")
            if cached:
                return cached
    except OSError:
        pass
    out = None
    for _ in range(2):
        try:
            r = httpx.post(f"{BASE}/translate", headers={"api-subscription-key": key()}, json={
                "input": text[:1000], "source_language_code": "en-IN", "target_language_code": target_lang,
                "model": TRANSLATE_MODEL, "mode": "modern-colloquial", "speaker_gender": "Female",
                "numerals_format": "international"}, timeout=8.0)
            if r.status_code != 200:
                return None
            out = (r.json().get("translated_text") or "").strip() or None
            break
        except ValueError:
            continue
        except Exception:
            return None
    if out and path:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(out, encoding="utf-8")
        except OSError:
            pass
    return out


def translate_many(texts: list[str], target_lang: str) -> list[str]:
    """Translate concurrently; any failure keeps that sentence as it was."""
    if not texts or not enabled():
        return list(texts)
    futs = [_POOL.submit(translate, t, target_lang) for t in texts]
    out = []
    for t, f in zip(texts, futs):
        try:
            r = f.result(timeout=10)
        except Exception:
            r = None
        out.append(r or t)
    return out


# --------------------------------------------------------------------------- TTS

def _tts_call(text: str, model: str, speaker: str | None, lang: str = "hi-IN") -> tuple[bytes | None, int]:
    body = {"text": text, "language_code": _lang(lang), "model": model, "pace": 0.95,
            "speech_sample_rate": TTS_SAMPLE_RATE, "output_audio_codec": TTS_CODEC}
    if speaker:
        body["speaker"] = speaker
    status = 0
    for _ in range(2):  # Sarvam has returned an empty body once: retry once on empty / non-JSON
        try:
            r = httpx.post(f"{BASE}/text-to-speech", headers={"api-subscription-key": key()}, json=body, timeout=15.0)
            status = r.status_code
            if status != 200:
                return None, status
            audios = r.json().get("audios") or []
            audio = b"".join(base64.b64decode(a) for a in audios if a)
            if audio:
                return audio, 200
        except Exception:
            continue
    return None, status


def synthesize(text: str, cache_dir: Path, lang: str = "hi-IN") -> tuple[bytes, str] | None:
    """Returns (audio bytes, media type) or None."""
    text = (text or "").strip()[:2500]
    lang = _lang(lang)
    if not enabled() or not text:
        return None
    model, speaker = tts_voice()
    media = "audio/mpeg"
    h = hashlib.sha256(f"{model}|{speaker}|{lang}|{TTS_CODEC}|{text}".encode()).hexdigest()[:32]
    path = Path(cache_dir) / f"{h}.mp3"
    try:
        if path.is_file() and path.stat().st_size > 0:
            return path.read_bytes(), media
    except OSError:
        pass
    audio, status = _tts_call(text, model, speaker, lang)
    if audio is None and status in (400, 422):
        audio, status = _tts_call(text, model, None, lang)  # speaker refused: let the model pick its default
    if audio is None and status in (400, 422) and model != DEFAULT_TTS_MODEL:
        audio, status = _tts_call(text, DEFAULT_TTS_MODEL, None, lang)
    if not audio:
        return None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(audio)
        tmp.replace(path)
    except OSError:
        pass
    return audio, media
