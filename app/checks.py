"""Compare what the owner said with what the money shows, and check the story against itself.
Ported from the first prototype's checks.js. Plain arithmetic: every figure has a readable formula.

Each check's `question` is {"en": [sentences], "hi": [sentences]}: amounts are written as words so the
voice never reads digits, and the wording asks how the money moves; it never says the owner is wrong.
"""
import re

from app import loan as loanmod
from app import numbers_hi as nh

try:
    from app import numbers_en as ne
except Exception:  # pragma: no cover
    ne = None

# ILLUSTRATIVE ranges only. In a real deployment these are set with the lender.
BENCHMARKS = {
    "kirana": {"label": "Kirana / general store", "margin_min": 10, "margin_max": 20},
    "tea_stall": {"label": "Tea stall", "margin_min": 40, "margin_max": 65},
    "tailor": {"label": "Tailoring", "margin_min": 50, "margin_max": 80},
    "mobile_repair": {"label": "Mobile repair", "margin_min": 30, "margin_max": 60},
    "general": {"label": "Small shop (general)", "margin_min": 15, "margin_max": 40},
}

ASSUMPTIONS = {
    "days_per_month": 30,
    "mismatch_threshold": 0.3,          # flag gaps above 30%
    "margin_tolerance": 5,              # percentage points either side of the illustrative range
    "loan_months": loanmod.MONTHS,      # this build's loan maths (loan.py), one figure everywhere
    "repayment_cap_share": 0.5,         # RBI microfinance: repayments up to 50% of monthly household income
    "microfinance_income_limit": 300000,  # RBI microfinance: annual household income up to ₹3 lakh
}

CHECK_ORDER = ["upi_sales", "supplier", "margin", "adds_up"]   # order gap questions are asked in
UNKNOWN = re.compile(r"पता\s*नहीं|मालूम\s*नहीं|नहीं\s*पता|don'?t\s*know|do not know|no\s*idea|pata\s*nahi|malum\s*nahi",
                     re.I)


def detect_business(text) -> str:
    s = str(text or "").lower()
    if re.search(r"किराना|किराने|kirana|grocery|ग्रोसरी|जनरल स्टोर|जनरल|general store|राशन|ration|परचून|parchun", s):
        return "kirana"
    if re.search(r"चाय|\btea\b|chai", s):
        return "tea_stall"
    if re.search(r"दर्जी|टेलर|tailor|सिलाई|silai|boutique|बुटीक", s):
        return "tailor"
    if re.search(r"मोबाइल|mobile|repair|रिपेयर", s):
        return "mobile_repair"
    return "general"


def inr(n) -> str:
    return nh.format_inr(int(round(n or 0)))


def pct(n) -> str:
    return f"{int(round(n))}%"


def _hw(n) -> str:
    return nh.to_hindi_words(int(round(n)))


def _ew(n) -> str:
    if ne is not None:
        try:
            return ne.to_words(int(round(n)))
        except Exception:
            pass
    return f"{int(round(n)):,}"


