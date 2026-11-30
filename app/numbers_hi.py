"""Hindi number parsing for Saakh.

Parses amounts from Chrome hi-IN speech transcripts: digits ("5,000", "₹5000",
"५०००"), Devanagari words ("पाँच हज़ार", "साढ़े तीन हज़ार"), Roman
transliteration ("paanch hazaar", "dedh lakh") and mixes ("2 lakh 50 hazar").
Standard library only. See docs/CONTRACT.md for the interface.
"""
from __future__ import annotations

import datetime
import re
import unicodedata

# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_PUNCT = ".,!?।॥;:\"'()[]{}<>|/\\-–—…“”‘’*"


def _norm_dev(s: str) -> str:
    """Fold Devanagari spelling variants: nukta, chandrabindu, visarga,
    long/short i and u, ठ्ठ/ट्ठ."""
    s = unicodedata.normalize("NFD", s)
    s = s.replace("़", "")          # nukta
    s = s.replace("ँ", "ं")    # chandrabindu -> anusvara
    s = s.replace("ः", "")          # visarga
    s = s.replace("ी", "ि")    # ी -> ि
    s = s.replace("ू", "ु")    # ू -> ु
    s = s.replace("ठ्ठ", "ट्ठ")
    s = s.replace("‍", "").replace("‌", "")
    return unicodedata.normalize("NFC", s)


def _norm_roman(s: str) -> str:
    s = s.lower()
    s = s.replace("z", "j").replace("w", "v").replace("chch", "ch").replace("chh", "ch")
    for a, b in (("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u")):
        s = s.replace(a, b)
    s = re.sub(r"([bcdfgjklmnpqrstvxy])\1", r"\1", s)
    if len(s) > 2 and s.endswith("h") and s[-2] in "aeiou":
        s = s[:-1]
    return s


def _norm(tok: str) -> str:
    t = tok.strip(_PUNCT).translate(_DEV_DIGITS)
    if not t:
        return ""
    if re.fullmatch(r"[A-Za-z]+", t):
        return _norm_roman(t)
    return _norm_dev(t)


def _is_roman(tok: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z]+", tok.strip(_PUNCT)))


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

# Canonical spelling first (used by to_hindi_words), then variants.
_HI_0_99 = {
    0: "शून्य", 1: "एक", 2: "दो", 3: "तीन", 4: "चार", 5: "पाँच|पांच|पाच",
    6: "छह|छः|छै|छे|छ", 7: "सात", 8: "आठ", 9: "नौ", 10: "दस",
    11: "ग्यारह|ग्यारा", 12: "बारह", 13: "तेरह", 14: "चौदह", 15: "पंद्रह|पन्द्रह",
    16: "सोलह", 17: "सत्रह", 18: "अठारह|अट्ठारह", 19: "उन्नीस|उनीस", 20: "बीस",
    21: "इक्कीस", 22: "बाईस|बाइस", 23: "तेईस|तेइस", 24: "चौबीस", 25: "पच्चीस|पचीस",
    26: "छब्बीस", 27: "सत्ताईस|सत्ताइस", 28: "अट्ठाईस|अठाईस|अट्ठाइस", 29: "उनतीस",
    30: "तीस", 31: "इकतीस|इकत्तीस", 32: "बत्तीस", 33: "तैंतीस|तेंतीस|तैतीस",
    34: "चौंतीस|चौतीस", 35: "पैंतीस|पैतीस", 36: "छत्तीस", 37: "सैंतीस|सैतीस",
    38: "अड़तीस", 39: "उनतालीस|उन्तालीस", 40: "चालीस", 41: "इकतालीस",
    42: "बयालीस|बियालीस", 43: "तैंतालीस|तेंतालीस|तैतालीस", 44: "चौवालीस|चवालीस|चौंवालीस",
    45: "पैंतालीस|पैतालीस", 46: "छियालीस", 47: "सैंतालीस|सैतालीस", 48: "अड़तालीस",
    49: "उनचास", 50: "पचास", 51: "इक्यावन|इक्कावन|इकावन", 52: "बावन", 53: "तिरपन|तिरेपन",
    54: "चौवन|चौव्वन|चउवन", 55: "पचपन", 56: "छप्पन", 57: "सत्तावन", 58: "अट्ठावन|अठावन",
    59: "उनसठ", 60: "साठ", 61: "इकसठ", 62: "बासठ|बांसठ", 63: "तिरसठ", 64: "चौंसठ|चौसठ",
    65: "पैंसठ|पैसठ", 66: "छियासठ", 67: "सड़सठ|सरसठ", 68: "अड़सठ", 69: "उनहत्तर",
    70: "सत्तर", 71: "इकहत्तर", 72: "बहत्तर|बहात्तर", 73: "तिहत्तर", 74: "चौहत्तर",
    75: "पचहत्तर", 76: "छिहत्तर|छियत्तर", 77: "सतहत्तर|सतत्तर", 78: "अठहत्तर|अठत्तर",
    79: "उन्यासी|उनासी|उन्नासी", 80: "अस्सी", 81: "इक्यासी", 82: "बयासी", 83: "तिरासी",
    84: "चौरासी", 85: "पचासी", 86: "छियासी", 87: "सत्तासी", 88: "अट्ठासी|अठासी",
    89: "नवासी", 90: "नब्बे", 91: "इक्यानवे|इक्यान्वे", 92: "बानवे|बान्वे",
    93: "तिरानवे|तिरान्वे", 94: "चौरानवे|चौरान्वे", 95: "पचानवे|पंचानवे|पचान्वे",
    96: "छियानवे|छियान्वे", 97: "सत्तानवे|सत्तान्वे", 98: "अट्ठानवे|अठानवे|अट्ठान्वे",
    99: "निन्यानवे|निन्यान्वे|निन्नानवे",
}

