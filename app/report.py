"""Lender file: renders a finished session dict as one printable ledger page.

render_report(session, base_url="") -> str
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from jinja2 import Environment, FileSystemLoader, select_autoescape

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates")
CSS_PATH = os.path.join(HERE, "static", "report.css")

FOOTER = ("Saakh records and structures the interview. It does not score the "
          "applicant or judge honesty. The lender decides.")
FLOOR = "Payment data shows a floor on sales, not total sales."

# Fallback labels; flow.SLOTS (if importable) overrides label_en.
SLOT_ORDER = ["name", "shop_type_years", "sales_good_day", "sales_slow_day", "cash_share",
              "rent", "stock_monthly", "household_monthly", "other_emi", "loan_need"]
_FALLBACK_LABELS = {
    "shop_type_years": ("दुकान और साल", "Years running"),
    "sales_good_day": ("अच्छे दिन की बिक्री", "Good day sales"),
    "sales_slow_day": ("हल्के दिन की बिक्री", "Slow day sales"),
    "cash_share": ("नकद हिस्सा", "Cash share, stated"),
    "rent": ("किराया", "Monthly rent"),
    "stock_monthly": ("महीने का माल", "Monthly stock purchase"),
    "other_emi": ("दूसरी किस्त", "Other EMIs"),
    "name": ("नाम", "Name"),
    "household_monthly": ("घर का खर्च", "Household spending"),
    "loan_need": ("लोन की ज़रूरत", "Loan amount asked"),
}


def _labels() -> dict:
    labels = {k: v[1] for k, v in _FALLBACK_LABELS.items()}
    try:  # optional: flow.py may not exist yet
        from app import flow  # type: ignore
        for s in getattr(flow, "SLOTS", []) or []:
            if isinstance(s, dict) and s.get("id") in labels and s.get("label_en"):
                labels[s["id"]] = s["label_en"]
    except Exception:
        pass
    # Report-specific wording where the generic label would be ambiguous here.
    labels["shop_type_years"] = "Years running"
    labels["cash_share"] = "Cash share, stated"
    labels["name"] = "Name"
    labels["household_monthly"] = "Household spending"
    return labels


_FALLBACK_LANG_NAMES = {
    "en-IN": "English", "hi-IN": "Hindi", "bn-IN": "Bengali", "ta-IN": "Tamil", "te-IN": "Telugu",
    "mr-IN": "Marathi", "gu-IN": "Gujarati", "kn-IN": "Kannada", "ml-IN": "Malayalam", "pa-IN": "Punjabi",
}
_BETA = {"bn-IN", "ta-IN", "te-IN", "mr-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN"}


def _lang_name(code: str) -> str:
    try:
        from app import flow  # type: ignore
        names = getattr(flow, "LANG_NAMES", {}) or {}
        v = names.get(code)
        if v:
            return v[0] if isinstance(v, (list, tuple)) else str(v)
    except Exception:
        pass
    return _FALLBACK_LANG_NAMES.get(code, code or "English")


def _said_words(n, lang: str) -> str:
    """Saakh's spoken-back words for a figure, in the session language (en/hi only)."""
    try:
        if lang == "hi-IN":
            from app.numbers_hi import to_hindi_words  # type: ignore
            return to_hindi_words(int(n))
        if lang == "en-IN":
            from app.numbers_en import to_words  # type: ignore
            return to_words(int(n))
    except Exception:
        pass
    return ""


def inr(n) -> str:
    """Indian digit grouping: 150000 -> ₹1,50,000."""
    if n is None:
        return ""
    try:
        n = int(round(float(n)))
    except (TypeError, ValueError):
        return str(n)
    sign = "-" if n < 0 else ""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return f"{sign}₹{s}"


def _parse_ts(ts):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


_IST = timezone(timedelta(hours=5, minutes=30))


def _ist(d):
    return d.astimezone(_IST) if d is not None and d.utcoffset() is not None else d


def _fmt_date(ts) -> str:
    d = _ist(_parse_ts(ts))
    if not d:
        return str(ts or "")
    tz = ""
    off = d.utcoffset()
    if off is not None:
        tz = " IST" if off.total_seconds() == 19800 else (" UTC" if off.total_seconds() == 0 else "")
    return f"{d.day} {d.strftime('%B %Y')}, {d.strftime('%H:%M')}{tz}"


def _fmt_time(ts) -> str:
    d = _ist(_parse_ts(ts))
    return d.strftime("%H:%M:%S") if d else (str(ts) if ts else "")


def _fmt_stamp_date(ts) -> str:
    d = _ist(_parse_ts(ts))
    return f"{d.day} {d.strftime('%b %Y')}" if d else ""


def _fmt_short(ts) -> str:
    d = _ist(_parse_ts(ts))
    return f"{d.day} {d.strftime('%b %Y')}, {d.strftime('%H:%M')}" if d else str(ts or "")


class _Ctx:
    def __init__(self, session: dict, base_url: str):
        self.s = session or {}
        self.sid = str(self.s.get("id") or "")
        self.base = (base_url or "").rstrip("/")
        self.slots = self.s.get("slots") or {}
        self.labels = _labels()
        self.lang = str(self.s.get("lang") or "en-IN")
        prim = self.lang.split("-")[0].lower()
        # lang attribute for the owner's words: none for English, else the session language
        self.owner_lang = None if prim == "en" else prim

    def clip(self, key: str, has: bool):
        return f"{self.base}/clip/{self.sid}/{key}.webm" if has and self.sid else None

    def slot(self, sid: str) -> dict:
        return self.slots.get(sid) or {}


def _missing_figure(slot: dict):
    st = slot.get("status")
    if st == "skipped":
        return "skipped", "muted"
    if st in ("not_captured", None, "pending", "asking") or (slot.get("value") is None and not _name_of(slot)):
        return "not captured", "red"
    return None, ""


