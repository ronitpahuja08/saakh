"""'Tell me about your shop': one free answer fills the record; only missing questions are asked."""
import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="saakh_test_")
os.environ.pop("SARVAM_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _story_on(monkeypatch):
    monkeypatch.setenv("SAAKH_STORY", "1")
    monkeypatch.setenv("CROSSCHECK_SOURCE", "soundbox")


def start(lang="en-IN"):
    return client.post("/api/session", json={"lang": lang}).json()["session_id"]


def ans(sid, text, event="answer"):
    r = client.post("/api/answer", json={"session_id": sid, "transcript": text, "event": event})
    assert r.status_code == 200, r.text
    return r.json()


def disp(t, sid):
    return next(r for r in t["profile"] if r["slot"] == sid)["display"]


def test_consent_leads_to_the_open_story_question():
    sid = start()
    t = ans(sid, "yes")
    assert t["state"] == "STORY" and "in your own words" in " ".join(t["say"])
    assert t["expect"] == "free"


def test_full_english_story_fills_everything_it_hears():
    sid = start()
    ans(sid, "yes")
    t = ans(sid, "My name is Sunita. We sell groceries, it has been six years. On a good day I make ten thousand, "
                 "on a slow day five thousand. About fifty out of a hundred comes in cash. Rent is three thousand "
                 "five hundred. I buy seventy two thousand of stock a month. Household spending is nine thousand. "
                 "I pay fifteen hundred for another loan. I need fifty thousand for a new fridge.")
    say = " ".join(t["say"])
    assert "noted" in say
    assert disp(t, "name") == "Sunita"
    assert disp(t, "sales_good_day") == "₹10,000"
    assert disp(t, "sales_slow_day") == "₹5,000"
    assert disp(t, "rent") == "₹3,500"
    assert disp(t, "stock_monthly") == "₹72,000"
    assert disp(t, "household_monthly") == "₹9,000"
    assert disp(t, "loan_need") == "₹50,000"
    assert disp(t, "other_emi") == "₹1,500"          # "another loan" is an EMI, not the loan asked for
    rent_words = next(r for r in t["profile"] if r["slot"] == "rent")["raw_text"].lower()
    assert "rent" in rent_words and "fridge" not in rent_words   # each row keeps only its own words
    # whatever it could not hear is asked next, not the whole list again
    assert t["state"] in ("ASK", "CROSSCHECK_LISTEN")


def test_partial_story_asks_only_the_missing_questions():
    sid = start()
    ans(sid, "yes")
    t = ans(sid, "I run a kirana shop for six years. On a good day ten thousand, slow day five thousand.")
    assert disp(t, "sales_good_day") == "₹10,000" and disp(t, "sales_slow_day") == "₹5,000"
    assert t["state"] == "ASK" and t["slot"] == "name"   # name was not said
    ans(sid, "Sunita"); t = ans(sid, "yes")
    assert t["slot"] == "cash_share"                       # good/slow day skipped


def test_hindi_story():
    sid = start("hi-IN")
    ans(sid, "हाँ")
    t = ans(sid, "किराने की दुकान है, छह साल से। अच्छे दिन में दस हज़ार, हल्के दिन में पाँच हज़ार। "
                 "किराया साढ़े तीन हज़ार। घर का खर्च नौ हज़ार। पचास हज़ार चाहिए फ्रिज के लिए।")
    assert disp(t, "sales_good_day") == "₹10,000"
    assert disp(t, "sales_slow_day") == "₹5,000"
    assert disp(t, "rent") == "₹3,500"
    assert disp(t, "household_monthly") == "₹9,000"
    assert disp(t, "loan_need") == "₹50,000"


def test_empty_or_silent_story_falls_back_to_questions():
    sid = start()
    ans(sid, "yes")
    t = ans(sid, "", event="silence")
    assert t["state"] == "ASK" and t["slot"] == "name"
    sid = start()
    ans(sid, "yes")
    t = ans(sid, "umm I don't know")
    assert t["state"] == "ASK" and t["slot"] == "name"


def test_own_shop_in_story_means_no_rent():
    sid = start()
    ans(sid, "yes")
    t = ans(sid, "The shop is our own, so no rent. On a good day eight thousand.")
    assert "own" in disp(t, "rent").lower() or disp(t, "rent") in ("Own", "own premises", "अपनी")