_ROMAN_0_99 = {
    0: "shunya|shoonya|zero", 1: "ek", 2: "do", 3: "teen|tin", 4: "char|chaar",
    5: "paanch|panch|paach|pach", 6: "chhah|chhe|chah|che|chhai|cheh", 7: "saat|sat",
    8: "aath|ath", 9: "nau", 10: "das|dus", 11: "gyarah|gyara|gyaarah", 12: "barah|bara",
    13: "terah", 14: "chaudah|chouda", 15: "pandrah|pandra|pundrah", 16: "solah|sola",
    17: "satrah|satra", 18: "atharah|athara|attharah", 19: "unnis|unees|unnees",
    20: "bees|bis", 21: "ikkis|ikkees", 22: "bais|baees|baais", 23: "teis|taees|teees",
    24: "chaubis|chaubees|chobis", 25: "pachchis|pachis|pachees|pacchis", 26: "chhabbis|chabbis",
    27: "sattais|sattaees", 28: "atthais|athais|atthaees", 29: "untis|untees",
    30: "tees|tis", 31: "iktis|ikattis", 32: "battis|battees", 33: "taintis|tentis|taitis",
    34: "chauntis|chautis|chontis", 35: "paintis|paitis|pentis", 36: "chhattis|chattis",
    37: "saintis|saitis", 38: "adtis|adhtis|artis", 39: "untalis|untaalis",
    40: "chalis|chaalis|chalees", 41: "iktalis|iktaalis", 42: "bayalis|bayaalis|biyalis",
    43: "taintalis|taitalis|tentalis", 44: "chavalis|chauvalis|chawalis", 45: "paintalis|paitalis",
    46: "chhiyalis|chiyalis", 47: "saintalis|saitalis", 48: "adtalis|artalis", 49: "unchas",
    50: "pachas|pachaas", 51: "ikyavan|ikyawan|ikkavan", 52: "bavan|baawan", 53: "tirpan|tirepan",
    54: "chauvan|chauwan|chouvan", 55: "pachpan", 56: "chhappan|chappan", 57: "sattavan|sattawan",
    58: "atthavan|athavan|atthawan", 59: "unsath|unsaath", 60: "saath|sath", 61: "iksath|iksaath",
    62: "basath|baasath", 63: "tirsath|tirsaath", 64: "chaunsath|chausath|chonsath",
    65: "painsath|paisath", 66: "chhiyasath|chiyasath", 67: "sadsath|sarsath", 68: "adsath|arsath",
    69: "unhattar", 70: "sattar", 71: "ikhattar|ikhattar", 72: "bahattar", 73: "tihattar",
    74: "chauhattar|chohattar", 75: "pachhattar|pachattar", 76: "chhihattar|chihattar",
    77: "sathattar|satattar", 78: "athhattar|athattar", 79: "unyasi|unasi",
    80: "assi|assee", 81: "ikyasi", 82: "bayasi|biyasi", 83: "tirasi", 84: "chaurasi|chorasi",
    85: "pachasi", 86: "chhiyasi|chiyasi", 87: "sattasi", 88: "atthasi|athasi", 89: "navasi|nawasi",
    90: "nabbe|nabe", 91: "ikyanve|ikyanave", 92: "banve|baanve", 93: "tiranve", 94: "chauranve",
    95: "pachanve|panchanve", 96: "chhiyanve|chiyanve", 97: "sattanve", 98: "atthanve|athanve",
    99: "ninyanve|ninnyanve",
}

