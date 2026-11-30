"""The interview state machine (PRD 11.4). The server owns the flow; the browser listens and speaks.

CONSENT -> ASK(slot) <-> CONFIRM(slot) -> CROSSCHECK_LISTEN -> GAP_QUESTION -> READBACK <-> FIX(slot)
        -> (true cost) SEND_CONSENT -> DONE.   "no" at consent -> ENDED.

Languages: en-IN (default) and hi-IN are hand-written in MSG. Beta languages are built in English and
each spoken sentence is machine-translated by Sarvam at the end of the turn (English on failure).
"""
import os
import re
import threading
from datetime import datetime, timedelta, timezone

from app import checks, crosscheck, llm, loan, sarvam, statement
from app import numbers_hi as nh

try:
    from app import numbers_en as ne
except Exception:  # pragma: no cover - only while the parser is being written
    ne = None

IST = timezone(timedelta(hours=5, minutes=30))

FULL_LANGS = ["en-IN", "hi-IN"]
BETA_LANGS = ["bn-IN", "ta-IN", "te-IN", "mr-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN"]
LANG_NAMES = {
    "en-IN": ("English", "English"), "hi-IN": ("Hindi", "हिंदी"), "bn-IN": ("Bengali", "বাংলা"),
    "ta-IN": ("Tamil", "தமிழ்"), "te-IN": ("Telugu", "తెలుగు"), "mr-IN": ("Marathi", "मराठी"),
    "gu-IN": ("Gujarati", "ગુજરાતી"), "kn-IN": ("Kannada", "ಕನ್ನಡ"), "ml-IN": ("Malayalam", "മലയാളം"),
    "pa-IN": ("Punjabi", "ਪੰਜਾਬੀ"),
}
DEFAULT_LANG = "en-IN"

SLOTS = [
    {"id": "name", "label_hi": "नाम", "label_en": "Name",
     "question_hi": "आपका नाम क्या है?", "question_en": "What is your name?",
     "kind": "text", "lo": 0, "hi": 0},
    {"id": "shop_type_years", "label_hi": "दुकान", "label_en": "Shop type and years running",
     "question_hi": "आपकी दुकान किस चीज़ की है, और कितने साल से चल रही है?",
     "question_en": "What does your shop sell, and how many years has it been running?",
     "kind": "years", "lo": 0, "hi": 60},
    {"id": "sales_good_day", "label_hi": "अच्छे दिन की बिक्री", "label_en": "Sales on a good day",
     "question_hi": "अच्छे दिन में कितने रुपये की बिक्री होती है?",
     "question_en": "On a good day, how many rupees of sales do you make?",
     "kind": "rupees", "lo": 200, "hi": 200000},
    {"id": "sales_slow_day", "label_hi": "हल्के दिन की बिक्री", "label_en": "Sales on a slow day",
     "question_hi": "और हल्के दिन में?", "question_en": "And on a slow day?",
     "kind": "rupees", "lo": 100, "hi": 200000},
    {"id": "cash_share", "label_hi": "नकद हिस्सा", "label_en": "Cash share (of every ₹100)",
     "question_hi": "सौ रुपये की बिक्री में से कितने रुपये नकद आते हैं?",
     "question_en": "Out of every hundred rupees of sales, how many rupees come in cash?",
     "kind": "share", "lo": 0, "hi": 100},
    {"id": "rent", "label_hi": "किराया", "label_en": "Monthly rent",
     "question_hi": "दुकान का महीने का किराया कितना है? अपनी दुकान है तो 'अपनी' बोलिए।",
     "question_en": "What is the monthly rent for your shop? If you own it, say 'own'.",
     "kind": "rent", "lo": 0, "hi": 200000},
    {"id": "stock_monthly", "label_hi": "महीने का माल", "label_en": "Stock bought per month",
     "question_hi": "महीने में कितने रुपये का माल खरीदते हैं?",
     "question_en": "How many rupees of stock do you buy in a month?",
     "kind": "rupees", "lo": 0, "hi": 5000000},
    {"id": "household_monthly", "label_hi": "घर का खर्च", "label_en": "Household spending per month",
     "question_hi": "घर का महीने का खर्च कितना है?",
     "question_en": "How much does your household spend in a month?",
     "kind": "rupees", "lo": 0, "hi": 500000},
    {"id": "other_emi", "label_hi": "दूसरी किस्त", "label_en": "Other EMIs per month",
     "question_hi": "कोई और किस्त चल रही है? हर महीने कितनी?",
     "question_en": "Do you pay any other loan instalment? How much each month?",
     "kind": "emi", "lo": 0, "hi": 500000},
    {"id": "loan_need", "label_hi": "लोन की ज़रूरत", "label_en": "Loan needed",
     "question_hi": "आपको कितने रुपये चाहिए, और किस काम के लिए?",
     "question_en": "How many rupees do you need, and for what?",
     "kind": "rupees", "lo": 5000, "hi": 500000},
]
SLOT = {s["id"]: s for s in SLOTS}
ORDER = [s["id"] for s in SLOTS]
TOTAL_STEPS = 14   # consent, ten questions, cross-check, read-back, send
MAX_TRIES = 3

