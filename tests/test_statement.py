import pytest

from app import statement as st

SAMPLE = st.SAMPLE_PATH.read_text(encoding="utf-8")
OLD = (st.ROOT / "demo" / "statement.csv").read_text(encoding="utf-8")


def test_sample_layout_summary():
    s = st.summarise_csv(SAMPLE)
    assert s["days"] == 92 and s["short"] is False
    assert 850 <= s["upi_daily_avg"] <= 950
    assert s["customer_upi_count"] > 500
    assert 60000 <= s["supplier_monthly"] <= 80000
    assert s["top_suppliers"][0]["name"] == "Gupta Traders" and s["top_suppliers"][0]["monthly"] > 0
    assert s["cash_deposits_monthly"] > 0 and s["rent_monthly"] > 0 and s["emi_monthly"] > 0
    for k in ("days", "months", "upi_daily_avg", "customer_upi_count", "supplier_monthly", "top_suppliers",
              "cash_deposits_monthly", "rent_monthly", "emi_monthly", "short"):
        assert k in s


def test_old_credit_debit_layout():
    s = st.summarise_csv(OLD)
    assert s["days"] == 30 and not s["short"]
    assert s["supplier_monthly"] == 110000
    assert s["rent_monthly"] == 5000 and s["emi_monthly"] == 2300
    assert 1300 <= s["upi_daily_avg"] <= 1500


def test_signed_amount_and_dd_mm_dates_and_short_flag():
    csv = ("Date,Narration,Amount\n"
           "01/11/2026,UPI/CR/123/Ravi,500\n"
           "02/11/2026,\"NEFT/Sharma Traders, Delhi\",-2000\n"
           "05/11/2026,CASH DEPOSIT,1000\n"
           "06/11/2026,ATM WDL,-500\n")
    s = st.summarise_csv(csv)
    assert s["days"] == 6 and s["short"] is True
    assert s["customer_upi_count"] == 1 and s["supplier_monthly"] > 0 and s["cash_deposits_monthly"] > 0


def test_categorise():
    assert st.categorise("CR", "UPI/CR/1/x") == "customer_upi"
    assert st.categorise("CR", "CASH DEPOSIT") == "cash_deposit"
    assert st.categorise("CR", "INTEREST") == "other_credit"
    assert st.categorise("DR", "NACH EMI BAJAJ") == "emi"
    assert st.categorise("DR", "Shop rent") == "rent"
    assert st.categorise("DR", "ATM withdrawal") == "cash_withdrawal"
    assert st.categorise("DR", "UPI/DR", "Annapurna Dairy") == "supplier"
    assert st.categorise("DR", "Mobile recharge") == "other_debit"


@pytest.mark.parametrize("text,msg", [
    ("", "no transactions"),
    ("date,description,amount\n", "no transactions"),
    ("foo,bar\n1,2\n", "Could not find date, description and amount"),
    ("date,description,amount\nnot a date,x,5\n", "No readable transactions"),
])
def test_bad_statements(text, msg):
    with pytest.raises(st.StatementError) as e:
        st.summarise_csv(text)
    assert msg in str(e.value)
