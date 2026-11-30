"""Indian-English number parsing for Saakh. Mirrors app/numbers_hi.py.

Parses amounts from en-IN speech transcripts (Chrome or Sarvam, possibly
machine-translated): "5,000", "Rs 5000", "5k", "five thousand", "1.5 lakh",
"one and a half lakh", "twelve hundred", "2 lakh 50 thousand", "5-6 thousand".
Standard library only. See docs/CONTRACT.md for the interface.
"""
from __future__ import annotations

import datetime
import re
import unicodedata

_PUNCT = ".,!?;:\"'()[]{}<>|\\…“”‘’*"

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
         "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
         "seventeen", "eighteen", "nineteen"]
_TENS = {20: "twenty", 30: "thirty", 40: "forty", 50: "fifty", 60: "sixty",
         70: "seventy", 80: "eighty", 90: "ninety"}

_WORD = {w: i for i, w in enumerate(_ONES)}
_WORD.update({w: n for n, w in _TENS.items()})
_WORD.update({"fourty": 40, "ninty": 90, "nil": 0, "oh": 0})
_WORD.pop("oh")  # too ambiguous in speech ("oh, five thousand")

_UNIT = {"hundred": 100, "hundreds": 100, "thousand": 1000, "thousands": 1000,
         "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "lack": 100_000,
         "lacks": 100_000, "laakh": 100_000, "million": 1_000_000, "millions": 1_000_000,
         "crore": 10_000_000, "crores": 10_000_000, "billion": 1_000_000_000, "k": 1000}
# units that may not start a phrase without a number before them
_NEEDS_NUM = {"k", "lack", "lacks", "hundreds", "thousands", "millions"}

_CONN = {"to", "-", "or"}
_CURW = {"rupees", "rupee", "rs", "inr", "₹", "/-", "bucks", "rupaye", "rupay", "rupaiya", "rps"}
_TIMEW = {"years", "year", "yrs", "yr", "decade", "decades"}
_MONTHW = {"month", "months", "monthly", "mahina", "mahine"}
_PCTW = {"percent", "percentage", "%", "per cent"}
_RATEW = {"per", "every", "each", "a"}
_HEDGE = {"around", "about", "approx", "approximately", "roughly", "nearly", "almost",
          "maybe", "some", "just", "only", "like", "near", "over", "above", "under", "below"}
_LEADW = {"for", "since", "from", "of"}

_NUM_RE = re.compile(r"^(?:\d{1,3}(?:,\d{2,3})+|\d+(?:\.\d+)?)$")


def _norm(tok: str) -> str:
    t = unicodedata.normalize("NFKC", tok).lower().replace("’", "'")
    if t in ("-", "/-", "%", "₹"):
        return t
    t = t.strip(_PUNCT).replace("'", "")
    return t


class _Tok:
    __slots__ = ("orig", "norm", "cls", "digit")

    def __init__(self, orig: str):
        self.orig = orig
        self.norm = _norm(orig)
        self.digit = False
        self.cls = self._classify()

    def _classify(self):
        t = self.norm
        if not t:
            return None
        raw = self.orig.strip(_PUNCT)
        if _NUM_RE.match(raw):
            self.digit = True
            v = float(raw.replace(",", ""))
            return ("num", int(v) if v == int(v) else v)
        if t in _WORD:
            return ("num", _WORD[t])
        if t in _UNIT:
            return ("unit", _UNIT[t])
        if t == "half":
            return ("half",)
        if t == "and":
            return ("and",)
        if t in ("a", "an"):
            return ("a",)
        if t in _CONN:
            return ("conn",)
        return None


def _tokenize(text: str) -> list:
    text = unicodedata.normalize("NFKC", text or "")
    text = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", text)            # fifty-six
    text = text.replace("/-", " /- ")                                  # 5,000/-
    text = re.sub(r"(?<=[A-Za-z₹]\.)(?=\d)", " ", text)                # Rs.5000
    text = re.sub(r"(?<=\d)(?=[^\d.,\s/%-])|(?<=[^\d.,\s])(?=\d)", " ", text)  # 5k, rs5000, ₹5
    text = re.sub(r"(?<=\d)[.,](?=\s|$)", " ", text)                    # "5000." at sentence end
    text = re.sub(r"(?<=[^\s/])\s*[-–]\s*(?=\S)", " - ", text)         # 5-6
    text = re.sub(r"(?<=\d)%", " %", text)
    return [_Tok(t) for t in text.split()]


