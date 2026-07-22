"""PLAN-universe-coverage Phase 1 exit-criteria checks.

Proves, against the REAL universe CSV and the REAL filter code path:
  - the pinned production env (cron/default-dispatch) resolves to exactly 1,035 tickers
  - bare MOSEE_FULL=1 resolves to exactly 7,049 tickers (the whole CSV; the
    Russia exclusion is a guard, not a reducer — the CSV holds zero Russia rows)
  - explicit env allow-lists win over the full-market flag
No network, no DB.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.run_weekly_analysis import (  # noqa: E402
    DEFAULT_CAP_SIZES,
    DEFAULT_COUNTRIES,
    apply_universe_filters,
    resolve_filters,
)

CSV = Path(__file__).parent.parent / "data" / "ticker_data_enhanced.csv"

# The workflow's pinned values, verbatim from .github/workflows/weekly-analysis.yml
PINNED_COUNTRIES_ENV = "United States,United Kingdom,Canada,Germany,France,Japan,Australia"
PINNED_CAPS_ENV = "mega,large"


# The REAL filter implementation — shared with run_analysis, so these proofs
# can never drift from production behavior.
_apply = apply_universe_filters


def test_pinned_production_env_resolves_to_1035():
    df = pd.read_csv(CSV)
    countries, caps, _, _ = resolve_filters(
        full_market=True,  # the cron sets MOSEE_FULL=1 — the pin must still win
        countries_env=PINNED_COUNTRIES_ENV,
        caps_env=PINNED_CAPS_ENV,
    )
    assert countries == PINNED_COUNTRIES_ENV.split(",")
    assert caps == ["mega", "large"]
    assert len(_apply(df, countries, caps)) == 1035


def test_bare_full_market_resolves_to_7049():
    df = pd.read_csv(CSV)
    countries, caps, _, _ = resolve_filters(
        full_market=True, countries_env=None, caps_env=None,
    )
    assert countries is None and caps is None
    assert len(_apply(df, countries, caps)) == 7049


def test_unset_not_full_keeps_legacy_defaults():
    df = pd.read_csv(CSV)
    countries, caps, _, _ = resolve_filters(
        full_market=False, countries_env=None, caps_env=None,
    )
    assert countries == DEFAULT_COUNTRIES
    assert caps == DEFAULT_CAP_SIZES
    assert len(_apply(df, countries, caps)) == 1035


def test_explicit_all_lifts_filters_without_full_flag():
    countries, caps, _, _ = resolve_filters(
        full_market=False, countries_env="all", caps_env="ALL",
    )
    assert countries is None and caps is None


def test_explicit_list_wins_over_full_flag():
    countries, caps, _, _ = resolve_filters(
        full_market=True, countries_env="Ireland", caps_env="small,extra_small",
    )
    assert countries == ["Ireland"]
    assert caps == ["small", "extra_small"]