_UNITS = {
    100: "सौ|sau|hundred",
    1000: "हज़ार|हजार|hazaar|hazar|hajar|hajaar|hazzar|thousand",
    100000: "लाख|lakh|lac|lakhs|laakh|lacs|lakh",
    10000000: "करोड़|करोड|करोर|crore|crores|karod|karor|carore",
}
# absolute fraction words act like numbers; delta words modify the next number
_ABS = {1.5: "डेढ़|डेड़|डेढ|dedh|dedhh|derh|ded|dhed", 2.5: "ढाई|अढ़ाई|dhai|dhaai|adhai|dhaee"}
_DELTA = {0.5: "साढ़े|साढे|सादे|saadhe|sadhe|saade|sade|saare|sare",
          0.25: "सवा|sava|savaa|sawa|swa",
          -0.25: "पौने|पोने|paune|pone|pauney|paune"}
_CONN = "से|या|se|ya|to|or"

_CURRENCY = "रुपये|रुपया|रुपए|रूपये|रूपया|रूपए|रुपय|रुपैया|रु|₹|rupees|rupee|rupaye|rupaiya|rupay|rs|inr|/-"
_TIME = "साल|सालों|वर्ष|बरस|saal|sal|years|year|varsh|baras"
_MONTH = "महीना|महीने|माह|mahina|mahine|month|monthly|mahine"
_PERCENT = "प्रतिशत|परसेंट|फीसदी|फ़ीसदी|टका|%|percent|pratishat|parsent"
_POSTPOS = "का|की|के|से|तक|ka|ki|ke|se|tak"


def _keyset(spec: str) -> set:
    return {("/-" if w == "/-" else _norm(w)) for w in spec.split("|")} - {""}


_WORD: dict = {}
_CANON: dict = {}
_ROMAN_KEYS: set = set()
for _n, _spec in _HI_0_99.items():
    _CANON[_n] = _spec.split("|")[0]
    for _w in _spec.split("|"):
        _WORD[_norm(_w)] = _n
for _n, _spec in _ROMAN_0_99.items():
    for _w in _spec.split("|"):
        _WORD[_norm(_w)] = _n
        _ROMAN_KEYS.add(_norm(_w))
_UNIT = {k: u for u, spec in _UNITS.items() for k in _keyset(spec)}
_ABSW = {k: v for v, spec in _ABS.items() for k in _keyset(spec)}
_DELTAW = {k: v for v, spec in _DELTA.items() for k in _keyset(spec)}
_CONNW = _keyset(_CONN) | {"-"}
_CURW = _keyset(_CURRENCY)
_TIMEW = _keyset(_TIME)
_MONTHW = _keyset(_MONTH)
_PCTW = _keyset(_PERCENT)
_POSTW = _keyset(_POSTPOS)
_EK = {_norm("एक"), _norm("ek")}
_DO = {_norm("दो"), _norm("do")}
_VERBISH = _keyset("दे|कर|बता|ले|दिला|de|kar|bata|le|dila")

_NUM_RE = re.compile(r"^(?:\d{1,3}(?:,\d{2,3})+|\d+(?:\.\d+)?)$")

# ---------------------------------------------------------------------------
# Tokenising and classifying
# ---------------------------------------------------------------------------


class _Tok:
    __slots__ = ("orig", "norm", "cls", "digit", "roman")

    def __init__(self, orig: str):
        self.orig = orig
        self.norm = orig if orig in ("/-", "-") else _norm(orig)
        self.digit = False
        self.roman = _is_roman(orig)
        self.cls = self._classify()

    def _classify(self):
        t = self.norm
        if not t:
            return None
        raw = self.orig.strip(_PUNCT).translate(_DEV_DIGITS)
        if _NUM_RE.match(raw):
            self.digit = True
            v = float(raw.replace(",", ""))
            return ("num", int(v) if v == int(v) else v)
        if t in _WORD:
            return ("num", _WORD[t])
        if t in _UNIT:
            return ("unit", _UNIT[t])
        if t in _ABSW:
            return ("num", _ABSW[t])
        if t in _DELTAW:
            return ("delta", _DELTAW[t])
        if t in _CONNW:
            return ("conn",)
        return None