def _range_ok(a, b) -> bool:
    return a < b <= max(a * 2, a + 2) and b - a <= 10 and b < 100


def _kind(tok, n):
    if tok.digit:
        return "digit"
    if n in _TENS:
        return "tens"
    return "small"


def _parse_at(toks: list, i: int):
    n = len(toks)
    total = 0.0
    current = None
    last = None
    last_big = None
    top = None
    used = []
    j = i

    def cls(k):
        return toks[k].cls if 0 <= k < n else None

    def is_unit(k, allow_k=True):
        c = cls(k)
        return bool(c and c[0] == "unit" and (allow_k or toks[k].norm not in _NEEDS_NUM))

    while j < n:
        c = cls(j)
        if c is None:
            break
        t = c[0]
        if t == "a":
            if current is None and is_unit(j + 1, allow_k=False):
                current, last = 1, "small"
                used.append(j)
                j += 1
                continue
            break
        if t == "num":
            v = c[1]
            tok = toks[j]
            if current is None:
                if last_big is not None and v >= last_big:
                    break
                if last_big is not None and is_unit(j + 1) and toks[j + 1].cls[1] >= last_big:
                    break
                current, last = v, _kind(tok, v)
            elif last == "tens" and not tok.digit and 1 <= v <= 9:
                current += v
                last = "small"
            elif last == "hundred" and v < 100:
                current += v
                last = _kind(tok, v)
            else:
                if total == 0 and current < 100 and _range_ok(current, v):
                    k = j + 1
                    u = 1
                    if is_unit(k):
                        u = toks[k].cls[1]
                        k += 1
                    used += list(range(j, k))
                    return {"start": i, "end": k, "value": v * u, "low": current * u,
                            "high": v * u, "top": u if u > 1 else None, "used": used}
                break
            used.append(j)
            j += 1
            continue
        if t == "half":
            if current is None and total == 0:
                k = j + 1
                if cls(k) == ("a",):
                    k += 1
                if is_unit(k, allow_k=False):
                    current, last = 0.5, "frac"
                    used += list(range(j, k))
                    j = k
                    continue
            break
        if t == "and":
            # "one and a half lakh", "one and half thousand"
            if current is not None and last in ("small", "digit", "tens"):
                k = j + 1
                if cls(k) == ("a",):
                    k += 1
                if cls(k) == ("half",):
                    current += 0.5
                    last = "frac"
                    used += list(range(j, k + 1))
                    j = k + 1
                    continue
            # "one hundred and fifty", "two lakh and fifty thousand"
            if last in ("hundred", "big") and cls(j + 1) and cls(j + 1)[0] in ("num", "a"):
                used.append(j)
                j += 1
                continue
            break
        if t == "unit":
            u = c[1]
            if current is None and (used or toks[j].norm in _NEEDS_NUM):
                break
            if u == 100:
                if last == "hundred" or (current is not None and current >= 100):
                    break
                current = (current if current is not None else 1) * 100
                last = "hundred"
            else:
                if last_big is not None and u >= last_big:
                    break
                total += (current if current is not None else 1) * u
                current = None
                last = "big"
                last_big = u
                top = top or u
            used.append(j)
            j += 1
            continue
        break
    # a trailing "and" is not part of the number
    while used and toks[used[-1]].cls == ("and",):
        used.pop()
        j -= 1
    if not used:
        return None
    if top is None and last == "hundred":
        top = 100
    value = total + (current or 0)
    return {"start": i, "end": j, "value": value, "low": None, "high": None,
            "top": top, "used": used}


