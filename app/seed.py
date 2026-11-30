"""A finished demo application (the first prototype's Sunita Devi story), so the lender view has something
to show on a fresh `docker compose up`. Marked demo: true; it has no audio clips."""
from app import flow, loan

DEMO_ID = "5a11e7a0"
T0 = "2026-11-28T15:30:00+05:30"

ANSWERS = [
    # slot id, value, flags, extra_text, what she said, status
    ("name", "सुनीता देवी", [], "", "सुनीता देवी", "confirmed"),
    ("shop_type_years", 6, [], "किराना की दुकान", "किराना की दुकान है, छह साल से", "confirmed"),
    ("sales_good_day", 3500, [], "", "अच्छे दिन में साढ़े तीन हज़ार", "confirmed"),
    ("sales_slow_day", 2500, [], "", "हल्के दिन में ढाई हज़ार", "confirmed"),
    ("cash_share", 50, [], "", "आधा आधा, सौ में से पचास", "confirmed"),
    ("rent", 3500, [], "", "साढ़े तीन हज़ार", "corrected"),      # read-back fix: 3,000 -> 3,500
    ("stock_monthly", 72000, [], "", "बहत्तर हज़ार के आसपास", "confirmed"),
    ("household_monthly", 9000, [], "", "नौ हज़ार", "confirmed"),
    ("other_emi", 1500, [], "", "हाँ, पंद्रह सौ की किस्त है", "confirmed"),
    ("loan_need", 50000, [], "नया फ्रिज, दूध और कोल्ड ड्रिंक रखने के लिए", "पचास हज़ार, नया फ्रिज, दूध और कोल्ड ड्रिंक रखने के लिए",
     "confirmed"),
]
EXPLANATION = "असल में ज़्यादातर ग्राहक नकद ही देते हैं, करीब सत्तर परसेंट। नकद हर सोमवार बैंक में जमा कर देती हूँ।"
EXPLANATION_EN = ("Actually most customers pay in cash, about seventy percent. "
                  "I deposit the cash in the bank every Monday.")
SOUNDBOX = [(50, "पेटीएम पर पचास रुपये प्राप्त हुए"), (120, "PhonePe पर ₹120 प्राप्त हुए"),
            (35, "Paytm पर ₹35 प्राप्त हुए"), (240, "PhonePe से ₹240 प्राप्त हुए"), (85, "Paytm पर ₹85 प्राप्त हुए")]


def build() -> dict:
    s = flow.new_session(DEMO_ID, "both", "hi-IN")
    s.update({"created_at": T0, "demo": True, "state": "DONE"})
    for sid, value, flags, extra, said, status in ANSWERS:
        flow._commit(s, sid, {"value": value, "flags": flags, "extra_text": extra, "transcript": said}, status)
    s["slots"]["rent"]["updated_from"] = 3000
    s["consent"] = {"start": {"ts": "2026-11-28T15:30:10+05:30", "transcript": "हाँ", "has_clip": False},
                    "send": {"ts": "2026-11-28T15:42:30+05:30", "transcript": "हाँ, भेज दीजिए", "has_clip": False}}
    s["crosscheck"] = {"source": "soundbox", "label_hi": "आज सुने गए भुगतान", "label_en": "Payments heard today",
                       "payments": [{"amount": a, "text": t} for a, t in SOUNDBOX],
                       "total": sum(a for a, _ in SOUNDBOX), "count": len(SOUNDBOX)}

    # The UPI question was asked with the stated 50% cash share; her answer moved it to 70%.
    s["flow"]["asked_checks"] = ["upi_sales"]
    an = flow.build_analysis(s)
    upi = next(c for c in an["checks"] if c["id"] == "upi_sales")
    question = " ".join(upi["_q"]["hi"]) if upi.get("_q") else upi.get("question") or ""
    s["gaps"] = [{"key": "gap_1", "kind": "upi_sales", "check_id": "upi_sales", "question_hi": question,
                  "question": question, "transcript": EXPLANATION, "transcript_en": EXPLANATION_EN,
                  "summary_en": "Most sales (about 70%) are in cash; she deposits the cash every Monday.",
                  "has_clip": False, "skipped": False, "update": {"field": "cash_share", "from": 50, "to": 70}}]
    flow._commit(s, "cash_share", {"value": 70, "flags": [], "extra_text": "", "transcript": "आधा आधा, सौ में से पचास"},
                 "corrected")
    s["slots"]["cash_share"].update({"updated_from": 50, "updated_by": "gap_1"})
    s["loan"] = loan.compute(50000)
    flow.build_analysis(s)
    s["flow"]["progress"] = flow.TOTAL_STEPS
    return s


def ensure(sessions: dict, save, load) -> None:
    """Create the demo application if it is neither in memory nor on disk."""
    if DEMO_ID in sessions or load(DEMO_ID) is not None:
        return
    s = build()
    sessions[DEMO_ID] = s
    save(s)