def _tokenize(text: str) -> list:
    text = unicodedata.normalize("NFC", text or "").translate(_DEV_DIGITS)
    # split digits from glued letters/symbols: "₹5000" -> "₹ 5000", "5हज़ार" -> "5 हज़ार"
    text = re.sub(r"(?<=\d)(?=[^\d.,\s])|(?<=[^\d.,\s])(?=\d)", " ", text)
    text = re.sub(r"(?<=\d)[.,](?=\s|$)", " ", text)  # trailing sentence punctuation after digits
    text = re.sub(r"(?<=[^\s/])\s*[-–]\s*(?=\S)", " - ", text)  # "4-5 हज़ार" -> "4 - 5 हज़ार"
    return [_Tok(t) for t in text.split()]


# ---------------------------------------------------------------------------
# Phrase parser
# ---------------------------------------------------------------------------


def _range_ok(a, b) -> bool:
    return a < b <= max(a * 2, a + 2) and b - a <= 10 and b < 100


def _parse_at(toks: list, i: int):
    """Parse one number phrase starting at toks[i]. Returns a dict or None."""
    n = len(toks)
    total = 0.0
    group = 0.0
    pending = None
    last_unit = None
    top_unit = None
    j = i
    used = []

    def cls(k):
        return toks[k].cls if 0 <= k < n else None

    while j < n:
        c = cls(j)
        if c is None:
            break
        if c[0] == "num":
            val = c[1]
            if pending is not None:
                if total == 0 and group == 0 and last_unit is None and _range_ok(pending, val):
                    k = j + 1
                    u = 1
                    nc = cls(k)
                    if nc and nc[0] == "unit":
                        u = nc[1]
                        k += 1
                    used += list(range(j, k))
                    return {"start": i, "end": k, "value": val * u, "low": pending * u,
                            "high": val * u, "top": u if u > 1 else None, "used": used}
                break
            if last_unit is not None:
                nc = cls(j + 1)
                if nc and nc[0] == "unit" and nc[1] >= last_unit:
                    break
                if val >= last_unit:
                    break
            pending = val
            used.append(j)
            j += 1
            continue
        if c[0] == "delta":
            if pending is not None:
                break
            nc = cls(j + 1)
            if nc and nc[0] == "num" and isinstance(nc[1], int) and nc[1] < 100:
                if last_unit is not None and (nc[1] + c[1]) >= last_unit:
                    break
                pending = nc[1] + c[1]
                used += [j, j + 1]
                j += 2
                continue
            if nc and nc[0] == "unit":
                pending = 1 + c[1]
                used.append(j)
                j += 1
                continue
            break
        if c[0] == "unit":
            u = c[1]
            if last_unit is not None and u >= last_unit:
                break
            val = pending if pending is not None else 1
            if u == 100:
                group = val * 100
            else:
                if group:
                    break
                total += val * u
            pending = None
            last_unit = u
            top_unit = top_unit or u
            used.append(j)
            j += 1
            continue
        break
    if j == i or not used:
        return None
    value = total + group + (pending or 0)
    return {"start": i, "end": j, "value": value, "low": None, "high": None,
            "top": top_unit, "used": used}


def _phrases(toks: list) -> list:
    """All number phrases in order, with 'X से Y' ranges merged."""
    out = []
    i = 0
    n = len(toks)
    while i < n:
        c = toks[i].cls
        if c is None or c[0] == "conn":
            i += 1
            continue
        p = _parse_at(toks, i)
        if p is None:
            i += 1
            continue
        # "चार से पाँच हज़ार" / "4000 से 5000"
        e = p["end"]
        if p["low"] is None and e < n and toks[e].cls == ("conn",):
            q = _parse_at(toks, e + 1)
            if q is not None and q["low"] is None:
                a = p["value"]
                if p["top"] is None and q["top"]:
                    a = a * q["top"]
                if a < q["value"]:
                    p = {"start": p["start"], "end": q["end"], "value": q["value"], "low": a,
                         "high": q["value"], "top": q["top"], "used": p["used"] + [e] + q["used"]}
        if not _is_filler(toks, p):
            out.append(p)
        i = p["end"]
    return out