def _slot_row(c: _Ctx, sid: str, figure_fn=None, label=None, words=None) -> dict:
    sl = c.slot(sid)
    has = bool(sl.get("has_clip"))
    row = {
        "label": label or c.labels.get(sid, sid),
        "words": sl.get("raw_text") or "" if words is None else words,
        "spoken": True,
        "figure": "", "fig_class": "",
        "clip": c.clip(sid, has),
        "expects_clip": True,
        "corrected": bool(sl.get("corrected")) or sl.get("status") == "corrected",
    }
    miss, cls = _missing_figure(sl)
    if miss:
        row["figure"], row["fig_class"] = miss, cls
    else:
        v = sl.get("value")
        row["figure"] = figure_fn(sl) if figure_fn else (sl.get("display") or inr(v))
    return row


def _text_row(label, words="", figure="", fig_class="", spoken=True, clip=None,
              expects_clip=False, note="") -> dict:
    return {"label": label, "words": words or "", "spoken": spoken, "figure": figure,
            "fig_class": fig_class, "clip": clip, "expects_clip": expects_clip,
            "corrected": False, "note": note}


def _name_of(slot: dict) -> str:
    v = slot.get("value")
    if isinstance(v, str) and v.strip():
        return v.strip()
    for k in ("display", "extra_text"):
        if isinstance(slot.get(k), str) and slot[k].strip():
            return slot[k].strip()
    return ""


def _sentence(items) -> str:
    t = ", ".join(items)
    return (t[:1].upper() + t[1:] + ".") if t else ""


