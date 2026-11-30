import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="saakh_test_")
os.environ.pop("LLM_API_KEY", None)
os.environ.pop("SARVAM_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

client = TestClient(main.app)

ANSWERS = {
    "name": "मेरा नाम सुनीता देवी है",
    "shop_type_years": "किराने की दुकान है, दस साल से",
    "sales_good_day": "आठ हज़ार",
    "sales_slow_day": "पाँच हज़ार",
    "cash_share": "सौ में से साठ",
    "rent": "अपनी है",
    "stock_monthly": "एक लाख अस्सी हज़ार",
    "household_monthly": "नौ हज़ार",
    "other_emi": "कोई नहीं",
    "loan_need": "पचास हज़ार चाहिए माल के लिए",
}


@pytest.fixture(autouse=True)
def _soundbox(monkeypatch):
    monkeypatch.setenv("CROSSCHECK_SOURCE", "soundbox")


def start(lang="hi-IN"):
    r = client.post("/api/session", json={"lang": lang} if lang else {})
    assert r.status_code == 200
    return r.json()


def ans(sid, text="", event="answer"):
    r = client.post("/api/answer", json={"session_id": sid, "transcript": text, "event": event})
    assert r.status_code == 200, r.text
    t = r.json()
    check_shape(t)
    return t


def check_shape(t):
    for k in ("session_id", "state", "lang", "slot", "say", "listen", "clip_key", "heard", "profile",
              "crosscheck", "loan", "report_url", "progress"):
        assert k in t
    assert len(t["profile"]) == 10
    assert [r["slot"] for r in t["profile"]] == list(main.flow.ORDER)
    assert t["progress"]["total"] == 14
    assert t["expect"] in ("yesno", "amount", "text", "free", "none")
    assert all("label" in r and "words" in r for r in t["profile"])
    if t["heard"] is not None:
        assert "words" in t["heard"] and "words_hi" in t["heard"]
    if t["crosscheck"] is not None:
        assert "label" in t["crosscheck"]
    assert all(isinstance(x, str) and x for x in t["say"])


def row(t, slot):
    return next(r for r in t["profile"] if r["slot"] == slot)


def interview(sid, answers=ANSWERS, stop_before=None, yes="हाँ"):
    t = ans(sid, yes)
    for slot in main.flow.ORDER:
        if slot == stop_before:
            return t
        assert t["state"] == "ASK" and t["slot"] == slot and t["clip_key"] == slot
        t = ans(sid, answers[slot])
        assert t["state"] == "CONFIRM" and t["clip_key"] == slot + "_alt", t
        t = ans(sid, yes)
    return t


def test_happy_path_soundbox():
    t = start()
    sid = t["session_id"]
    assert len(sid) == 8 and t["state"] == "CONSENT" and t["clip_key"] == "consent_start"
    assert t["say"][-1] == "क्या आप तैयार हैं?"
    assert t["progress"]["step"] == 1

    t = ans(sid, "हाँ")
    assert t["state"] == "ASK" and t["slot"] == "name" and t["expect"] == "text"
    assert t["say"] == ["आपका नाम क्या है?"]
    t = ans(sid, ANSWERS["name"])
    assert t["state"] == "CONFIRM" and t["say"] == ["सुनीता देवी।", "सही है?"] and t["expect"] == "yesno"
    t = ans(sid, "हाँ")
    assert t["slot"] == "shop_type_years" and row(t, "name")["display"] == "सुनीता देवी"
    t = ans(sid, ANSWERS["shop_type_years"])
    assert t["state"] == "CONFIRM" and "दस साल से।" in t["say"][0] and "किराने" in t["say"][0]
    t = ans(sid, "हाँ")
    t = ans(sid, "आठ हज़ार")
    assert t["say"] == ["आठ हज़ार रुपये।", "सही है?"]
    assert t["heard"]["display"] == "₹8,000" and t["heard"]["words_hi"] == "आठ हज़ार" and t["heard"]["ok"]
    t = ans(sid, "हाँ")
    assert row(t, "sales_good_day")["status"] == "confirmed" and row(t, "sales_good_day")["display"] == "₹8,000"
    t = ans(sid, "पाँच हज़ार"); t = ans(sid, "हाँ")
    t = ans(sid, "सौ में से साठ")
    assert t["say"] == ["सौ में से साठ रुपये नकद।", "सही है?"]
    t = ans(sid, "हाँ")
    t = ans(sid, "अपनी है")
    assert t["say"] == ["अपनी दुकान।", "सही है?"]
    t = ans(sid, "हाँ")
    t = ans(sid, "एक लाख अस्सी हज़ार"); t = ans(sid, "हाँ")
    assert t["slot"] == "household_monthly" and t["say"] == ["घर का महीने का खर्च कितना है?"] and t["expect"] == "amount"
    t = ans(sid, "नौ हज़ार")
    assert t["say"] == ["नौ हज़ार रुपये।", "सही है?"]
    t = ans(sid, "हाँ")
    t = ans(sid, "कोई नहीं")
    assert t["say"] == ["कोई किस्त नहीं।", "सही है?"]
    t = ans(sid, "हाँ")
    t = ans(sid, ANSWERS["loan_need"]); t = ans(sid, "हाँ")
    assert t["state"] == "CROSSCHECK_LISTEN" and t["listen"] == "soundbox" and t["clip_key"] is None
    assert t["crosscheck"]["count"] == 0

    for seg in ["पेटीएम पर पचास रुपये प्राप्त हुए", "फोनपे पर दो सौ रुपये प्राप्त हुए",
                "पेटीएम पर एक सौ बीस रुपये प्राप्त हुए", "फोनपे पर डेढ़ सौ रुपये प्राप्त हुए",
                "पेटीएम पर सौ रुपये प्राप्त हुए"]:
        r = client.post("/api/soundbox", json={"session_id": sid, "transcript": seg}).json()
    assert r["count"] == 5 and r["total"] == 620 and r["done"] is False
    r = client.post("/api/soundbox", json={"session_id": sid, "transcript": "बस"}).json()
    assert r["done"] is True

    t = ans(sid, "", "soundbox_done")
    assert t["state"] == "GAP_QUESTION" and t["clip_key"] == "gap_1"
    assert t["say"][-1] == "बाकी पैसा कैसे आता है?"
    assert t["crosscheck"]["total"] == 620

    t = ans(sid, "बाकी लोग नकद देते हैं, कुछ उधार भी")
    assert t["state"] == "READBACK" and t["say"][-1] == "सब सही है?"
    assert any("आठ हज़ार" in s for s in t["say"])
    assert 4 <= len([s for s in t["say"] if s not in ("धन्यवाद।", "सब सही है?")]) <= 6
    assert "आपका नाम सुनीता देवी है।" in t["say"]
    assert "महीने का माल एक लाख अस्सी हज़ार रुपये का, घर का खर्च नौ हज़ार रुपये महीना, और कोई किस्त नहीं।" in t["say"]

    t = ans(sid, "हाँ")
    assert t["state"] == "SEND_CONSENT" and t["clip_key"] == "consent_send"
    assert t["say"][0] == "पचास हज़ार का लोन, बारह महीने के लिए।"
    assert "छप्पन हज़ार सात सौ" in t["say"][1] and "एक सौ पचपन" in t["say"][1]
    assert t["say"][-1] == "क्या मैं यह भेज दूँ?"
    assert t["loan"]["emi"] == 4728 and t["loan"]["spoken_total"] == 56700

    t = ans(sid, "हाँ, भेज दीजिए")
    assert t["state"] == "DONE" and t["report_url"] == f"/report/{sid}" and t["listen"] == "none"
    assert t["say"] == ["भेज दिया।", "कंपनी दो दिन में आपसे बात करेगी।"]

    s = main.SESSIONS[sid]
    assert s["gaps"][0]["transcript"] == "बाकी लोग नकद देते हैं, कुछ उधार भी"
    assert s["gaps"][0]["kind"] == "less_upi"
    assert s["consent"]["start"]["transcript"] == "हाँ"
    assert s["consent"]["send"]["transcript"] == "हाँ, भेज दीजिए"
    assert s["slots"]["shop_type_years"]["value"] == 10
    assert "किराने" in s["slots"]["shop_type_years"]["extra_text"]
    assert s["slots"]["loan_need"]["extra_text"] == "माल"
    assert s["slots"]["rent"]["flags"] == ["own"]
    assert s["crosscheck"]["gap_points"] == 30
    assert (main.DATA_DIR / sid / "session.json").is_file()

    # clips, report, QR, delete
    r = client.post("/api/clip", data={"session_id": sid, "key": "rent"},
                    files={"file": ("a.webm", b"\x1aE\xdf\xa3fake", "audio/webm")})
    assert r.json() == {"ok": True}
    assert main.SESSIONS[sid]["slots"]["rent"]["has_clip"] is True
    r = client.get(f"/clip/{sid}/rent.webm")
    assert r.status_code == 200 and r.content.startswith(b"\x1aE")
    assert client.get(f"/report/{sid}").status_code == 200
    r = client.get(f"/qr/{sid}.svg")
    assert r.status_code == 200 and b"<svg" in r.content
    assert client.delete(f"/api/session/{sid}").json() == {"ok": True}
    assert not (main.DATA_DIR / sid).exists()
    assert client.post("/api/answer", json={"session_id": sid, "transcript": "हाँ"}).status_code == 404


def test_no_at_confirm_reasks_and_fresh_amount_is_correction():
    sid = start()["session_id"]
    t = interview(sid, stop_before="sales_good_day")
    t = ans(sid, "आठ हज़ार")
    t = ans(sid, "नहीं")
    assert t["state"] == "ASK" and t["slot"] == "sales_good_day" and t["clip_key"] == "sales_good_day"
    assert t["say"][0] == "ठीक है, फिर से बताइए।"
    t = ans(sid, "नौ हज़ार")
    assert t["say"][0] == "नौ हज़ार रुपये।"
    t = ans(sid, "नहीं, दस हज़ार")
    assert t["state"] == "CONFIRM" and t["say"][0] == "दस हज़ार रुपये।"
    t = ans(sid, "हाँ जी")
    assert t["slot"] == "sales_slow_day" and row(t, "sales_good_day")["display"] == "₹10,000"


def test_three_failures_not_captured():
    sid = start()["session_id"]
    interview(sid, stop_before="sales_good_day")
    t = ans(sid, "पता नहीं भाई")
    assert t["say"] == ["मुझे रकम समझ नहीं आई, एक बार फिर बोलिए।"] and t["slot"] == "sales_good_day"
    t = ans(sid, "आठ हज़ार")
    t = ans(sid, "नहीं")
    assert t["state"] == "ASK"
    t = ans(sid, "उम्म")
    assert t["slot"] == "sales_slow_day" and row(t, "sales_good_day")["status"] == "not_captured"
    assert t["say"][0] == "कोई बात नहीं, आगे बढ़ते हैं।"


def test_range_asks_which():
    sid = start()["session_id"]
    interview(sid, stop_before="sales_good_day")
    t = ans(sid, "चार पाँच हज़ार")
    assert t["state"] == "ASK" and t["say"] == ["चार हज़ार या पाँच हज़ार?"]
    t = ans(sid, "पाँच हज़ार")
    assert t["state"] == "CONFIRM" and t["say"][0] == "पाँच हज़ार रुपये।"
    t = ans(sid, "हाँ")
    t = ans(sid, "छह हज़ार")  # slow day above good day: confirmed gently, not rejected
    assert t["say"] == ["छह हज़ार रुपये।", "यह अच्छे दिन की बिक्री से ज़्यादा है।", "सही है?"]
    t = ans(sid, "हाँ")
    assert t["slot"] == "cash_share" and row(t, "sales_slow_day")["status"] == "confirmed"


def test_silence_then_skip():
    sid = start()["session_id"]
    interview(sid, stop_before="sales_good_day")
    t = ans(sid, "", "silence")
    assert t["state"] == "ASK" and t["say"] == ["अच्छे दिन में कितने रुपये की बिक्री होती है?"]
    t = ans(sid, "", "silence")
    assert "बाद में" in " ".join(t["say"])
    t = ans(sid, "बाद में")
    assert t["slot"] == "sales_slow_day" and row(t, "sales_good_day")["status"] == "skipped"
    # three silences also skip
    ans(sid, "", "silence"); ans(sid, "", "silence")
    t = ans(sid, "", "silence")
    assert t["slot"] == "cash_share" and row(t, "sales_slow_day")["status"] == "skipped"


def test_consent_no_ends():
    sid = start()["session_id"]
    t = ans(sid, "नहीं")
    assert t["state"] == "ENDED" and t["listen"] == "none" and t["say"]
    t = ans(sid, "हाँ")
    assert t["state"] == "ENDED" and t["say"] == []


def test_readback_correction():
    sid = start()["session_id"]
    interview(sid)
    for seg in ["पेटीएम पर पचास रुपये प्राप्त हुए", "बस"]:
        client.post("/api/soundbox", json={"session_id": sid, "transcript": seg})
    t = ans(sid, "", "soundbox_done")
    assert t["state"] == "GAP_QUESTION"
    t = ans(sid, "उधार चलता है")
    assert t["state"] == "READBACK"
    t = ans(sid, "किराया गलत है")
    assert t["state"] == "FIX" and t["slot"] == "rent" and t["clip_key"] == "rent"
    t = ans(sid, "पाँच हज़ार")
    assert t["state"] == "CONFIRM" and t["say"][0] == "पाँच हज़ार रुपये।"
    t = ans(sid, "हाँ")
    assert t["state"] == "READBACK" and row(t, "rent")["status"] == "corrected"
    assert any("किराया पाँच हज़ार रुपये" in s for s in t["say"])
    assert main.SESSIONS[sid]["slots"]["rent"]["corrected"] is True
    # plain "नहीं" asks which; unknown answer asks again; keyword fixes
    t = ans(sid, "नहीं")
    assert t["state"] == "FIX" and t["slot"] is None and t["say"] == ["कौन सी बात गलत है?"]
    t = ans(sid, "वो वाली")
    assert t["say"][-1] == "कौन सी बात गलत है?"
    t = ans(sid, "हल्के दिन की बिक्री")
    assert t["slot"] == "sales_slow_day"
    t = ans(sid, "छह हज़ार"); t = ans(sid, "हाँ")
    assert t["state"] == "READBACK"
    t = ans(sid, "हाँ")
    assert t["state"] == "SEND_CONSENT"
    t = ans(sid, "नहीं")
    assert t["state"] == "READBACK" and t["say"][-1] == "कौन सी बात बदलनी है?"
    t = ans(sid, "माल")
    assert t["state"] == "FIX" and t["slot"] == "stock_monthly"


def test_statement_source(monkeypatch):
    monkeypatch.setenv("CROSSCHECK_SOURCE", "statement")
    sid = start()["session_id"]
    assert client.get("/api/status").json()["source"] == "statement"
    t = interview(sid)
    assert t["state"] == "GAP_QUESTION" and t["clip_key"] == "gap_1"
    assert t["crosscheck"]["source"] == "statement"
    assert t["say"][-1] == "बाकी पैसा कैसे आता है?"
    t = ans(sid, "बाकी नकद आता है")
    assert t["state"] == "GAP_QUESTION" and t["clip_key"] == "gap_2"
    assert t["say"][-1] == "बाकी माल कैसे खरीदते हैं?"
    t = ans(sid, "कुछ माल नकद में मंडी से लेते हैं")
    assert t["state"] == "READBACK"
    gaps = main.SESSIONS[sid]["gaps"]
    assert [g["key"] for g in gaps] == ["gap_1", "gap_2"] and gaps[1]["kind"] == "supplier"
    assert gaps[1]["summary_en"] is None


def test_gibberish_out_of_range_and_missing_loan():
    sid = start()["session_id"]
    t = ans(sid, "asdf qwerty")
    assert t["state"] == "CONSENT"
    t = ans(sid, "हाँ")
    t = ans(sid, "!!!")
    assert t["say"] == ["मुझे नाम समझ नहीं आया, एक बार फिर बोलिए।"] and t["slot"] == "name"
    t = ans(sid, "सुनीता"); t = ans(sid, "हाँ")
    t = ans(sid, "!!!")
    t = ans(sid, "किराना")
    assert t["say"] == ["और कितने साल से चल रही है?"]
    t = ans(sid, "पाँच साल")
    assert t["state"] == "CONFIRM" and "पाँच साल से।" in t["say"][0] and "किराना" in t["say"][0]
    t = ans(sid, "हाँ")
    t = ans(sid, "पचास लाख")
    assert t["say"] == ["आपने पचास लाख कहा।", "सही है?"]
    t = ans(sid, "हाँ")
    t = ans(sid, "नब्बे लाख")
    assert t["say"][0] == "आपने नब्बे लाख कहा।"
    t = ans(sid, "नहीं")
    t = ans(sid, "साठ लाख")
    assert t["say"][0] == "आपने साठ लाख कहा।"
    t = ans(sid, "हाँ")
    t = ans(sid, "सौ में से दो सौ")
    assert t["say"][0] == "आपने सौ में से दो सौ कहा।"
    t = ans(sid, "हाँ")
    for _ in range(3):
        t = ans(sid, "🙂🙂")
    assert t["slot"] == "stock_monthly" and row(t, "rent")["status"] == "not_captured"
    t = ans(sid, "बाद में"); t = ans(sid, "बाद में"); t = ans(sid, "बाद में")
    t = ans(sid, "बाद में")
    assert t["state"] == "CROSSCHECK_LISTEN"
    t = ans(sid, "", "silence")
    t = ans(sid, "", "silence")
    assert t["state"] == "READBACK"
    t = ans(sid, "हाँ")
    assert t["state"] == "SEND_CONSENT" and t["say"] == ["क्या मैं यह भेज दूँ?"] and t["loan"] is None
    t = ans(sid, "हाँ")
    assert t["state"] == "DONE"
    assert client.get(f"/report/{sid}").status_code == 200


def test_bad_inputs():
    assert client.post("/api/answer", json={"session_id": "../../etc", "transcript": "x"}).status_code == 404
    sid = start()["session_id"]
    r = client.post("/api/clip", data={"session_id": sid, "key": "../x"},
                    files={"file": ("a.webm", b"x", "audio/webm")})
    assert r.status_code == 400
    assert client.get(f"/clip/{sid}/nope.webm").status_code == 404
    assert client.get("/clip/zzzzzzzz/rent.webm").status_code == 404
    assert client.get("/qr/zzzz.svg").status_code == 404
    assert client.delete("/api/session/..").status_code in (400, 404, 405)


def test_misc_routes():
    assert client.get("/").status_code == 200
    s = client.get("/api/status").json()
    assert s["llm"] == "not set" and s["stt"] == "browser" and s["tts"] == "browser" and s["rate"] == 0.24
    assert "clips" in client.get("/api/soundbox/samples").json()
    r = client.post("/api/stt", files={"file": ("a.webm", b"x", "audio/webm")})
    assert r.status_code == 503 and r.json() == {"error": "stt_unavailable"}
    r = client.post("/api/tts", json={"text": "नमस्ते"})
    assert r.status_code == 503


def test_digit_range_from_sarvam_style():
    sid = start()["session_id"]
    interview(sid, stop_before="sales_good_day")
    t = ans(sid, "4-5 हज़ार")
    assert t["say"] == ["चार हज़ार या पाँच हज़ार?"]


EN_ANSWERS = {
    "name": "my name is sunita devi",
    "shop_type_years": "grocery shop, ten years",
    "sales_good_day": "eight thousand",
    "sales_slow_day": "5000",
    "cash_share": "sixty out of a hundred",
    "rent": "we own it",
    "stock_monthly": "one lakh eighty thousand",
    "household_monthly": "nine thousand",
    "other_emi": "none",
    "loan_need": "fifty thousand for stock",
}


def test_happy_path_english_default():
    t = start(None)
    sid = t["session_id"]
    assert t["lang"] == "en-IN" and t["state"] == "CONSENT"
    assert t["say"] == ["Hello.", "I am Saakh.",
                        "I will ask a few questions about your shop and send your answers to the lending company.",
                        "Your voice will be recorded.", "Are you ready?"]
    t = ans(sid, "yes")
    assert t["say"] == ["What is your name?"]
    t = ans(sid, EN_ANSWERS["name"])
    assert t["say"] == ["Sunita Devi.", "Is that right?"]
    t = ans(sid, "Sunita Kumari")  # a different name at the confirm is the corrected answer
    assert t["say"] == ["Sunita Kumari.", "Is that right?"]
    t = ans(sid, "yes")
    assert t["say"] == ["What does your shop sell, and how many years has it been running?"]
    assert row(t, "rent")["label"] == "Monthly rent"
    t = ans(sid, EN_ANSWERS["shop_type_years"])
    assert t["say"] == ["Grocery shop, for ten years.", "Is that right?"]
    t = ans(sid, "yes")
    t = ans(sid, "eight thousand")
    assert t["say"] == ["Eight thousand rupees.", "Is that right?"]
    assert t["heard"]["words"] == "eight thousand rupees" and t["heard"]["words_hi"] == "आठ हज़ार"
    t = ans(sid, "yes")
    t = ans(sid, "पाँच हज़ार")  # Hindi inside an English session still parses
    assert t["say"][0] == "Five thousand rupees."
    t = ans(sid, "haan")
    t = ans(sid, EN_ANSWERS["cash_share"])
    assert t["say"] == ["Sixty rupees in cash out of every hundred.", "Is that right?"]
    t = ans(sid, "yes")
    t = ans(sid, EN_ANSWERS["rent"])
    assert t["say"] == ["Your own shop.", "Is that right?"]
    t = ans(sid, "yes")
    t = ans(sid, EN_ANSWERS["stock_monthly"]); t = ans(sid, "yes")
    assert t["say"] == ["How much does your household spend in a month?"]
    t = ans(sid, "nine thousand"); t = ans(sid, "yes")
    t = ans(sid, "none")
    assert t["say"] == ["No other instalments.", "Is that right?"]
    t = ans(sid, "yes")
    t = ans(sid, EN_ANSWERS["loan_need"]); t = ans(sid, "yes")
    assert t["state"] == "CROSSCHECK_LISTEN" and t["say"][-1] == "Play the payment sounds, then say 'stop'."
    for seg in ["पेटीएम पर पचास रुपये प्राप्त हुए", "PhonePe पर ₹120 प्राप्त हुए", "Received four hundred fifty rupees on Paytm"]:
        client.post("/api/soundbox", json={"session_id": sid, "transcript": seg})
    r = client.post("/api/soundbox", json={"session_id": sid, "transcript": "stop"}).json()
    assert r["done"] and r["total"] == 620 and r["count"] == 3
    t = ans(sid, "", "soundbox_done")
    assert t["state"] == "GAP_QUESTION" and t["crosscheck"]["label"] == "Sample: today's payments"
    assert t["say"] == ["You mentioned sales of about six thousand five hundred rupees a day, with sixty out of every hundred in cash.",
                        "The soundbox heard six hundred twenty rupees.", "How does the rest of the money come in?"]
    t = ans(sid, "most customers pay cash, some take credit")
    assert t["state"] == "READBACK" and t["say"][-1] == "Is everything right?"
    assert "Your grocery shop has been running for ten years." in t["say"]
    assert "Sixty out of every hundred comes in cash, and the shop is your own." in t["say"]
    assert "You need fifty thousand rupees, for stock." in t["say"]
    t = ans(sid, "the rent is wrong")
    assert t["state"] == "FIX" and t["slot"] == "rent"
    t = ans(sid, "five thousand"); t = ans(sid, "yes")
    assert row(t, "rent")["status"] == "corrected" and row(t, "rent")["words"] == "five thousand rupees"
    t = ans(sid, "yes")
    assert t["state"] == "SEND_CONSENT"
    assert t["say"] == ["A loan of fifty thousand rupees for twelve months.",
                        "You would repay about fifty-six thousand seven hundred rupees in total, "
                        "which is about one hundred fifty-five rupees a day.",
                        "This is only an estimate; the lender decides the actual interest.", "Shall I send this?"]
    t = ans(sid, "yes, send it")
    assert t["state"] == "DONE" and t["say"] == ["Sent.", "The company will speak to you within two days."]
    s = main.SESSIONS[sid]
    assert s["lang"] == "en-IN" and s["slots"]["sales_good_day"]["raw_text"] == "eight thousand"
    assert s["slots"]["sales_good_day"]["words"] == "eight thousand rupees"
    assert s["slots"]["sales_good_day"]["words_hi"] == "आठ हज़ार"
    assert client.get(f"/report/{sid}").status_code == 200


def test_english_skip_and_silence():
    sid = start("en-IN")["session_id"]
    interview(sid, EN_ANSWERS, stop_before="sales_good_day", yes="yes")
    t = ans(sid, "", "silence")
    assert t["say"] == ["On a good day, how many rupees of sales do you make?"]
    t = ans(sid, "", "silence")
    assert t["say"] == ["No problem.", "If you don't remember now, just say 'later'."]
    t = ans(sid, "later")
    assert t["slot"] == "sales_slow_day" and row(t, "sales_good_day")["status"] == "skipped"
    t = ans(sid, "blah blah")
    assert t["say"] == ["I did not catch the amount. Please say it once more."]
    t = ans(sid, "four or five thousand")
    assert t["say"] == ["Four thousand or five thousand?"]


def test_consent_no_english():
    sid = start(None)["session_id"]
    t = ans(sid, "no")
    assert t["state"] == "ENDED" and t["say"] == ["No problem.", "Thank you, goodbye."]


def test_beta_language_without_key_falls_back_to_english():
    # without SARVAM_API_KEY a beta language is unavailable: the session falls back to English
    t = start("ta-IN")
    assert t["lang"] == "en-IN"
    langs = {l["code"]: l for l in client.get("/api/status").json()["languages"]}
    assert langs["ta-IN"]["available"] is False and langs["ta-IN"]["beta"] is True
    assert langs["en-IN"]["available"] and langs["hi-IN"]["available"]


def test_beta_language_translation_failure_keeps_english(monkeypatch):
    from app import flow, sarvam
    monkeypatch.setattr(sarvam, "enabled", lambda: True)
    calls = []

    def fail(text, lang):
        calls.append((text, lang))
        return None  # simulates any Sarvam failure
    monkeypatch.setattr(sarvam, "translate", fail)
    t = start("ta-IN")
    sid = t["session_id"]
    assert t["lang"] == "ta-IN" and t["say"][-1] == "Are you ready?"
    assert calls and all(l == "ta-IN" for _, l in calls)
    # the owner speaks Tamil; Sarvam's English translation is what gets parsed
    t = client.post("/api/answer", json={"session_id": sid, "transcript": "ஆமாம்", "transcript_en": "Yes"}).json()
    assert t["state"] == "ASK" and t["slot"] == "name"
    t = client.post("/api/answer", json={"session_id": sid, "transcript": "சுனிதா", "transcript_en": "Sunita"}).json()
    assert t["say"][0] == "சுனிதா."
    t = client.post("/api/answer", json={"session_id": sid, "transcript": "ஆமாம்", "transcript_en": "Yes"}).json()
    assert t["slot"] == "shop_type_years"
    t = client.post("/api/answer", json={"session_id": sid, "transcript": "மளிகைக் கடை, பத்து வருடம்",
                                         "transcript_en": "Grocery shop, ten years"}).json()
    assert t["state"] == "CONFIRM" and t["say"][-1] == "Is that right?"
    assert "ten years" in t["say"][0]
    t = client.post("/api/answer", json={"session_id": sid, "transcript": "ஆமாம்", "transcript_en": "Yes"}).json()
    assert row(t, "shop_type_years")["raw_text"] == "மளிகைக் கடை, பத்து வருடம்"
    assert row(t, "shop_type_years")["status"] == "confirmed"


def test_beta_language_translated(monkeypatch):
    from app import sarvam
    monkeypatch.setattr(sarvam, "enabled", lambda: True)
    monkeypatch.setattr(sarvam, "translate", lambda text, lang: f"[{lang}] {text}")
    t = start("bn-IN")
    assert t["say"][0] == "[bn-IN] Hello."
    t = ans(t["session_id"], "yes")
    assert t["say"] == ["[bn-IN] What is your name?"]
    assert row(t, "rent")["label"] == "Monthly rent"


def test_stt_route_with_mocked_sarvam(monkeypatch):
    from app import sarvam
    monkeypatch.setattr(sarvam, "enabled", lambda: True)
    seen = {}

    def fake_stt(audio, filename, ctype, lang, purpose):
        seen.update(lang=lang, purpose=purpose)
        return {"transcript": "x", "transcript_en": None}
    monkeypatch.setattr(sarvam, "stt", fake_stt)
    r = client.post("/api/stt", data={"lang": "hi-IN", "purpose": "soundbox"},
                    files={"file": ("a.webm", b"x", "audio/webm")})
    assert r.json() == {"transcript": "x", "transcript_en": None} and seen == {"lang": "hi-IN", "purpose": "soundbox"}


SUNITA_EN = {"name": "Sunita Devi", "shop_type_years": "kirana shop, six years", "sales_good_day": "3500",
             "sales_slow_day": "2500", "cash_share": "fifty out of a hundred", "rent": "3500",
             "stock_monthly": "seventy two thousand", "household_monthly": "nine thousand", "other_emi": "1500",
             "loan_need": "fifty thousand for a fridge"}
SUNITA_HI = {"name": "मेरा नाम सुनीता देवी है", "shop_type_years": "किराना की दुकान है, छह साल से",
             "sales_good_day": "साढ़े तीन हज़ार", "sales_slow_day": "ढाई हज़ार", "cash_share": "सौ में से पचास",
             "rent": "साढ़े तीन हज़ार", "stock_monthly": "बहत्तर हज़ार", "household_monthly": "नौ हज़ार",
             "other_emi": "पंद्रह सौ", "loan_need": "पचास हज़ार, नया फ्रिज लेना है"}


def _both_until_gap(monkeypatch, lang, answers, yes):
    monkeypatch.setenv("CROSSCHECK_SOURCE", "both")
    sid = start(lang)["session_id"]
    t = interview(sid, answers, yes=yes)
    assert t["state"] == "CROSSCHECK_LISTEN" and t["expect"] == "none"
    client.post("/api/soundbox", json={"session_id": sid, "transcript": "पेटीएम पर पचास रुपये प्राप्त हुए"})
    t = ans(sid, "", "soundbox_done")
    return sid, t


def test_both_source_english_sunita(monkeypatch):
    sid, t = _both_until_gap(monkeypatch, None, SUNITA_EN, "yes")
    assert t["state"] == "GAP_QUESTION" and t["clip_key"] == "gap_1" and t["expect"] == "free"
    assert t["crosscheck"]["label"] == "Payments heard today" and t["crosscheck"]["total"] == 50
    assert t["say"][0] == "Now I will compare your answers with the bank statement."
    assert t["say"][1] == "You said about three thousand rupees of sales a day, with fifty out of every hundred in cash."
    assert t["say"][-1] == "How does the rest of the money come in?"
    t = ans(sid, "most customers pay cash, about seventy percent")
    assert t["state"] == "READBACK"
    assert "With seventy out of every hundred in cash, the numbers now match." in t["say"]
    s = main.SESSIONS[sid]
    assert s["slots"]["cash_share"]["value"] == 70 and s["slots"]["cash_share"]["status"] == "corrected"
    assert s["gaps"][0]["check_id"] == "upi_sales" and s["gaps"][0]["update"] == {"field": "cash_share", "from": 50, "to": 70}
    c = {x["id"]: x for x in s["analysis"]["checks"]}
    assert c["upi_sales"]["display_status"] == "explained_consistent"
    assert c["upi_sales"]["question"].startswith("You said about three thousand rupees")
    assert c["supplier"]["display_status"] == "match" and c["cash_deposits"]["display_status"] == "info"
    assert s["analysis"]["rbi"]["proposed_emi"] == 4728
    t = ans(sid, "yes"); t = ans(sid, "yes")
    assert t["state"] == "DONE"
    assert sid in [a["id"] for a in client.get("/api/applications").json()]


def test_both_source_hindi_sunita(monkeypatch):
    sid, t = _both_until_gap(monkeypatch, "hi-IN", SUNITA_HI, "हाँ")
    assert t["say"][0] == "अब मैं आपके जवाब बैंक स्टेटमेंट से मिलाती हूँ।"
    assert t["say"][-1] == "बाकी पैसा कैसे आता है?"
    t = ans(sid, "असल में ज़्यादातर ग्राहक नकद ही देते हैं, करीब सत्तर परसेंट।")
    assert "सौ में से सत्तर नकद के हिसाब से अब आंकड़े मिलते हैं।" in t["say"]
    assert main.SESSIONS[sid]["analysis"]["checks"][0]["display_status"] == "explained_consistent"


def test_both_source_two_questions_then_not_asked(monkeypatch):
    answers = {**SUNITA_EN, "stock_monthly": "one lakh fifty thousand"}
    sid, t = _both_until_gap(monkeypatch, None, answers, "yes")
    assert t["state"] == "GAP_QUESTION" and t["clip_key"] == "gap_1"
    t = ans(sid, "I don't know")
    assert t["state"] == "GAP_QUESTION" and t["clip_key"] == "gap_2"
    assert t["say"][-1] == "Do you pay for the rest in cash?"
    t = ans(sid, "yes, I buy some stock in cash at the mandi")
    assert t["state"] == "READBACK"
    s = main.SESSIONS[sid]
    st = {c["id"]: c["display_status"] for c in s["analysis"]["checks"]}
    assert st["upi_sales"] == "unexplained" and st["supplier"] == "explained"
    assert st["margin"] == "not_asked" and st["adds_up"] == "not_asked"
    assert [g["check_id"] for g in s["gaps"]] == ["upi_sales", "supplier"]


def test_soundbox_mode_still_builds_analysis():
    sid = start()["session_id"]
    interview(sid)
    t = ans(sid, "", "silence"); t = ans(sid, "", "silence")
    assert t["state"] == "READBACK"
    assert main.SESSIONS[sid]["analysis"]["checks"]


def test_default_source_is_both_and_asks_upi_statement_question(monkeypatch):
    monkeypatch.delenv("CROSSCHECK_SOURCE", raising=False)
    assert client.get("/api/status").json()["source"] == "both"
    sid = start(None)["session_id"]
    t = interview(sid, SUNITA_EN, yes="yes")
    assert t["state"] == "CROSSCHECK_LISTEN"
    t = ans(sid, "", "silence"); t = ans(sid, "", "silence")   # nothing heard from the soundbox
    assert t["state"] == "GAP_QUESTION" and t["clip_key"] == "gap_1"
    assert t["say"][-1] == "How does the rest of the money come in?" and "statement shows" in t["say"][2]
    assert t["crosscheck"]["statement"] == {"source": "sample", "summary": {"days": 92, "short": False}}
    assert main.SESSIONS[sid]["flow"]["asked_checks"] == ["upi_sales"]
    t = ans(sid, "about seventy percent is cash")
    assert t["state"] == "READBACK" and main.SESSIONS[sid]["gaps"][0]["check_id"] == "upi_sales"
