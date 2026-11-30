from __future__ import annotations

import datetime
import random

import pytest

from app.numbers_en import extract_amounts, parse_amount, to_words, yes_no


def val(text, kind="rupees"):
    r = parse_amount(text, kind)
    return None if r is None else r["value"]


@pytest.mark.parametrize("text,expected", [
    ("5000", 5000), ("5,000", 5000), ("Rs 5000", 5000), ("Rs.5000", 5000), ("rs5000", 5000),
    ("₹5,000", 5000), ("Rs 5,000/-", 5000), ("5k", 5000), ("5 thousand", 5000),
    ("five thousand", 5000), ("fifty thousand rupees", 50000), ("1.5 lakh", 150000),
    ("one and a half lakh", 150000), ("one and half lakh", 150000),
    ("two and a half thousand", 2500), ("2 lakh 50 thousand", 250000),
    ("one lakh fifty thousand", 150000), ("a lakh", 100000), ("half a lakh", 50000),
    ("twelve hundred", 1200), ("fifteen hundred", 1500), ("one crore", 10000000),
    ("1,50,000", 150000), ("150000", 150000), ("around eight thousand", 8000),
    ("about 5000 rupees", 5000), ("one hundred fifty thousand", 150000),
    ("1.5 million", 1500000), ("fifty-six thousand seven hundred", 56700),
    ("fifty six thousand seven hundred", 56700), ("one hundred and fifty", 150),
    ("two lakh and fifty thousand", 250000), ("twenty five thousand", 25000),
    ("5000 per month", 5000), ("3 lakhs", 300000), ("2 lacs", 200000), ("a thousand rupees", 1000),
    ("forty", 40), ("fourty thousand", 40000), ("zero", 0), ("hundred rupees", 100),
])
def test_forms(text, expected):
    assert val(text) == expected


@pytest.mark.parametrize("text,low,high", [
    ("five to six thousand", 5000, 6000), ("5-6 thousand", 5000, 6000),
    ("4 or 5 thousand", 4000, 5000), ("4000 to 5000", 4000, 5000),
    ("five six thousand", 5000, 6000), ("ten to twelve thousand", 10000, 12000),
])
def test_ranges(text, low, high):
    r = parse_amount(text)
    assert (r["low"], r["high"], r["value"]) == (low, high, high)
    assert "range" in r["flags"]


@pytest.mark.parametrize("text", ["fifty thousand", "twenty five thousand", "one hundred fifty"])
def test_compound_is_not_range(text):
    assert "range" not in parse_amount(text)["flags"]


def test_flags_and_raw_text():
    r = parse_amount("Rs 5000 please")
    assert "digits" in r["flags"] and r["raw_text"] == "Rs 5000 please"
    assert parse_amount("five thousand")["flags"] == []


def test_sentence_purpose():
    r = parse_amount("I need fifty thousand rupees for buying stock")
    assert r["value"] == 50000
    assert "buying stock" in r["remainder"]
    assert "rupees" not in r["remainder"] and "fifty" not in r["remainder"]


@pytest.mark.parametrize("text", ["It is a grocery shop running for ten years",
                                  "grocery shop for ten years"])
def test_sentence_years(text):
    r = parse_amount(text, "years")
    assert r["value"] == 10
    assert "grocery shop" in r["remainder"] and "years" not in r["remainder"]


def test_years_since():
    assert val("since 2015", "years") == datetime.date.today().year - 2015
    assert val("a decade", "years") == 10
    assert val("two decades", "years") == 20
    assert val("one year", "years") == 1


@pytest.mark.parametrize("text", ["own", "owned", "my own", "it's mine", "no rent", "It is my own shop"])
def test_rent_own(text):
    r = parse_amount(text, "rent")
    assert r["value"] == 0 and r["flags"] == ["own"]


def test_rent_amount():
    assert val("eight thousand a month", "rent") == 8000


@pytest.mark.parametrize("text", ["no", "none", "nothing", "no EMI", "no loan", "No, I don't have any"])
def test_emi_none(text):
    r = parse_amount(text, "emi")
    assert r["value"] == 0 and r["flags"] == ["none"]


def test_emi_with_amount():
    r = parse_amount("yes, two thousand", "emi")
    assert r["value"] == 2000 and "none" not in r["flags"]


@pytest.mark.parametrize("text,expected", [
    ("sixty", 60), ("60 rupees", 60), ("60 out of 100", 60), ("sixty percent", 60), ("60%", 60),
    ("half", 50), ("all", 100), ("out of hundred, sixty", 60),
    ("of every hundred rupees, sixty", 60), ("a hundred percent", 100),
])
def test_share(text, expected):
    assert val(text, "share") == expected


def test_article_and_homophones():
    assert parse_amount("one more time") is None
    assert parse_amount("I want to pay for it") is None
    assert parse_amount("a shop for my family too") is None
    assert val("one") == 1


@pytest.mark.parametrize("text", ["", "   ", "hello there", "what?", "!!!", None, "lakh of problems"])
def test_garbage_returns_none(text):
    assert parse_amount(text) is None


def test_extract_amounts():
    assert extract_amounts("received 50 rupees, then 120 rupees, then one hundred fifty") == [50, 120, 150]
    assert extract_amounts("received fifty rupees and a hundred rupees") == [50, 100]
    assert extract_amounts("nothing here") == []


@pytest.mark.parametrize("n,words", [
    (0, "zero"), (7, "seven"), (56, "fifty-six"), (105, "one hundred five"),
    (5000, "five thousand"), (56700, "fifty-six thousand seven hundred"),
    (150000, "one lakh fifty thousand"), (4728, "four thousand seven hundred twenty-eight"),
    (10000000, "one crore"),
])
def test_to_words(n, words):
    assert to_words(n) == words


def test_round_trip_sample():
    rng = random.Random(7)
    sample = list(range(0, 1001)) + [rng.randint(0, 999_999_999) for _ in range(3000)]
    sample += [10**k for k in range(9)] + [10**k - 1 for k in range(1, 10)]
    bad = [n for n in sample if val(to_words(n)) != n]
    assert bad == []


@pytest.mark.parametrize("text,expected", [
    ("yes", "yes"), ("Yeah", "yes"), ("yep", "yes"), ("correct", "yes"), ("that's right", "yes"),
    ("ok", "yes"), ("Okay", "yes"), ("sure", "yes"), ("send it", "yes"), ("go ahead", "yes"),
    ("haan", "yes"), ("ji", "yes"),
    ("no", "no"), ("nope", "no"), ("wrong", "no"), ("incorrect", "no"), ("not right", "no"),
    ("don't send", "no"), ("nahi", "no"), ("yes no", "no"), ("No, that's wrong", "no"),
    ("I know", None), ("note this", None), ("", None), ("hmm", None), ("I don't know", None),
])
def test_yes_no(text, expected):
    assert yes_no(text) == expected
