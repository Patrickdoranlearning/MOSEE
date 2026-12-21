from unittest.mock import Mock

import pandas as pd
import pytest

from MOSEE.analysis_runner import _to_common
from MOSEE.data_retrieval.fundamental_data import get_shares_outstanding
from MOSEE.financial_history import HISTORY_SOURCE
from MOSEE.scoring.quality_capitulation import calculate_quality_capitulation
from scripts import bootstrap_warehouse as bootstrap


@pytest.mark.parametrize('net, common, expected', [(100, 80, 40), (0, 80, 50), (100, -1, -51), (None, 80, None)])
def test_normal_earnings_use_common_fraction(net, common, expected):
    assert _to_common(50, net, common) == expected
    assert _to_common(-50, 100, 80) == -40


@pytest.mark.parametrize('shares, implied, quoted, expected', [
    (100, 140, 55, 100), (None, 140, 55, 140), (0, 55, 140, 140), (None, None, 55, 55)])
def test_multiclass_shares(shares, implied, quoted, expected):
    assert get_shares_outstanding('X', dict(shares=shares, impliedSharesOutstanding=implied,
                                            sharesOutstanding=quoted)) == expected


def test_skipped_flags_are_visible_without_decline_evidence():
    score = calculate_quality_capitulation(dict(financial_statements={
        'income_statement': {'latest_year': 2025}, 'cash_flow': {'latest_year': 2025}}))
    assert score.red_flags == [f'{field} not tested: current figure missing'
                               for field in ('free cash flow', 'revenue', 'gross margin')]
    assert not score.structural_decline_evidence


def test_bootstrap_seed_is_untrusted(monkeypatch):
    db = Mock()
    db.save_financial_history.return_value = 1
    monkeypatch.setattr(bootstrap, 'resolve_cik', lambda _: 1)
    monkeypatch.setattr(bootstrap, 'edgar_get_financials', lambda _: dict(
        financials=pd.DataFrame({pd.Timestamp('2025-12-31'): {'Revenue': 8}})))
    bootstrap.bootstrap_ticker('X', 'USD', db)
    assert db.save_financial_history.call_args.kwargs['source'] != HISTORY_SOURCE