# --------------------------------------------------------------------------- message catalog
# Every spoken sentence, by id. A value is one sentence, or a list of sentences (one `say` item each).
MSG = {
    "consent": {"en": ["Hello.", "I am Saakh.",
                       "I will ask a few questions about your shop and send your answers to the lending company.",
                       "Your voice will be recorded.", "Are you ready?"],
                "hi": ["नमस्ते।", "मैं साख हूँ।",
                       "मैं आपकी दुकान के बारे में कुछ सवाल पूछूँगी और आपके जवाब लोन देने वाली कंपनी को भेजूँगी।",
                       "आपकी आवाज़ रिकॉर्ड होगी।", "क्या आप तैयार हैं?"]},
    "ready_q": {"en": "Are you ready?", "hi": "क्या आप तैयार हैं?"},
    "say_yes_no": {"en": "Please say yes or no.", "hi": "हाँ या नहीं बोलिए।"},
    "goodbye": {"en": ["No problem.", "Thank you, goodbye."], "hi": ["कोई बात नहीं।", "आपका धन्यवाद, नमस्ते।"]},
    "not_understood": {"en": "I did not catch the amount. Please say it once more.",
                       "hi": "मुझे रकम समझ नहीं आई, एक बार फिर बोलिए।"},
    "move_on": {"en": "No problem, let us move on.", "hi": "कोई बात नहीं, आगे बढ़ते हैं।"},
    "offer_later": {"en": ["No problem.", "If you don't remember now, just say 'later'."],
                    "hi": ["कोई बात नहीं।", "अभी याद न हो तो 'बाद में' बोलिए।"]},
    "ok_later": {"en": "Okay, later.", "hi": "ठीक है, बाद में।"},
    "again": {"en": "Okay, please tell me again.", "hi": "ठीक है, फिर से बताइए।"},
    "ok": {"en": "Okay.", "hi": "ठीक है।"},
    "thanks": {"en": "Thank you.", "hi": "धन्यवाद।"},
    "how_many_years": {"en": "And for how many years has it been running?", "hi": "और कितने साल से चल रही है?"},
    "right_q": {"en": "Is that right?", "hi": "सही है?"},
    "c_name": {"en": "{n}.", "hi": "{n}।"},
    "name_not_understood": {"en": "I did not catch your name. Please say it once more.",
                            "hi": "मुझे नाम समझ नहीं आया, एक बार फिर बोलिए।"},
    "rb_name": {"en": "Your name is {n}.", "hi": "आपका नाम {n} है।"},
    "rb_household": {"en": "your household spends {h} rupees a month", "hi": "घर का खर्च {h} रुपये महीना"},
    "checks_intro": {"en": "Now I will compare your answers with the bank statement.",
                     "hi": "अब मैं आपके जवाब बैंक स्टेटमेंट से मिलाती हूँ।"},
    "checks_match": {"en": "Your answers and the bank statement match closely.",
                     "hi": "आपके जवाब और बैंक स्टेटमेंट मिलते-जुलते हैं।"},
    "cash_now_match": {"en": "With {w} out of every hundred in cash, the numbers now match.",
                       "hi": "सौ में से {w} नकद के हिसाब से अब आंकड़े मिलते हैं।"},
    "cash_still_gap": {"en": "Even with {w} out of every hundred in cash, some difference remains; the officer will go through it with you.",
                       "hi": "सौ में से {w} नकद मानकर भी कुछ फ़र्क बचता है; अधिकारी इसे आपके साथ देखेंगे।"},
    "c_rupees": {"en": "{w} rupees.", "hi": "{w} रुपये।"},
    "c_own": {"en": "Your own shop.", "hi": "अपनी दुकान।"},
    "c_none": {"en": "No other instalments.", "hi": "कोई किस्त नहीं।"},
    "c_out": {"en": "You said {w}.", "hi": "आपने {w} कहा।"},
    "c_out_years": {"en": "You said {w} years.", "hi": "आपने {w} साल कहा।"},
    "c_out_share": {"en": "You said {w} out of a hundred.", "hi": "आपने सौ में से {w} कहा।"},
    "c_slow_above": {"en": "That is more than your good day's sales.", "hi": "यह अच्छे दिन की बिक्री से ज़्यादा है।"},
    "c_share": {"en": "{w} rupees in cash out of every hundred.", "hi": "सौ में से {w} रुपये नकद।"},
    "c_years_t": {"en": "{t}, for {w} years.", "hi": "{t}, {w} साल से।"},
    "c_years": {"en": "For {w} years.", "hi": "{w} साल से।"},
    "range": {"en": "{a} or {b}?", "hi": "{a} या {b}?"},
    "fixed_earlier": {"en": "Okay, I have changed {label} to {w}.", "hi": "ठीक है, {label} {w} कर दिया।"},
    "story_q": {"en": ["Let us start with your shop.",
                       "Tell me about it in your own words: what you sell and for how long, sales on a good day and a slow day, how much comes in cash, rent, stock, household spending, other instalments, and how much you need.",
                       "Say as much as you like."],
                "hi": ["चलिए आपकी दुकान से शुरू करते हैं।",
                       "अपने शब्दों में बताइए: क्या बेचते हैं और कितने साल से, अच्छे दिन और हल्के दिन की बिक्री, कितना नकद आता है, किराया, माल, घर का खर्च, कोई और किस्त, और कितने रुपये चाहिए।",
                       "जितना चाहें उतना बोलिए।"]},
    "story_got": {"en": "Thank you. I noted {n} things from that.", "hi": "धन्यवाद। मैंने इसमें से {n} बातें लिख लीं।"},
    "story_rest": {"en": "Just a few more questions.", "hi": "बस कुछ और सवाल।"},
    "story_all": {"en": "That covers everything I need.", "hi": "मुझे जो चाहिए था, सब मिल गया।"},
    "story_none": {"en": "No problem, I will ask one thing at a time.", "hi": "कोई बात नहीं, मैं एक-एक करके पूछती हूँ।"},
    "afford_ok": {"en": "From your own numbers, you can afford an instalment of about {e} rupees a month, which supports a loan of about {p} rupees.",
                  "hi": "आपके बताए हिसाब से आप महीने में लगभग {e} रुपये की किस्त भर सकते हैं, यानी लगभग {p} रुपये का लोन।"},
    "afford_more": {"en": "That is more than the {n} rupees you asked for.", "hi": "यह आपके माँगे {n} रुपये से ज़्यादा है।"},
    "afford_less": {"en": "That is less than the {n} rupees you asked for, so the officer may suggest a smaller amount or a longer term.",
                    "hi": "यह आपके माँगे {n} रुपये से कम है, इसलिए अधिकारी कम रकम या ज़्यादा समय सुझा सकते हैं।"},
    "afford_none": {"en": "From your own numbers, your current spending leaves little room for a new instalment; the officer will go through options with you.",
                    "hi": "आपके बताए हिसाब से अभी के खर्च के बाद नई किस्त की गुंजाइश कम है; अधिकारी आपसे विकल्पों पर बात करेंगे।"},
    "range_share": {"en": "{a} or {b} out of a hundred?", "hi": "सौ में से {a} या {b}?"},
    "range_years": {"en": "{a} years or {b} years?", "hi": "{a} साल या {b} साल?"},
    "soundbox_intro": {"en": ["Now I will listen to your soundbox.", "Play the payment sounds, then say 'stop'."],
                       "hi": ["अब मैं आपके साउंडबॉक्स को सुनूँगी।", "भुगतान की आवाज़ चलाइए, फिर 'बस' बोलिए।"]},
    "statement_intro": {"en": "Now I will look at a sample of your bank account.",
                        "hi": "अब मैं आपके बैंक खाते का नमूना देखती हूँ।"},
    "all_right_q": {"en": "Is everything right?", "hi": "सब सही है?"},
    "sorry": {"en": "Sorry, I did not understand.", "hi": "माफ़ कीजिए, समझ नहीं आया।"},
    "which_wrong": {"en": "Which part is wrong?", "hi": "कौन सी बात गलत है?"},
    "which_hint": {"en": "For example rent, sales, stock or loan.", "hi": "जैसे किराया, बिक्री, माल या लोन।"},
    "what_change": {"en": "What should I change?", "hi": "कौन सी बात बदलनी है?"},
    "send_q": {"en": "Shall I send this?", "hi": "क्या मैं यह भेज दूँ?"},
    "done": {"en": ["Sent.", "The company will speak to you within two days."],
             "hi": ["भेज दिया।", "कंपनी दो दिन में आपसे बात करेगी।"]},
    # read-back
    "rb_shop_ty": {"en": "Your {t} has been running for {w} years.", "hi": "आपकी {t} {w} साल से चल रही है।"},
    "rb_shop_ty2": {"en": "Your {t} shop has been running for {w} years.", "hi": "आपकी {t} की दुकान {w} साल से चल रही है।"},
    "rb_shop_y": {"en": "Your shop has been running for {w} years.", "hi": "आपकी दुकान {w} साल से चल रही है।"},
    "rb_shop_t": {"en": "You have a {t}.", "hi": "आपकी {t}।"},
    "rb_shop_t2": {"en": "You have a {t} shop.", "hi": "आपकी {t} की दुकान है।"},
    "rb_sales": {"en": "Sales are {g} rupees on a good day and {s} rupees on a slow day.",
                 "hi": "अच्छे दिन में {g} और हल्के दिन में {s} रुपये की बिक्री।"},
    "rb_sales_g": {"en": "Sales are {g} rupees on a good day.", "hi": "अच्छे दिन में {g} रुपये की बिक्री।"},
    "rb_sales_s": {"en": "Sales are {s} rupees on a slow day.", "hi": "हल्के दिन में {s} रुपये की बिक्री।"},
    "rb_cash": {"en": "{c} out of every hundred comes in cash", "hi": "सौ में से {c} नकद"},
    "rb_own": {"en": "the shop is your own", "hi": "दुकान अपनी है"},
    "rb_rent": {"en": "the rent is {r} rupees", "hi": "किराया {r} रुपये"},
    "rb_stock": {"en": "you buy {m} rupees of stock a month", "hi": "महीने का माल {m} रुपये का"},
    "rb_no_emi": {"en": "there are no other instalments", "hi": "कोई किस्त नहीं"},
    "rb_emi": {"en": "you pay an instalment of {e} rupees a month", "hi": "किस्त {e} रुपये महीना"},
    "rb_and": {"en": ", and ", "hi": ", और "},
    "rb_loan_p": {"en": "You need {w} rupees, for {p}.", "hi": "आपको {w} रुपये चाहिए, {p} के लिए।"},
    "rb_loan": {"en": "You need {w} rupees.", "hi": "आपको {w} रुपये चाहिए।"},
    # true cost
    "cost_1": {"en": "A loan of {p} rupees for twelve months.", "hi": "{p} का लोन, बारह महीने के लिए।"},
    "cost_2": {"en": "You would repay about {t} rupees in total, which is about {d} rupees a day.",
               "hi": "आपको कुल लगभग {t} लौटाने होंगे, यानी रोज़ लगभग {d} रुपये।"},
    "cost_3": {"en": "This is only an estimate; the lender decides the actual interest.",
               "hi": "यह सिर्फ़ अंदाज़ा है, असली ब्याज कंपनी तय करेगी।"},
}

# read-back fix: first match wins, so the more specific words come first.
# Devanagari keywords match as substrings; Latin ones as whole words ("rent" must not match "current").
FIX_KEYWORDS = [
    (("नाम", "naam", "name"), "name"),
    (("घर का खर्च", "घर के खर्च", "घर", "ghar", "household", "home expenses", "home expense", "home",
      "family expenses"), "household_monthly"),
    (("हल्के", "हल्का", "halke", "slow", "quiet", "low day"), "sales_slow_day"),
    (("अच्छे दिन", "अच्छा दिन", "achhe din", "good day", "good days"), "sales_good_day"),
    (("किराया", "किराए", "किराये", "kiraya", "rent"), "rent"),
    (("नकद", "कैश", "nakad", "cash"), "cash_share"),
    (("माल", "maal", "stock", "goods", "purchase", "purchases"), "stock_monthly"),
    (("किस्त", "क़िस्त", "ईएमआई", "emi", "kist", "instalment", "installment", "instalments", "installments"),
     "other_emi"),
    (("बिक्री", "bikri", "sale", "sales"), "sales_good_day"),
    (("लोन", "रकम", "loan", "amount"), "loan_need"),
    (("साल", "दुकान", "saal", "dukan", "years", "year", "shop"), "shop_type_years"),
]

_LATER = re.compile(r"(बाद\s*में|बाद\s*मे|baad\s*m[ae]i?n|\blater\b|\bskip\b|\bnot now\b)", re.I)
_TOKS = re.compile(r"[\s,।.!?|]+")
_OWN_RE = re.compile(r"(अपनी|अपना|खुद|ख़ुद|apni|apna|khud|\bown\b|\bowned\b|\bmine\b|\bmy own\b)", re.I)
_DIGIT_RANGE = re.compile(r"(\d)\s*[-–—]\s*(\d)")
_SHOP_FILLER = set("साल सालों वर्ष बरस से है हैं था चल रही रहा रहे और लगभग करीब हो गए गये गई हुए जी हाँ हां तो "
                   "मेरी मेरा हमारी हमारा यह ये वो बस sal saal se hai "
                   "years year yrs since for it its it's is has have been running about around and i we our my "
                   "the from old sell sells selling we're it’s".split())