def build_context(session: dict, base_url: str = "") -> dict:
    c = _Ctx(session, base_url)
    s = c.s
    cc = s.get("crosscheck") or None
    loan = s.get("loan") or None
    gaps = [g for g in (s.get("gaps") or []) if isinstance(g, dict)]
    consent = s.get("consent") or {}
    sections = []

    # Shop
    shop = c.slot("shop_type_years")
    years_fn = lambda sl: f"{sl.get('value')} yr" + ("" if sl.get("value") == 1 else "s")
    rent_fn = lambda sl: ("own premises" if ("own" in (sl.get("flags") or []))
                          else (sl.get("display") or inr(sl.get("value"))))
    name_slot = c.slot("name")
    name_row = _slot_row(c, "name", lambda sl: "")
    if not _name_of(name_slot) and name_slot.get("status") in ("confirmed", "corrected"):
        name_row["figure"], name_row["fig_class"] = "not stated", "muted"
    sections.append({"title": "Shop", "rows": [
        name_row,
        _text_row("Type of shop", shop.get("extra_text") or "",
                  "" if shop.get("extra_text") else "not stated",
                  "" if shop.get("extra_text") else "muted"),
        _slot_row(c, "shop_type_years", years_fn),
        _slot_row(c, "rent", rent_fn),
    ]})

    # Sales
    good, slow = c.slot("sales_good_day"), c.slot("sales_slow_day")
    avg = (cc or {}).get("avg_sales_day")
    if avg is None and good.get("value") is not None and slow.get("value") is not None:
        avg = (good["value"] + slow["value"]) / 2
    sections.append({"title": "Sales", "rows": [
        _slot_row(c, "sales_slow_day"),
        _slot_row(c, "sales_good_day"),
        _text_row("Average per day", "midpoint of slow and good day" if avg is not None
                  else "needs both figures",
                  inr(avg) if avg is not None else "not available",
                  "" if avg is not None else "muted", spoken=False),
    ]})

    # Payments seen
    if cc:
        src = cc.get("source")
        src_label = {"soundbox": "Payments heard today", "statement": "Bank statement, 30 days"}.get(src, str(src or "Payments"))
        pays = [p.get("amount") for p in (cc.get("payments") or []) if isinstance(p, dict)
                and p.get("amount") is not None]
        count = cc.get("count") if cc.get("count") is not None else len(pays)
        detail = f"{count} payment" + ("" if count == 1 else "s")
        if src == "soundbox" and pays:
            shown = " + ".join(inr(a) for a in pays[:8]) + (" + …" if len(pays) > 8 else "")
            detail += f": {shown}"
        rows = [_text_row(src_label, detail, inr(cc.get("total")), spoken=False)]
        if cc.get("label"):
            rows[0]["sub"], rows[0]["sub_lang"] = cc.get("label"), c.owner_lang
        elif cc.get("label_hi"):
            rows[0]["sub"], rows[0]["sub_lang"] = cc.get("label_hi"), "hi"
        if cc.get("seen_upi_day") is not None and src != "soundbox":
            rows.append(_text_row("UPI seen per day", "credits ÷ 30", inr(cc.get("seen_upi_day")), spoken=False))
        if cc.get("supplier_debits") is not None:
            rows.append(_text_row("Supplier debits, month", "from statement", inr(cc.get("supplier_debits")), spoken=False))
    else:
        rows = [_text_row("Payment data", "no cross-check in this interview", "none", "muted", spoken=False)]
    sections.append({"title": "Payments seen", "rows": rows})

    # Cash
    cash_fn = lambda sl: f"{sl.get('value')}%"
    cash_rows = [_slot_row(c, "cash_share", cash_fn)]
    if cc and cc.get("implied_cash_pct") is not None:
        gp = cc.get("gap_points")
        note = "average sales less payments seen"
        if gp is not None:
            note += f"; {abs(int(round(gp)))} points from stated"
        cash_rows.append(_text_row("Cash share, implied", note, f"{int(round(cc['implied_cash_pct']))}%", spoken=False))
    else:
        cash_rows.append(_text_row("Cash share, implied", "no cross-check", "none", "muted", spoken=False))
    sections.append({"title": "Cash", "rows": cash_rows})

    # Differences
    drows = []
    for i, g in enumerate(gaps, 1):
        key = g.get("key") or f"gap_{i}"
        drows.append(_text_row("Saakh asked", g.get("question") or g.get("question_hi") or ""))
        said = g.get("transcript") or ""
        ans = _text_row("Owner explained", said,
                        "" if said else "no answer", "" if said else "muted",
                        clip=c.clip(key, bool(g.get("has_clip"))), expects_clip=True)
        en = (g.get("transcript_en") or "").strip()
        if en and en.casefold() != said.strip().casefold():
            ans["words_en"] = en
        drows.append(ans)
        if g.get("summary_en"):
            drows.append(_text_row("Summary", g["summary_en"], spoken=False, note="summary"))
    analysis = s.get("analysis") if isinstance(s.get("analysis"), dict) else None
    a_checks = [x for x in ((analysis or {}).get("checks") or []) if isinstance(x, dict)]
    if a_checks:
        asked = sum(1 for x in a_checks if isinstance(x.get("followup"), dict))
        drows = [_text_row("On page 2",
                           (f"{asked} question{'' if asked == 1 else 's'} Saakh asked about how the money moves, "
                            "with the owner's explanations and recordings, are on page 2."
                            if asked else "The statement checks are on page 2; no question was needed."),
                           spoken=False)]
    if not drows:
        msg = ("Stated sales and payments seen were within 15 points; no question asked."
               if cc else "No cross-check, so no difference to explain.")
        drows.append(_text_row("No question", msg, spoken=False))
    sections.append({"title": "Differences", "rows": drows, "text": True})

    # Costs and debt
    emi_fn = lambda sl: ("none" if ("none" in (sl.get("flags") or []) or sl.get("value") == 0)
                         else (sl.get("display") or inr(sl.get("value"))) + "/mo")
    sections.append({"title": "Costs and debt", "rows": [
        _slot_row(c, "stock_monthly"),
        _slot_row(c, "household_monthly", lambda sl: (sl.get("display") or inr(sl.get("value"))) + "/mo"),
        _slot_row(c, "other_emi", emi_fn),
    ]})

    # The ask
    need = c.slot("loan_need")
    ask = [_slot_row(c, "loan_need"),
           _text_row("Purpose", need.get("extra_text") or "",
                     "" if need.get("extra_text") else "not stated",
                     "" if need.get("extra_text") else "muted")]
    if loan:
        months = loan.get("months") or 12
        tot_heard = loan.get("spoken_total") or loan.get("total")
        day_heard = loan.get("spoken_per_day") or loan.get("per_day")
        rate = loan.get("annual_rate")
        exact = []
        if loan.get("total") is not None and loan.get("total") != tot_heard:
            exact.append(f"exact {inr(loan.get('total'))}")
        if loan.get("emi") is not None:
            exact.append(f"{inr(loan.get('emi'))}/month")

        exact.insert(0, f"{months} months")
        ask.append(_text_row("Repayment heard",
                             _said_words(tot_heard, c.lang) if tot_heard is not None else "",
                             f"≈ {inr(tot_heard)}" if tot_heard is not None else "",
                             note=", ".join(exact)))
        ask.append(_text_row("Per day heard",
                             _said_words(day_heard, c.lang) if day_heard is not None else "",
                             f"≈ {inr(day_heard)}" if day_heard is not None else ""))
        if rate is not None:
            pct = rate * 100
            pct_s = f"{pct:.0f}" if abs(pct - round(pct)) < 1e-9 else f"{pct:.1f}"
            ask.append(_text_row("Rate", "illustrative; the lender sets the real rate",
                                 f"{pct_s}% a year", spoken=False))
    else:
        ask.append(_text_row("Repayment heard", "no repayment was read out", "none", "muted", spoken=False))
    sections.append({"title": "The ask", "rows": ask})

    # Consent
    con_rows = []
    for k, lab in (("start", "Agreed to record"), ("send", "Agreed to send")):
        e = consent.get(k) or {}
        if e:
            con_rows.append(_text_row(lab, e.get("transcript") or "",
                                      _fmt_time(e.get("ts")) or "", "time",
                                      clip=c.clip(f"consent_{k}", bool(e.get("has_clip"))),
                                      expects_clip=True))
        else:
            con_rows.append(_text_row(lab, "", "not recorded", "red"))
    send = consent.get("send") or {}
    stamp = ({"date": _fmt_stamp_date(send.get("ts") or s.get("created_at")), "hi": c.lang == "hi-IN"}
             if send.get("ts") or send.get("transcript") else None)
    sections.append({"title": "Consent", "rows": con_rows, "stamp": stamp})

    # What was checked
    compared, stated, missing = [], [], []
    names = {
        "name": "name", "household_monthly": "household spending",
        "shop_type_years": "shop type and years", "sales_good_day": "good day sales",
        "sales_slow_day": "slow day sales", "cash_share": "cash share", "rent": "rent",
        "stock_monthly": "monthly stock", "other_emi": "other EMIs", "loan_need": "loan amount and purpose",
    }
    cmp_ids = set()
    if cc and (cc.get("seen_upi_day") is not None or cc.get("total") is not None):
        cmp_ids |= {"sales_good_day", "sales_slow_day", "cash_share"}
    if cc and cc.get("supplier_debits") is not None:
        cmp_ids.add("stock_monthly")
    check_map = {"upi_sales": {"sales_good_day", "sales_slow_day", "cash_share"},
                 "supplier": {"stock_monthly"}, "cash_deposits": {"cash_share"}}
    for x in a_checks:
        cmp_ids |= check_map.get(x.get("id"), set())
    for sid in SLOT_ORDER:
        sl = c.slot(sid)
        if sid not in c.slots and sid in ("name", "household_monthly"):
            continue  # older sessions had eight slots
        if sl.get("value") is None and not _name_of(sl) and sl.get("status") not in ("confirmed", "corrected"):
            missing.append(names[sid])
        elif sid in cmp_ids:
            compared.append(names[sid])
        else:
            stated.append(names[sid])
    src_word = {"soundbox": "the soundbox sample", "statement": "the bank statement"}.get((cc or {}).get("source"), "payment data")
    if a_checks:
        src_word = "the statement" + (" and payments heard" if cc and cc.get("source") == "soundbox" else "")
    checked = []
    if compared:
        checked.append(("Compared with " + src_word, _sentence(compared)))
    else:
        checked.append(("Compared with payment data", "Nothing; no payment data was used."))
    if stated:
        checked.append(("Only stated by the owner", _sentence(stated)))
    if missing:
        checked.append(("Not captured or skipped", _sentence(missing)))

    try:
        css = open(CSS_PATH, encoding="utf-8").read()
    except OSError:
        css = ""

    shop_label = ((analysis or {}).get("business") or {}).get("label") or shop.get("extra_text") or ""
    return {
        "sid": c.sid,
        "name": _name_of(name_slot),
        "shop_line": ", ".join(x for x in [shop_label,
                               (years_fn(shop) + " running") if isinstance(shop.get("value"), (int, float)) else ""] if x),
        "demo": bool(s.get("demo")),
        "base": c.base,
        "page2": _page_two(c, analysis, loan),
        "brief": _brief(c, analysis, loan),
        "date": _fmt_date(s.get("created_at")),
        "lang_name": _lang_name(c.lang),
        "lang_beta": c.lang in _BETA,
        "owner_lang": c.owner_lang,
        "sections": sections,
        "checked": checked,
        "floor": FLOOR,
        "footer": FOOTER,
        "css": css,
        "corrections": sum(1 for sec in sections for r in sec["rows"] if r.get("corrected")),
    }


