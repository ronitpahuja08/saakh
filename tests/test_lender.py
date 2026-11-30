import os
import tempfile

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="saakh_test_"))
os.environ.pop("SARVAM_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main, review, seed  # noqa: E402

client = TestClient(main.app)


def test_seed_demo_application():
    s = main.SESSIONS[seed.DEMO_ID]
    assert s["demo"] is True and s["state"] == "DONE" and s["lang"] == "hi-IN"
    assert all(sl["status"] in ("confirmed", "corrected") for sl in s["slots"].values())
    assert s["slots"]["name"]["value"] == "सुनीता देवी"
    assert s["slots"]["cash_share"]["value"] == 70 and s["slots"]["cash_share"]["updated_from"] == 50
    assert s["slots"]["rent"]["corrected"] is True
    c = {x["id"]: x for x in s["analysis"]["checks"]}
    assert c["upi_sales"]["display_status"] == "explained_consistent"
    assert c["upi_sales"]["followup"]["key"] == "gap_1" and "सत्तर परसेंट" in c["upi_sales"]["followup"]["transcript"]
    assert s["gaps"][0]["check_id"] == "upi_sales" and s["loan"]["emi"] == 4728
    assert s["analysis"]["statement"]["source"] == "sample"
    assert (main.DATA_DIR / seed.DEMO_ID / "session.json").is_file()
    assert not any(sl["has_clip"] for sl in s["slots"].values())
    # idempotent
    seed.ensure(main.SESSIONS, main.save, main.get_session)
    assert client.get(f"/report/{seed.DEMO_ID}").status_code == 200


def test_applications_list_and_lender_page():
    apps = client.get("/api/applications").json()
    demo = next(a for a in apps if a["id"] == seed.DEMO_ID)
    assert demo == {"id": "5a11e7a0", "name": "सुनीता देवी", "shop": "किराना की दुकान", "loan": 50000,
                    "created_at": "2026-11-28T15:30:00+05:30", "lang": "hi-IN", "demo": True,
                    "review": demo["review"]}
    assert all(a.get("id") for a in apps)
    assert [a["created_at"] for a in apps] == sorted([a["created_at"] for a in apps], reverse=True)
    r = client.get("/lender")
    assert r.status_code == 200 and "5a11e7a0" in r.text


def test_reload_from_disk():
    main.SESSIONS.pop(seed.DEMO_ID)
    main._load_all()
    assert seed.DEMO_ID in main.SESSIONS


@pytest.mark.parametrize("body,msg", [
    ({"decision": "approve", "amount": 1}, "officer's name"),
    ({"officer": "R. Mehta", "decision": "maybe"}, "Choose a decision"),
    ({"officer": "R. Mehta", "decision": "approve"}, "approved amount"),
    ({"officer": "R. Mehta", "decision": "approve", "amount": -5}, "approved amount"),
    ({"officer": "R. Mehta", "decision": "approve_lower", "amount": 50000}, "lower amount"),
])
def test_review_rules(body, msg):
    r = client.post(f"/api/review/{seed.DEMO_ID}", json=body)
    assert r.status_code == 400 and msg in r.json()["message"]


def test_review_records_and_keeps_history():
    r = client.post(f"/api/review/{seed.DEMO_ID}", json={"officer": "R. Mehta", "decision": "visit", "notes": "see shop"})
    assert r.status_code == 200 and r.json()["review"]["label"] == "Field visit needed"
    assert r.json()["review"]["amount"] is None
    r = client.post(f"/api/review/{seed.DEMO_ID}",
                    json={"officer": "R. Mehta", "decision": "approve_lower", "amount": "40000.4"})
    rv = r.json()["review"]
    assert rv["amount"] == 40000 and rv["decision"] == "approve_lower"
    s = main.SESSIONS[seed.DEMO_ID]
    assert s["review_history"][-1]["decision"] == "visit"
    a = next(x for x in client.get("/api/applications").json() if x["id"] == seed.DEMO_ID)
    assert a["review"]["decision"] == "approve_lower" and a["review"]["officer"] == "R. Mehta"
    assert set(a["review"]) == {"decision", "label", "officer", "amount", "at"}


def test_review_unit_rules():
    s = {"slots": {"loan_need": {"value": 50000, "status": "confirmed"}}}
    assert review.apply_review(s, {"officer": "A", "decision": "decline"})["label"] == "Declined by officer"
    assert review.apply_review(s, {"officer": "A", "decision": "approve", "amount": 50000})["amount"] == 50000
    assert len(s["review_history"]) == 1


def test_review_unknown_or_unsent():
    assert client.post("/api/review/ffffffff", json={}).status_code == 404
    sid = client.post("/api/session", json={}).json()["session_id"]
    r = client.post(f"/api/review/{sid}", json={"officer": "A", "decision": "visit"})
    assert r.status_code == 400 and r.json()["error"] == "not_sent"
    assert sid not in [a["id"] for a in client.get("/api/applications").json()]


def test_statement_upload_good_and_bad():
    sid = client.post("/api/session", json={}).json()["session_id"]
    good = (main.ROOT / "demo" / "statement.csv").read_bytes()
    r = client.post("/api/statement", data={"session_id": sid}, files={"file": ("s.csv", good, "text/csv")})
    assert r.status_code == 200 and r.json()["ok"] and r.json()["summary"]["days"] == 30
    assert main.SESSIONS[sid]["statement"]["source"] == "uploaded"
    r = client.post("/api/statement", data={"session_id": sid}, files={"file": ("s.csv", b"foo,bar\n1,2\n", "text/csv")})
    assert r.status_code == 400 and r.json()["error"] == "bad_statement" and "columns" in r.json()["message"]
    big = b"date,description,amount\n" + b"2026-11-01,UPI,1\n" * 200000
    r = client.post("/api/statement", data={"session_id": sid}, files={"file": ("s.csv", big, "text/csv")})
    assert r.status_code == 400 and "2 MB" in r.json()["message"]
    assert client.post("/api/statement", data={"session_id": "zzzzzzzz"},
                       files={"file": ("s.csv", good, "text/csv")}).status_code == 404