_PURPOSE_FILLER = set("मुझे हमें मैं चाहिए चाहिये के लिए लिये की का रुपये रुपए और जी हाँ हां तो बस है हैं लगभग करीब "
                      "काम mujhe chahiye ke liye "
                      "i we need want rupees rupee rs for to the a an my buy buying some and about it is".split())


def now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- language helpers

def normalise_lang(lang, sarvam_on: bool | None = None) -> str:
    sarvam_on = sarvam.enabled() if sarvam_on is None else sarvam_on
    if lang in FULL_LANGS:
        return lang
    if lang in BETA_LANGS and sarvam_on:
        return lang
    return DEFAULT_LANG


def languages(sarvam_on: bool | None = None) -> list:
    sarvam_on = sarvam.enabled() if sarvam_on is None else sarvam_on
    return [{"code": c, "name": LANG_NAMES[c][0], "native": LANG_NAMES[c][1],
             "available": c in FULL_LANGS or sarvam_on, "beta": c in BETA_LANGS}
            for c in FULL_LANGS + BETA_LANGS]


def _cat(session) -> str:
    """Catalog language: 'hi' for Hindi, 'en' for English and the beta languages (translated later)."""
    return "hi" if session.get("lang") == "hi-IN" else "en"


def _is_beta(session) -> bool:
    return session.get("lang") in BETA_LANGS


def T(session, mid, **kw):
    v = MSG[mid][_cat(session)]
    if isinstance(v, list):
        return [x.format(**kw) for x in v]
    return v.format(**kw)


def L(session, mid, **kw) -> list:
    v = T(session, mid, **kw)
    return v if isinstance(v, list) else [v]


def _en_words(n: int) -> str:
    if ne is not None:
        try:
            return ne.to_words(int(n))
        except Exception:
            pass
    return f"{int(n):,}"


def _w(session, n) -> str:
    return nh.to_hindi_words(int(n)) if _cat(session) == "hi" else _en_words(n)


def _q(session, sid) -> str:
    return SLOT[sid]["question_hi"] if _cat(session) == "hi" else SLOT[sid]["question_en"]


def _texts(session, text):
    """(primary texts in parse order) for the current answer."""
    en = (session["flow"].get("cur_en") or "").strip()
    text = (text or "").strip()
    if _is_beta(session):
        order = [en, text]
    else:
        order = [text, en]
    return [t for t in order if t]


def _parsers(session):
    mods = [nh, ne] if _cat(session) == "hi" else [ne, nh]
    return [m for m in mods if m is not None]


def _scan(session, text) -> str:
    """Everything the owner said this turn, for keyword checks."""
    return " ".join(t for t in (text or "", session["flow"].get("cur_en") or "") if t)


def _yn(session, text):
    for t in _texts(session, text):
        for m in _parsers(session):
            try:
                r = m.yes_no(t)
            except Exception:
                r = None
            if r:
                return r
    s = _scan(session, text).lower()
    if any(k in s for k in ("तैयार", "चलिए", "चलो", "taiyar", "ready", "let's start", "go ahead", "sure")):
        return "yes"
    return None


def _parse(session, text: str, kind: str):
    for t in _texts(session, text):
        # numbers_hi reads "4-5 हज़ार" (Sarvam's digit style) as 4; "4 5 हज़ार" is its range form
        t = _DIGIT_RANGE.sub(r"\1 \2", t)
        for m in _parsers(session):
            try:
                p = m.parse_amount(t, kind)
            except Exception:
                p = None
            if p and isinstance(p.get("value"), (int, float)):
                p = dict(p)
                p["value"] = int(p["value"])
                p["flags"] = list(p.get("flags") or [])
                p.setdefault("remainder", "")
                return p
    return None


_NAME_LEAD = re.compile(r"^\s*(?:my\s+name\s+is|my\s+name's|name\s+is|i\s+am|i'm|this\s+is|it\s+is|it's|"
                        r"मेरा\s+नाम|मेरा\s+नाम\s+है|हमारा\s+नाम|नाम|mera\s+naam|naam)\s*[:,-]?\s*", re.I)
_NAME_TAIL = re.compile(r"\s*(?:है|हैं|hai|जी|ji)\s*$", re.I)


def name_from(text: str) -> str:
    """'मेरा नाम सुनीता देवी है' -> 'सुनीता देवी'; 'my name is sunita devi' -> 'Sunita Devi'."""
    t = re.sub(r"[।.!?,]+$", "", (text or "").strip()).strip()
    t = _NAME_LEAD.sub("", t)
    for _ in range(2):
        t = _NAME_TAIL.sub("", t).strip(" ,.")
    t = re.sub(r"\s+", " ", t)[:60]
    if not re.search(r"[^\W\d_]", t):
        return ""
    if t.isascii():
        t = " ".join(w[:1].upper() + w[1:] for w in t.split())
    return t


def _clean(text: str, filler: set) -> str:
    toks = [t for t in _TOKS.split(text or "") if t and t.lower() not in filler]
    return " ".join(toks).strip()


def _display(session, sid: str, value, flags) -> str:
    if value is None:
        return ""
    kind, flags, hi = SLOT[sid]["kind"], flags or [], _cat(session) == "hi"
    if kind == "text":
        return str(value)
    if kind == "share":
        return f"{value} / 100"
    if kind == "years":
        return f"{value} साल" if hi else (f"{value} yr" if value == 1 else f"{value} yrs")
    if kind == "rent" and "own" in flags:
        return "अपनी" if hi else "Own"
    if kind == "emi" and "none" in flags:
        return "कोई नहीं" if hi else "None"
    return nh.format_inr(value)


def _words_lang(cat: str, sid: str, value, flags) -> str:
    if value is None:
        return ""
    kind, flags = SLOT[sid]["kind"], flags or []
    if kind == "text":
        return str(value)
    w = nh.to_hindi_words(int(value)) if cat == "hi" else _en_words(value)
    if cat == "hi":
        if kind == "share":
            return f"सौ में से {w}"
        if kind == "years":
            return f"{w} साल"
        if kind == "rent" and "own" in flags:
            return "अपनी दुकान"
        if kind == "emi" and "none" in flags:
            return "कोई किस्त नहीं"
        return w
    if kind == "share":
        return f"{w} out of a hundred"
    if kind == "years":
        return f"{w} years"
    if kind == "rent" and "own" in flags:
        return "own shop"
    if kind == "emi" and "none" in flags:
        return "no instalments"
    return f"{w} rupees"


def _words(session, sid, value, flags) -> str:
    return _words_lang(_cat(session), sid, value, flags)


def _val(session, sid):
    s = session["slots"].get(sid) or {}
    return s.get("value") if s.get("status") in ("confirmed", "corrected") else None


def _flags(session, sid):
    return (session["slots"].get(sid) or {}).get("flags") or []


def _empty_slot() -> dict:
    return {"value": None, "display": "", "words": "", "words_hi": "", "raw_text": "", "flags": [],
            "extra_text": "", "status": "pending", "corrected": False, "has_clip": False}


# --------------------------------------------------------------------------- session

def new_session(sid: str, source: str = "soundbox", lang: str = DEFAULT_LANG) -> dict:
    return {
        "id": sid, "created_at": now_iso(), "state": "CONSENT", "lang": normalise_lang(lang),
        "slots": {s: _empty_slot() for s in ORDER},
        "consent": {"start": None, "send": None},
        "crosscheck": None, "gaps": [], "loan": None, "analysis": None, "statement": None,
        "demo": False, "review": None, "review_history": [],
        "status": {"llm": "set" if llm.is_set() else "not set", "source": source},
        "flow": {"slot": None, "pending": None, "tries": 0, "silence": 0, "range": None, "mode": "interview",
                 "gap_qs": [], "gap_i": 0, "prompt": [], "shop_partial": "", "fix_prev": None,
                 "fix_tries": 0, "progress": 1, "cur_en": ""},
    }


def _progress_for(session) -> int:
    st, f = session["state"], session["flow"]
    if st == "CONSENT":
        return 1
    if st == "STORY":
        return 2
    n = len(ORDER)
    if st == "CONFIRM" and f.get("mode") == "fix":
        return n + 3
    if st in ("ASK", "CONFIRM"):
        return 2 + ORDER.index(f["slot"]) if f.get("slot") in ORDER else 2
    if st in ("CROSSCHECK_LISTEN", "GAP_QUESTION"):
        return n + 2
    if st in ("READBACK", "FIX"):
        return n + 3
    if st in ("SEND_CONSENT", "DONE"):
        return n + 4
    return f.get("progress", 1)


def _profile(session) -> list:
    rows = []
    hi = _cat(session) == "hi"
    for s in SLOTS:
        sl = session["slots"][s["id"]]
        rows.append({"slot": s["id"], "label_hi": s["label_hi"], "label_en": s["label_en"],
                     "label": s["label_hi"] if hi else s["label_en"],
                     "display": sl.get("display") or "", "words": sl.get("words") or "",
                     "words_hi": sl.get("words_hi") or "",
                     "raw_text": sl.get("raw_text") or "", "note": sl.get("extra_text") or "",
                     "status": sl.get("status") or "pending"})
    return rows


def _cc_label(session, cc) -> str:
    if _cat(session) == "hi":
        return cc.get("label_hi") or ""
    if cc.get("label_en"):
        return cc["label_en"]
    return crosscheck.STATEMENT_LABEL_EN if cc.get("source") == "statement" else crosscheck.SOUNDBOX_LABEL_EN