# ---------------------------------------------------------------- officer's brief (top of page one)

SLOT_LABEL = {"name": "Name", "shop_type_years": "Shop and years", "sales_good_day": "Sales on a good day",
              "sales_slow_day": "Sales on a slow day", "cash_share": "Cash share", "rent": "Monthly rent",
              "stock_monthly": "Stock bought a month", "household_monthly": "Household spending",
              "other_emi": "Other EMIs", "loan_need": "Loan needed"}
ORDER_IDS = list(SLOT_LABEL)

# What to look at on the visit when a check needs review. Plain, practical, never accusing.
VISIT_ASK = {
    "upi_sales": "Watch a few sales at the counter and ask how a normal day splits between cash and UPI.",
    "supplier": "Ask to see a recent wholesaler bill or delivery note to confirm monthly stock purchases.",
    "margin": "Check the buying and selling price of a few common items on the shelf.",
    "adds_up": "Ask who else in the household earns, and roughly how much a month.",
}


def _brief(c, analysis, loan) -> dict:
    """One-glance summary for the loan officer: the numbers that matter, what needs attention,
    what to ask on the visit, and what is consistent. Built only from figures already in the file."""
    a = analysis or {}
    cf = a.get("cashflow") if isinstance(a.get("cashflow"), dict) else {}
    rbi = a.get("rbi") if isinstance(a.get("rbi"), dict) else {}
    ln = loan if isinstance(loan, dict) else {}
    need_sl = c.slot("loan_need") or {}

    stats = []
    need = need_sl.get("value")
    if isinstance(need, (int, float)) and need:
        purpose = (need_sl.get("extra_text") or "").strip()
        stats.append({"label": "Loan requested", "value": inr(need), "sub": purpose[:60], "tone": ""})
    if _num(ln.get("emi")):
        stats.append({"label": "Instalment (illustrative)", "value": inr(ln.get("emi")) + " / month",
                      "sub": "about " + inr(ln.get("per_day")) + " a day, " + str(ln.get("months", 12)) + " months",
                      "tone": ""})
    if cf.get("business_surplus") is not None:
        v = _num(cf.get("business_surplus"))
        stats.append({"label": "Business earns (est.)", "value": _signed_inr(v) + " / month",
                      "sub": "sales minus stock and rent, stated figures",
                      "tone": "review" if v is not None and v <= 0 else ""})
    if cf.get("net_after_household") is not None:
        v = _num(cf.get("net_after_household"))
        stats.append({"label": "Left after household & EMIs", "value": _signed_inr(v) + " / month",
                      "sub": "before the new instalment", "tone": "review" if v is not None and v < 0 else "ok"})

    attention, visit, consistent = [], [], []
    n_ok = n_scored = 0
    for x in a.get("checks") or []:
        if not isinstance(x, dict):
            continue
        ds = x.get("display_status") or x.get("status") or "info"
        if ds == "info":
            continue
        n_scored += 1
        title = x.get("title") or x.get("id") or "Check"
        if ds in ("match", "explained_consistent"):
            n_ok += 1
            consistent.append(title + (" (after the owner's explanation)" if ds == "explained_consistent" else ""))
        else:
            attention.append(title + ": " + STATUS.get(ds, STATUS["mismatch"])[0].lower() + ".")
            ask = VISIT_ASK.get(x.get("id") or "")
            if ask and ask not in visit:
                visit.append(ask)

    if rbi:
        if rbi.get("within_repayment_cap") is False:
            attention.append("Instalments would exceed half of household income (" + inr(rbi.get("total_emi"))
                             + " vs limit " + inr(rbi.get("repayment_cap")) + "). Consider a lower amount or longer term.")
        elif rbi.get("within_repayment_cap") is True:
            consistent.append("Instalments within half of household income (" + inr(rbi.get("total_emi"))
                              + " of " + inr(rbi.get("repayment_cap")) + ")")
        if rbi.get("within_income_limit") is False:
            attention.append("Household income is above the 3 lakh microfinance limit (illustrative).")

    for sid in ORDER_IDS:
        sl = c.slot(sid) or {}
        st = sl.get("status")
        label = SLOT_LABEL[sid]
        if st in ("not_captured", "skipped"):
            attention.append(label + " was " + ("skipped." if st == "skipped" else "not captured."))
            visit.append("Ask for " + label.lower() + " in person.")
        elif sl.get("corrected"):
            attention.append("The owner corrected " + label.lower() + " to "
                             + (sl.get("display") or inr(sl.get("value"))) + " during the interview.")

    st = a.get("statement") if isinstance(a.get("statement"), dict) else {}
    sm = st.get("summary") if isinstance(st.get("summary"), dict) else {}
    if sm.get("short"):
        attention.append("The bank statement covers under 30 days.")
    visit.append("Confirm the shop, the stock on the shelves and the owner's KYC documents.")

    headline = (str(n_ok) + " of " + str(n_scored) + " checks consistent") if n_scored else "No statement checks run"
    if attention:
        headline += " · " + str(len(attention)) + " point" + ("s" if len(attention) != 1 else "") + " for the officer"
    return {"stats": stats, "attention": attention, "visit": visit, "consistent": consistent,
            "headline": headline, "all_clear": not attention and n_scored > 0}


# ---------------------------------------------------------------- page two

