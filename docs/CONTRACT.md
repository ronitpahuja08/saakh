# Saakh build contract

Shared by everyone building in this repo. The PRD (`docs/PRD.md`) says what to build; this file fixes the seams between parts. If a seam is wrong, say so in your report. Do not silently change it.

## Ownership (touch only your files)

| Owner | Files |
|---|---|
| parser | `app/numbers_hi.py`, `tests/test_numbers_hi.py` |
| logic | `app/main.py`, `app/flow.py`, `app/crosscheck.py`, `app/loan.py`, `app/llm.py`, `app/__init__.py`, `demo/statement.csv`, `tests/test_crosscheck.py`, `tests/test_loan.py`, `tests/test_flow.py` |
| report | `app/report.py`, `app/templates/report.html`, `app/static/report.css` |
| frontend | `app/static/index.html`, `app/static/app.js`, `app/static/style.css` |
| infra | `Dockerfile`, `docker-compose.yml`, `.env.example`, `requirements.txt`, `README.md`, `.gitignore`, `.dockerignore`, `demo/soundbox/*` |

Python 3.12 in Docker (the host has only 3.9: run tests with `docker run --rm -v "$PWD":/w -w /w python:3.12-slim sh -c "pip install -q -r requirements.txt && pytest -q"`). Requirements: fastapi, uvicorn[standard], jinja2, python-multipart, segno, httpx, pytest. No database, no front-end build step, no secrets needed.

## `app/numbers_hi.py` interface

```python
def parse_amount(text: str, kind: str = "rupees") -> dict | None
# kind: "rupees" | "rent" | "emi" | "share" | "years"
# returns {"value": int, "raw_text": str, "confidence": float, "flags": list[str],
#          "low": int|None, "high": int|None, "remainder": str}
# - finds the amount anywhere inside a sentence ("मुझे पचास हज़ार चाहिए माल के लिए" -> 50000)
# - remainder = text with the number phrase and currency words removed, trimmed (used for shop type / loan purpose)
# - flags: "range" (low/high set, value = high), "own" (kind=rent only, value 0),
#          "none" (kind=emi only, value 0), "digits", "roman"
# - kind="share": "सौ में से साठ" -> 60 (the leading "सौ में से" is the question's frame, not the answer)
# - None when nothing parses

def extract_amounts(text: str) -> list[int]      # every amount in the text, in order
def to_hindi_words(n: int) -> str                # 5000 -> "पाँच हज़ार", 56700 -> "छप्पन हज़ार सात सौ", 0 -> "शून्य"
def format_inr(n: int) -> str                    # 150000 -> "₹1,50,000" (Indian grouping)
def yes_no(text: str) -> str | None              # "yes" | "no" | None
```

## HTTP API (server owns the state machine)

Every flow response is a **Turn**:

```jsonc
{
  "session_id": "ab12cd34",
  "state": "CONSENT|ASK|CONFIRM|CROSSCHECK_LISTEN|GAP_QUESTION|READBACK|FIX|SEND_CONSENT|DONE|ENDED",
  "slot": "rent",                 // current slot id or null
  "say": ["हिंदी वाक्य", "..."],   // speak in order, one sentence each
  "listen": "answer|soundbox|none",
  "clip_key": "rent",             // upload the audio of the NEXT answer under this key; null = do not upload
  "heard": {"transcript": "पाँच हज़ार", "display": "₹5,000", "words_hi": "पाँच हज़ार", "ok": true} ,  // what was understood from the answer just sent, or null
  "profile": [                    // always all 8 rows, in question order
    {"slot": "rent", "label_hi": "किराया", "label_en": "Monthly rent",
     "display": "₹5,000", "words_hi": "पाँच हज़ार", "raw_text": "पाँच हज़ार", "note": "",
     "status": "pending|asking|confirmed|corrected|not_captured|skipped"}
  ],
  "crosscheck": {"source": "soundbox|statement", "label_hi": "नमूना: आज के भुगतान",
                 "payments": [{"amount": 50, "text": "पेटीएम पर पचास रुपये प्राप्त हुए"}],
                 "total": 620, "count": 5},          // null before the cross-check
  "loan": {"principal": 50000, "months": 12, "annual_rate": 0.24, "emi": 4728,
           "total": 56736, "per_day": 155, "spoken_total": 56700, "spoken_per_day": 155},  // null before TRUE_COST
  "report_url": "/report/ab12cd34",   // only when state == DONE
  "progress": {"step": 3, "total": 12}
}
```

