"""
Tests for MOSEE/capitulation.py

The load-bearing tests here are the CURRENCY ones. The historic-multiple band
mixes a trading-currency price series with USD-converted statements, and getting
that wrong reproduces the "Market MoS both-sides-same-currency" bug — silently,
and only for non-USD reporters, which is the entire target population.

Enterprise value is a SUM, so a constant factor does NOT cancel out of it the way
it cancels out of a ratio. The FX-invariance test therefore uses a fixture with
MATERIAL NET DEBT: without it the test would pass on the ratio alone and prove
nothing about the sum.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from MOSEE.capitulation import (  # noqa: E402
    calculate_capitulation_metrics,
    drawdown_from_high,
    equity_value_decline,
    historic_multiple_band,
    CURRENCY_MISMATCH_REASON,
)


def _monthly(start_year, prices):
    """One point per month starting in January of start_year."""
    out = []
    y, m = start_year, 1
    for p in prices:
        out.append({"date": f"{y:04d}-{m:02d}", "price": p})
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


def _yearly(start_year, values):
    return [{"year": start_year + i, "value": v} for i, v in enumerate(values)]


# --- degenerate input ------------------------------------------------------

@pytest.mark.parametrize("bad", [None, [], "nonsense", [{"bad": 1}],
                                 [{"date": "2020-01", "price": None}],
                                 [{"date": "2020-01", "price": float("nan")}]])
def test_drawdown_degenerate_returns_none(bad):
    value, detail = drawdown_from_high(bad)
    assert value is None


def test_drawdown_requires_minimum_history():
    value, _ = drawdown_from_high(_monthly(2024, [100] * 6))
    assert value is None


def test_zero_and_negative_prices_dropped():
    series = _monthly(2020, [100] * 12 + [0, -5] + [50] * 12)
    value, detail = drawdown_from_high(series)
    assert value is not None
    assert detail["low_price"] == 50


# --- the measurement itself ------------------------------------------------

def test_drawdown_basic():
    series = _monthly(2020, [50] * 6 + [100] * 6 + [40] * 12)
    value, detail = drawdown_from_high(series)
    assert value == pytest.approx(0.60)
    assert detail["high_price"] == 100
    assert detail["last_price"] == 40
    assert detail["window_years"] == pytest.approx(1.9, abs=0.2)


def test_window_is_reported_with_the_number():
    """A drawdown without its window is an anecdote, not a measurement."""
    series = _monthly(2015, [100] * 120 + [30] * 12)
    _, detail = drawdown_from_high(series)
    assert detail["window_years"] is not None
    assert detail["window_years"] > 10


def test_months_since_peak():
    series = _monthly(2020, [100] * 12 + [50] * 24)
    _, detail = drawdown_from_high(series)
    assert detail["months_since_peak"] == pytest.approx(24, abs=1)


def test_price_range_position():
    series = _monthly(2020, [100] * 12 + [50] * 12 + [75] * 12)
    _, detail = drawdown_from_high(series)
    assert detail["price_range_position"] == pytest.approx(0.5, abs=0.01)


# --- FX: price-only ratios must be exactly invariant ----------------------

def test_drawdown_is_fx_invariant():
    """
    Both sides of the ratio come from the same series, so any constant scaling —
    an FX rate, a minor-unit divisor — cancels EXACTLY.
    """
    base = _monthly(2020, [100] * 12 + [40] * 12)
    for factor in (0.0067, 0.85, 1.0, 150.0):
        scaled = [{"date": r["date"], "price": r["price"] * factor} for r in base]
        assert drawdown_from_high(scaled)[0] == pytest.approx(
            drawdown_from_high(base)[0], abs=1e-12)


def test_equity_value_decline_accounts_for_share_count():
    prices = _monthly(2020, [100] * 12 + [50] * 12)
    # Share count halves via buybacks: market cap falls less than the price.
    shares = _yearly(2020, [1000, 500])
    decline = equity_value_decline(prices, shares)
    assert decline == pytest.approx(0.75, abs=0.01)


def test_equity_value_decline_falls_back_without_share_history():
    prices = _monthly(2020, [100] * 12 + [50] * 12)
    assert equity_value_decline(prices, None) == pytest.approx(0.50, abs=0.01)


# --- the historic multiple band: the currency contract --------------------

def _band_fixture(rate):
    """
    A non-USD reporter with MATERIAL NET DEBT. Statements arrive already
    multiplied by `rate` (as analysis_runner does); prices never are.
    """
    prices = _monthly(2016, [100] * 108 + [40] * 12)
    # RAW counts: convert_dataframe_to_usd exempts share rows from FX scaling, so
    # this is what the pipeline actually hands the band. Pre-scaling them here
    # would make the test mirror the old bug and pass over a live defect.
    shares = [{"year": y, "value": 1000} for y in range(2016, 2026)]
    income = {
        "net_income": [{"year": y, "value": 10000 * rate} for y in range(2016, 2026)],
        "ebit": [{"year": y, "value": 15000 * rate} for y in range(2016, 2026)],
    }
    balance = {
        # Net debt of 80,000 in reporting currency — comparable to the equity
        # value, so a mis-scaled sum cannot hide.
        "total_debt": [{"year": y, "value": 100000 * rate} for y in range(2016, 2026)],
        "cash_and_equivalents": [{"year": y, "value": 20000 * rate} for y in range(2016, 2026)],
    }
    return prices, shares, income, balance


def test_band_is_fx_invariant_including_the_EV_SUM():
    """
    THE test. EV = market cap + net debt is a SUM: a constant factor does not
    cancel out of it the way it cancels out of a ratio. If the implementation
    left prices in trading currency while debt stayed in USD, this fails for
    every rate except 1.0.
    """
    results = []
    for rate in (0.0067, 0.85, 1.0, 1.35):
        prices, shares, income, balance = _band_fixture(rate)
        results.append(historic_multiple_band(
            prices, shares, income, balance, rate, "EUR", "EUR"))

    for key in ("pe_median", "pe_current", "ev_ebit_median", "ev_ebit_current"):
        values = [r[key] for r in results]
        assert all(v is not None for v in values), f"{key} unavailable: {results[0]}"
        for v in values[1:]:
            assert v == pytest.approx(values[0], rel=1e-9), (
                f"{key} moved with the FX rate: {values} — currency spaces are mixed")


def test_band_refuses_on_currency_mismatch():
    """An ADR: trades USD, reports EUR. No historical FX series exists and one
    must never be approximated with a current rate."""
    prices, shares, income, balance = _band_fixture(1.1)
    band = historic_multiple_band(prices, shares, income, balance, 1.1, "USD", "EUR")
    assert band["reason"] == CURRENCY_MISMATCH_REASON
    assert band["pe_median"] is None
    assert band["ev_ebit_median"] is None


def test_band_drops_years_missing_debt_or_cash_never_backfills():
    """
    EV needs cash PER YEAR. Reusing today's cash for a past year is silently
    wrong precisely when cash is moving — the capitulation case.
    """
    prices, shares, income, balance = _band_fixture(1.0)
    balance["cash_and_equivalents"] = balance["cash_and_equivalents"][:3]
    band = historic_multiple_band(prices, shares, income, balance, 1.0, "EUR", "EUR")
    assert any("dropped from the EV band" in n for n in band["notes"])


def test_band_requires_minimum_paired_years():
    prices = _monthly(2023, [100] * 24)
    shares = [{"year": 2023, "value": 1000}]
    income = {"net_income": [{"year": 2023, "value": 100}], "ebit": [{"year": 2023, "value": 150}]}
    band = historic_multiple_band(prices, shares, income, {}, 1.0, "EUR", "EUR")
    assert band["pe_median"] is None
    assert band["reason"] == "insufficient_paired_years"


def test_band_excludes_loss_years_from_pe():
    """A loss year has no meaningful P/E. It is excluded, never scored as zero."""
    prices = _monthly(2016, [100] * 120)
    shares = [{"year": y, "value": 1000} for y in range(2016, 2026)]
    income = {
        "net_income": [{"year": y, "value": (-500 if y >= 2024 else 10000)}
                       for y in range(2016, 2026)],
        "ebit": [{"year": y, "value": 15000} for y in range(2016, 2026)],
    }
    band = historic_multiple_band(prices, shares, income, {}, 1.0, "EUR", "EUR")
    assert band["pe_median"] is not None
    assert band["pe_median"] > 0


def test_band_handles_missing_rate():
    prices, shares, income, balance = _band_fixture(1.0)
    for bad_rate in (None, 0, -1, float("nan")):
        band = historic_multiple_band(prices, shares, income, balance, bad_rate, "EUR", "EUR")
        assert band["reason"] == "reporting_rate_unavailable"


# --- the assembled read ----------------------------------------------------

def test_calculate_never_reads_usd_price_fields():
    """
    The 'current' side of every price ratio must come from the price series, not
    from metrics['current_price'] (USD). Changing those USD fields must move
    nothing.
    """
    prices, shares, income, balance = _band_fixture(1.1)
    metrics = {
        "price_history_monthly": prices,
        "historical_shares_outstanding": shares,
        "financial_statements": {"income_statement": income, "balance_sheet": balance},
        "stock_currency": "EUR", "reporting_currency": "EUR",
        "reporting_to_usd_rate": 1.1,
    }
    clean = calculate_capitulation_metrics(metrics).to_dict()
    polluted = dict(metrics)
    polluted["current_price"] = 12345.0
    polluted["market_cap"] = 9.9e12
    dirty = calculate_capitulation_metrics(polluted).to_dict()
    assert clean == dirty


def test_calculate_on_empty_metrics_is_all_none():
    r = calculate_capitulation_metrics({})
    assert r.drawdown_from_high is None
    assert r.historic_pe_median is None
    assert r.equity_value_decline is None


def test_share_counts_are_NOT_un_converted():
    """
    Regression pin for a defect that shipped green once.

    convert_dataframe_to_usd exempts share-count rows from FX multiplication, so
    shares reach this module AS REPORTED. An earlier version divided them by the
    rate as well — double-correcting, and putting the EV sum's equity term back
    into a different currency space from its debt term. The FX-invariance test
    above did not catch it, because its fixture pre-scaled the shares and so
    mirrored the very bug it was meant to detect.

    Here the shares are raw and the expected multiples are computed by hand.
    """
    prices = _monthly(2016, [100] * 120)
    shares = [{"year": y, "value": 1000} for y in range(2016, 2026)]
    rate = 0.0067  # JPY-shaped: a double-correction shows up as a ~150x error
    income = {
        "net_income": [{"year": y, "value": 10000 * rate} for y in range(2016, 2026)],
        "ebit": [{"year": y, "value": 15000 * rate} for y in range(2016, 2026)],
    }
    balance = {
        "total_debt": [{"year": y, "value": 100000 * rate} for y in range(2016, 2026)],
        "cash_and_equivalents": [{"year": y, "value": 20000 * rate} for y in range(2016, 2026)],
    }
    band = historic_multiple_band(prices, shares, income, balance, rate, "JPY", "JPY")
    # market cap = 100 x 1000 = 100,000; net income = 10,000 -> P/E 10
    assert band["pe_median"] == pytest.approx(10.0, rel=1e-9)
    # EV = 100,000 + 100,000 - 20,000 = 180,000; EBIT = 15,000 -> 12.0
    assert band["ev_ebit_median"] == pytest.approx(12.0, rel=1e-9)