STATUS = {
    # display_status -> (chip text, tone). Wording describes the evidence, never the person.
    "match": ("Matches", "ok"),
    "explained_consistent": ("Explained, now consistent", "ok"),
    "explained": ("Explained, officer to review", "review"),
    "unexplained": ("Not explained, officer to review", "review"),
    "not_asked": ("Not asked, officer to review", "quiet"),
    "info": ("Evidence", "info"),
    "mismatch": ("Officer to review", "review"),
}

DECISIONS = [
    ("approve", "Approve"),
    ("approve_lower", "Approve a lower amount"),
    ("visit", "Field visit needed"),
    ("more_info", "More information needed"),
    ("decline", "Decline"),
]
DECISION_RECORDED = {
    "approve": "Approved by officer",
    "approve_lower": "Approved for a lower amount",
    "visit": "Field visit needed",
    "more_info": "More information needed",
    "decline": "Declined by officer",
}
DECISION_TONE = {"approve": "ok", "approve_lower": "ok", "visit": "review", "more_info": "review",
                 "decline": "quiet"}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _signed_inr(v) -> str:
    n = _num(v)
    if n is None:
        return ""
    return ("−" if n < 0 else "") + inr(abs(n))


def _review_view(r) -> dict | None:
    if not isinstance(r, dict) or not r.get("decision"):
        return None
    d = r.get("decision")
    return {
        "decision": d,
        "label": r.get("label") or DECISION_RECORDED.get(d, str(d)),
        "tone": DECISION_TONE.get(d, "quiet"),
        "amount": inr(r["amount"]) if _num(r.get("amount")) else "",
        "officer": r.get("officer") or "",
        "notes": r.get("notes") or "",
        "at": _fmt_short(r.get("at")) if r.get("at") else "",
    }


def _page_two(c: "_Ctx", analysis, loan) -> dict:
    s = c.s
    a = analysis or {}
    gap_by_key = {g.get("key"): g for g in (s.get("gaps") or []) if isinstance(g, dict)}
    checks = []
    for x in a.get("checks") or []:
        if not isinstance(x, dict):
            continue
        ds = x.get("display_status") or x.get("status") or "info"
        text, tone = STATUS.get(ds, STATUS["mismatch"] if ds else STATUS["info"])
        item = {"title": x.get("title") or x.get("id") or "Check", "chip": text, "tone": tone,
                "formula": x.get("formula") or "", "asked": None}
        f = x.get("followup") if isinstance(x.get("followup"), dict) else None
        if f or (ds == "not_asked" and x.get("question")):
            f = f or {}
            said = f.get("transcript") or ""
            en = (f.get("transcript_en") or "").strip()
            upd = f.get("update") if isinstance(f.get("update"), dict) else None
            item["asked"] = {
                "question": x.get("question") or f.get("question") or "",
                "said": said,
                "en": en if en and en.casefold() != said.strip().casefold() else "",
                "clip": c.clip(f.get("key") or "", bool(f.get("has_clip") and f.get("key"))),
                "summary": (f.get("summary_en") or (gap_by_key.get(f.get("key")) or {}).get("summary_en") or ""),
                "expects_clip": bool(f),
                "not_asked": ds == "not_asked" and not f,
                "update_note": (f"Cash share updated from {upd.get('from')}% to {upd.get('to')}% "
                           "from this answer.") if upd and upd.get("from") is not None else "",
            }
        checks.append(item)

    cf = a.get("cashflow") if isinstance(a.get("cashflow"), dict) else {}
    cash_lines = []
    for ln in cf.get("lines") or []:
        if isinstance(ln, dict):
            v = _num(ln.get("value"))
            cash_lines.append({"label": ln.get("label") or "", "how": ln.get("how") or "",
                               "value": _signed_inr(v), "neg": v is not None and v < 0,
                               "total": bool(ln.get("total"))})
    if cash_lines and not any(l["total"] for l in cash_lines) and cf.get("net_after_household") is not None:
        v = _num(cf.get("net_after_household"))
        cash_lines.append({"label": "Left each month", "how": "after household and EMIs",
                           "value": _signed_inr(v), "neg": v is not None and v < 0, "total": True})

    rbi = a.get("rbi") if isinstance(a.get("rbi"), dict) else None
    rbi_view = None
    if rbi:
        def yes(k):
            v = rbi.get(k)
            return None if v is None else bool(v)
        rbi_view = {
            "income_m": inr(rbi.get("household_income_monthly")),
            "income_y": inr(rbi.get("household_income_annual")),
            "within_income": yes("within_income_limit"),
            "cap": inr(rbi.get("repayment_cap")),
            "existing": inr(rbi.get("existing_emi") or 0),
            "proposed": inr(rbi.get("proposed_emi") or 0),
            "total": inr(rbi.get("total_emi")),
            "within_cap": yes("within_repayment_cap"),
            "note": rbi.get("note") or "",
        }

    st = a.get("statement") if isinstance(a.get("statement"), dict) else None
    st_view = None
    if st:
        sm = st.get("summary") if isinstance(st.get("summary"), dict) else {}
        sups = [t for t in (sm.get("top_suppliers") or []) if isinstance(t, dict) and t.get("name")]
        days = sm.get("days")
        months = sm.get("months")
        cover = ""
        if days is not None:
            cover = f"{days} days"
        rows = []
        def add(label, value, how=""):
            if value is not None and value != "":
                rows.append({"label": label, "value": value, "how": how})
        n_upi = sm.get("customer_upi_count")
        add("Customer UPI, per day", inr(sm.get("upi_daily_avg")) if sm.get("upi_daily_avg") is not None else None,
            f"{n_upi} customer payments in the period" if n_upi is not None else "")
        add("Paid to suppliers, month", inr(sm.get("supplier_monthly")) if sm.get("supplier_monthly") is not None else None,
            ", ".join(f"{t['name']} {inr(t.get('monthly'))}" for t in sups[:3]))
        add("Cash deposited, month", inr(sm.get("cash_deposits_monthly")) if sm.get("cash_deposits_monthly") is not None else None)
        add("Rent seen, month", inr(sm.get("rent_monthly")) if sm.get("rent_monthly") else None)
        add("EMIs seen, month", inr(sm.get("emi_monthly")) if sm.get("emi_monthly") else None)
        months_txt = ""
        if _num(months) and _num(months) >= 1:
            m = int(round(_num(months)))
            months_txt = f", about {m} month{'' if m == 1 else 's'}"
        n_upi = sm.get("customer_upi_count")
        if n_upi is not None:
            months_txt += f", {n_upi} customer UPI payments"
        st_view = {
            "source": ("Uploaded by the owner" if st.get("source") == "uploaded" else "Sample statement (demo data)") + months_txt,
            "cover": cover,
            "short": bool(sm.get("short")) or (_num(days) is not None and _num(days) < 30),
            "rows": [],  # the figures already appear in the checks and cash flow
        }

    hist = [v for v in (_review_view(r) for r in reversed(s.get("review_history") or [])) if v]
    need = (c.slot("loan_need") or {}).get("value")
    review = s.get("review") if isinstance(s.get("review"), dict) else {}
    # Rough height estimate so the printed page two can scale down to stay on one sheet.
    rv = _review_view(review)
    score = 2 * len(checks) + len(cash_lines) * 0.8 + (3 if rbi_view else 0) + (2 if st_view else 0)
    for k in checks:
        q = k.get("asked") or {}
        if q:
            score += 3 + (1 if q.get("en") else 0) + (1 if q.get("summary") else 0)
    if rv:
        score += 3 + len(rv["notes"]) / 120 + min(2, len(hist))
    if st_view and st_view["short"]:
        score += 1
    density = "" if score <= 36 else ("dense" if score <= 44 else "denser")
    return {
        "density": density, "score": round(score, 1),
        "has_analysis": bool(analysis),
        "business": (a.get("business") or {}).get("label") if isinstance(a.get("business"), dict) else "",
        "checks": checks,
        "cash": cash_lines,
        "rbi": rbi_view,
        "statement": st_view,
        "review": _review_view(review),
        "review_raw": {"officer": review.get("officer") or "", "decision": review.get("decision") or "",
                       "amount": review.get("amount") or (need if isinstance(need, (int, float)) else ""),
                       "notes": review.get("notes") or ""},
        "history": hist,
        "decisions": DECISIONS,
        "post_url": f"{c.base}/api/review/{c.sid}",
    }


