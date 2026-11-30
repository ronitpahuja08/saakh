"""What the OWNER gets back after talking: indicative offers from simulated lenders, a Business
Passport they keep and can share, and coaching from their own numbers. Plain arithmetic on
figures already in the session. The lenders are simulated and labelled so; Saakh itself decides
nothing. Every amount is rounded and called an estimate."""
from app import flow, loan

# Simulated lenders. Generic names on purpose: these are not real institutions.
LENDERS = [
    {"id": "mfi", "name": "Lender A", "kind": "Microfinance group loan", "kind_hi": "माइक्रोफ़ाइनेंस ग्रुप लोन",
     "rate": 0.22, "months": 12, "max": 100000},
    {"id": "nbfc", "name": "Lender B", "kind": "NBFC business loan", "kind_hi": "एनबीएफ़सी बिज़नेस लोन",
     "rate": 0.26, "months": 18, "max": 300000},
    {"id": "sfb", "name": "Lender C", "kind": "Small finance bank", "kind_hi": "स्मॉल फ़ाइनेंस बैंक",
     "rate": 0.19, "months": 24, "max": 500000},
]

MSG = {
    "best": {"en": "Three lenders looked at your file. The best for you: {lender}, {amt} rupees, about {emi} rupees a month.",
             "hi": "तीन संस्थाओं ने आपकी फ़ाइल देखी। आपके लिए सबसे अच्छा: {lender}, {amt} रुपये, लगभग {emi} रुपये महीना।"},
    "partial": {"en": "Three lenders looked at your file. The best offer is {amt} rupees from {lender}, about {emi} rupees a month.",
                "hi": "तीन संस्थाओं ने आपकी फ़ाइल देखी। सबसे अच्छा ऑफ़र {lender} से {amt} रुपये का है, लगभग {emi} रुपये महीना।"},
    "none": {"en": "The lenders need a little more before an offer. Here is how to get there.",
             "hi": "ऑफ़र के लिए संस्थाओं को थोड़ी और जानकारी चाहिए। यह रहा तरीका।"},
    "upi": {"en": "Only {v} out of every hundred rupees you earn leave a digital trail. Taking twenty more by UPI makes about {x} rupees a month more of your sales visible to lenders.",
            "hi": "आपकी कमाई के सौ में से सिर्फ़ {v} रुपये का डिजिटल रिकॉर्ड बनता है। बीस रुपये और UPI से लेने पर हर महीने लगभग {x} रुपये की बिक्री लोन देने वालों को दिखेगी।"},
    "afford_ok": {"en": "You can comfortably afford this: setting aside about {d} rupees a day covers the instalment.",
                  "hi": "यह आपकी पहुँच में है: रोज़ लगभग {d} रुपये अलग रखने से किस्त निकल जाएगी।"},
    "afford_low": {"en": "Your numbers support about {p} rupees. Asking for that, or a longer term, makes approval more likely.",
                   "hi": "आपके हिसाब से लगभग {p} रुपये का लोन ठीक बैठता है। इतना माँगने से, या ज़्यादा समय लेने से, मंज़ूरी आसान होगी।"},
    "afford_none": {"en": "Right now your spending leaves little room for a new instalment. Bringing household or other instalments down would open it up.",
                    "hi": "अभी के खर्च के बाद नई किस्त की गुंजाइश कम है। घर का खर्च या दूसरी किस्त कम होने से रास्ता खुलेगा।"},
}


def _r(x, step):
    return int(round(float(x) / step) * step)


def _pv(payment, annual_rate, months):
    r = annual_rate / 12
    return payment * (1 - (1 + r) ** -months) / r if r > 0 else payment * months


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _t(session, key, **kw):
    lang = "hi" if flow._cat(session) == "hi" else "en"
    return MSG[key][lang].format(**kw)


def _room(a) -> float | None:
    rbi = a.get("rbi") if isinstance(a.get("rbi"), dict) else None
    if not rbi or rbi.get("repayment_cap") is None:
        return None
    return float(rbi.get("repayment_cap") or 0) - float(rbi.get("existing_emi") or 0)


