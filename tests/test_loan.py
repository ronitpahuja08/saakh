from app import loan


def test_check_case_50000():
    r = loan.compute(50000, 0.24)
    assert r["emi"] == 4728
    assert r["total"] == 56736
    assert r["per_day"] == 155
    assert r["spoken_total"] == 56700
    assert r["spoken_per_day"] == 155
    assert r["months"] == 12 and r["principal"] == 50000 and r["annual_rate"] == 0.24


def test_default_rate_from_env(monkeypatch):
    monkeypatch.delenv("LOAN_ANNUAL_RATE", raising=False)
    assert loan.compute(50000)["emi"] == 4728
    monkeypatch.setenv("LOAN_ANNUAL_RATE", "0.12")
    assert loan.compute(50000)["annual_rate"] == 0.12
    monkeypatch.setenv("LOAN_ANNUAL_RATE", "junk")
    assert loan.annual_rate() == 0.24


def test_missing_or_bad_principal():
    assert loan.compute(None) is None
    assert loan.compute(0) is None
    assert loan.compute(-5) is None
    assert loan.compute("abc") is None


def test_rounding_steps():
    r = loan.compute(200000, 0.24)
    assert r["spoken_total"] % 100 == 0
    assert r["spoken_per_day"] % 5 == 0
    assert abs(r["spoken_total"] - r["total"]) <= 50


def test_zero_rate():
    r = loan.compute(12000, 0.0)
    assert r["emi"] == 1000 and r["total"] == 12000