def turn(session, say, listen="answer", clip_key=None, heard=None) -> dict:
    f = session["flow"]
    f["progress"] = _progress_for(session)
    cc = session.get("crosscheck")
    cc_out = None
    if cc:
        cc_out = {"source": cc.get("source"), "label": _cc_label(session, cc), "label_hi": cc.get("label_hi"),
                  "payments": [{"amount": p["amount"], "text": p.get("text", "")} for p in cc.get("payments", [])][-12:],
                  "total": cc.get("total", 0), "count": cc.get("count", 0)}
        for k in ("upi_per_day", "supplier_debits", "implied_cash_pct", "gap_points"):
            if cc.get(k) is not None:
                cc_out[k] = cc[k]
        an_st = (session.get("analysis") or {}).get("statement")
        if an_st and an_st.get("summary"):
            sm = an_st["summary"]
            cc_out["statement"] = {"source": an_st.get("source", "sample"),
                                   "summary": {"days": sm.get("days"), "short": bool(sm.get("short"))}}
    say = [x for x in say if x]
    heard = dict(heard) if heard else None
    if heard is not None:
        heard.setdefault("words", "")
        heard.setdefault("words_hi", "")
    if _is_beta(session) and (say or (heard and heard.get("words"))):
        hw = [heard["words"]] if heard and heard.get("words") else []
        out = sarvam.translate_many(say + hw, session["lang"])
        say = out[:len(say)]
        if hw:
            heard["words"] = out[-1]
    st = session["state"]
    return {
        "session_id": session["id"], "state": st, "lang": session.get("lang", DEFAULT_LANG),
        "slot": f.get("slot") if st in ("ASK", "CONFIRM", "FIX") else None,
        "say": say, "listen": listen, "clip_key": clip_key, "heard": heard,
        "profile": _profile(session), "crosscheck": cc_out, "loan": session.get("loan"),
        "report_url": f"/report/{session['id']}" if st == "DONE" else None,
        "progress": {"step": f["progress"], "total": TOTAL_STEPS},
        "expect": _expect(session),
    }


def _expect(session) -> str:
    """What kind of answer the browser should offer a fallback control for."""
    st, f = session["state"], session["flow"]
    if st in ("CONSENT", "CONFIRM", "SEND_CONSENT"):
        return "yesno"
    if st == "ASK" or (st == "FIX" and f.get("slot")):
        if f.get("range"):
            return "amount"
        return "text" if SLOT.get(f.get("slot"), {}).get("kind") in ("text", "years") else "amount"
    if st in ("GAP_QUESTION", "READBACK", "FIX", "STORY"):
        return "free"
    return "none"


def start_turn(session) -> dict:
    session["state"] = "CONSENT"
    session["flow"]["prompt"] = [T(session, "ready_q")]
    return turn(session, L(session, "consent"), clip_key="consent_start")


def current_turn(session) -> dict:
    """Re-render the last prompt without changing state."""
    return _prompt_turn(session, session["flow"].get("prompt") or [], set_prompt=False)


def _listen_for(state):
    return {"CROSSCHECK_LISTEN": "soundbox", "DONE": "none", "ENDED": "none"}.get(state, "answer")


def _clip_for(session):
    st, f = session["state"], session["flow"]
    if st == "CONSENT":
        return "consent_start"
    if st == "STORY":
        return "story"
    if st in ("ASK", "FIX") and f.get("slot") and not f.get("range") and not f.get("shop_partial"):
        return f["slot"]
    if st == "CONFIRM" and f.get("slot"):
        return f["slot"] + "_alt"  # kept only if this answer turns out to be a corrected amount
    if st == "GAP_QUESTION":
        return f"gap_{f['gap_i'] + 1}"
    if st == "SEND_CONSENT":
        return "consent_send"
    return None


def _prompt_turn(session, say, heard=None, prefix=None, set_prompt=True):
    if set_prompt:
        session["flow"]["prompt"] = list(say)
    st = session["state"]
    return turn(session, (prefix or []) + list(say), listen=_listen_for(st), clip_key=_clip_for(session), heard=heard)


def _heard_text(t, ok=True):
    t = (t or "").strip()
    return {"transcript": t, "display": t, "words": "", "words_hi": "", "ok": ok}


def _heard_yn(session, t, yn):
    hi = _cat(session) == "hi"
    disp = {"yes": "हाँ" if hi else "Yes", "no": "नहीं" if hi else "No"}.get(yn, "")
    return {"transcript": (t or "").strip(), "display": disp, "words": "", "words_hi": "", "ok": yn is not None}


def _heard_amount(session, sid, t, p):
    t = (t or "").strip()
    if not p:
        return {"transcript": t, "display": "", "words": "", "words_hi": "", "ok": False}
    if "range" in p["flags"] and p.get("low") is not None:
        a, b = p["low"], p["high"]
        sep = " या " if _cat(session) == "hi" else " or "
        return {"transcript": t, "display": f"{_display(session, sid, a, [])} – {_display(session, sid, b, [])}",
                "words": f"{_w(session, a)}{sep}{_w(session, b)}",
                "words_hi": f"{nh.to_hindi_words(a)} या {nh.to_hindi_words(b)}", "ok": True}
    return {"transcript": t, "display": _display(session, sid, p["value"], p["flags"]),
            "words": _words(session, sid, p["value"], p["flags"]),
            "words_hi": _words_lang("hi", sid, p["value"], p["flags"]), "ok": True}


# --------------------------------------------------------------------------- slot asking

def _begin_slot(session, sid, mode="interview"):
    f = session["flow"]
    f.update({"slot": sid, "pending": None, "tries": 0, "silence": 0, "range": None, "mode": mode,
              "shop_partial": ""})
    if mode == "fix":
        f["fix_prev"] = dict(session["slots"][sid])
    session["slots"][sid]["status"] = "asking"


def _ask(session, sid, prefix=None, heard=None, mode="interview"):
    _begin_slot(session, sid, mode)
    session["state"] = "FIX" if mode == "fix" else "ASK"
    return _prompt_turn(session, [_q(session, sid)], heard=heard, prefix=prefix)


def _reask(session, prefix, heard=None):
    f = session["flow"]
    f.update({"pending": None, "range": None, "silence": 0, "shop_partial": ""})
    session["state"] = "FIX" if f["mode"] == "fix" else "ASK"
    return _prompt_turn(session, [_q(session, f["slot"])], heard=heard, prefix=prefix)


def _confirm_say(session, sid, p) -> list:
    v, flags, meta = p["value"], p["flags"], SLOT[sid]
    right = T(session, "right_q")
    if meta["kind"] == "text":
        return [T(session, "c_name", n=v), right]
    if "own" in flags:
        return [T(session, "c_own"), right]
    if "none" in flags:
        return [T(session, "c_none"), right]
    w = _w(session, v)
    if v < meta["lo"] or v > meta["hi"]:
        if meta["kind"] == "years":
            return [T(session, "c_out_years", w=w), right]
        if meta["kind"] == "share":
            return [T(session, "c_out_share", w=w), right]
        return [T(session, "c_out", w=w), right]
    if sid == "sales_slow_day":
        good = _val(session, "sales_good_day")
        if good is not None and v > good:
            return [_cap(T(session, "c_rupees", w=w)), T(session, "c_slow_above"), right]
    if meta["kind"] == "share":
        return [_cap(T(session, "c_share", w=w)), right]
    if meta["kind"] == "years":
        t = p.get("extra_text") or ""
        return [_cap(T(session, "c_years_t", t=t, w=w)) if t else T(session, "c_years", w=w), right]
    return [_cap(T(session, "c_rupees", w=w)), right]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s and s[0].isascii() else s


def _to_confirm(session, sid, p, transcript, prefix=None):
    f = session["flow"]
    if sid == "shop_type_years":
        rest = " ".join(x for x in (f.get("shop_partial", ""), _clean(p.get("remainder", ""), _SHOP_FILLER)) if x)
        p["extra_text"] = rest.strip()
    elif sid == "loan_need":
        p["extra_text"] = _clean(p.get("remainder", ""), _PURPOSE_FILLER)
    else:
        p["extra_text"] = ""
    p["transcript"] = (transcript or "").strip() or (f.get("cur_en") or "").strip()
    f.update({"pending": {k: p.get(k) for k in ("value", "flags", "extra_text", "transcript", "raw_text")},
              "range": None, "silence": 0})
    session["state"] = "CONFIRM"
    return _prompt_turn(session, _confirm_say(session, sid, p), heard=_heard_amount(session, sid, transcript, p),
                        prefix=prefix)


def _commit(session, sid, pending, status):
    sl = session["slots"][sid]
    v, flags = pending["value"], pending.get("flags") or []
    sl.update({"value": v, "display": _display(session, sid, v, flags), "words": _words(session, sid, v, flags),
               "words_hi": _words_lang("hi", sid, v, flags),
               "raw_text": pending.get("transcript") or pending.get("raw_text") or "",
               "flags": [x for x in flags if x != "range"], "extra_text": pending.get("extra_text") or "",
               "status": status, "corrected": status == "corrected"})


def _mark(session, sid, status):
    sl = session["slots"][sid]
    sl.update({"value": None, "display": "", "words": "", "words_hi": "", "flags": [], "status": status,
               "corrected": False})


