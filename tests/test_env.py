"""The .env.example placeholders must behave exactly like 'not set'."""
from pathlib import Path

from app import llm, sarvam

ROOT = Path(__file__).resolve().parent.parent


def test_placeholder_keys_count_as_not_set(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "your-sarvam-api-key-here")
    monkeypatch.setenv("LLM_API_KEY", "your-anthropic-api-key-here")
    assert sarvam.enabled() is False
    assert llm.is_set() is False


def test_real_looking_keys_count_as_set(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_live_abc123")
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-abc123")
    assert sarvam.enabled() is True
    assert llm.is_set() is True


def test_blank_keys_count_as_not_set(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "  ")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert sarvam.enabled() is False
    assert llm.is_set() is False


def test_env_example_lists_every_variable_the_app_reads():
    """Judges read .env.example to see every variable; keep it complete."""
    import re
    used = set()
    for f in (ROOT / "app").glob("*.py"):
        used |= set(re.findall(r"""environ\.get\(\s*["']([A-Z_]+)["']""", f.read_text(encoding="utf-8")))
    listed = {line.split("=", 1)[0].strip() for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
              if "=" in line and not line.lstrip().startswith("#")}
    assert used, "no environment variables found"
    assert used <= listed, f"missing from .env.example: {sorted(used - listed)}"
    # Every listed key has a placeholder or default value, not a blank.
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            assert line.split("=", 1)[1].strip(), f"blank value in .env.example: {line}"
