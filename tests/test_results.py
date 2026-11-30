"""What the owner gets back: simulated offers, Business Passport, coaching."""
import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="saakh_test_")
os.environ.pop("SARVAM_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("SAAKH_STORY", "1")
    monkeypatch.setenv("CROSSCHECK_SOURCE", "statement")


def ans(sid, text, event="answer"):
    r = client.post("/api/answer", json={"session_id": sid, "transcript": text, "event": event})
    assert r.status_code == 200, r.text
    return r.json()


def finished(story, lang="en-IN"):
    sid = client.post("/api/session", json={"lang": lang}).json()["session_id"]
    t = ans(sid, "yes")
    t = ans(sid, story)
    for _ in range(40):  # answer whatever is left: yes to confirms, a figure to questions
        if t["state"] == "DONE":
            break
        if t["state"] in ("ASK",):
            t = ans(sid, {"name": "Sunita", "shop_type_years": "kirana shop six years", "cash_share": "fifty",
                          "rent": "three thousand five hundred", "stock_monthly": "seventy two thousand",
                          "household_monthly": "nine thousand", "other_emi": "fifteen hundred",
                          "loan_need": "fifty thousand for a fridge", "sales_good_day": "four thousand",
                          "sales_slow_day": "two thousand"}.get(t["slot"], "five thousand"))
        elif t["state"] == "GAP_QUESTION":
            t = ans(sid, "most customers pay cash, about seventy out of a hundred")
        elif t["state"] == "CROSSCHECK_LISTEN":
            t = ans(sid, "", event="soundbox_done")
        else:
            t = ans(sid, "yes")
    assert t["state"] == "DONE", t["state"]
    r = client.get(f"/api/result/{sid}")
    assert r.status_code == 200
    return r.json()


STORY = ("My name is Sunita. Kirana shop, six years. Good day four thousand, slow day two thousand. "
         "Fifty out of a hundred in cash. Rent three thousand five hundred. Stock seventy two thousand a month. "
         "Household nine thousand. Other instalment fifteen hundred. I need fifty thousand for a fridge.")


def test_results_have_offers_passport_tips_and_speech():
    r = finished(STORY)
    assert r["simulated"] is True
    assert len(r["offers"]) == 3 and {o["name"] for o in r["offers"]} == {"Lender A", "Lender B", "Lender C"}
    live = [o for o in r["offers"] if o["status"] == "offer"]
    assert live, r["offers"]
    best = [o for o in r["offers"] if o.get("best")]
    assert len(best) == 1 and r["best"] == best[0]["id"]
    for o in live:
        assert o["amount"] <= 50000 and o["emi"] > 0 and o["total"] >= o["amount"]
    p = r["passport"]
    assert p["name"] == "Sunita" and p["monthly_sales"] == 90000 and p["statement_days"]
    assert any(t["id"] == "upi" for t in r["tips"])
    assert r["say"] and "lenders looked at your file" in r["say"][0].lower()
    assert "Built by voice" in r["share_text"] and "/report/" in r["share_text"]


def test_best_offer_covers_the_full_amount_when_one_can():
    r = finished(STORY)
    best = next(o for o in r["offers"] if o.get("best"))
    full = [o for o in r["offers"] if o.get("full")]
    if full:
        assert best.get("full") and best["total"] == min(o["total"] for o in full)


def test_impossible_spending_gives_no_offers_and_honest_coaching():
    story = ("My name is Ravi. Tea stall, two years. Good day one thousand, slow day five hundred. "
             "Fifty out of a hundred in cash. Household spending forty thousand. I need fifty thousand.")
    r = finished(story)
    assert all(o["status"] == "not_yet" for o in r["offers"])
    assert r["best"] is None
    assert "need a little more" in r["say"][0].lower()


def test_hindi_results_speech():
    r = finished("मेरा नाम सुनीता है। किराने की दुकान, छह साल। अच्छे दिन में चार हज़ार, हल्के दिन में दो हज़ार। "
                 "किराया साढ़े तीन हज़ार। घर का खर्च नौ हज़ार। पचास हज़ार चाहिए।", lang="hi-IN")
    assert r["say"] and ("संस्थाओं" in r["say"][0])


def test_result_for_unknown_session_is_404():
    assert client.get("/api/result/nope1234").status_code == 404