# ---------------------------------------------------------------- applications list

def _loan_amount(v):
    if isinstance(v, dict):
        v = v.get("principal") or v.get("amount") or v.get("value")
    return inr(v) if _num(v) else ""


def build_lender_context(apps) -> dict:
    rows = []
    for a in apps or []:
        if not isinstance(a, dict) or not a.get("id"):
            continue
        rv = _review_view(a.get("review"))
        rows.append({
            "id": str(a["id"]),
            "name": a.get("name") or "Name not recorded",
            "shop": a.get("shop") or "",
            "loan": _loan_amount(a.get("loan")),
            "date": _fmt_short(a.get("created_at")) if a.get("created_at") else "",
            "lang": _lang_name(str(a.get("lang") or "en-IN")),
            "demo": bool(a.get("demo")),
            "status": rv["label"] if rv else "Awaiting officer",
            "tone": rv["tone"] if rv else "waiting",
        })
    try:
        css = open(CSS_PATH, encoding="utf-8").read()
    except OSError:
        css = ""
    waiting = sum(1 for r in rows if r["tone"] == "waiting")
    return {"apps": rows, "css": css, "waiting": waiting, "footer": FOOTER}


def render_lender(apps: list) -> str:
    return _env.get_template("lender.html").render(**build_lender_context(apps))



_env = Environment(loader=FileSystemLoader(TEMPLATES),
                   autoescape=select_autoescape(["html"]),
                   trim_blocks=True, lstrip_blocks=True)


def render_report(session: dict, base_url: str = "") -> str:
    ctx = build_context(session or {}, base_url)
    return _env.get_template("report.html").render(**ctx)


def _en_slot(value, display, words, raw, extra="", flags=None, status="confirmed", corrected=False):
    return {"value": value, "display": display, "words": words, "words_hi": "", "raw_text": raw,
            "flags": flags or [], "extra_text": extra, "status": status, "corrected": corrected,
            "has_clip": True}