The true cost is spoken as part of the turn that lands in `SEND_CONSENT` (its `say` holds the cost sentences then "क्या मैं यह भेज दूँ?").

| Route | Body | Returns |
|---|---|---|
| `GET /` | | `app/static/index.html` |
| `GET /static/*` | | static files |
| `GET /api/status` | | `{"llm": "set"\|"not set", "stt": "browser", "source": "soundbox"\|"statement", "rate": 0.24}` |
| `POST /api/session` | `{}` | Turn (state CONSENT) |
| `POST /api/answer` | `{"session_id", "transcript": "...", "event": "answer"}` | Turn. `event` is `answer` (default), `silence` (8 s of nothing heard), or `soundbox_done` |
| `POST /api/clip` | multipart: `session_id`, `key`, `file` (webm) | `{"ok": true}`. Re-upload overwrites. |
| `POST /api/soundbox` | `{"session_id", "transcript"}` | `{"payments": [...], "total", "count", "done": bool}` (`done` true when the owner said "बस") |
| `GET /api/soundbox/samples` | | `{"clips": ["/demo/soundbox/01.m4a", ...]}` (any audio files in `demo/soundbox/`) |
| `GET /demo/soundbox/*` | | the sample announcement audio |
| `GET /report/{sid}` | | lender file HTML |
| `GET /qr/{sid}.svg` | | QR of the absolute report URL (segno) |
| `GET /clip/{sid}/{key}.webm` | | audio |
| `DELETE /api/session/{sid}` | | `{"ok": true}`, removes memory + files |

### Voice: Sarvam first, browser as the no-key fallback

Voice is the product. When `SARVAM_API_KEY` is set, Sarvam does both listening and speaking; the key never reaches the browser. Without a key the app must still work fully, using Chrome's `SpeechRecognition` and `speechSynthesis`.

| Route | Body | Returns |
|---|---|---|
| `POST /api/stt` | multipart: `file` (webm/opus from MediaRecorder), optional `session_id` | `{"transcript": "..."}`; 503 `{"error": "stt_unavailable"}` when no key or Sarvam fails (browser then falls back) |
| `POST /api/tts` | `{"text": "हिंदी वाक्य"}` | audio bytes (`audio/wav` or `audio/mpeg`), cached on disk by hash of text+voice under `{DATA_DIR}/tts_cache/`; 503 when no key or failure |

`/api/status` reports `"stt": "sarvam"|"browser"` and `"tts": "sarvam"|"browser"`.

