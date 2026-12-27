"""PLAN-universe-coverage Phase 1 exit-criteria checks.

Proves, against the REAL universe CSV and the REAL filter code path:
  - the env in the production workflow resolves to exactly 8,392 tickers
  - an explicit env allow-list resolves to exactly the 1,037 it names, even in full mode
  - bare MOSEE_FULL=1 resolves to exactly 8,392 tickers (the whole CSV; the
    Russia exclusion is a guard, not a reducer — the CSV holds zero Russia rows)
  - explicit env allow-lists win over the full-market flag
No network, no DB.
"""
import re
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

WORKFLOW = Path(__file__).parent.parent / ".github" / "workflows" / "market-refresh.yml"

# The filters production was pinned to before the full rollout (1,035 stocks then; Verisure
# and Standard Life joined them on 2026-12-27).
PINNED_COUNTRIES_ENV = "United States,United Kingdom,Canada,Germany,France,Japan,Australia"
PINNED_CAPS_ENV = "mega,large"


# The REAL filter implementation — shared with run_analysis, so these proofs
# can never drift from production behavior.
_apply = apply_universe_filters


def test_production_workflow_covers_the_whole_universe():
    text = WORKFLOW.read_text()
    env = {
        name: re.search(rf"{name}: .*\|\| '([^']*)'", text).group(1)
        for name in ("MOSEE_COUNTRIES", "MOSEE_CAPS")
    }
    countries, caps, _, _ = resolve_filters(
        full_market=False,
        countries_env=env["MOSEE_COUNTRIES"],
        caps_env=env["MOSEE_CAPS"],
    )
    assert len(_apply(pd.read_csv(CSV), countries, caps)) == 8392


def test_explicit_allow_list_resolves_to_only_its_stocks_even_in_full_mode():
    df = pd.read_csv(CSV)
    countries, caps, _, _ = resolve_filters(
        full_market=True,
        countries_env=PINNED_COUNTRIES_ENV,
        caps_env=PINNED_CAPS_ENV,
    )
    assert countries == PINNED_COUNTRIES_ENV.split(",")
    assert caps == ["mega", "large"]
    assert len(_apply(df, countries, caps)) == 1037


def test_bare_full_market_resolves_to_8392():
    df = pd.read_csv(CSV)
    countries, caps, _, _ = resolve_filters(
        full_market=True, countries_env=None, caps_env=None,
    )
    assert countries is None and caps is None
    assert len(_apply(df, countries, caps)) == 8392


def test_unset_not_full_keeps_legacy_defaults():
    df = pd.read_csv(CSV)
    countries, caps, _, _ = resolve_filters(
        full_market=False, countries_env=None, caps_env=None,
    )
    assert countries == DEFAULT_COUNTRIES
    assert caps == DEFAULT_CAP_SIZES
    assert len(_apply(df, countries, caps)) == 1037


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