def _r10(n) -> int:
    return int(round((n or 0) / 10.0)) * 10


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def analyse(answers: dict, summary: dict | None, loan: dict | None = None) -> dict:
    """answers: name, business_type, years, rent, sales_good_day, sales_slow_day, cash_share, stock_monthly,
    household_monthly, other_emi, loan_need (None = not captured). summary: statement.summarise() or None.
    loan: loan.compute() for loan_need (computed here if omitted)."""
    A = ASSUMPTIONS
    a = answers or {}
    good, slow = _num(a.get("sales_good_day")), _num(a.get("sales_slow_day"))
    if good is not None and slow is not None:
        daily = (good + slow) / 2
    else:
        daily = good if good is not None else slow
    cash = _num(a.get("cash_share"))
    cash = None if cash is None else min(100.0, max(0.0, cash))
    stock = _num(a.get("stock_monthly"))
    rent = _num(a.get("rent")) or 0
    household = _num(a.get("household_monthly")) or 0
    existing_emi = _num(a.get("other_emi")) or 0
    need = _num(a.get("loan_need"))
    key = detect_business(a.get("business_type"))
    bench = BENCHMARKS[key]
    monthly_sales = daily * A["days_per_month"] if daily is not None else None
    checks = []

    if summary:
        # 1. Sales vs UPI money coming in
        if daily is not None and cash is not None:
            expected = daily * (1 - cash / 100)
            actual = summary.get("upi_daily_avg", 0)
            gap = (expected - actual) / expected if expected > 0 else (-1 if actual > 300 else 0)
            mm = abs(gap) > A["mismatch_threshold"]
            checks.append({
                "id": "upi_sales", "kind": "statement", "title": "Stated sales vs UPI money coming in",
                "status": "mismatch" if mm else "match",
                "numbers": {"stated_daily": round(daily), "cash_share": round(cash), "expected_upi_daily": round(expected),
                            "statement_upi_daily": actual, "gap_pct": round(gap * 100)},
                "formula": (f"Expected UPI per day = stated daily sales {inr(daily)} (average of good and slow day) "
                            f"× (100% − {pct(cash)} cash) = {inr(expected)}. "
                            f"The statement shows {inr(actual)} per day on average."),
                "question": {
                    "en": [f"You said about {_ew(daily)} rupees of sales a day, with {_ew(cash)} out of every hundred in cash.",
                           f"So about {_ew(_r10(expected))} rupees a day would come in by UPI, "
                           f"but the statement shows about {_ew(_r10(actual))}.",
                           "How does the rest of the money come in?"],
                    "hi": [f"आपने बताया रोज़ लगभग {_hw(daily)} रुपये की बिक्री होती है, जिसमें सौ में से {_hw(cash)} नकद।",
                           f"तो यूपीआई में रोज़ लगभग {_hw(_r10(expected))} रुपये आने चाहिए, "
                           f"पर स्टेटमेंट में रोज़ लगभग {_hw(_r10(actual))} दिखते हैं।",
                           "बाकी पैसा कैसे आता है?"],
                } if mm else None,
                "updates_field": "cash_share",
            })

        # 2. Stock purchases vs payments to suppliers
        paid = summary.get("supplier_monthly", 0)
        st = stock or 0
        if stock is not None and (st > 0 or paid > 0):
            g = (st - paid) / st if st > 0 else -1
            mm = abs(g) > A["mismatch_threshold"]
            less = paid < st
            names = ", ".join(s["name"] for s in summary.get("top_suppliers", []))
            if not mm:
                q = None
            elif less:
                q = {"en": [f"You said you buy about {_ew(st)} rupees of stock a month,",
                            f"but the statement shows about {_ew(_r10(paid))} going to suppliers.",
                            "Do you pay for the rest in cash?"],
                     "hi": [f"आपने बताया हर महीने लगभग {_hw(st)} रुपये का सामान खरीदते हैं,",
                            f"पर स्टेटमेंट में सप्लायर्स को लगभग {_hw(_r10(paid))} रुपये जाते दिखते हैं।",
                            "क्या बाकी सामान नकद में खरीदते हैं?"]}
            else:
                q = {"en": [f"The statement shows about {_ew(_r10(paid))} rupees a month going to suppliers,",
                            f"more than the {_ew(st)} rupees you mentioned.", "Does that include anything else?"],
                     "hi": [f"स्टेटमेंट में सप्लायर्स को हर महीने लगभग {_hw(_r10(paid))} रुपये जाते हैं,",
                            f"जो आपके बताए {_hw(st)} रुपये से ज़्यादा है।", "क्या इसमें कुछ और भी शामिल है?"]}
            checks.append({
                "id": "supplier", "kind": "statement", "title": "Stated stock purchases vs payments to suppliers",
                "status": "mismatch" if mm else "match",
                "numbers": {"stated_monthly_stock": round(st), "statement_supplier_monthly": paid,
                            "gap_pct": round(g * 100), "suppliers": summary.get("top_suppliers", [])},
                "formula": (f"Stated stock bought per month {inr(st)}. Payments to suppliers in the statement average "
                            f"{inr(paid)} per month" + (f" ({names})" if names else "") + "."),
                "question": q,
            })

        # Evidence only: cash deposits back up a cash-heavy story
        dep = summary.get("cash_deposits_monthly", 0)
        if dep > 0:
            cs = (monthly_sales or 0) * (cash or 0) / 100
            checks.append({
                "id": "cash_deposits", "kind": "evidence", "title": "Cash deposited into the bank", "status": "info",
                "numbers": {"cash_deposits_monthly": dep, "stated_cash_sales_monthly": round(cs)},
                "formula": (f"Cash deposits average {inr(dep)} per month. Stated cash sales are about {inr(cs)} per month "
                            f"({pct(cash or 0)} of {inr(monthly_sales or 0)})."),
                "question": None,
            })

    # 3a. Does the margin look like this kind of business?
    if monthly_sales and stock:
        margin = (1 - stock / monthly_sales) * 100
        lo, hi = bench["margin_min"], bench["margin_max"]
        out = margin < lo - A["margin_tolerance"] or margin > hi + A["margin_tolerance"]
        checks.append({
            "id": "margin", "kind": "story",
            "title": f"Sales vs stock: margin compared with typical {bench['label'].lower()} (illustrative)",
            "status": "mismatch" if out else "match",
            "numbers": {"monthly_sales": round(monthly_sales), "monthly_stock": round(stock),
                        "implied_margin_pct": round(margin), "range_min": lo, "range_max": hi},
            "formula": (f"Implied margin = 1 − stock {inr(stock)} ÷ monthly sales {inr(monthly_sales)} = {pct(margin)}. "
                        f"Illustrative range for {bench['label'].lower()}: {lo}–{hi}% (to be set with the lender)."),
            "question": {
                "en": [f"From your sales and stock figures, the margin comes to about {_ew(max(0, margin))} percent.",
                       f"Shops like yours usually make {_ew(lo)} to {_ew(hi)} percent.",
                       "Could you tell me a bit more about that?"],
                "hi": [f"आपकी बताई बिक्री और सामान की खरीद से मुनाफ़ा लगभग {_hw(max(0, margin))} प्रतिशत बनता है।",
                       f"ऐसी दुकानों में आमतौर पर यह {_hw(lo)} से {_hw(hi)} प्रतिशत होता है।",
                       "क्या आप इसके बारे में थोड़ा बताएंगे?"],
            } if out else None,
        })

    # 3b. Do household costs fit inside what the business earns?
    surplus = (monthly_sales or 0) - (stock or 0) - rent
    outgo = household + existing_emi
    if monthly_sales:
        short = outgo > surplus
        checks.append({
            "id": "adds_up", "kind": "story", "title": "Household expenses and loan repayments vs business earnings",
            "status": "mismatch" if short else "match",
            "numbers": {"business_surplus": round(surplus), "household": round(household),
                        "existing_emi": round(existing_emi), "outgo": round(outgo)},
            "formula": (f"Business earnings = sales {inr(monthly_sales)} − stock {inr(stock or 0)} − rent {inr(rent)} = "
                        f"{inr(surplus)} per month. Household expenses {inr(household)} + existing EMIs "
                        f"{inr(existing_emi)} = {inr(outgo)}."),
            "question": {
                "en": [f"From what you told me, the business leaves about {_ew(max(0, surplus))} rupees a month,",
                       f"and household costs and instalments come to {_ew(outgo)} rupees.",
                       "Does anyone else in the household earn?"],
                "hi": [f"आपकी बताई कमाई से लगभग {_hw(max(0, surplus))} रुपये महीने बचते हैं,",
                       f"और घर का खर्च और किस्तें मिलाकर {_hw(outgo)} रुपये होते हैं।",
                       "क्या घर में कोई और भी कमाता है?"],
            } if short else None,
        })

    # Cash flow and RBI microfinance indicators (for the officer, not a decision)
    ms = monthly_sales or 0
    lo_ = loan if loan is not None else loanmod.compute(need)
    proposed = (lo_ or {}).get("emi", 0) or 0
    income = max(0, surplus)
    cap = round(income * A["repayment_cap_share"])
    left = surplus - household - existing_emi
    sm = summary or {}
    cashflow = {
        "monthly_sales": round(ms), "monthly_stock": round(stock or 0), "rent": round(rent),
        "business_surplus": round(surplus), "household": round(household), "existing_emi": round(existing_emi),
        "net_after_household": round(left),
        "lines": [
            {"label": "Sales", "value": round(ms), "source": "stated", "total": False,
             "how": f"Stated {inr(daily or 0)} per day (average of good and slow day) × {A['days_per_month']} days"},
            {"label": "Stock purchases", "value": -round(stock or 0), "total": False,
             "how": f"Stated; statement shows {inr(sm['supplier_monthly'])} to suppliers" if summary else "Stated",
             "source": "stated + statement" if summary else "stated"},
            {"label": "Shop rent", "value": -round(rent), "source": "stated", "total": False,
             "how": f"Stated; statement shows {inr(sm['rent_monthly'])}" if sm.get("rent_monthly") else "Stated"},
            {"label": "Business earnings", "value": round(surplus), "how": "Sales − stock − rent",
             "source": "calculated", "total": True},
            {"label": "Household expenses", "value": -round(household), "how": "Stated", "source": "stated",
             "total": False},
            {"label": "Existing EMIs", "value": -round(existing_emi), "source": "stated", "total": False,
             "how": f"Stated; statement shows {inr(sm['emi_monthly'])}" if sm.get("emi_monthly") else "Stated"},
            {"label": "Left each month", "value": round(left), "how": "Business earnings − household − EMIs",
             "source": "calculated", "total": True},
        ],
    }
    rate = (lo_ or {}).get("annual_rate", loanmod.annual_rate())
    rbi = {
        "household_income_monthly": round(income),
        "household_income_annual": round(income * 12),
        "within_income_limit": income * 12 <= A["microfinance_income_limit"],
        "repayment_cap": cap,
        "existing_emi": round(existing_emi),
        "proposed_emi": proposed,
        "total_emi": round(existing_emi + proposed),
        "within_repayment_cap": existing_emi + proposed <= cap,
        "note": (f"Household income taken as business earnings (no other income recorded). Proposed EMI is "
                 f"illustrative: {inr(need or 0)} at {round(rate * 100)}% a year over {A['loan_months']} months. "
                 f"Check against current RBI rules and the lender's policy."),
    }
    return {"business": {"key": key, "label": bench["label"]}, "checks": checks, "cashflow": cashflow, "rbi": rbi,
            "assumptions": {**A, "loan_annual_rate": rate}}


def followup_status(check: dict, followup: dict | None, asked: bool = True) -> str:
    """match | explained_consistent | explained | unexplained | not_asked | info (prototype's followupStatus)."""
    if check["status"] == "match" and followup:
        return "explained_consistent"
    if check["status"] in ("match", "info"):
        return check["status"]
    if not followup:
        return "unexplained" if asked else "not_asked"
    t = (followup.get("transcript_en") or "") + " " + (followup.get("transcript") or "")
    if not t.strip() or UNKNOWN.search(t):
        return "unexplained"
    return "explained"