Sarvam facts checked today against docs.sarvam.ai (re-read https://docs.sarvam.ai/api-reference/speech-to-text/transcribe and https://docs.sarvam.ai/api-reference/text-to-speech/convert for model and speaker names before coding):
- Base `https://api.sarvam.ai`, header `api-subscription-key: <key>`.
- STT `POST /speech-to-text`, multipart fields `file`, `model` (`saaras:v3` / `saaras:v4`), `mode` (`transcribe`), `language_code` (`hi-IN`), optional `keyterms`. WebM/Opus accepted. Short clips (under 30 s). Response has `transcript`.
- TTS `POST /text-to-speech`, JSON `text` (max 2,500 chars), `language_code` (`hi-IN`), `speaker`, `model`, `pace`, `speech_sample_rate`, `output_audio_codec`. Response `audios`: list of base64 audio.
- Model and speaker are env-configurable: `SARVAM_STT_MODEL`, `SARVAM_TTS_MODEL`, `SARVAM_TTS_SPEAKER` (a warm female Hindi voice by default, since Saakh speaks as "पूछूँगी").

In Sarvam mode the browser runs one microphone pipeline only: MediaRecorder plus an energy-based end-of-speech detector (AnalyserNode). When the owner stops talking (~1.1 s of quiet after speech) the clip is sent to `/api/stt`, the same blob is uploaded to `/api/clip`, and the transcript goes to `/api/answer`. For the soundbox, each announcement is one detected segment: `/api/stt` then `/api/soundbox`.

Clip keys: `consent_start`, the eight slot ids, `gap_1`, `gap_2`, `consent_send`.
Silence: first `silence` event repeats the question; the second offers "बाद में"; saying "बाद में" marks the slot `skipped`.
With `CROSSCHECK_SOURCE=statement` the `CROSSCHECK_LISTEN` state is skipped; the server reads `demo/statement.csv` and goes straight on.

Env: `LLM_API_KEY`, `LLM_MODEL`, `SARVAM_API_KEY`, `SARVAM_STT_MODEL`, `SARVAM_TTS_MODEL`, `SARVAM_TTS_SPEAKER`, `CROSSCHECK_SOURCE` (default `soundbox`), `LOAN_ANNUAL_RATE` (default `0.24`), `PORT` (8000), `DATA_DIR` (default `/data` if writable else `./data`).

## Session dict (in memory, also written to `{DATA_DIR}/{sid}/session.json`)

```jsonc
{
  "id": "ab12cd34", "created_at": "2026-11-30T15:04:05+05:30", "state": "DONE",
  "slots": {                                  // keyed by slot id, all eight present
    "rent": {"value": 5000, "display": "₹5,000", "words_hi": "पाँच हज़ार", "raw_text": "पाँच हज़ार रुपये",
             "flags": [], "extra_text": "", "status": "confirmed", "corrected": false, "has_clip": true}
  },                                          // shop_type_years: value = years, extra_text = shop type; loan_need: extra_text = purpose
  "consent": {"start": {"ts": "...", "transcript": "हाँ", "has_clip": true},
              "send":  {"ts": "...", "transcript": "हाँ, भेज दीजिए", "has_clip": true}},
  "crosscheck": {"source": "soundbox", "label_hi": "...", "payments": [...], "total": 620, "count": 5,
                 "avg_sales_day": 6500, "seen_upi_day": 620, "implied_cash_pct": 90, "stated_cash_pct": 60,
                 "gap_points": 30, "supplier_debits": null},
  "gaps": [{"key": "gap_1", "kind": "less_upi|more_upi|supplier", "question_hi": "...",
            "transcript": "...", "summary_en": null, "has_clip": true}],
  "loan": { /* same as Turn.loan */ },
  "status": {"llm": "not set", "source": "soundbox"}
}
```

`app/report.py` exposes `render_report(session: dict, base_url: str = "") -> str`; `main.py` calls it.
`app/flow.py` exposes `SLOTS` (ordered list of dicts: `id, label_hi, label_en, question_hi, kind, lo, hi`) so the report can import labels.

## Look (frontend and report share this)

The subject's world is the Indian shop ledger (bahi-khata): pale ruled account paper, a red margin rule, blue column rules, fountain-pen ink, a rubber stamp. The app is a ledger page that writes itself as the owner speaks; the lender file is that same page, finished and printable.

```css
--paper: #EEF2E3;      /* ledger paper, faintly green */
--paper-deep: #E2E8D2; /* page edge, wells */
--ink: #16213A;        /* fountain-pen blue-black: all text */
--rule-blue: #8FB0CF;  /* horizontal and column rules */
--rule-red: #D4483B;   /* the margin rule; errors; "not captured" */
--marigold: #F0A202;   /* Saakh's voice, the listening state, the one accent */
--stamp: #1F6B4C;      /* confirmed stamp, success */
```

Type (Google Fonts, with system fallbacks, since the demo machine is online): display `Rozha One` for big Devanagari and Latin headings, text `Mukta` (400/500/700), figures `IBM Plex Mono` with tabular numerals. Never Inter, never emoji, no numbered "01/02" meta labels, no gradient blobs.

## Languages (added later; overrides anything above that says "Hindi only")

English is the main language. The owner picks a language on the start screen; everything Saakh says and the on-screen copy follow it.

| Tier | Languages | How |
|---|---|---|
| Full, works with no key | `en-IN` (default), `hi-IN` | Hand-written prompts in `flow.py`'s message catalog. Parsers: `app/numbers_en.py` and `app/numbers_hi.py`. Browser speech works for both. |
| Sarvam-powered, needs `SARVAM_API_KEY` | `bn-IN`, `ta-IN`, `te-IN`, `mr-IN`, `gu-IN`, `kn-IN`, `ml-IN`, `pa-IN` | Saakh's English sentences are machine-translated to the language (Sarvam translate, cached on disk, English on failure) and spoken with Sarvam TTS. The owner's speech is transcribed in their language AND translated to English by Sarvam STT; the English text is what gets parsed. Marked "beta" in the UI. |

`app/numbers_en.py` mirrors numbers_hi: `parse_amount(text, kind)`, `extract_amounts(text)`, `to_words(n)` (Indian English: "one lakh fifty thousand", "five thousand"), `yes_no(text)`. `format_inr` stays in numbers_hi.

API changes:
- `GET /api/status` adds `"languages": [{"code": "en-IN", "name": "English", "native": "English", "available": true, "beta": false}, ...]` (Sarvam-only languages have `available: false` without a key) and `"default_lang": "en-IN"`.
- `POST /api/session` body `{"lang": "en-IN"}` (default `en-IN`; unknown or unavailable -> `en-IN`). Every Turn carries `"lang"`.
- Turn text is in the session language: `say`, `heard.words` (new: the spoken-back words in the session language; `words_hi` stays for compatibility), `profile[].label` (new: label in the session language, English for beta languages), `profile[].words`, `crosscheck.label` (new).
- `POST /api/tts` body `{"text", "lang"}`. `POST /api/stt` multipart adds `lang` and optional `purpose` (`answer` | `soundbox`); returns `{"transcript": "<as spoken>", "transcript_en": "<English>" | null}`. Soundbox announcements may be Hindi or English whatever the session language: the server handles that.
- `POST /api/answer` and `POST /api/soundbox` accept optional `transcript_en`; the server parses with the session language's parser and falls back to the other texts. `raw_text` keeps the words as spoken.
- Browser fallback (no key): `SpeechRecognition.lang` and the `speechSynthesis` voice follow the session language; only `en-IN` and `hi-IN` are offered.
- The lender file keeps English labels; the owner's words appear in whatever language they spoke.

## Port of the earlier prototype's features (added last; overrides earlier sections where they conflict)

The team's first prototype (Node/React, read-only copy at `/private/tmp/claude-501/-Users-shreshthbehal--claude-spares-spare-mgwQqs/90992445-6c5b-4a3f-9711-6ca45a3a92fe/scratchpad/teammate/repo`, also in this repo's git history at `origin/main`) had features this build lacks. They are ported here, on this server. Read its `server/src/checks.js`, `statement.js`, `application.js`, `review.js`, `seed.js`, and `web/src/screens/Report.jsx`, `Lender.jsx`, `ReviewPanel.jsx` and port behaviour faithfully; improve wording only where it must fit this build.

