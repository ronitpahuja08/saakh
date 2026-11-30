from __future__ import annotations

import random

import pytest

from app.numbers_hi import extract_amounts, format_inr, parse_amount, to_hindi_words, yes_no


def val(text, kind="rupees"):
    r = parse_amount(text, kind)
    return None if r is None else r["value"]


# --- PRD 7.4 table, every row ------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("5000", 5000), ("5,000", 5000), ("₹5000", 5000),
    ("पाँच हज़ार", 5000), ("पांच हजार", 5000),
    ("paanch hazaar", 5000), ("panch hazar", 5000),
    ("ढाई हज़ार", 2500), ("dhai hazaar", 2500),
    ("डेढ़ लाख", 150000), ("dedh lakh", 150000),
    ("साढ़े तीन हज़ार", 3500), ("saadhe teen hazaar", 3500),
    ("सवा दो हज़ार", 2250),
    ("पौने दो लाख", 175000),
    ("पचास हज़ार", 50000),
])
def test_prd_table(text, expected):
    assert val(text) == expected


def test_prd_range():
    r = parse_amount("चार पाँच हज़ार")
    assert (r["low"], r["high"], r["value"]) == (4000, 5000, 5000)
    assert "range" in r["flags"]


def test_prd_share():
    assert val("साठ", "share") == 60


@pytest.mark.parametrize("text", ["अपनी", "खुद की", "अपनी है", "apni"])
def test_prd_rent_own(text):
    r = parse_amount(text, "rent")
    assert r["value"] == 0 and r["flags"] == ["own"]


@pytest.mark.parametrize("text", ["नहीं", "कोई नहीं", "नहीं है", "nahi"])
def test_prd_emi_none(text):
    r = parse_amount(text, "emi")
    assert r["value"] == 0 and r["flags"] == ["none"]


# --- more forms ----------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("५०००", 5000), ("₹1,50,000", 150000), ("50,000 रुपये", 50000), ("5000/-", 5000),
    ("5 हज़ार", 5000), ("50 hazar", 50000), ("1.5 लाख", 150000), ("2 lakh 50 hazar", 250000),
    ("एक लाख पचास हज़ार", 150000), ("छप्पन हज़ार सात सौ", 56700), ("तीन सौ पचास", 350),
    ("एक सौ पचास", 150), ("डेढ़ सौ", 150), ("ढाई सौ", 250), ("सवा सौ", 125),
    ("साढ़े सात सौ", 750), ("दो करोड़", 20000000), ("सौ", 100), ("हज़ार रुपये", 1000),
    ("पाँच हज़ार रुपये महीना", 5000), ("teen lakh", 300000), ("chhappan hazar", 56000),
    ("बीस पच्चीस हज़ार", 25000), ("साठ", 60), ("पैंतालीस", 45), ("पैंतालिस", 45),
    ("अड़तालीस", 48), ("अडतालीस", 48), ("निन्यानवे", 99),
])
def test_forms(text, expected):
    assert val(text) == expected


def test_range_with_se():
    r = parse_amount("चार से पाँच हज़ार")
    assert (r["low"], r["high"]) == (4000, 5000) and "range" in r["flags"]


@pytest.mark.parametrize("text", ["4-5 हज़ार", "4 se 5 hazar", "4 से 5 हज़ार", "चार-पाँच हज़ार", "4 - 5 हज़ार"])
def test_range_dash_and_se(text):
    r = parse_amount(text)
    assert (r["low"], r["high"], r["value"]) == (4000, 5000, 5000) and "range" in r["flags"]


def test_dash_suffix_not_range():
    assert parse_amount("5000/-")["flags"] == ["digits"]


def test_range_digits_se():
    r = parse_amount("4000 से 5000")
    assert (r["low"], r["high"]) == (4000, 5000)


@pytest.mark.parametrize("text", ["पचास हज़ार", "एक सौ पचास", "एक लाख पचास हज़ार"])
def test_compound_is_not_range(text):
    assert "range" not in parse_amount(text)["flags"]


def test_flags_digits_roman():
    assert "digits" in parse_amount("5000")["flags"]
    assert "roman" in parse_amount("paanch hazaar")["flags"]
    assert parse_amount("पाँच हज़ार")["flags"] == []


# --- in-sentence and remainder ------------------------------------------------

