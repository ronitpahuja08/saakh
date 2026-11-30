from app import checks, statement

SM = statement.sample_summary()
SUNITA = dict(business_type="किराना की दुकान", sales_good_day=3500, sales_slow_day=2500, cash_share=50, rent=3500,
              stock_monthly=72000, household_monthly=9000, other_emi=1500, loan_need=50000)


def by_id(r):
    return {c["id"]: c for c in r["checks"]}


def test_detect_business():
    assert checks.detect_business("किराना की दुकान") == "kirana"
    assert checks.detect_business("grocery shop") == "kirana"
    assert checks.detect_business("chai stall") == "tea_stall"
    assert checks.detect_business("सिलाई") == "tailor"
    assert checks.detect_business("mobile repair") == "mobile_repair"
    assert checks.detect_business("shoes") == "general"


def test_sunita_story():
    r = checks.analyse(SUNITA, SM)
    c = by_id(r)
    assert r["business"] == {"key": "kirana", "label": "Kirana / general store"}
    assert c["upi_sales"]["status"] == "mismatch" and c["upi_sales"]["numbers"]["expected_upi_daily"] == 1500
    assert "average of good and slow day" in c["upi_sales"]["formula"]
    assert c["upi_sales"]["question"]["en"][-1] == "How does the rest of the money come in?"
    assert c["upi_sales"]["question"]["hi"][-1] == "बाकी पैसा कैसे आता है?"
    assert c["supplier"]["status"] == "match" and c["margin"]["status"] == "match" and c["adds_up"]["status"] == "match"
    assert c["cash_deposits"]["status"] == "info"
    # her explanation: about seventy percent cash -> consistent
    assert by_id(checks.analyse({**SUNITA, "cash_share": 70}, SM))["upi_sales"]["status"] == "match"


def test_rbi_and_cashflow_use_loan_maths():
    r = checks.analyse(SUNITA, SM)
    assert r["rbi"]["proposed_emi"] == 4728 and r["rbi"]["existing_emi"] == 1500 and r["rbi"]["total_emi"] == 6228
    assert r["rbi"]["household_income_monthly"] == 14500 and r["rbi"]["repayment_cap"] == 7250
    assert r["rbi"]["within_repayment_cap"] and r["rbi"]["within_income_limit"]
    assert "12 months" in r["rbi"]["note"]
    assert r["cashflow"]["net_after_household"] == 4000
    assert [l["label"] for l in r["cashflow"]["lines"]][-1] == "Left each month"
    assert sum(1 for l in r["cashflow"]["lines"] if l["total"]) == 2


def test_supplier_both_ways():
    less = by_id(checks.analyse({**SUNITA, "stock_monthly": 150000}, SM))["supplier"]
    assert less["status"] == "mismatch" and less["question"]["en"][-1] == "Do you pay for the rest in cash?"
    more = by_id(checks.analyse({**SUNITA, "stock_monthly": 30000}, SM))["supplier"]
    assert more["status"] == "mismatch" and more["question"]["en"][-1] == "Does that include anything else?"


def test_margin_both_ways():
    assert by_id(checks.analyse(SUNITA, SM))["margin"]["status"] == "match"
    m = by_id(checks.analyse({**SUNITA, "stock_monthly": 40000}, SM))["margin"]
    assert m["status"] == "mismatch" and m["numbers"]["implied_margin_pct"] == 56 and m["question"]


def test_adds_up_both_ways():
    a = by_id(checks.analyse({**SUNITA, "household_monthly": 20000}, SM))["adds_up"]
    assert a["status"] == "mismatch" and a["question"]["en"][-1] == "Does anyone else in the household earn?"


def test_upi_more_than_expected():
    c = by_id(checks.analyse({**SUNITA, "cash_share": 90}, SM))["upi_sales"]
    assert c["status"] == "mismatch" and c["numbers"]["gap_pct"] < 0


def test_missing_answers_and_no_statement():
    r = checks.analyse({}, None)
    assert r["checks"] == [] and r["rbi"]["proposed_emi"] == 0
    r = checks.analyse({"sales_good_day": 3000}, SM)
    assert "upi_sales" not in by_id(r) and "adds_up" in by_id(r)


def test_followup_status():
    mm, ok = {"status": "mismatch"}, {"status": "match"}
    assert checks.followup_status(ok, {"transcript": "x"}) == "explained_consistent"
    assert checks.followup_status(ok, None) == "match"
    assert checks.followup_status({"status": "info"}, None) == "info"
    assert checks.followup_status(mm, None, asked=False) == "not_asked"
    assert checks.followup_status(mm, None) == "unexplained"
    assert checks.followup_status(mm, {"transcript": "पता नहीं"}) == "unexplained"
    assert checks.followup_status(mm, {"transcript": "उधार चलता है"}) == "explained"