Ownership additions: logic owns `app/statement.py`, `app/checks.py`, `app/review.py`, `app/seed.py`, their tests, `demo/sample-statement.csv` (the prototype's 3-month sample, already copied in); report owns `app/templates/lender.html` and `report.render_lender`; frontend owns everything under `app/static/` except `report.css`.

### Questions: ten slots
Order: `name` (text; "What is your name?"), `shop_type_years`, `sales_good_day`, `sales_slow_day`, `cash_share`, `rent`, `stock_monthly`, `household_monthly` (rupees; "How much does your household spend in a month?", sanity 0 to 5,00,000), `other_emi`, `loan_need`. `profile` has ten rows. Clip keys include the two new ids (and their `_alt`).

### Statement and checks
- `app/statement.py`: parse a bank/UPI CSV (the prototype's columns `date,description,counterparty,type,amount,balance`, and the older `date,description,credit,debit`), categorise rows, summarise: `{days, months, upi_daily_avg, customer_upi_count, supplier_monthly, top_suppliers: [{name, monthly}], cash_deposits_monthly, rent_monthly, emi_monthly, short: bool (under 30 days)}`.
- `POST /api/statement` multipart `session_id`, `file` (CSV, max 2 MB) -> `{"ok": true, "summary": {...}}` or 400 `{"error": "bad_statement", "message": "..."}`. Stored per session and used instead of the sample. Without an upload the sample `demo/sample-statement.csv` is used.
- `app/checks.py` `analyse(answers, summary, loan)` ports `checks.js`: checks `upi_sales`, `supplier`, `cash_deposits` (evidence), `margin` (illustrative ranges by business type), `adds_up`; plus `cashflow` lines and RBI microfinance indicators. Daily sales = average of good and slow day. The proposed EMI uses this build's loan maths (12 months, `LOAN_ANNUAL_RATE`), one consistent figure everywhere.
- `session["analysis"]`:
```jsonc
{"business": {"key": "kirana", "label": "Kirana / general store"},
 "statement": {"source": "sample|uploaded", "summary": {...}},
 "checks": [{"id": "upi_sales", "kind": "statement|evidence|story", "title": "...",
             "status": "match|mismatch|info",
             "display_status": "match|explained_consistent|explained|unexplained|not_asked|info",
             "numbers": {...}, "formula": "...", "question": "<as asked, session language>" ,
             "followup": {"key": "gap_1", "transcript": "...", "transcript_en": null, "has_clip": true} }],
 "cashflow": {"lines": [{"label": "Sales", "value": 195000, "how": "...", "source": "stated", "total": false}], "net_after_household": 0},
 "rbi": {"household_income_monthly": 0, "household_income_annual": 0, "within_income_limit": true,
         "repayment_cap": 0, "existing_emi": 0, "proposed_emi": 0, "total_emi": 0, "within_repayment_cap": true, "note": "..."},
 "assumptions": {...}}
```
- Cross-check step. `CROSSCHECK_SOURCE` default is now `both`: first the soundbox listening step (a live sample of today's payments, kept in `session["crosscheck"]` and shown as "Payments heard today"), then the statement checks. Gap questions come from mismatched checks in the order `upi_sales`, `supplier`, `margin`, `adds_up`; at most two are asked aloud (clips `gap_1`, `gap_2`); further mismatches get `display_status: "not_asked"`. If the explanation to `upi_sales` contains a new cash share ("about seventy percent cash"), recompute and tell the owner whether it now matches (`explained_consistent`), as the prototype did. Wording is always a question about how the money moves. `soundbox` and `statement` alone still work as before. `session["gaps"]` stays, each entry gaining `check_id`.
- Turn gains `"expect": "yesno|amount|text|free|none"` so the browser can offer its fallback controls.

### Lender side
- `GET /api/applications` -> `[{"id", "name", "shop", "loan", "created_at", "lang", "demo": bool, "review": {"decision", "label", "officer", "amount", "at"} | null}]` for every sent (DONE) application, newest first; applications are reloaded from disk at startup.
- `GET /lender` -> the applications list page (`report.render_lender(apps)`), linking to each `/report/{sid}`.
- `POST /api/review/{sid}` `{"officer", "decision": "approve|approve_lower|visit|more_info|decline", "amount", "notes"}` -> `{"ok": true, "review": {...}}` or 400 `{"error", "message"}`; rules as in the prototype's `review.js`; earlier decisions kept in `session["review_history"]`.
- `app/seed.py`: at startup, if absent, create one finished demo application ("Sunita Devi", kirana, the prototype's demo story) with `"demo": true`, id `5a11e7a0`, no audio clips. It is marked "Demo application" wherever shown.
- The lender file gains a second page: checks (status, formula, the question and the owner's explanation with play), cash flow, RBI microfinance indicators (marked illustrative), and the officer's decision panel (interactive on screen; printed as a record once decided). Page one stays the interview file.

Not ported: the Wispr API hook (no API access) and the Gemini fallback (this build uses `LLM_API_KEY` for the optional summary).