def test_sentence_loan_purpose():
    r = parse_amount("मुझे पचास हज़ार चाहिए माल भरने के लिए")
    assert r["value"] == 50000
    assert "माल भरने के लिए" in r["remainder"]
    assert "हज़ार" not in r["remainder"]
    assert r["raw_text"] == "मुझे पचास हज़ार चाहिए माल भरने के लिए"


def test_sentence_years_shop():
    r = parse_amount("किराने की दुकान है दस साल से", "years")
    assert r["value"] == 10
    assert r["remainder"].startswith("किराने की दुकान")
    assert "साल" not in r["remainder"] and "दस" not in r["remainder"]


def test_remainder_strips_currency():
    r = parse_amount("₹5000 रुपये किराया")
    assert r["value"] == 5000 and r["remainder"] == "किराया"


def test_years_range():
    r = parse_amount("चार पाँच साल", "years")
    assert (r["low"], r["high"]) == (4, 5)


def test_emi_with_amount():
    r = parse_amount("हाँ, दो हज़ार", "emi")
    assert r["value"] == 2000 and "none" not in r["flags"]


def test_rent_amount_beats_own():
    assert val("पाँच हज़ार", "rent") == 5000


@pytest.mark.parametrize("text,expected", [
    ("सौ में से साठ", 60), ("साठ रुपये नकद", 60), ("आधा", 50), ("आधे", 50),
    ("सब", 100), ("पूरा", 100), ("100 में से 70", 70),
])
def test_share(text, expected):
    assert val(text, "share") == expected


def test_ek_filler():
    assert parse_amount("एक बार फिर") is None
    assert val("एक") == 1
    assert val("एक लाख") == 100000
    assert val("एक साल", "years") == 1


@pytest.mark.parametrize("text", ["", "   ", "क्या बोल रहे हो", "hello there", "!!!", None])
def test_garbage_returns_none(text):
    assert parse_amount(text) is None


def test_extract_amounts():
    assert extract_amounts("पेटीएम पर पचास रुपये प्राप्त हुए, फिर 120 रुपये, फिर डेढ़ सौ") == [50, 120, 150]
    assert extract_amounts("कुछ नहीं") == []


# --- to_hindi_words and round trip ------------------------------------------

@pytest.mark.parametrize("n,words", [
    (0, "शून्य"), (5, "पाँच"), (99, "निन्यानवे"), (100, "एक सौ"), (155, "एक सौ पचपन"),
    (4728, "चार हज़ार सात सौ अट्ठाईस"), (5000, "पाँच हज़ार"), (56700, "छप्पन हज़ार सात सौ"),
    (150000, "एक लाख पचास हज़ार"), (20000000, "दो करोड़"),
    (999999999, "निन्यानवे करोड़ निन्यानवे लाख निन्यानवे हज़ार नौ सौ निन्यानवे"),
])
def test_to_hindi_words(n, words):
    assert to_hindi_words(n) == words


def test_round_trip_sample():
    rng = random.Random(42)
    sample = list(range(0, 1001)) + [rng.randint(0, 999_999_999) for _ in range(3000)]
    sample += [10**k for k in range(9)] + [10**k - 1 for k in range(1, 10)]  # max 99,99,99,999
    bad = [n for n in sample if val(to_hindi_words(n)) != n]
    assert bad == []


# --- format_inr ----------------------------------------------------------------

@pytest.mark.parametrize("n,s", [
    (0, "₹0"), (500, "₹500"), (5000, "₹5,000"), (150000, "₹1,50,000"),
    (12345678, "₹1,23,45,678"), (-4728, "-₹4,728"),
])
def test_format_inr(n, s):
    assert format_inr(n) == s


# --- yes_no --------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("हाँ", "yes"), ("हां जी", "yes"), ("जी", "yes"), ("सही है", "yes"), ("ठीक है", "yes"),
    ("बिल्कुल", "yes"), ("भेज दो", "yes"), ("haan", "yes"), ("yes", "yes"), ("OK", "yes"),
    ("नहीं", "no"), ("गलत", "no"), ("ना", "no"), ("nahi", "no"), ("no", "no"),
    ("जी नहीं", "no"), ("हाँ नहीं", "no"), ("सही है ना", "yes"),
    ("किराना", None), ("नाम", None), ("", None), ("पता नहीं क्या", "no"), ("उम्म", None),
])
def test_yes_no(text, expected):
    assert yes_no(text) == expected