def _is_filler(toks: list, p: dict) -> bool:
    """A lone 'एक' ("एक बार फिर") or verb 'दो' ("दे दो") is not an amount."""
    if p["end"] - p["start"] != 1 or toks[p["start"]].digit:
        return False
    t = toks[p["start"]].norm
    nxt = toks[p["end"]].norm if p["end"] < len(toks) else ""
    if nxt in _CURW or nxt in _TIMEW or nxt in _MONTHW or nxt in _PCTW:
        return False
    if t in _EK:
        return len(toks) > 1
    if t in _DO and p["start"] > 0 and toks[p["start"] - 1].norm in _VERBISH:
        return True
    return False


def _to_int(v) -> int:
    return int(v + 0.5) if v >= 0 else -int(-v + 0.5)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_OWN = _keyset("अपनी|अपना|अपने|खुद|ख़ुद|स्वयं|apni|apna|apne|khud|own|khudki")
_NEG = _keyset("नहीं|नही|नहि|नइ|ना|न|nahi|nahin|nai|na|no|none|nil|zero|kuch|कुछ")
_NEG_STRICT = _keyset("नहीं|नही|नहि|nahi|nahin|nai|no|none|nil|na|ना")
_HALF = _keyset("आधा|आधे|आधी|aadha|adha|aadhe|adhe|half")
_ALL = _keyset("सब|सारा|सारे|पूरा|पूरे|पूरी|sab|sara|saara|pura|poora|pure|all|full")
_SPECIAL_FILL = _keyset("है|हैं|की|का|के|कोई|जी|हाँ|हां|भी|तो|hai|ki|ka|koi|ji")
_SHARE_FRAME = _keyset("में|मे|me|mein|men")


def _remainder(toks: list, drop: set) -> str:
    words = [t.orig for k, t in enumerate(toks) if k not in drop]
    s = " ".join(words)
    s = re.sub(r"\s+([,.!?।])", r"\1", s)
    s = s.strip(" ,.!?।-")
    s = re.sub(r"\s+(है|हैं|था|hai)$", "", s).strip(" ,.!?।-")
    return s


def _phrase_drop(toks: list, p: dict, kind: str) -> set:
    drop = set(range(p["start"], p["end"]))
    k = p["start"] - 1
    while k >= 0 and toks[k].norm in _CURW:
        drop.add(k)
        k -= 1
    k = p["end"]
    consumed = False
    while k < len(toks) and (toks[k].norm in _CURW or toks[k].norm in _TIMEW
                             or toks[k].norm in _MONTHW or toks[k].norm in _PCTW):
        drop.add(k)
        consumed = True
        k += 1
    if (consumed or kind == "years") and k < len(toks) and toks[k].norm in _POSTW:
        drop.add(k)
    return drop