def _advance(session, prefix=None, heard=None):
    f = session["flow"]
    if f["mode"] == "fix":
        f["mode"] = "interview"
        return _readback(session, prefix=prefix, heard=heard)
    nxt = _next_pending(session, f.get("slot"))
    if nxt:
        return _ask(session, nxt, prefix=prefix, heard=heard)
    return _start_crosscheck(session, prefix=prefix, heard=heard)


def _fail_try(session, sid, heard):
    """One failed try. On the third, mark not_captured and move on (a failed correction loses the figure too)."""
    f = session["flow"]
    f["tries"] += 1
    if f["tries"] >= MAX_TRIES:
        _mark(session, sid, "not_captured")
        return _advance(session, prefix=[T(session, "move_on")], heard=heard)
    return None


def _skip_slot(session, heard=None):
    f = session["flow"]
    sid = f["slot"]
    if f["mode"] == "fix" and f.get("fix_prev"):
        session["slots"][sid].update(f["fix_prev"])  # keep what was there; back to the read-back
    else:
        _mark(session, sid, "skipped")
    return _advance(session, prefix=[T(session, "ok_later")], heard=heard)


def _slot_answer(session, text, prefix=None):
    """An answer to the slot question (ASK, or FIX with a slot)."""
    f = session["flow"]
    sid = f["slot"]
    meta = SLOT[sid]
    if meta["kind"] == "text":
        name = name_from(text or f.get("cur_en") or "")
        if not name:
            heard = _heard_text(text, False)
            done = _fail_try(session, sid, heard)
            if done:
                return done
            session["state"] = "FIX" if f["mode"] == "fix" else "ASK"
            return _prompt_turn(session, [T(session, "name_not_understood")], heard=heard, set_prompt=False)
        return _to_confirm(session, sid, {"value": name, "flags": [], "remainder": "", "raw_text": text}, text,
                           prefix=prefix)
    p = _parse(session, text, meta["kind"])
    if p is None:
        spoken = text or f.get("cur_en") or ""
        if sid == "shop_type_years" and not f.get("shop_partial") and re.search(r"[^\W\d_]", spoken):
            typ = _clean(spoken, _SHOP_FILLER)
            if typ:
                f["shop_partial"] = typ
                f["tries"] += 1
                session["state"] = "FIX" if f["mode"] == "fix" else "ASK"
                return _prompt_turn(session, [T(session, "how_many_years")], heard=_heard_text(spoken, False))
        heard = _heard_amount(session, sid, spoken, None)
        done = _fail_try(session, sid, heard)
        if done:
            return done
        session["state"] = "FIX" if f["mode"] == "fix" else "ASK"
        f["silence"] = 0
        return _prompt_turn(session, [T(session, "not_understood")], heard=heard, set_prompt=False)
    if "range" in p["flags"] and p.get("low") is not None and p.get("high") is not None:
        f["range"] = {"low": p["low"], "high": p["high"]}
        session["state"] = "FIX" if f["mode"] == "fix" else "ASK"
        a, b = _w(session, p["low"]), _w(session, p["high"])
        mid = {"share": "range_share", "years": "range_years"}.get(meta["kind"], "range")
        return _prompt_turn(session, [_cap(T(session, mid, a=a, b=b))], heard=_heard_amount(session, sid, text, p),
                            prefix=prefix)
    small = _too_small_amount(sid, p)
    if small:
        # "ten" for a day's sales is almost always a cut-off or misheard "ten thousand": ask which
        f["range"] = {"low": p["value"], "high": small}
        session["state"] = "FIX" if f["mode"] == "fix" else "ASK"
        a, b = _w(session, p["value"]), _w(session, small)
        return _prompt_turn(session, [_cap(T(session, "range", a=a, b=b))], heard=_heard_amount(session, sid, text, p),
                            prefix=prefix)
    return _to_confirm(session, sid, p, text, prefix=prefix)


# Below these, a money answer is probably misheard ("ten" for "ten thousand").
_SOFT_FLOOR = {"rent": 100, "stock_monthly": 100, "household_monthly": 100, "other_emi": 100}


def _too_small_amount(sid, p):
    """The 'thousand' reading of a suspiciously small amount, or None."""
    meta = SLOT[sid]
    if meta["kind"] not in ("rupees", "rent", "emi") or {"own", "none", "range"} & set(p.get("flags") or []):
        return None
    v = p.get("value")
    floor = max(meta["lo"], _SOFT_FLOOR.get(sid, 0))
    if not isinstance(v, int) or v <= 0 or v >= floor or v >= 1000:
        return None
    big = v * 1000
    return big if big <= meta["hi"] else None


def _confirm_answer(session, text):
    f = session["flow"]
    sid, pending = f["slot"], f["pending"]
    meta = SLOT[sid]
    yn = _yn(session, text)
    f.setdefault("alt", {})[sid] = "discard"
    if meta["kind"] == "text":
        if yn is None and name_from(text):
            f["alt"][sid] = "promote"  # a different name said at the confirm is the corrected answer
            return _slot_answer(session, text)
        p = None
    else:
        p = _parse(session, text, meta["kind"])
    if p is not None:
        if "none" in p["flags"]:
            p = None  # at a confirm, "no" is a refusal, not "no EMI"
        elif "own" in p["flags"] and not _OWN_RE.search(_scan(session, text)):
            p = None  # same for rent: a bare "no" is a refusal
        elif yn == "yes" and p["value"] != pending["value"] and p["value"] < 10 and meta["kind"] not in ("years", "share"):
            p = None  # "हाँ एक दम सही" / "yes, that one"
    if p is not None and p["value"] == pending["value"] and "range" not in p["flags"]:
        yn = "yes"
    elif p is not None:
        # a fresh amount at confirm is the corrected answer; its audio replaces the slot's clip
        f["alt"][sid] = "promote"
        return _slot_answer(session, text)
    if yn == "yes":
        status = "corrected" if f["mode"] == "fix" else "confirmed"
        _commit(session, sid, pending, status)
        heard = _heard_yn(session, text, "yes")
        heard.update({"display": _display(session, sid, pending["value"], pending["flags"]),
                      "words": _words(session, sid, pending["value"], pending["flags"]),
                      "words_hi": _words_lang("hi", sid, pending["value"], pending["flags"])})
        return _advance(session, heard=heard)
    if yn == "no":
        heard = _heard_yn(session, text, "no")
        done = _fail_try(session, sid, heard)
        if done:
            return done
        return _reask(session, [T(session, "again")], heard=heard)
    return _prompt_turn(session, [T(session, "say_yes_no")] + _confirm_say(session, sid, pending),
                        heard=_heard_yn(session, text, None), set_prompt=False)


# --------------------------------------------------------------------------- cross-check and gaps

def _start_crosscheck(session, prefix=None, heard=None):
    f = session["flow"]
    f.update({"slot": None, "silence": 0})
    source = session["status"].get("source", "soundbox")
    if source == "statement":
        session["crosscheck"] = crosscheck.read_statement()
        return _finish_crosscheck(session, prefix=(prefix or []) + [T(session, "statement_intro")], heard=heard)
    session["crosscheck"] = crosscheck.new_soundbox_tally()
    if source == "both":
        session["crosscheck"].update({"label_hi": "आज सुने गए भुगतान", "label_en": "Payments heard today"})
    session["state"] = "CROSSCHECK_LISTEN"
    return _prompt_turn(session, L(session, "soundbox_intro"), heard=heard, prefix=prefix)


def soundbox_segment(session, text, text_en=None) -> dict:
    """POST /api/soundbox: append one recognised segment to the tally."""
    if session.get("crosscheck") is None or session["crosscheck"].get("source") != "soundbox":
        session["crosscheck"] = crosscheck.new_soundbox_tally()
    tally = session["crosscheck"]
    before = tally["count"]
    tally, done = crosscheck.add_soundbox_segment(tally, text or "")
    if tally["count"] == before and text_en:
        tally, done2 = crosscheck.add_soundbox_segment(tally, text_en)
        done = done or done2
    elif text_en and not done:
        done = crosscheck.said_done(text_en)
    return {"payments": tally["payments"], "total": tally["total"], "count": tally["count"], "done": done}


def _finish_crosscheck(session, prefix=None, heard=None):
    f = session["flow"]
    if session["status"].get("source") == "both":
        return _finish_checks(session, prefix=prefix, heard=heard)
    cc, qs = crosscheck.analyse(session["slots"], session["crosscheck"], lang=_cat(session))
    session["crosscheck"] = cc
    build_analysis(session)
    f["gap_qs"], f["gap_i"] = qs, 0
    pre = list(prefix or [])
    if qs:
        return _ask_gap(session, prefix=pre, heard=heard)
    if cc.get("gap_points") is not None and abs(cc["gap_points"]) <= crosscheck.GAP_THRESHOLD:
        pre.append(crosscheck.match_line(_cat(session)))
    return _readback(session, prefix=pre, heard=heard)


def _finish_checks(session, prefix=None, heard=None):
    """Source "both": after the soundbox sample, ask about mismatched statement/story checks (at most two)."""
    f = session["flow"]
    an = build_analysis(session)
    by = {c["id"]: c for c in an["checks"]}
    cat = _cat(session)
    asked, qs = [], []
    for cid in checks.CHECK_ORDER:
        c = by.get(cid)
        if c and c["status"] == "mismatch" and c.get("_q") and len(qs) < 2:
            asked.append(cid)
            say = c["_q"][cat]
            qs.append({"kind": cid, "check_id": cid, "say": say, "question_hi": " ".join(say)})
    f["asked_checks"], f["gap_qs"], f["gap_i"] = asked, qs, 0
    build_analysis(session)
    pre = list(prefix or [])
    if qs:
        return _ask_gap(session, prefix=pre + [T(session, "checks_intro")], heard=heard)
    return _readback(session, prefix=pre + [T(session, "checks_match")], heard=heard)