SAMPLE_SESSION = {
    "id": "k7m2q9xa", "lang": "en-IN", "created_at": "2026-11-30T15:04:05+05:30", "state": "DONE",
    "demo": False,
    "slots": {
        "name": _en_slot("Sunita Devi", "Sunita Devi", "Sunita Devi", "My name is Sunita Devi"),
        "household_monthly": _en_slot(15000, "₹15,000", "fifteen thousand",
                                      "The house runs on about fifteen thousand a month"),
        "shop_type_years": _en_slot(10, "10", "ten", "It's a kirana store, running for ten years now",
                                    extra="kirana store"),
        "sales_good_day": _en_slot(8000, "₹8,000", "eight thousand", "On a good day about eight thousand"),
        "sales_slow_day": _en_slot(5000, "₹5,000", "five thousand", "Slow day, five thousand",
                                   status="corrected", corrected=True),
        "cash_share": _en_slot(60, "60", "sixty", "Sixty rupees comes in cash"),
        "rent": _en_slot(12000, "₹12,000", "twelve thousand", "Rent is twelve thousand a month"),
        "stock_monthly": _en_slot(180000, "₹1,80,000", "one lakh eighty thousand",
                                  "I buy around one lakh eighty thousand of stock every month"),
        "other_emi": _en_slot(0, "₹0", "zero", "No, no other EMI", flags=["none"]),
        "loan_need": _en_slot(50000, "₹50,000", "fifty thousand", "I need fifty thousand for stock",
                              extra="for stock"),
    },
    "consent": {"start": {"ts": "2026-11-30T15:04:12+05:30", "transcript": "Yes", "has_clip": True},
                "send": {"ts": "2026-11-30T15:11:48+05:30", "transcript": "Yes, please send it", "has_clip": True}},
    "crosscheck": {"source": "soundbox", "label": "Sample: today's payments", "label_hi": "नमूना: आज के भुगतान",
                   "payments": [{"amount": 50, "text": "Received 50 rupees on Paytm"},
                                {"amount": 120, "text": "Received 120 rupees on PhonePe"},
                                {"amount": 200, "text": "Received 200 rupees"},
                                {"amount": 150, "text": "Received 150 rupees"},
                                {"amount": 100, "text": "Received 100 rupees"}],
                   "total": 620, "count": 5, "avg_sales_day": 6500, "seen_upi_day": 620,
                   "implied_cash_pct": 90, "stated_cash_pct": 60, "gap_points": 30, "supplier_debits": None},
    "gaps": [{"key": "gap_1", "kind": "less_upi",
              "question": "You said about 6,500 in sales a day, and 60 of every 100 rupees in cash. The soundbox heard 620 rupees. How does the rest of the money come in?",
              "question_hi": "You said about 6,500 in sales a day, and 60 of every 100 rupees in cash. The soundbox heard 620 rupees. How does the rest of the money come in?",
              "transcript": "Most of my regulars buy on credit and settle at month end, and the bigger customers pay straight into my bank account",
              "transcript_en": "Most of my regulars buy on credit and settle at month end, and the bigger customers pay straight into my bank account",
              "summary_en": "Regular customers settle credit at month end; larger buyers pay by bank transfer, which the soundbox does not announce.",
              "has_clip": True, "check_id": "upi_sales"},
             {"key": "gap_2", "kind": "margin", "check_id": "margin",
              "question": "You buy about 1,80,000 of stock a month and sell about 1,95,000. How much is left over after paying for the stock?",
              "transcript": "Some of the stock is for the wholesale side, I sell rice and oil in bulk to two small hotels",
              "transcript_en": None, "summary_en": None, "has_clip": True}],
    "analysis": {
        "business": {"key": "kirana", "label": "Kirana / general store"},
        "statement": {"source": "sample", "summary": {
            "days": 92, "months": 3, "upi_daily_avg": 1180, "customer_upi_count": 1420,
            "supplier_monthly": 162000,
            "top_suppliers": [{"name": "Gupta Traders", "monthly": 98000}, {"name": "Sharma Wholesale", "monthly": 64000}],
            "cash_deposits_monthly": 85000, "rent_monthly": 12000, "emi_monthly": 0, "short": False}},
        "checks": [
            {"id": "upi_sales", "kind": "statement", "title": "Stated sales vs UPI money coming in",
             "status": "mismatch", "display_status": "explained", "numbers": {},
             "formula": "Expected UPI per day = stated daily sales ₹6,500 × (100% − 60% cash) = ₹2,600. Statement shows ₹1,180 per day on average.",
             "question": "You said about 6,500 in sales a day, and 60 of every 100 rupees in cash. The statement shows about 1,180 a day by UPI. How does the rest of the money come in?",
             "followup": {"key": "gap_1", "transcript": "Most of my regulars buy on credit and settle at month end, and the bigger customers pay straight into my bank account",
                          "transcript_en": None, "has_clip": True}},
            {"id": "supplier", "kind": "statement", "title": "Stated stock purchases vs payments to suppliers",
             "status": "match", "display_status": "match", "numbers": {},
             "formula": "Stated stock bought per month ₹1,80,000. Payments to suppliers in the statement average ₹1,62,000 per month (Gupta Traders, Sharma Wholesale)."},
            {"id": "cash_deposits", "kind": "evidence", "title": "Cash deposited into the bank",
             "status": "info", "display_status": "info", "numbers": {},
             "formula": "Cash deposits average ₹85,000 per month. Stated cash sales are about ₹1,17,000 per month (60% of ₹1,95,000)."},
            {"id": "margin", "kind": "story", "title": "Sales vs stock: margin compared with typical kirana / general store (illustrative)",
             "status": "mismatch", "display_status": "explained", "numbers": {},
             "formula": "Implied margin = 1 − stock ₹1,80,000 ÷ monthly sales ₹1,95,000 = 8%. Illustrative range for kirana / general store: 10–20% (to be set with the lender).",
             "question": "You buy about 1,80,000 of stock a month and sell about 1,95,000. How much is left over after paying for the stock?",
             "followup": {"key": "gap_2", "transcript": "Some of the stock is for the wholesale side, I sell rice and oil in bulk to two small hotels",
                          "transcript_en": None, "has_clip": True}},
            {"id": "adds_up", "kind": "story", "title": "Household expenses and loan repayments vs business earnings",
             "status": "mismatch", "display_status": "not_asked", "numbers": {},
             "formula": "Business earnings = sales ₹1,95,000 − stock ₹1,80,000 − rent ₹12,000 = ₹3,000 per month. Household expenses ₹15,000 + existing EMIs ₹0 = ₹15,000.",
             "question": "Your household spends about 15,000 a month. Where does that money come from?"},
        ],
        "cashflow": {"lines": [
            {"label": "Sales", "value": 195000, "how": "Stated ₹6,500 per day × 30 days", "source": "stated", "total": False},
            {"label": "Stock purchases", "value": -180000, "how": "Stated; statement shows ₹1,62,000 to suppliers", "source": "stated + statement", "total": False},
            {"label": "Shop rent", "value": -12000, "how": "Stated; statement shows ₹12,000", "source": "stated", "total": False},
            {"label": "Business earnings", "value": 3000, "how": "Sales − stock − rent", "source": "calculated", "total": True},
            {"label": "Household expenses", "value": -15000, "how": "Stated", "source": "stated", "total": False},
            {"label": "Existing EMIs", "value": 0, "how": "Stated", "source": "stated", "total": False},
            {"label": "Left each month", "value": -12000, "how": "Business earnings − household − EMIs", "source": "calculated", "total": True}],
            "net_after_household": -12000},
        "rbi": {"household_income_monthly": 3000, "household_income_annual": 36000, "within_income_limit": True,
                "repayment_cap": 1500, "existing_emi": 0, "proposed_emi": 4728, "total_emi": 4728,
                "within_repayment_cap": False,
                "note": "Household income taken as business earnings (no other income recorded). Proposed EMI is illustrative: ₹50,000 at 24% a year over 12 months. Check against current RBI rules and the lender's policy."},
        "assumptions": {},
    },
    "review": None,
    "review_history": [],
    "loan": {"principal": 50000, "months": 12, "annual_rate": 0.24, "emi": 4728,
             "total": 56736, "per_day": 155, "spoken_total": 56700, "spoken_per_day": 155},
    "status": {"llm": "set", "source": "soundbox"},
}

