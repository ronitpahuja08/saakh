"""Loan maths (PRD section 9). Plain code, illustrative rate only."""
import os

MONTHS = 12


def annual_rate() -> float:
    try:
        r = float(os.environ.get("LOAN_ANNUAL_RATE", "0.24"))
        return r if 0 <= r < 5 else 0.24
    except ValueError:
        return 0.24


def _round_to(x: float, step: int) -> int:
    return int((x + step / 2) // step * step)


def compute(principal, rate: float | None = None, months: int = MONTHS) -> dict | None:
    """EMI, total and per-day for a loan. None when principal is missing or not positive."""
    if principal is None:
        return None
    try:
        p = int(principal)
    except (TypeError, ValueError):
        return None
    if p <= 0:
        return None
    rate = annual_rate() if rate is None else rate
    r = rate / 12
    if r == 0:
        emi = p / months
    else:
        f = (1 + r) ** months
        emi = p * r * f / (f - 1)
    emi = int(round(emi))
    total = emi * months
    per_day = int(round(total / 365))
    return {
        "principal": p,
        "months": months,
        "annual_rate": rate,
        "emi": emi,
        "total": total,
        "per_day": per_day,
        "spoken_total": _round_to(total, 100),
        "spoken_per_day": max(5, _round_to(total / 365, 5)),
    }