def build(session) -> dict:
    s = session
    if not isinstance(s.get("analysis"), dict) or not s.get("analysis"):
        flow.build_analysis(s)
    a = s.get("analysis") or {}
    slots = s.get("slots") or {}
    val = lambda k: (slots.get(k) or {}).get("value")
    need = val("loan_need") if isinstance(val("loan_need"), (int, float)) else None
    years = val("shop_type_years") if isinstance(val("shop_type_years"), (int, float)) else None
    rbi = a.get("rbi") if isinstance(a.get("rbi"), dict) else {}
    checks = [x for x in a.get("checks") or [] if isinstance(x, dict)]
    scored = [x for x in checks if (x.get("display_status") or x.get("status")) not in ("info", None)]
    ok = [x for x in scored if (x.get("display_status") or x.get("status")) in ("match", "explained_consistent")]
    st = (a.get("statement") or {}).get("summary") or {}
    days = st.get("days")
    room = _room(a)
    plausible = room is not None and 0 < room < 500000

    # ---- simulated lender offers
    offers = []
    for L in LENDERS:
        o = {"id": L["id"], "name": L["name"], "kind": L["kind"], "kind_hi": L["kind_hi"],
             "rate_pct": round(L["rate"] * 100), "months": L["months"], "status": "offer", "reason": ""}
        why = ""
        if L["id"] == "mfi" and rbi.get("within_income_limit") is False:
            why = "Household income is above the microfinance limit."
        if L["id"] == "nbfc" and years is not None and years < 2:
            why = "Needs at least 2 years of running the shop."
        if L["id"] == "sfb":
            if years is not None and years < 3:
                why = "Needs at least 3 years of running the shop."
            elif scored and len(ok) < len(scored):
                why = "Needs every check consistent; clear the open points with the officer first."
            elif days is not None and days < 60:
                why = "Needs at least 2 months of bank statement."
        if not plausible:
            why = why or "Your spending leaves no room for a new instalment yet."
        if why:
            o.update(status="not_yet", reason=why)
            offers.append(o)
            continue
        cap_principal = _pv(room, L["rate"], L["months"])
        want = need or cap_principal
        amount = int(min(want, L["max"], cap_principal) // 1000 * 1000)
        if amount < 5000:
            o.update(status="not_yet", reason="The instalment would be more than half of household income.")
            offers.append(o)
            continue
        c = loan.compute(amount, rate=L["rate"], months=L["months"])
        o.update(amount=amount, emi=c["emi"], total=c["total"], per_day=c["per_day"],
                 full=bool(need) and amount >= need, cost=c["total"] - amount)
        offers.append(o)
    live = [o for o in offers if o["status"] == "offer"]
    best = None
    if live:
        full = [o for o in live if o.get("full")]
        best = min(full, key=lambda o: o["total"]) if full else max(live, key=lambda o: o["amount"])
        best["best"] = True

    # ---- coaching from the owner's own numbers
    tips = []
    good, slow, cash = val("sales_good_day"), val("sales_slow_day"), val("cash_share")
    daily = None
    if isinstance(good, (int, float)) and isinstance(slow, (int, float)):
        daily = (good + slow) / 2
    elif isinstance(good, (int, float)) or isinstance(slow, (int, float)):
        daily = good if isinstance(good, (int, float)) else slow
    monthly_sales = daily * 30 if daily else None
    if monthly_sales and isinstance(cash, (int, float)) and 30 <= cash <= 100:
        visible = 100 - cash
        extra = _r(monthly_sales * min(20, cash) / 100, 500)
        tips.append({"id": "upi", "title": "Build your digital trail",
                     "text": f"Only {visible} of every ₹100 you earn shows up in bank records. Taking 20 more by UPI "
                             f"makes about ₹{extra:,} a month more of your sales visible to lenders, which is what "
                             "raises your limit next time.",
                     "say": _t(s, "upi", v=flow._w(s, visible), x=flow._w(s, extra))})
    lo = s.get("loan") or (loan.compute(need) if need else None)
    if plausible and need:
        supported = _r(_pv(room, loan.annual_rate(), loan.MONTHS), 1000)
        if supported >= need and lo:
            tips.append({"id": "afford", "title": "You can afford this",
                         "text": f"Setting aside about ₹{lo['per_day']:,} a day covers the instalment of ₹{lo['emi']:,} a month.",
                         "say": _t(s, "afford_ok", d=flow._w(s, lo["per_day"]))})
        else:
            tips.append({"id": "afford", "title": "Ask for what fits",
                         "text": f"Your own numbers support about ₹{supported:,} over {loan.MONTHS} months. Asking for "
                                 "that, or a longer term, makes approval more likely.",
                         "say": _t(s, "afford_low", p=flow._w(s, supported))})
    elif room is not None and room <= 0:
        tips.append({"id": "afford", "title": "Make room first",
                     "text": "After household spending and other instalments there is little left for a new one.",
                     "say": _t(s, "afford_none")})
    mg = next((x for x in checks if x.get("id") == "margin"), None)
    if mg and isinstance(mg.get("numbers"), dict):
        n = mg["numbers"]
        m, lo_r, hi_r = n.get("implied_margin_pct"), n.get("range_min"), n.get("range_max")
        if m is not None and lo_r is not None and hi_r is not None:
            where = "within" if lo_r <= m <= hi_r else ("above" if m > hi_r else "below")
            tips.append({"id": "margin", "title": "Your margin",
                         "text": f"You keep about {m}% of sales after stock, {where} the usual {lo_r}–{hi_r}% for a "
                                 f"business like yours (illustrative).", "say": ""})

    # ---- what Saakh says out loud on the results screen (two or three short lines)
    say = []
    if best:
        key = "best" if best.get("full") else "partial"
        say.append(_t(s, key, lender=best["name"], amt=flow._w(s, best["amount"]), emi=flow._w(s, best["emi"])))
    else:
        say.append(_t(s, "none"))
    for tip in tips[:2]:
        if tip.get("say"):
            say.append(tip["say"])

    # ---- the Business Passport the owner keeps
    shop = slots.get("shop_type_years") or {}
    passport = {
        "name": flow._val(s, "name") or "",
        "shop": (shop.get("extra_text") or "").strip(),
        "years": years,
        "monthly_sales": _r(monthly_sales, 1000) if monthly_sales else None,
        "cash_share": cash if isinstance(cash, (int, float)) else None,
        "statement_days": days,
        "checks_ok": len(ok), "checks_total": len(scored),
        "afford_emi": _r(room, 50) if plausible else None,
        "loan_need": need,
        "voice_minutes": _minutes(s),
    }
    return {"offers": offers, "best": best["id"] if best else None, "tips": tips, "say": say,
            "passport": passport, "simulated": True}


def _minutes(s):
    try:
        a = flow.datetime.fromisoformat((s.get("consent") or {}).get("start", {}).get("ts"))
        b = flow.datetime.fromisoformat((s.get("consent") or {}).get("send", {}).get("ts"))
        return max(1, round((b - a).total_seconds() / 60))
    except Exception:
        return None
