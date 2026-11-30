"""Cross-check: soundbox tally (source A), statement reader (source B), gap rules (PRD 8.3)."""
import csv
import os
import re
from pathlib import Path

from app import numbers_hi

try:
    from app import numbers_en
except Exception:  # pragma: no cover
    numbers_en = None

ROOT = Path(__file__).resolve().parent.parent
STATEMENT_PATH = ROOT / "demo" / "statement.csv"

SOUNDBOX_LABEL = "नमूना: आज के भुगतान"
STATEMENT_LABEL = "नमूना: बैंक खाता, 30 दिन"
SOUNDBOX_LABEL_EN = "Sample: today's payments"
STATEMENT_LABEL_EN = "Sample: bank statement, 30 days"

GAP_THRESHOLD = 15
SUPPLIER_THRESHOLD = 0.30

_CURRENCY = re.compile(r"(रुपये|रुपए|रूपये|रूपए|रुपया|रुपय|rupaye|rupaiye|rupees|rupee|rupay|rs\.?)", re.I)
_RUPEE_SIGN = re.compile(r"₹\s*([\d,]+)")
_RECEIVED = re.compile(r"(प्राप्त|प्रप्त|prapt|praapt|received|credited|मिले|मिला|जमा)", re.I)
_SPLIT = re.compile(r"[।|!?\n]+|(?<!\d)\.(?!\d)")
_TOKEN_SPLIT = re.compile(r"[\s,।.!?|]+")
_DONE_WORDS = {"बस", "bas", "bass", "बास", "stop", "done", "enough"}
_DONE_PHRASES = ("हो गया", "हो गई", "ho gaya", "hogaya", "बस करो", "बंद करो", "that's all", "that is all", "thats all")

SUPPLIER_WORDS = ("TRADERS", "WHOLESALE", "DISTRIBUTOR", "AGENCIES", "AGENCY", "SUPPLIER", "ENTERPRISES")


def _amount_before(segment: str) -> int | None:
    # announcements may be Hindi or English: the script decides which parser goes first
    mods = (numbers_hi, numbers_en) if re.search(r"[\u0900-\u097F]", segment) else (numbers_en, numbers_hi)
    for mod in mods:
        if mod is None:
            continue
        try:
            amounts = mod.extract_amounts(segment)
        except Exception:
            amounts = []
        amounts = [int(a) for a in amounts if isinstance(a, (int, float)) and a > 0]
        if amounts:
            return amounts[-1]
    return None


def parse_payments(text: str) -> list[dict]:
    """Payments announced in one recognised segment: an amount followed by a rupee word,
    in a phrase that says the money was received."""
    out = []
    if not text or not text.strip():
        return out
    for phrase in _SPLIT.split(text):
        phrase = phrase.strip()
        if not phrase:
            continue
        cur = list(_CURRENCY.finditer(phrase))
        if cur:
            prev_end = 0
            for i, m in enumerate(cur):
                nxt = cur[i + 1].start() if i + 1 < len(cur) else len(phrase)
                window = phrase[prev_end:nxt]
                if _RECEIVED.search(window):
                    amt = _amount_before(phrase[prev_end:m.start()])
                    if amt:
                        out.append({"amount": amt, "text": phrase[prev_end:nxt].strip(" ,")})
                prev_end = m.end()
        else:
            # "₹50 प्राप्त हुए" (recogniser wrote the sign instead of the word)
            if _RECEIVED.search(phrase):
                for m in _RUPEE_SIGN.finditer(phrase):
                    try:
                        amt = int(m.group(1).replace(",", ""))
                    except ValueError:
                        continue
                    if amt > 0:
                        out.append({"amount": amt, "text": phrase})
    return out


def said_done(text: str) -> bool:
    if not text:
        return False
    low = text.lower()
    if any(p in low for p in _DONE_PHRASES):
        return True
    return any(t in _DONE_WORDS for t in _TOKEN_SPLIT.split(low) if t)


