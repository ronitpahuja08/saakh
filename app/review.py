"""The loan officer's own decision on an application (ported from the first prototype's review.js).
Saakh only assists: this is the one place a decision is recorded, and only a person makes it."""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

DECISIONS = {
    "approve": "Approved by officer",
    "approve_lower": "Approved for a lower amount",
    "visit": "Field visit needed",
    "more_info": "More information needed",
    "decline": "Declined by officer",
}


class ReviewError(ValueError):
    """Message is shown to the officer."""


def requested_amount(session: dict):
    sl = (session.get("slots") or {}).get("loan_need") or {}
    return sl.get("value") if sl.get("status") in ("confirmed", "corrected") else None


def apply_review(session: dict, data: dict) -> dict:
    """Validate and record a decision on the session. Returns the new review; earlier ones go to review_history."""
    data = data or {}
    officer = str(data.get("officer") or "").strip()[:80]
    decision = str(data.get("decision") or "")
    notes = str(data.get("notes") or "").strip()[:2000]
    if not officer:
        raise ReviewError("Enter the loan officer's name.")
    if decision not in DECISIONS:
        raise ReviewError("Choose a decision.")
    amount = None
    if decision in ("approve", "approve_lower"):
        try:
            amount = float(data.get("amount"))
        except (TypeError, ValueError):
            amount = None
        if amount is None or amount != amount or amount <= 0:
            raise ReviewError("Enter the approved amount.")
        if decision == "approve_lower" and amount >= float(requested_amount(session) or 0):
            raise ReviewError("A lower amount must be less than the amount requested.")
        amount = int(round(amount))
    review = {"officer": officer, "decision": decision, "label": DECISIONS[decision], "amount": amount,
              "notes": notes, "at": datetime.now(IST).isoformat(timespec="seconds")}
    if session.get("review"):
        session.setdefault("review_history", []).append(session["review"])
    session.setdefault("review_history", [])
    session["review"] = review
    return review
