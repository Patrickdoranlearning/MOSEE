"""
Phase 2.5 — growth-measurement fixes.

Pins:
  (a) asymmetric consistency: acceleration is NOT penalized (scores like a stable
      series); deceleration IS penalized.
  (b) regression-slope CAGR is used and is robust to a noisy endpoint.
  (c) per-share / dilution-adjusted growth: a diluter's per-share growth is below
      its total growth.
"""

import pandas as pd
import pytest

from MOSEE.fundamental_analysis.growth_metrics import (
    calculate_sales_cagr,
    calculate_regression_cagr,
    calculate_per_share_growth,
)


def _series(values, start_year=2015):
    idx = pd.to_datetime([f"{start_year + i}-12-31" for i in range(len(values))])
    return pd.Series(values, index=idx, dtype=float)


# ---------------------------------------------------------------------------
# (a) Asymmetric consistency
# ---------------------------------------------------------------------------

def test_stable_growth_is_fully_consistent():
    stable = _series([100, 110, 121, 133.1, 146.41])  # constant 10% YoY
    _, details = calculate_sales_cagr(stable)
    assert details["growth_consistency"] == pytest.approx(1.0, abs=1e-9)


def test_acceleration_is_not_penalized():
    stable = _series([100, 110, 121, 133.1, 146.41])
    accelerating = _series([100, 105, 116, 132, 155])  # YoY rising each year
    _, stable_d = calculate_sales_cagr(stable)
    _, accel_d = calculate_sales_cagr(accelerating)
    # An accelerating grower scores AS consistent as a stable one — the old
    # symmetric CV would have punished it for growing faster.
    assert accel_d["growth_consistency"] == pytest.approx(stable_d["growth_consistency"], abs=1e-9)
    assert accel_d["growth_consistency"] == pytest.approx(1.0, abs=1e-9)


def test_deceleration_is_penalized():
    decelerating = _series([100, 130, 150, 162, 168])  # YoY: .30 .154 .08 .037
    accelerating = _series([100, 105, 116, 132, 155])
    _, decel_d = calculate_sales_cagr(decelerating)
    _, accel_d = calculate_sales_cagr(accelerating)
    assert decel_d["growth_consistency"] < accel_d["growth_consistency"]
    assert decel_d["growth_consistency"] < 0.8


# ---------------------------------------------------------------------------
# (b) Regression-slope CAGR
# ---------------------------------------------------------------------------

def test_regression_cagr_used_and_recorded():
    rev = _series([100, 110, 121, 133.1, 146.41])
    cagr, details = calculate_sales_cagr(rev)
    assert "regression_cagr" in details and "endpoint_cagr" in details
    assert cagr == pytest.approx(details["regression_cagr"])
    # a clean 10% compounder → ~10% regression CAGR
    assert cagr == pytest.approx(0.10, abs=0.005)


def test_regression_cagr_robust_to_noisy_endpoint():
    # Steady 10% trend, but a depressed final year. Endpoint CAGR collapses;
    # the regression CAGR still reflects the durable trend.
    clean = [100, 110, 121, 133.1, 146.4, 161.1]
    noisy = clean[:-1] + [120.0]  # last year slumps
    endpoint = calculate_regression_cagr  # sanity: function importable
    _, clean_d = calculate_sales_cagr(_series(clean))
    _, noisy_d = calculate_sales_cagr(_series(noisy))
    # regression CAGR degrades but stays well above the endpoint CAGR of the noisy series
    assert noisy_d["regression_cagr"] > noisy_d["endpoint_cagr"]
    assert noisy_d["regression_cagr"] > 0.03


# ---------------------------------------------------------------------------
# (c) Per-share / dilution-adjusted growth
# ---------------------------------------------------------------------------

def test_diluter_per_share_growth_below_total_growth():
    revenue = _series([100, 110, 121, 133.1, 146.41])   # ~10% total growth
    shares = _series([100, 110, 121, 133.1, 146.41])    # shares grow in lockstep
    total_cagr, _ = calculate_sales_cagr(revenue)
    per_share_cagr, details = calculate_per_share_growth(revenue, shares)
    assert per_share_cagr < total_cagr
    # per-share is flat (all growth came from issuing shares)
    assert per_share_cagr == pytest.approx(0.0, abs=0.01)


def test_buyback_per_share_growth_above_total_growth():
    revenue = _series([100, 105, 110, 115, 120])        # modest total growth
    shares = _series([100, 96, 92, 88, 84])             # shrinking share count
    total_cagr, _ = calculate_sales_cagr(revenue)
    per_share_cagr, _ = calculate_per_share_growth(revenue, shares)
    assert per_share_cagr > total_cagr


def test_per_share_growth_insufficient_data_is_zero_not_crash():
    cagr, details = calculate_per_share_growth(pd.Series(dtype=float), pd.Series(dtype=float))
    assert cagr == 0.0
    assert "error" in details
