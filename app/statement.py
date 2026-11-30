"""Bank / UPI statement CSV: parse, categorise, summarise. Ported from the first prototype's statement.js.

Accepts the sample layout (date,description,counterparty,type,amount[,balance]), a signed single
amount column, and the common bank export shape (date, description/narration, credit, debit).
"""
import csv
import io
import re
from collections import OrderedDict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PATH = ROOT / "demo" / "sample-statement.csv"
MAX_BYTES = 2 * 1024 * 1024


class StatementError(ValueError):
    """A statement we cannot read. The message is shown to the person who uploaded it."""


def _parse_date(v) -> date | None:
    t = str(v or "").strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", t)
    try:
        if m:
            return date(int(m[1]), int(m[2]), int(m[3]))
        m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})", t)
        if m:
            y = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
            return date(y, int(m[2]), int(m[1]))
    except ValueError:
        return None
    return None


def _num(v) -> float:
    try:
        return float(re.sub(r"[₹,\s]", "", str(v or "")) or 0)
    except ValueError:
        return 0.0


def categorise(typ: str, description: str, counterparty: str = "") -> str:
    s = f"{description} {counterparty}"
    if typ == "CR":
        if re.search(r"cash\s*dep|cash\s*deposit|by\s*cash", s, re.I):
            return "cash_deposit"
        if re.search(r"upi|imps|p2m|qr", s, re.I):
            return "customer_upi"
        return "other_credit"
    if re.search(r"\bemi\b|nach|\becs\b|loan|microfin|finance", s, re.I):
        return "emi"
    if re.search(r"rent|kiraya", s, re.I):
        return "rent"
    if re.search(r"atm|cash\s*withdrawal|self\s*withdrawal", s, re.I):
        return "cash_withdrawal"
    if re.search(r"traders|wholesale|distributor|agenc|enterprise|supplier|suppl|dairy|foods|brothers|bros\b|mart|"
                 r"depot|stores?\b", s, re.I):
        return "supplier"
    return "other_debit"


def parse_statement(text: str) -> list[dict]:
    text = (text or "").lstrip("﻿")
    try:
        rows = [r for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
    except csv.Error:
        raise StatementError("The statement file is not a readable CSV.")
    if len(rows) < 2:
        raise StatementError("The statement file has no transactions.")
    header = [h.strip().lower() for h in rows[0]]

    def col(*names):
        for i, h in enumerate(header):
            if any(n in h for n in names):
                return i
        return -1
    i_date = col("date")
    i_desc = col("description", "narration", "particulars", "remarks", "details")
    i_party = col("counterparty", "payee", "name")
    i_type = col("type", "dr/cr", "cr/dr")
    i_amt = next((i for i, h in enumerate(header) if h == "amount" or h.startswith("amount")), -1)
    i_debit = col("debit", "withdrawal")
    i_credit = col("credit", "deposit")
    if i_date < 0 or i_desc < 0 or (i_amt < 0 and i_debit < 0 and i_credit < 0):
        raise StatementError("Could not find date, description and amount columns in the statement.")

    def cell(r, i):
        return r[i] if 0 <= i < len(r) else ""

    txns = []
    for r in rows[1:]:
        d = _parse_date(cell(r, i_date))
        if not d:
            continue
        if i_amt >= 0 and i_type >= 0:
            amount = abs(_num(cell(r, i_amt)))
            typ = "CR" if re.match(r"^c", cell(r, i_type).strip(), re.I) else "DR"
        elif i_amt >= 0:
            a = _num(cell(r, i_amt))
            amount, typ = abs(a), ("CR" if a >= 0 else "DR")
        else:
            dbt, crd = _num(cell(r, i_debit)), _num(cell(r, i_credit))
            amount, typ = (crd or dbt), ("CR" if crd else "DR")
        if not amount:
            continue
        desc = cell(r, i_desc).strip()
        party = cell(r, i_party).strip() if i_party >= 0 else ""
        txns.append({"date": d, "description": desc, "counterparty": party, "type": typ, "amount": amount,
                     "category": categorise(typ, desc, party)})
    if not txns:
        raise StatementError("No readable transactions in the statement.")
    return txns


def summarise(txns: list[dict]) -> dict:
    s = sorted(txns, key=lambda t: t["date"])
    first, last = s[0]["date"], s[-1]["date"]
    days = (last - first).days + 1
    months = days / 30

    def total(cat):
        return sum(t["amount"] for t in s if t["category"] == cat)
    suppliers: "OrderedDict[str, dict]" = OrderedDict()
    for t in s:
        if t["category"] == "supplier":
            name = t["counterparty"] or t["description"].split("/")[-1].strip()
            sp = suppliers.setdefault(name, {"name": name, "total": 0, "count": 0})
            sp["total"] += t["amount"]
            sp["count"] += 1
    weekday = [0.0] * 7
    for t in s:
        if t["category"] == "customer_upi":
            weekday[t["date"].weekday()] += t["amount"]
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    r = lambda n: int(round(n))  # noqa: E731
    top = sorted(suppliers.values(), key=lambda x: -x["total"])[:5]
    return {
        "period": {"from": first.isoformat(), "to": last.isoformat(), "days": days},
        "days": days,
        "months": round(months, 2),
        "short": days < 30,
        "transaction_count": len(s),
        "customer_upi_count": sum(1 for t in s if t["category"] == "customer_upi"),
        "upi_daily_avg": r(total("customer_upi") / days),
        "upi_monthly": r(total("customer_upi") / months),
        "cash_deposits_monthly": r(total("cash_deposit") / months),
        "supplier_monthly": r(total("supplier") / months),
        "rent_monthly": r(total("rent") / months),
        "emi_monthly": r(total("emi") / months),
        "cash_withdrawal_monthly": r(total("cash_withdrawal") / months),
        "other_debit_monthly": r(total("other_debit") / months),
        "total_credits_monthly": r(sum(t["amount"] for t in s if t["type"] == "CR") / months),
        "total_debits_monthly": r(sum(t["amount"] for t in s if t["type"] == "DR") / months),
        "top_suppliers": [{"name": x["name"], "total": r(x["total"]), "count": x["count"],
                           "monthly": r(x["total"] / months)} for x in top],
        "busiest_day": names[weekday.index(max(weekday))] if any(weekday) else None,
    }


def summarise_csv(text: str) -> dict:
    return summarise(parse_statement(text))


_SAMPLE: dict | None = None


def sample_summary() -> dict | None:
    global _SAMPLE
    if _SAMPLE is None:
        try:
            _SAMPLE = summarise_csv(SAMPLE_PATH.read_text(encoding="utf-8"))
        except (OSError, StatementError):
            return None
    return _SAMPLE