_PCT_RE = re.compile(r"(प्रतिशत|परसेंट|पर्सेंट|फीसदी|फ़ीसदी|%|percent|per cent|सौ में से|out of (a |every )?hundred|"
                     r"out of 100|नकद|कैश|\bcash\b)", re.I)


def _new_cash_share(session, text):
    """A new cash share inside the explanation to the UPI question ("करीब सत्तर परसेंट नकद")."""
    if not _PCT_RE.search(_scan(session, text)):
        return None
    p = _parse(session, text, "share")
    if p and 0 <= p["value"] <= 100 and "range" not in p["flags"]:
        return p["value"]
    return None


def _answers(session) -> dict:
    shop = session["slots"]["shop_type_years"]
    loan_s = session["slots"]["loan_need"]
    out = {sid: _val(session, sid) for sid in ORDER}
    out.update({"business_type": shop.get("extra_text") or shop.get("raw_text") or "",
                "years": _val(session, "shop_type_years"), "loan_purpose": loan_s.get("extra_text") or ""})
    return out


def build_analysis(session) -> dict:
    """Run the ported checks on the current answers and store session["analysis"] (contract shape)."""
    st = session.get("statement") or {"source": "sample", "summary": statement.sample_summary()}
    lo = loan.compute(_val(session, "loan_need"))
    res = checks.analyse(_answers(session), st.get("summary"), lo)
    gaps = {g["check_id"]: g for g in session.get("gaps", []) if g.get("check_id")}
    asked = set(session["flow"].get("asked_checks") or [])
    cat = _cat(session)
    out_checks = []
    for c in res["checks"]:
        q = c.pop("question", None)
        g = gaps.get(c["id"])
        fu = None
        if g:
            fu = {"key": g["key"], "transcript": g.get("transcript", ""), "transcript_en": g.get("transcript_en"),
                  "has_clip": bool(g.get("has_clip"))}
        c["question"] = (g.get("question") or g.get("question_hi")) if g else (" ".join(q[cat]) if q else None)
        c["followup"] = fu
        c["display_status"] = checks.followup_status(c, fu, asked=c["id"] in asked)
        c["_q"] = q
        out_checks.append(c)
    session["analysis"] = {"business": res["business"],
                           "statement": {"source": st.get("source", "sample"), "summary": st.get("summary")},
                           "checks": out_checks, "cashflow": res["cashflow"], "rbi": res["rbi"],
                           "assumptions": res["assumptions"]}
    return session["analysis"]


def _ask_gap(session, prefix=None, heard=None):
    f = session["flow"]
    session["state"] = "GAP_QUESTION"
    f["silence"] = 0
    return _prompt_turn(session, f["gap_qs"][f["gap_i"]]["say"], heard=heard, prefix=prefix)


def _summarise_async(gap: dict):
    text = gap.get("transcript_en") or gap.get("transcript")
    if not llm.is_set() or not text:
        return

    def run():
        try:
            gap["summary_en"] = llm.summarise_explanation(text)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def _gap_answer(session, text, skipped=False):
    f = session["flow"]
    q = f["gap_qs"][f["gap_i"]]
    key = f"gap_{f['gap_i'] + 1}"
    en = (f.get("cur_en") or "").strip() if not skipped else ""
    gap = {"key": key, "kind": q["kind"], "check_id": q.get("check_id"), "question_hi": q["question_hi"],
           "question": q["question_hi"], "transcript": (text or "").strip() or en, "transcript_en": en or None,
           "summary_en": None, "has_clip": False, "skipped": skipped}
    if _is_beta(session):
        gap["question"] = " ".join(sarvam.translate_many(q["say"], session["lang"]))
    session["gaps"] = [g for g in session["gaps"] if g.get("key") != key] + [gap]
    _summarise_async(gap)
    f["gap_i"] += 1
    heard = _heard_text(gap["transcript"]) if not skipped else None
    pre = [T(session, "ok_later")] if skipped else [T(session, "thanks")]
    if q.get("check_id") == "upi_sales" and not skipped:
        new = _new_cash_share(session, text)
        old = _val(session, "cash_share")
        if new is not None and new != old:
            sl = session["slots"]["cash_share"]
            _commit(session, "cash_share", {"value": new, "flags": [], "extra_text": "",
                                            "transcript": sl.get("raw_text") or ""}, "corrected")
            sl.update({"updated_from": old, "updated_by": key})
            gap["update"] = {"field": "cash_share", "from": old, "to": new}
            an = build_analysis(session)
            now = next((c for c in an["checks"] if c["id"] == "upi_sales"), None)
            pre.append(T(session, "cash_now_match" if now and now["status"] == "match" else "cash_still_gap",
                         w=_w(session, new)))
    build_analysis(session)
    if f["gap_i"] < len(f["gap_qs"]):
        return _ask_gap(session, prefix=pre, heard=heard)
    return _readback(session, prefix=pre, heard=heard)


# --------------------------------------------------------------------------- read-back, cost, send

def readback_sentences(session) -> list:
    out = []
    W = lambda n: _w(session, n)  # noqa: E731
    name = _val(session, "name")
    if name:
        out.append(T(session, "rb_name", n=name))
    shopword = "दुकान" if _cat(session) == "hi" else "shop"
    years = _val(session, "shop_type_years")
    shop = session["slots"]["shop_type_years"]
    typ = (shop.get("extra_text") or "").strip() if shop.get("status") in ("confirmed", "corrected") else ""
    if typ and years is not None:
        out.append(T(session, "rb_shop_ty" if shopword in typ.lower() else "rb_shop_ty2", t=typ, w=W(years)))
    elif years is not None:
        out.append(T(session, "rb_shop_y", w=W(years)))
    elif typ:
        out.append(T(session, "rb_shop_t" if shopword in typ.lower() else "rb_shop_t2", t=typ))

    good, slow = _val(session, "sales_good_day"), _val(session, "sales_slow_day")
    if good is not None and slow is not None:
        out.append(T(session, "rb_sales", g=W(good), s=W(slow)))
    elif good is not None:
        out.append(T(session, "rb_sales_g", g=W(good)))
    elif slow is not None:
        out.append(T(session, "rb_sales_s", s=W(slow)))

    joiner = T(session, "rb_and")
    parts = []
    cash, rent = _val(session, "cash_share"), _val(session, "rent")
    if cash is not None:
        parts.append(T(session, "rb_cash", c=W(cash)))
    if rent is not None:
        parts.append(T(session, "rb_own") if "own" in _flags(session, "rent") else T(session, "rb_rent", r=W(rent)))
    if parts:
        out.append(_cap(joiner.join(parts)) + ("।" if _cat(session) == "hi" else "."))

    parts = []
    stock, emi = _val(session, "stock_monthly"), _val(session, "other_emi")
    household = _val(session, "household_monthly")
    if stock is not None:
        parts.append(T(session, "rb_stock", m=W(stock)))
    if household is not None:
        parts.append(T(session, "rb_household", h=W(household)))
    if emi is not None:
        parts.append(T(session, "rb_no_emi") if ("none" in _flags(session, "other_emi") or emi == 0)
                     else T(session, "rb_emi", e=W(emi)))
    if parts:
        body = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + joiner + parts[-1]
        out.append(_cap(body) + ("।" if _cat(session) == "hi" else "."))

    need = _val(session, "loan_need")
    if need is not None:
        purpose = (session["slots"]["loan_need"].get("extra_text") or "").strip()
        out.append(T(session, "rb_loan_p", w=W(need), p=purpose) if purpose else T(session, "rb_loan", w=W(need)))
    return [_cap(s) for s in out]


def _readback(session, prefix=None, heard=None):
    f = session["flow"]
    session["state"] = "READBACK"
    f.update({"slot": None, "silence": 0, "mode": "interview", "fix_tries": 0})
    build_analysis(session)
    say = readback_sentences(session) + [T(session, "all_right_q")]
    t = _prompt_turn(session, say, heard=heard, prefix=prefix)
    f["prompt"] = [T(session, "all_right_q")]
    return t


def cost_sentences(lo: dict | None, session=None) -> list:
    if not lo:
        return []
    s = session or {"lang": "hi-IN"}
    return [T(s, "cost_1", p=_w(s, lo["principal"])),
            T(s, "cost_2", t=_w(s, lo["spoken_total"]), d=_w(s, lo["spoken_per_day"])),
            T(s, "cost_3")]


def _to_send(session, heard=None):
    session["loan"] = loan.compute(_val(session, "loan_need"))
    build_analysis(session)
    session["state"] = "SEND_CONSENT"
    session["flow"].update({"slot": None, "silence": 0})
    t = _prompt_turn(session, cost_sentences(session["loan"], session) + [T(session, "send_q")], heard=heard)
    session["flow"]["prompt"] = [T(session, "send_q")]
    return t