def new_soundbox_tally() -> dict:
    return {"source": "soundbox", "label_hi": SOUNDBOX_LABEL, "payments": [], "total": 0, "count": 0}


def add_soundbox_segment(tally: dict, text: str) -> tuple[dict, bool]:
    """Append payments from one final segment (the browser sends each segment once)."""
    for p in parse_payments(text):
        tally["payments"].append(p)
    tally["total"] = sum(p["amount"] for p in tally["payments"])
    tally["count"] = len(tally["payments"])
    return tally, said_done(text)


def _money(s) -> int:
    s = (s or "").strip().replace(",", "").replace("₹", "")
    if not s:
        return 0
    try:
        return int(round(float(s)))
    except ValueError:
        return 0


def is_supplier(description: str) -> bool:
    d = (description or "").upper()
    return any(w in d for w in SUPPLIER_WORDS)


def read_statement(path: str | os.PathLike | None = None) -> dict:
    """Read the demo statement. UPI credits / 30 = UPI per day; debits to named suppliers per month."""
    path = Path(path) if path else STATEMENT_PATH
    upi_rows, supplier_rows = [], []
    upi_total = supplier_total = 0
    days = set()
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                row = {(k or "").strip().lower(): (v or "") for k, v in row.items()}
                desc = row.get("description", "").strip()
                credit, debit = _money(row.get("credit")), _money(row.get("debit"))
                if row.get("date"):
                    days.add(row["date"].strip())
                if credit > 0 and "UPI" in desc.upper():
                    upi_total += credit
                    upi_rows.append({"amount": credit, "text": desc, "date": row.get("date", "").strip()})
                if debit > 0 and is_supplier(desc):
                    supplier_total += debit
                    supplier_rows.append({"amount": debit, "text": desc, "date": row.get("date", "").strip()})
    except (OSError, csv.Error):
        pass
    return {
        "source": "statement",
        "label_hi": STATEMENT_LABEL,
        "payments": upi_rows,
        "total": upi_total,
        "count": len(upi_rows),
        "days": 30,
        "upi_per_day": int(round(upi_total / 30)),
        "supplier_debits": supplier_total,
        "supplier_rows": supplier_rows,
    }


def _val(slots: dict, sid: str):
    s = (slots or {}).get(sid) or {}
    if s.get("status") in ("confirmed", "corrected"):
        return s.get("value")
    return None


def _w(n, lang: str = "hi") -> str:
    if lang != "hi" and numbers_en is not None:
        try:
            return numbers_en.to_words(int(n))
        except Exception:
            pass
    return numbers_hi.to_hindi_words(int(n)) if lang == "hi" else f"{int(n):,}"


GAP_MSG = {
    "less_upi": {"hi": "आपने रोज़ लगभग {avg} की बिक्री बताई और सौ में से {cash} नकद।",
                 "en": "You mentioned sales of about {avg} rupees a day, with {cash} out of every hundred in cash."},
    "seen_sb": {"hi": "साउंडबॉक्स ने {seen} रुपये सुने।", "en": "The soundbox heard {seen} rupees."},
    "seen_st": {"hi": "खाते में रोज़ लगभग {seen} रुपये यूपीआई से आए।",
                "en": "The bank account shows about {seen} rupees a day coming in by UPI."},
    "rest": {"hi": "बाकी पैसा कैसे आता है?", "en": "How does the rest of the money come in?"},
    "more_sb": {"hi": "साउंडबॉक्स ने {seen} रुपये सुने, जो आपकी बताई बिक्री से ज़्यादा लगता है।",
                "en": "The soundbox heard {seen} rupees, which seems more than the sales you mentioned."},
    "more_st": {"hi": "खाते में रोज़ लगभग {seen} रुपये यूपीआई से आए, जो आपकी बताई बिक्री से ज़्यादा लगता है।",
                "en": "The bank account shows about {seen} rupees a day by UPI, which seems more than the sales you mentioned."},
    "special_sb": {"hi": "क्या आज का दिन ख़ास था?", "en": "Was today a special day?"},
    "special_st": {"hi": "क्या कुछ दिन ख़ास थे?", "en": "Were some days special?"},
    "sup_1": {"hi": "आपने महीने का माल {stock} बताया।", "en": "You mentioned buying {stock} rupees of stock a month."},
    "sup_2": {"hi": "खाते में सप्लायर को {debits} गए हैं।", "en": "The account shows {debits} rupees paid to suppliers."},
    "sup_3": {"hi": "बाकी माल कैसे खरीदते हैं?", "en": "How do you buy the rest of your stock?"},
    "match": {"hi": "आपकी बताई बिक्री और भुगतान मिलते-जुलते हैं।",
              "en": "The sales you mentioned and the payments match closely."},
}


