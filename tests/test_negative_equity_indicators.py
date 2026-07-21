"""
Phase 1.3 — negative/unknown equity honesty.

calculate_roe and calculate_debt_to_equity must return None (unknown), never a
fabricated 0.0 ROE or an inf D/E, when equity is <= 0 or unknown.
"""
import math

from MOSEE.fundamental_analysis.indicators import (
    calculate_roe,
    calculate_debt_to_equity,
)


def test_roe_none_when_equity_zero():
    assert calculate_roe(100.0, 0.0) is None


def test_roe_none_when_equity_negative():
    # Buyback-eroded negative equity — ROE is mathematically meaningless.
    assert calculate_roe(500.0, -1200.0) is None


def test_roe_none_when_equity_missing():
    assert calculate_roe(100.0, None) is None


def test_roe_none_when_net_income_missing():
    assert calculate_roe(None, 1000.0) is None


def test_roe_computed_when_equity_positive():
    assert calculate_roe(150.0, 1000.0) == 0.15


def test_debt_to_equity_none_when_equity_zero():
    # Was float('inf') before Phase 1.3 — that read as real "max leverage".
    assert calculate_debt_to_equity(500.0, 0.0) is None


def test_debt_to_equity_none_when_equity_negative():
    assert calculate_debt_to_equity(500.0, -300.0) is None


def test_debt_to_equity_none_when_debt_missing():
    assert calculate_debt_to_equity(None, 1000.0) is None


def test_debt_to_equity_computed_when_positive():
    assert calculate_debt_to_equity(400.0, 1000.0) == 0.4


# ---- quant-reviewer Condition 2: non-finite inputs treated as unknown ----

def test_roe_none_when_equity_nan():
    # NaN <= 0 is False — the finiteness guard must catch it, else ni/NaN = NaN
    # rides downstream into the book-value roe_multiple.
    assert calculate_roe(100.0, float('nan')) is None


def test_roe_none_when_net_income_nan():
    assert calculate_roe(float('nan'), 1000.0) is None


def test_debt_to_equity_none_when_equity_nan():
    assert calculate_debt_to_equity(400.0, float('nan')) is None


def test_debt_to_equity_none_when_debt_nan():
    assert calculate_debt_to_equity(float('nan'), 1000.0) is None