def _is_filler(toks: list, p: dict) -> bool:
    """A lone "one" ("one more time") or bare unit ("lakh of problems") is not an amount."""
    if p["end"] - p["start"] != 1 or toks[p["start"]].digit or len(toks) == 1:
        return False
    tok = toks[p["start"]]
    nxt = toks[p["end"]].norm if p["end"] < len(toks) else ""
    if tok.norm == "one":
        return not (nxt in _CURW or nxt in _TIMEW or nxt in _MONTHW or nxt in _PCTW)
    if tok.cls and tok.cls[0] == "unit":  # bare "lakh" counts only as "lakh rupees"
        return not (nxt in _CURW or nxt in _PCTW)
    return False


def _phrases(toks: list) -> list:
    out = []
    i = 0
    n = len(toks)
    while i < n:
        c = toks[i].cls
        if c is None or c[0] in ("conn", "and"):
            i += 1
            continue
        p = _parse_at(toks, i)
        if p is None:
            i += 1
            continue
        e = p["end"]
        # "five to six thousand", "4 or 5 thousand", "4000 - 5000"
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


def _to_int(v) -> int:
    return int(v + 0.5) if v >= 0 else -int(-v + 0.5)


_OWN = {"own", "owned", "mine", "ours", "self", "apni", "apna", "khud", "myself"}
_NEG = {"no", "none", "nothing", "nil", "not", "dont", "never", "nahi", "nahin", "nope", "zero"}
_HALF = {"half"}
_ALL = {"all", "everything", "full", "entire", "whole", "fully", "entirely", "completely"}
_SPECIAL_FILL = {"is", "it", "its", "the", "a", "an", "my", "i", "have", "pay", "rent", "emi",
                 "loan", "loans", "any", "there", "do", "we", "our", "of"}