# A correction to an EARLIER answer, said while answering another question:
# "five thousand. actually on a good day I earn twelve thousand, not ten".
_CORRECTION_CUE = re.compile(
    r"(\bactually\b|\bsorry\b|\bi meant\b|\bi mean\b|\bcorrection\b|\bnot\b|\bwrong\b|\bchange\b|"
    r"\binstead\b|\bmistake\b|\bearlier\b|असल में|दरअसल|गलत|ग़लत|नहीं|सॉरी|माफ़|माफ|बदल|बल्कि|पहले)", re.I)
_BUT_RE = re.compile(r"(\bbut\b|\brather\b|बल्कि|लेकिन|पर\s)", re.I)


def find_fix_slot(text: str):
    """(slot id, position of the keyword) for the most specific slot named in text, or (None, -1)."""
    t = (text or "").lower()
    for words, sid in FIX_KEYWORDS:
        for w in words:
            w = w.lower()
            if w.isascii():
                m = re.search(r"\b" + re.escape(w) + r"\b", t)
                if m:
                    return sid, m.start()
            else:
                i = t.find(w)
                if i >= 0:
                    return sid, i
    return None, -1


def match_fix_slot(text: str):
    t = (text or "").lower()
    for words, sid in FIX_KEYWORDS:
        for w in words:
            w = w.lower()
            if w.isascii():
                if re.search(r"\b" + re.escape(w) + r"\b", t):
                    return sid
            elif w in t:
                return sid
    return None


_WRONG_RE = re.compile(r"(गलत|ग़लत|galat|बदल|\bwrong\b|\bchange\b|\bincorrect\b|\bnot right\b)", re.I)


def _readback_answer(session, text):
    f = session["flow"]
    yn = _yn(session, text)
    scan = _scan(session, text)
    sid = match_fix_slot(scan)
    if sid and (yn != "yes" or _WRONG_RE.search(scan)):
        return _ask(session, sid, prefix=[T(session, "ok")], heard=_heard_text(text), mode="fix")
    if yn == "yes":
        return _to_send(session, heard=_heard_yn(session, text, "yes"))
    if yn == "no":
        session["state"] = "FIX"
        f.update({"slot": None, "silence": 0, "fix_tries": 0})
        return _prompt_turn(session, [T(session, "which_wrong")], heard=_heard_yn(session, text, "no"))
    return _prompt_turn(session, [T(session, "sorry"), T(session, "all_right_q")], heard=_heard_text(text, False),
                        set_prompt=False)


def _which_answer(session, text):
    """FIX with no slot: the owner was asked which thing is wrong."""
    f = session["flow"]
    sid = match_fix_slot(_scan(session, text))
    if sid:
        return _ask(session, sid, prefix=[T(session, "ok")], heard=_heard_text(text), mode="fix")
    if _yn(session, text) == "yes":
        return _to_send(session, heard=_heard_yn(session, text, "yes"))
    f["fix_tries"] = f.get("fix_tries", 0) + 1
    if f["fix_tries"] >= MAX_TRIES:
        return _readback(session, prefix=[T(session, "move_on")], heard=_heard_text(text, False))
    return _prompt_turn(session, [T(session, "which_hint"), T(session, "which_wrong")],
                        heard=_heard_text(text, False), set_prompt=False)


def _send_answer(session, text):
    yn = _yn(session, text)
    if yn == "yes":
        session["consent"]["send"] = {"ts": now_iso(), "transcript": (text or "").strip(),
                                      "has_clip": bool((session["consent"].get("send") or {}).get("has_clip"))}
        session["state"] = "DONE"
        return _prompt_turn(session, L(session, "done"), heard=_heard_yn(session, text, "yes"))
    if yn == "no":
        session["state"] = "READBACK"
        session["flow"].update({"slot": None, "silence": 0})
        return _prompt_turn(session, [T(session, "ok"), T(session, "what_change")],
                            heard=_heard_yn(session, text, "no"))
    return _prompt_turn(session, [T(session, "send_q")], heard=_heard_yn(session, text, None), set_prompt=False)


# --------------------------------------------------------------------------- silence

def _silence(session):
    f = session["flow"]
    st = session["state"]
    f["silence"] = f.get("silence", 0) + 1
    n = f["silence"]
    if st == "CROSSCHECK_LISTEN":
        cc = session.get("crosscheck") or {}
        if cc.get("count", 0) > 0 or n >= 2:
            return _finish_crosscheck(session)
        return _prompt_turn(session, f.get("prompt") or [], set_prompt=False)
    skippable = st in ("ASK", "CONFIRM", "GAP_QUESTION") or (st == "FIX" and f.get("slot"))
    if skippable:
        if n == 1:
            return _prompt_turn(session, f.get("prompt") or [], set_prompt=False)
        if n == 2:
            return _prompt_turn(session, L(session, "offer_later"), set_prompt=False)
        if st == "GAP_QUESTION":
            return _gap_answer(session, "", skipped=True)
        return _skip_slot(session)
    if st in ("DONE", "ENDED"):
        return turn(session, [], listen="none")
    return _prompt_turn(session, f.get("prompt") or [], set_prompt=False)


# --------------------------------------------------------------------------- entry point

def _earlier_correction(session, text, scan):
    """Apply 'actually, on a good day I earn twelve thousand' to an already-answered slot.

    Only fires when the words name a different slot that was asked before this one, there is a
    correction cue (actually / not / गलत ...), and that slot's part of the sentence holds a number.
    Whatever comes before the correction is still treated as the answer to the current question."""
    f = session["flow"]
    cur = f.get("slot")
    if f.get("mode") == "fix" or cur not in ORDER or not _CORRECTION_CUE.search(scan):
        return None
    sid2, pos = find_fix_slot(scan)
    if not sid2 or sid2 == cur or ORDER.index(sid2) >= ORDER.index(cur):
        return None
    meta2 = SLOT[sid2]
    if meta2["kind"] == "text":
        return None
    seg = scan[pos:]
    but = _BUT_RE.search(seg)
    if but and re.search(r"(\bnot\b|नहीं)", seg[:but.start()]):
        seg = seg[but.end():]  # "not ten but twelve thousand"
    p = _parse(session, seg, meta2["kind"])
    if p is None or "range" in p["flags"] or not (meta2["lo"] <= p["value"] <= meta2["hi"] or p["flags"]):
        return None
    old = session["slots"][sid2]
    _commit(session, sid2, {"value": p["value"], "flags": p["flags"], "extra_text": old.get("extra_text") or "",
                            "transcript": text}, "corrected")
    label = SLOT[sid2]["label_hi"] if _cat(session) == "hi" else SLOT[sid2]["label_en"].lower()
    ack = T(session, "fixed_earlier", label=label, w=_words(session, sid2, p["value"], p["flags"]))
    cue = _CORRECTION_CUE.search(scan)
    before = scan[:min(pos, cue.start() if cue else pos)].strip(" ,.।-")
    st = session["state"]
    if st == "CONFIRM":
        pending = f.get("pending")
        if before and _yn(session, before) in ("yes", "no"):
            r = _confirm_answer(session, before)
            r["say"] = [ack] + list(r.get("say") or [])
            return r
        return _prompt_turn(session, [ack] + _confirm_say(session, cur, pending), set_prompt=False)
    if before and _parse(session, before, SLOT[cur]["kind"]) is not None:
        return _slot_answer(session, before, prefix=[ack])
    return _reask(session, [ack])


# --------------------------------------------------------------------------- story: one open answer fills the record

# Phrases checked BEFORE the read-back keywords: "another loan" is an EMI, not the loan being asked for.
STORY_FIRST = [
    (("another loan", "other loan", "existing loan", "previous loan", "old loan", "running loan", "loan instalment",
      "loan installment", "दूसरा लोन", "दूसरे लोन", "पुराना लोन", "पुराने लोन", "चल रहा लोन", "और लोन"), "other_emi"),
]
# Extra words that only make sense in a free story ("I need fifty thousand", "we sell groceries").
STORY_KEYWORDS = [
    (("चाहिए", "चाहिये", "chahiye", "need", "needs", "want", "loan", "लोन"), "loan_need"),
    (("बेचते", "बेचती", "बेचता", "sell", "sells", "selling", "दुकान", "dukan", "shop", "store", "साल", "saal",
      "years", "year", "running"), "shop_type_years"),
]
_STORY_SKIP = {"sale", "sales", "bikri", "बिक्री", "amount", "रकम"}  # too vague in a story
_CLAUSE_SPLIT = re.compile(r"[.!?।;\n]+|(?<!\d),|,(?!\d)|\band\b|\bthen\b|\balso\b|\bबाकी\b|और|फिर|तथा", re.I)


def _story_matches(clause: str):
    """All (pos, slot) keyword hits in a clause, most specific words first, no overlaps."""
    t = clause.lower()
    hits = []
    for words, sid in STORY_FIRST + list(FIX_KEYWORDS) + STORY_KEYWORDS:
        for w in words:
            w = w.lower()
            if w in _STORY_SKIP:
                continue
            if w.isascii():
                it = [(m.start(), m.end()) for m in re.finditer(r"\b" + re.escape(w) + r"\b", t)]
            else:
                it, i = [], t.find(w)
                while i >= 0:
                    it.append((i, i + len(w)))
                    i = t.find(w, i + 1)
            for a, b in it:
                if not any(a < hb and b > ha for ha, hb, _ in hits):
                    hits.append((a, b, sid))
    return sorted(hits)