def parse_amount(text: str, kind: str = "rupees") -> dict | None:
    """Find the amount in a hi-IN transcript. See docs/CONTRACT.md."""
    if not text or not text.strip():
        return None
    raw = text.strip()
    toks = _tokenize(raw)
    if not toks:
        return None
    norms = [t.norm for t in toks]
    frame = set()

    if kind == "share":
        # "सौ में से साठ": drop the question's frame
        for k in range(len(toks) - 2):
            c = toks[k].cls
            if c and c[0] in ("num", "unit") and (c[1] == 100) and norms[k + 1] in _SHARE_FRAME:
                frame = {k, k + 1}
                if k + 2 < len(toks) and norms[k + 2] in _POSTW:
                    frame.add(k + 2)
                break
        if frame:
            for k in frame:
                toks[k].cls = None

    phrases = _phrases(toks)

    if phrases:
        p = phrases[0]
        if kind == "years":
            for q in phrases:
                if q["end"] < len(toks) and toks[q["end"]].norm in _TIMEW:
                    p = q
                    break
        else:
            non_time = [q for q in phrases
                        if not (q["end"] < len(toks) and toks[q["end"]].norm in _TIMEW)]
            if non_time:
                p = non_time[0]
        value = _to_int(p["value"])
        if kind == "years" and 1950 <= value <= datetime.date.today().year and p["low"] is None:
            value = datetime.date.today().year - value  # "2015 से" -> years since
        flags = []
        used_toks = [toks[k] for k in p["used"]]
        if p["low"] is not None:
            flags.append("range")
        if any(t.digit for t in used_toks):
            flags.append("digits")
        if any(t.roman for t in used_toks):
            flags.append("roman")
        conf = 0.95 if "digits" in flags else (0.8 if "roman" in flags else 0.9)
        if "range" in flags:
            conf = 0.6
        if any(t.cls and t.cls[0] == "delta" for t in used_toks):
            conf -= 0.05
        drop = _phrase_drop(toks, p, kind) | frame
        return {
            "value": value,
            "raw_text": raw,
            "confidence": round(conf, 2),
            "flags": flags,
            "low": _to_int(p["low"]) if p["low"] is not None else None,
            "high": _to_int(p["high"]) if p["high"] is not None else None,
            "remainder": _remainder(toks, drop),
        }

    def special(value, flag, words):
        drop = {k for k, w in enumerate(norms) if w in words or w in _SPECIAL_FILL}
        return {"value": value, "raw_text": raw, "confidence": 0.9, "flags": [flag] if flag else [],
                "low": None, "high": None, "remainder": _remainder(toks, drop)}

    if kind == "rent" and any(w in _OWN for w in norms):
        return special(0, "own", _OWN)
    if kind == "rent" and any(w in _NEG_STRICT for w in norms):
        return special(0, "own", _NEG)
    if kind == "emi" and any(w in _NEG for w in norms) and any(w in _NEG_STRICT for w in norms):
        return special(0, "none", _NEG)
    if kind == "share":
        if any(w in _HALF for w in norms):
            return special(50, None, _HALF)
        if any(w in _ALL for w in norms):
            return special(100, None, _ALL)
    return None


def extract_amounts(text: str) -> list:
    """Every amount in the text, in order (ranges contribute their high value)."""
    if not text:
        return []
    return [_to_int(p["value"]) for p in _phrases(_tokenize(text))]


def to_hindi_words(n: int) -> str:
    """Natural Hindi words: 4728 -> "चार हज़ार सात सौ अट्ठाईस"."""
    n = int(n)
    if n < 0:
        return "माइनस " + to_hindi_words(-n)
    if n == 0:
        return _CANON[0]
    parts = []
    crore, n = divmod(n, 10_000_000)
    if crore:
        parts.append(to_hindi_words(crore) + " करोड़")
    lakh, n = divmod(n, 100_000)
    if lakh:
        parts.append(_CANON[lakh] + " लाख")
    thousand, n = divmod(n, 1000)
    if thousand:
        parts.append(_CANON[thousand] + " हज़ार")
    hundred, n = divmod(n, 100)
    if hundred:
        parts.append(_CANON[hundred] + " सौ")
    if n:
        parts.append(_CANON[n])
    return " ".join(parts)


def format_inr(n: int) -> str:
    """150000 -> "₹1,50,000" (Indian digit grouping)."""
    n = int(round(n))
    sign = "-" if n < 0 else ""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return f"{sign}₹{s}"


_YES = _keyset("हाँ|हां|हा|हाँजी|जी|सही|ठीक|बिल्कुल|बिलकुल|भेज|भेजो|भेजिए|भेजिये|भेजें|भेजना"
               "|haan|han|haa|haanji|ji|jee|yes|yeah|yep|ok|okay|theek|thik|sahi|bilkul|bhej|bhejo|done")
_NO = _keyset("नहीं|नही|नहि|गलत|ग़लत|ना|मत|nahi|nahin|nai|no|nope|galat|mat|na")
_TAG = _keyset("है|हैं|hai|ho|हो")


def yes_no(text: str) -> str | None:
    """'yes' | 'no' | None. 'no' wins when both appear; whole words only."""
    if not text:
        return None
    norms = [_norm(t) for t in re.split(r"[\s,.!?।]+", unicodedata.normalize("NFC", text))]
    norms = [w for w in norms if w]
    found_yes = found_no = False
    for k, w in enumerate(norms):
        if w in _NO:
            # "सही है ना" / "ठीक है न": tag question, not a refusal
            if w in _keyset("ना|na") and k == len(norms) - 1 and k > 0 and norms[k - 1] in _TAG:
                continue
            found_no = True
        elif w in _YES:
            found_yes = True
    if found_no:
        return "no"
    if found_yes:
        return "yes"
    return None