def _remainder(toks: list, drop: set) -> str:
    s = " ".join(t.orig for k, t in enumerate(toks) if k not in drop)
    s = re.sub(r"\s+([,.!?])", r"\1", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip(" ,.!?-")


def _phrase_drop(toks: list, p: dict, kind: str) -> set:
    drop = set(range(p["start"], p["end"]))
    k = p["start"] - 1
    while k >= 0 and (toks[k].norm in _CURW or toks[k].norm in _HEDGE):
        drop.add(k)
        k -= 1
    k = p["end"]
    timeish = False
    while k < len(toks):
        w = toks[k].norm
        if w in _CURW or w in _PCTW or w in _MONTHW or w in _TIMEW:
            timeish = timeish or w in _TIMEW
            drop.add(k)
        elif w in _RATEW and k + 1 < len(toks) and toks[k + 1].norm in _MONTHW:
            drop.add(k)
        else:
            break
        k += 1
    # "for ten years", "since 2015": the lead word belongs to the number
    k = min(drop) - 1
    if k >= 0 and toks[k].norm in _LEADW and (timeish or kind == "years"):
        drop.add(k)
    return drop


def _find_frame(toks: list) -> set:
    """Share question frame: "out of 100", "of every hundred", "per hundred", "in 100"."""
    norms = [t.norm for t in toks]
    for k, w in enumerate(norms):
        c = toks[k].cls
        if not (c and c[1:] and c[1] == 100):
            continue
        frame = {k}
        m = k - 1
        while m >= 0 and norms[m] in {"out", "of", "every", "per", "in", "from", "a", "each"}:
            frame.add(m)
            m -= 1
        if any(norms[m] in {"out", "of", "every", "per", "in", "from"} for m in frame):
            return frame
    return set()


def parse_amount(text: str, kind: str = "rupees") -> dict | None:
    """Find the amount in an en-IN transcript. Same contract as numbers_hi.parse_amount."""
    if not text or not text.strip():
        return None
    raw = text.strip()
    toks = _tokenize(raw)
    if not toks:
        return None
    norms = [t.norm for t in toks]
    frame = set()
    if kind == "share":
        frame = _find_frame(toks)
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
        low = _to_int(p["low"]) if p["low"] is not None else None
        high = _to_int(p["high"]) if p["high"] is not None else None
        if kind == "years":
            nxt = toks[p["end"]].norm if p["end"] < len(toks) else ""
            if nxt in ("decade", "decades"):
                value *= 10
            elif 1950 <= value <= datetime.date.today().year and low is None:
                value = datetime.date.today().year - value  # "since 2015"
        used = [toks[k] for k in p["used"]]
        flags = []
        if low is not None:
            flags.append("range")
        if any(t.digit for t in used):
            flags.append("digits")
        conf = 0.95 if "digits" in flags else 0.9
        if "range" in flags:
            conf = 0.6
        if any(t.cls in (("half",), ("and",)) for t in used):
            conf -= 0.05
        return {"value": value, "raw_text": raw, "confidence": round(conf, 2), "flags": flags,
                "low": low, "high": high,
                "remainder": _remainder(toks, _phrase_drop(toks, p, kind) | frame)}

    def special(value, flag, words):
        drop = {k for k, w in enumerate(norms) if w in words or w in _SPECIAL_FILL} | frame
        return {"value": value, "raw_text": raw, "confidence": 0.9,
                "flags": [flag] if flag else [], "low": None, "high": None,
                "remainder": _remainder(toks, drop)}

    if kind == "rent" and any(w in _OWN for w in norms):
        return special(0, "own", _OWN)
    if kind == "rent" and any(w in _NEG for w in norms):
        return special(0, "own", _NEG)
    if kind == "emi" and any(w in _NEG for w in norms):
        return special(0, "none", _NEG)
    if kind == "years" and any(w in ("decade", "decades") for w in norms):
        return {"value": 10, "raw_text": raw, "confidence": 0.8, "flags": [], "low": None,
                "high": None, "remainder": _remainder(
                    toks, {k for k, w in enumerate(norms) if w in ("a", "decade", "decades",
                                                                  "for", "since", "over")})}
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


def _below_100(n: int) -> str:
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return _TENS[tens * 10] + ("-" + _ONES[ones] if ones else "")


def to_words(n: int) -> str:
    """Indian English: 150000 -> "one lakh fifty thousand", 56700 -> "fifty-six thousand seven hundred"."""
    n = int(n)
    if n < 0:
        return "minus " + to_words(-n)
    if n == 0:
        return "zero"
    parts = []
    crore, n = divmod(n, 10_000_000)
    if crore:
        parts.append(to_words(crore) + " crore")
    lakh, n = divmod(n, 100_000)
    if lakh:
        parts.append(_below_100(lakh) + " lakh")
    thousand, n = divmod(n, 1000)
    if thousand:
        parts.append(_below_100(thousand) + " thousand")
    hundred, n = divmod(n, 100)
    if hundred:
        parts.append(_ONES[hundred] + " hundred")
    if n:
        parts.append(_below_100(n))
    return " ".join(parts)


_YES = {"yes", "yeah", "yea", "yep", "yup", "ya", "correct", "right", "ok", "okay", "okk", "sure",
        "send", "haan", "han", "haa", "ji", "fine", "absolutely", "exactly", "perfect", "true",
        "confirm", "confirmed", "definitely", "alright"}
_NO = {"no", "nope", "nah", "wrong", "incorrect", "dont", "not", "nahi", "nahin", "never",
       "cancel", "false"}
_UNSURE = (("dont", "know"), ("not", "sure"), ("no", "idea"))


def yes_no(text: str) -> str | None:
    """'yes' | 'no' | None. 'no' wins when both appear; whole words only."""
    if not text:
        return None
    words = [_norm(w) for w in re.split(r"[\s,.!?;:]+", text)]
    words = [w for w in words if w]
    # "I don't know" / "not sure" is neither
    k = 0
    cleaned = []
    while k < len(words):
        if k + 1 < len(words) and (words[k], words[k + 1]) in _UNSURE:
            k += 2
            continue
        cleaned.append(words[k])
        k += 1
    found_yes = any(w in _YES for w in cleaned) or any(
        a == "go" and b == "ahead" for a, b in zip(cleaned, cleaned[1:]))
    found_no = any(w in _NO for w in cleaned)
    if found_no:
        return "no"
    if found_yes:
        return "yes"
    return None
