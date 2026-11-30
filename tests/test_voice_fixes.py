"""Fixes from the first real-user test: tiny amounts get a 'ten or ten thousand?' check,
and an earlier answer can be corrected while answering a later question."""
import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="saakh_test_")
os.environ.pop("LLM_API_KEY", None)
os.environ.pop("SARVAM_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _soundbox(monkeypatch):
    monkeypatch.setenv("CROSSCHECK_SOURCE", "soundbox")


def start(lang="en-IN"):
    r = client.post("/api/session", json={"lang": lang})
    assert r.status_code == 200
    return r.json()["session_id"]


def ans(sid, text):
    r = client.post("/api/answer", json={"session_id": sid, "transcript": text, "event": "answer"})
    assert r.status_code == 200, r.text
    return r.json()


def say(t):
    return " ".join(t["say"]).lower()


def slot(t, sid):
    return next(r for r in t["profile"] if r["slot"] == sid)


def to_slow_day(lang="en-IN"):
    sid = start(lang)
    ans(sid, "yes")                        # consent
    ans(sid, "Sunita"); ans(sid, "yes")    # name
    ans(sid, "kirana shop, six years"); ans(sid, "yes")
    ans(sid, "ten thousand"); t = ans(sid, "yes")  # good day = 10,000
    assert t["slot"] == "sales_slow_day"
    return sid


def test_tiny_sales_amount_asks_ten_or_ten_thousand():
    sid = start()
    ans(sid, "yes"); ans(sid, "Sunita"); ans(sid, "yes"); ans(sid, "kirana, six years"); ans(sid, "yes")
    t = ans(sid, "10")                     # cut off: "ten ... thousand"
    assert "ten or ten thousand" in say(t)
    t = ans(sid, "ten thousand")
    assert t["state"] == "CONFIRM" and "ten thousand" in say(t)


def test_tiny_amount_yes_picks_the_thousand_reading():
    sid = start()
    ans(sid, "yes"); ans(sid, "Sunita"); ans(sid, "yes"); ans(sid, "kirana, six years"); ans(sid, "yes")
    ans(sid, "10")
    t = ans(sid, "yes")
    assert t["state"] == "CONFIRM" and "ten thousand" in say(t)


def test_normal_amounts_are_not_questioned():
    sid = start()
    ans(sid, "yes"); ans(sid, "Sunita"); ans(sid, "yes"); ans(sid, "kirana, six years"); ans(sid, "yes")
    t = ans(sid, "four thousand")
    assert t["state"] == "CONFIRM" and " or " not in say(t)


def test_correct_earlier_answer_while_answering_next_question():
    sid = to_slow_day()
    t = ans(sid, "Five thousand. Actually on a good day I earn twelve thousand, not ten")
    assert "changed sales on a good day to twelve thousand" in say(t)
    assert slot(t, "sales_good_day")["display"] == "₹12,000"
    # the slow-day answer in the same sentence is still taken
    assert t["state"] == "CONFIRM" and t["slot"] == "sales_slow_day" and "five thousand" in say(t)


def test_correction_alone_reasks_current_question():
    sid = to_slow_day()
    t = ans(sid, "Sorry, the good day is actually fifteen thousand")
    assert slot(t, "sales_good_day")["display"] == "₹15,000"
    assert t["state"] == "ASK" and t["slot"] == "sales_slow_day"
    assert "slow day" in say(t)


def test_not_x_but_y_takes_y():
    sid = to_slow_day()
    t = ans(sid, "good day is not ten but eleven thousand")
    assert slot(t, "sales_good_day")["display"] == "₹11,000"


def test_hindi_correction():
    sid = start("hi-IN")
    ans(sid, "हाँ"); ans(sid, "सुनीता"); ans(sid, "हाँ"); ans(sid, "किराने की दुकान, छह साल"); ans(sid, "हाँ")
    ans(sid, "दस हज़ार"); t = ans(sid, "हाँ")
    assert t["slot"] == "sales_slow_day"
    t = ans(sid, "पाँच हज़ार, असल में अच्छे दिन में बारह हज़ार होती है")
    assert slot(t, "sales_good_day")["display"] == "₹12,000"
    assert t["state"] == "CONFIRM" and t["slot"] == "sales_slow_day"


def test_mentioning_current_slot_is_not_a_correction():
    sid = to_slow_day()
    t = ans(sid, "On a slow day not much, about five thousand")
    assert slot(t, "sales_good_day")["display"] == "₹10,000"   # untouched
    assert t["state"] == "CONFIRM" and "five thousand" in say(t)


def test_later_questions_cannot_be_corrected_early():
    sid = to_slow_day()
    t = ans(sid, "five thousand, not rent of three thousand")  # rent comes later: ignore
    assert slot(t, "rent")["display"] == ""
