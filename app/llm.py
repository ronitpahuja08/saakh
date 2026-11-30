"""Optional one-line English summary of an owner's explanation. No-op without LLM_API_KEY. Never raises."""
import os

import httpx

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-haiku-5-5"

PROMPT = (
    "A small shop owner in India answered a loan interviewer's question in Hindi. "
    "Write ONE short neutral English sentence summarising what they said, for a loan officer. "
    "Do not judge, add facts or give advice. Output only the sentence.\n\nOwner's words: "
)


def _key() -> str:
    k = os.environ.get("LLM_API_KEY", "").strip()
    v = k.lower()
    # Dummy values from .env.example count as "not set".
    if v.startswith(("your-", "your_", "<")) or v.endswith("-here") or v in {"changeme", "placeholder", "xxx"}:
        return ""
    return k


def is_set() -> bool:
    return bool(_key())


def summarise_explanation(hindi_text: str) -> str | None:
    key = _key()
    if not key or not hindi_text or not hindi_text.strip():
        return None
    try:
        r = httpx.post(
            API_URL,
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={
                "model": os.environ.get("LLM_MODEL", "").strip() or DEFAULT_MODEL,
                "max_tokens": 120,
                "messages": [{"role": "user", "content": PROMPT + hindi_text.strip()[:2000]}],
            },
            timeout=8.0,
        )
        if r.status_code != 200:
            return None
        parts = [b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text"]
        text = " ".join(" ".join(parts).split())
        return text[:300] or None
    except Exception:
        return None