def _m(mid, lang, **kw) -> str:
    s = GAP_MSG[mid]["hi" if lang == "hi" else "en"].format(**kw)
    return s[:1].upper() + s[1:]


def match_line(lang: str = "hi") -> str:
    return _m("match", lang)


def _round(n, step):
    return int((n + step / 2) // step * step)


def analyse(slots: dict, cc: dict, lang: str = "hi") -> tuple[dict, list[dict]]:
    """Fill the arithmetic into cc (crosscheck dict) and return (cc, gap_questions).
    Each gap question: {"kind", "say": [sentences], "question_hi"}. At most two. lang: "hi" or "en"."""
    good, slow = _val(slots, "sales_good_day"), _val(slots, "sales_slow_day")
    cash = _val(slots, "cash_share")
    stock = _val(slots, "stock_monthly")
    source = cc.get("source", "soundbox")

    if good is not None and slow is not None:
        avg = (good + slow) / 2
    elif good is not None or slow is not None:
        avg = good if good is not None else slow
    else:
        avg = None

    seen = cc.get("upi_per_day") if source == "statement" else cc.get("total", 0)
    seen = seen or 0

    implied = gap = None
    if avg and avg > 0:
        implied = 100 * (1 - seen / avg)
        implied = int(round(max(0.0, min(100.0, implied))))
        if cash is not None:
            gap = implied - cash

    cc.update({
        "avg_sales_day": int(round(avg)) if avg is not None else None,
        "seen_upi_day": int(seen),
        "implied_cash_pct": implied,
        "stated_cash_pct": cash,
        "gap_points": gap,
        "supplier_debits": cc.get("supplier_debits") if source == "statement" else None,
    })

    W = lambda n: _w(n, lang)  # noqa: E731
    st = source == "statement"
    questions: list[dict] = []
    heard_something = seen > 0 and (st or cc.get("count", 0) > 0)
    if gap is not None and heard_something:
        seen_w = W(_round(seen, 10) if st else seen)
        if gap > GAP_THRESHOLD:
            questions.append({"kind": "less_upi", "say": [
                _m("less_upi", lang, avg=W(_round(avg, 100)), cash=W(cash)),
                _m("seen_st" if st else "seen_sb", lang, seen=seen_w),
                _m("rest", lang)]})
        elif gap < -GAP_THRESHOLD:
            questions.append({"kind": "more_upi", "say": [
                _m("more_st" if st else "more_sb", lang, seen=seen_w),
                _m("special_st" if st else "special_sb", lang)]})

    debits = cc.get("supplier_debits")
    if st and stock and stock > 0 and debits is not None:
        if abs(debits - stock) / stock > SUPPLIER_THRESHOLD:
            questions.append({"kind": "supplier", "say": [
                _m("sup_1", lang, stock=W(stock)),
                _m("sup_2", lang, debits=W(_round(debits, 1000))),
                _m("sup_3", lang)]})

    questions = questions[:2]
    for q in questions:
        q["question_hi"] = " ".join(q["say"])
    return cc, questions


MATCH_LINE = "आपकी बताई बिक्री और भुगतान मिलते-जुलते हैं।"