def extract_story(session, text: str) -> dict:
    """{slot: pending} for every figure found in a free description of the shop."""
    found = {}
    shop_type = ""
    raw = (text or "").strip()
    if not raw:
        return found
    m = _NAME_LEAD.match(raw)
    if m:
        nm = name_from(re.split(r"[.,!?।;]| and | और ", raw[m.start():], maxsplit=1)[0])
        if nm and len(nm.split()) <= 4:
            found["name"] = {"value": nm, "flags": [], "extra_text": "",
                             "transcript": re.split(r"[.!?।]", raw, maxsplit=1)[0].strip()}
    for clause in _CLAUSE_SPLIT.split(_scan(session, raw)):
        clause = (clause or "").strip()
        if not clause:
            continue
        hits = _story_matches(clause)
        if _OWN_RE.search(clause) and not any(s == "rent" for _, _, s in hits) and "rent" not in found:
            if re.search(r"(दुकान|shop|store|premises|place|जगह|अपनी)", clause, re.I):
                found["rent"] = {"value": 0, "flags": ["own"], "extra_text": "", "transcript": clause}
                continue
        if not hits:
            continue
        # one segment per keyword: "good day ten thousand slow day five thousand"
        segs = []
        for i, (a, _b, sid) in enumerate(hits):
            end = hits[i + 1][0] if i + 1 < len(hits) else len(clause)
            start = 0 if i == 0 else a
            if segs and segs[-1][0] == sid:
                segs[-1] = (sid, segs[-1][1] + clause[start:end])
            else:
                segs.append((sid, clause[start:end]))
        for sid, seg in segs:
            if sid in found or sid == "name":
                continue
            meta = SLOT[sid]
            p = _parse(session, seg, meta["kind"])
            if p is None:
                if sid == "shop_type_years":
                    shop_type = shop_type or _clean(seg, _SHOP_FILLER)
                continue
            if "range" in p["flags"]:
                continue
            v = p["value"]
            if not p["flags"] and not (meta["lo"] <= v <= meta["hi"]):
                continue
            if _too_small_amount(sid, p):
                continue  # "ten" for a day's sales: ask instead of guessing
            extra = ""
            if sid == "shop_type_years":
                extra = _clean(p.get("remainder", ""), _SHOP_FILLER) or shop_type
            elif sid == "loan_need":
                extra = _clean(p.get("remainder", ""), _PURPOSE_FILLER)
            # each figure keeps only its own words, not the whole story
            found[sid] = {"value": v, "flags": p["flags"], "extra_text": extra, "transcript": seg.strip(" ,.")}
    if "shop_type_years" in found and not found["shop_type_years"]["extra_text"] and shop_type:
        found["shop_type_years"]["extra_text"] = shop_type
    return found


def story_enabled() -> bool:
    """Optional open 'tell me about your shop' turn after consent. Off by default: Saakh asks the ten
    questions one at a time, which suits owners who don't have every figure ready. SAAKH_STORY=1 turns it on."""
    return os.environ.get("SAAKH_STORY", "0").strip() == "1"


def _next_pending(session, after=None):
    """The first question not yet answered, after slot `after` (or from the start)."""
    i = ORDER.index(after) if after in ORDER else -1
    for sid in ORDER[i + 1:]:
        if session["slots"][sid].get("status") not in ("confirmed", "corrected"):
            return sid
    return None


def _ask_story(session, heard=None):
    f = session["flow"]
    session["state"] = "STORY"
    f.update({"slot": None, "pending": None, "tries": 0, "silence": 0, "range": None, "mode": "interview"})
    return _prompt_turn(session, L(session, "story_q"), heard=heard)


def _story_answer(session, text):
    found = extract_story(session, text)
    for sid, pending in found.items():
        _commit(session, sid, pending, "confirmed")
        session["slots"][sid]["from_story"] = True
    session["flow"]["story_slots"] = list(found)
    heard = _heard_text(text, bool(found))
    nxt = _next_pending(session)
    if not found:
        return _ask(session, nxt or ORDER[0], prefix=[T(session, "story_none")], heard=heard)
    got = T(session, "story_got", n=len(found))
    if nxt is None:
        return _start_crosscheck(session, prefix=[got, T(session, "story_all")], heard=heard)
    return _ask(session, nxt, prefix=[got, T(session, "story_rest")], heard=heard)


def affordability(session) -> dict | None:
    """What the owner's own numbers support, by RBI's 'repayments within half of income' rule.
    Arithmetic only; an estimate for the owner, never a decision."""
    a = session.get("analysis") or {}
    rbi = a.get("rbi") if isinstance(a.get("rbi"), dict) else None
    lo = session.get("loan") or {}
    if not rbi or rbi.get("repayment_cap") is None:
        return None
    room = float(rbi.get("repayment_cap") or 0) - float(rbi.get("existing_emi") or 0)
    rate = float(lo.get("annual_rate") or loan.annual_rate()) / 12
    n = int(lo.get("months") or loan.MONTHS)
    if room <= 0:
        return {"room": 0, "principal": 0}
    principal = room * (1 - (1 + rate) ** -n) / rate if rate > 0 else room * n
    r = lambda x, step: int(round(x / step) * step)
    return {"room": r(room, 50), "principal": r(principal, 1000)}


def afford_sentences(session) -> list:
    af = affordability(session)
    if af is None:
        return []
    if af["principal"] < 1000:
        return [T(session, "afford_none")]
    out = [T(session, "afford_ok", e=_w(session, af["room"]), p=_w(session, af["principal"]))]
    need = _val(session, "loan_need")
    if isinstance(need, (int, float)) and need > 0:
        if af["principal"] >= need * 1.1:
            out.append(T(session, "afford_more", n=_w(session, need)))
        elif af["principal"] < need * 0.9:
            out.append(T(session, "afford_less", n=_w(session, need)))
    return out


def handle(session, transcript: str = "", event: str = "answer", transcript_en: str | None = None) -> dict:
    text = (transcript or "").strip()
    st = session["state"]
    f = session["flow"]
    f["cur_en"] = (transcript_en or "").strip()
    event = event or "answer"
    if not text and f["cur_en"]:
        text = f["cur_en"]

    if st in ("DONE", "ENDED"):
        return turn(session, [], listen="none")

    if st == "CROSSCHECK_LISTEN":
        if event == "soundbox_done":
            if text:
                soundbox_segment(session, text, f["cur_en"] if f["cur_en"] != text else None)
            return _finish_crosscheck(session)
        if event == "silence" or not text:
            return _silence(session)
        r = soundbox_segment(session, text, f["cur_en"] if f["cur_en"] != text else None)
        if r["done"]:
            return _finish_crosscheck(session)
        return turn(session, [], listen="soundbox")

    if st == "STORY":
        if event == "silence" or not text:
            return _ask(session, ORDER[0], prefix=[T(session, "story_none")])
        return _story_answer(session, text)

    if event == "silence" or not text:
        return _silence(session)
    f["silence"] = 0
    scan = _scan(session, text)

    if st == "CONSENT":
        yn = _yn(session, text)
        if yn == "yes":
            session["consent"]["start"] = {"ts": now_iso(), "transcript": text,
                                           "has_clip": bool((session["consent"].get("start") or {}).get("has_clip"))}
            if story_enabled():
                return _ask_story(session, heard=_heard_yn(session, text, "yes"))
            return _ask(session, ORDER[0], heard=_heard_yn(session, text, "yes"))
        if yn == "no":
            session["state"] = "ENDED"
            return turn(session, L(session, "goodbye"), listen="none", heard=_heard_yn(session, text, "no"))
        return _prompt_turn(session, [T(session, "say_yes_no"), T(session, "ready_q")],
                            heard=_heard_yn(session, text, None), set_prompt=False)

    if st in ("ASK", "CONFIRM") or (st == "FIX" and f.get("slot")):
        if _LATER.search(scan):
            return _skip_slot(session, heard=_heard_text(text))
        fixed = _earlier_correction(session, text, scan)
        if fixed is not None:
            return fixed
        if st == "CONFIRM":
            return _confirm_answer(session, text)
        if f.get("range"):
            p = _parse(session, text, SLOT[f["slot"]]["kind"])
            if p is None:
                low, high = f["range"]["low"], f["range"]["high"]
                if re.search(r"(पहल|pehla|pahla|कम|\bfirst\b|\blower\b|\bless\b|\bsmaller\b)", scan, re.I):
                    p = {"value": low, "flags": [], "remainder": "", "raw_text": text}
                elif re.search(r"(दूसर|doosra|dusra|ज़्यादा|ज्यादा|zyada|jyada|\bsecond\b|\bhigher\b|\bmore\b|\bbigger\b)",
                               scan, re.I):
                    p = {"value": high, "flags": [], "remainder": "", "raw_text": text}
                elif _yn(session, text) == "yes":
                    p = {"value": high, "flags": [], "remainder": "", "raw_text": text}
            if p is not None and "range" not in p["flags"]:
                return _to_confirm(session, f["slot"], p, text)
        return _slot_answer(session, text)

    if st == "GAP_QUESTION":
        if _LATER.search(scan) and len(scan) < 24:
            return _gap_answer(session, "", skipped=True)
        return _gap_answer(session, text)

    if st == "READBACK":
        return _readback_answer(session, text)

    if st == "FIX":
        return _which_answer(session, text)

    if st == "SEND_CONSENT":
        return _send_answer(session, text)

    return _prompt_turn(session, f.get("prompt") or [], set_prompt=False)
