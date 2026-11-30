from app import crosscheck as cc


def slots(**vals):
    out = {}
    for k, v in vals.items():
        out[k] = {"value": v, "status": "confirmed", "flags": []}
    return out


DEMO = dict(sales_good_day=8000, sales_slow_day=5000, cash_share=60, stock_monthly=180000)


def test_parse_single_announcement():
    p = cc.parse_payments("पेटीएम पर पचास रुपये प्राप्त हुए")
    assert [x["amount"] for x in p] == [50]


def test_parse_several_in_one_segment():
    p = cc.parse_payments("फोनपे पर एक सौ बीस रुपये प्राप्त हुए। पेटीएम पर तीस रुपये प्राप्त हुए")
    assert [x["amount"] for x in p] == [120, 30]


def test_parse_digits_and_roman():
    assert [x["amount"] for x in cc.parse_payments("Paytm par 250 rupees received")] == [250]
    assert [x["amount"] for x in cc.parse_payments("पेटीएम पर 1,200 रुपये प्राप्त हुए")] == [1200]
    assert [x["amount"] for x in cc.parse_payments("₹75 प्राप्त हुए")] == [75]


def test_parse_ignores_non_payments():
    assert cc.parse_payments("आज बहुत गर्मी है") == []
    assert cc.parse_payments("पचास रुपये दे दो") == []
    assert cc.parse_payments("") == []


def test_done_word():
    assert cc.said_done("बस")
    assert cc.said_done("बस, हो गया")
    assert cc.said_done("ho gaya")
    assert not cc.said_done("बसंत पंचमी")
    assert not cc.said_done("पचास रुपये प्राप्त हुए")


def test_tally_appends():
    t = cc.new_soundbox_tally()
    t, done = cc.add_soundbox_segment(t, "पेटीएम पर पचास रुपये प्राप्त हुए")
    t, done = cc.add_soundbox_segment(t, "फोनपे पर दो सौ रुपये प्राप्त हुए")
    assert not done
    t, done = cc.add_soundbox_segment(t, "बस")
    assert done and t["total"] == 250 and t["count"] == 2


def test_less_upi_gap():
    t = {"source": "soundbox", "payments": [{"amount": 620}], "total": 620, "count": 5}
    out, qs = cc.analyse(slots(**DEMO), t)
    assert out["avg_sales_day"] == 6500 and out["seen_upi_day"] == 620
    assert out["implied_cash_pct"] == 90 and out["gap_points"] == 30
    assert [q["kind"] for q in qs] == ["less_upi"]
    assert qs[0]["say"][-1] == "बाकी पैसा कैसे आता है?"
    assert "छह हज़ार पाँच सौ" in qs[0]["question_hi"] and "छह सौ बीस" in qs[0]["question_hi"]
    assert "साठ" in qs[0]["question_hi"]


def test_more_upi_gap():
    t = {"source": "soundbox", "payments": [], "total": 5000, "count": 9}
    out, qs = cc.analyse(slots(**DEMO), t)
    assert out["gap_points"] < -15
    assert [q["kind"] for q in qs] == ["more_upi"]
    assert qs[0]["say"][-1] == "क्या आज का दिन ख़ास था?"


def test_within_15_no_question():
    t = {"source": "soundbox", "payments": [], "total": 620, "count": 5}
    out, qs = cc.analyse(slots(**{**DEMO, "cash_share": 80}), t)
    assert out["gap_points"] == 10 and qs == []


def test_clamp():
    t = {"source": "soundbox", "payments": [], "total": 20000, "count": 3}
    out, _ = cc.analyse(slots(**DEMO), t)
    assert out["implied_cash_pct"] == 0


def test_missing_slots_do_not_crash():
    t = {"source": "soundbox", "payments": [], "total": 620, "count": 5}
    out, qs = cc.analyse({}, t)
    assert qs == [] and out["implied_cash_pct"] is None and out["gap_points"] is None
    s = slots(sales_good_day=8000)
    s["cash_share"] = {"value": None, "status": "skipped"}
    out, qs = cc.analyse(s, t)
    assert qs == [] and out["implied_cash_pct"] is not None and out["gap_points"] is None


def test_nothing_heard_no_question():
    out, qs = cc.analyse(slots(**DEMO), cc.new_soundbox_tally())
    assert qs == []


def test_statement_reader():
    st = cc.read_statement()
    assert st["source"] == "statement"
    assert 1200 <= st["upi_per_day"] <= 1600
    assert 100000 <= st["supplier_debits"] <= 120000
    assert st["count"] > 30


def test_statement_demo_gives_both_gaps():
    out, qs = cc.analyse(slots(**DEMO), cc.read_statement())
    assert [q["kind"] for q in qs] == ["less_upi", "supplier"]
    assert qs[1]["say"][-1] == "बाकी माल कैसे खरीदते हैं?"
    assert "एक लाख अस्सी हज़ार" in qs[1]["question_hi"]


def test_supplier_rule_within_30pct():
    out, qs = cc.analyse(slots(**{**DEMO, "stock_monthly": 120000, "cash_share": 78}), cc.read_statement())
    assert qs == []


def test_statement_missing_file(tmp_path):
    st = cc.read_statement(tmp_path / "nope.csv")
    assert st["total"] == 0 and st["supplier_debits"] == 0