SAMPLE_SESSION_HI = {
    "id": "h3n8w4ka", "lang": "hi-IN", "created_at": "2026-11-30T15:04:05+05:30", "state": "DONE",
    "slots": {
        "name": {"value": "सुनीता देवी", "display": "सुनीता देवी", "words_hi": "", "raw_text": "मेरा नाम सुनीता देवी है",
                 "flags": [], "extra_text": "", "status": "confirmed", "corrected": False, "has_clip": True},
        "household_monthly": {"value": 15000, "display": "₹15,000", "words_hi": "पंद्रह हज़ार",
                              "raw_text": "घर का खर्च पंद्रह हज़ार महीना", "flags": [], "extra_text": "",
                              "status": "confirmed", "corrected": False, "has_clip": True},
        "shop_type_years": {"value": 10, "display": "10", "words_hi": "दस",
                            "raw_text": "किराने की दुकान है, दस साल से चल रही है", "flags": [],
                            "extra_text": "किराने की दुकान", "status": "confirmed", "corrected": False, "has_clip": True},
        "sales_good_day": {"value": 8000, "display": "₹8,000", "words_hi": "आठ हज़ार",
                           "raw_text": "अच्छे दिन में आठ हज़ार तक हो जाती है", "flags": [], "extra_text": "",
                           "status": "confirmed", "corrected": False, "has_clip": True},
        "sales_slow_day": {"value": 5000, "display": "₹5,000", "words_hi": "पाँच हज़ार",
                           "raw_text": "हल्के दिन में पाँच हज़ार", "flags": [], "extra_text": "",
                           "status": "corrected", "corrected": True, "has_clip": True},
        "cash_share": {"value": 60, "display": "60", "words_hi": "साठ", "raw_text": "साठ रुपये नकद",
                       "flags": [], "extra_text": "", "status": "confirmed", "corrected": False, "has_clip": True},
        "rent": {"value": 12000, "display": "₹12,000", "words_hi": "बारह हज़ार",
                 "raw_text": "बारह हज़ार रुपये महीना", "flags": [], "extra_text": "",
                 "status": "confirmed", "corrected": False, "has_clip": True},
        "stock_monthly": {"value": 180000, "display": "₹1,80,000", "words_hi": "एक लाख अस्सी हज़ार",
                          "raw_text": "महीने में एक लाख अस्सी हज़ार का माल आता है", "flags": [], "extra_text": "",
                          "status": "confirmed", "corrected": False, "has_clip": True},
        "other_emi": {"value": 0, "display": "₹0", "words_hi": "शून्य", "raw_text": "नहीं, कोई किस्त नहीं",
                      "flags": ["none"], "extra_text": "", "status": "confirmed", "corrected": False, "has_clip": True},
        "loan_need": {"value": 50000, "display": "₹50,000", "words_hi": "पचास हज़ार",
                      "raw_text": "मुझे पचास हज़ार चाहिए माल के लिए", "flags": [], "extra_text": "माल के लिए",
                      "status": "confirmed", "corrected": False, "has_clip": True},
    },
    "consent": {"start": {"ts": "2026-11-30T15:04:12+05:30", "transcript": "हाँ", "has_clip": True},
                "send": {"ts": "2026-11-30T15:11:48+05:30", "transcript": "हाँ, भेज दीजिए", "has_clip": True}},
    "crosscheck": {"source": "soundbox", "label_hi": "नमूना: आज के भुगतान",
                   "payments": [{"amount": 50, "text": "पेटीएम पर पचास रुपये प्राप्त हुए"},
                                {"amount": 120, "text": "फ़ोनपे पर एक सौ बीस रुपये प्राप्त हुए"},
                                {"amount": 200, "text": "दो सौ रुपये प्राप्त हुए"},
                                {"amount": 150, "text": "एक सौ पचास रुपये प्राप्त हुए"},
                                {"amount": 100, "text": "सौ रुपये प्राप्त हुए"}],
                   "total": 620, "count": 5, "avg_sales_day": 6500, "seen_upi_day": 620,
                   "implied_cash_pct": 90, "stated_cash_pct": 60, "gap_points": 30, "supplier_debits": None},
    "gaps": [{"key": "gap_1", "kind": "less_upi",
              "question_hi": "आपने रोज़ लगभग छह हज़ार पाँच सौ की बिक्री बताई और सौ में से साठ नकद। साउंडबॉक्स ने छह सौ बीस रुपये सुने। बाकी पैसा कैसे आता है?",
              "question": "आपने रोज़ लगभग छह हज़ार पाँच सौ की बिक्री बताई और सौ में से साठ नकद। साउंडबॉक्स ने छह सौ बीस रुपये सुने। बाकी पैसा कैसे आता है?",
              "transcript_en": "Most customers pay off their credit at the end of the month, and big customers deposit directly in the bank.",
              "transcript": "ज़्यादातर ग्राहक महीने के आखिर में उधारी चुकाते हैं, और बड़े ग्राहक सीधे बैंक में डाल देते हैं",
              "summary_en": "Most regular customers settle credit at month end; larger buyers pay by bank transfer, which the soundbox does not announce.",
              "has_clip": True}],
    "loan": {"principal": 50000, "months": 12, "annual_rate": 0.24, "emi": 4728,
             "total": 56736, "per_day": 155, "spoken_total": 56700, "spoken_per_day": 155},
    "status": {"llm": "set", "source": "soundbox"},
}


if __name__ == "__main__":
    import sys
    out = (sys.argv[1] if len(sys.argv) > 1 else
           "/private/tmp/claude-501/-Users-shreshthbehal--claude-spares-spare-mgwQqs/"
           "90992445-6c5b-4a3f-9711-6ca45a3a92fe/scratchpad/report_preview.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(render_report(SAMPLE_SESSION))
    print(out)
