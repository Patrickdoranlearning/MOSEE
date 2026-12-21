"""One freak year must never set the P/E valuation (EXOR 2024, NELLY 2025)."""
import pytest

from MOSEE.analysis_runner import _current_eps

INCOME = {'common_income_latest': 175.0}


@pytest.mark.parametrize('pattern, expected', [
    ({'latest_is_outlier': True, 'normalized_earnings': 75.0}, 7.5),
    ({'latest_is_outlier': False, 'normalized_earnings': 75.0}, 17.5),
    ({'latest_is_outlier': True, 'normalized_earnings': -5.0}, 17.5),
    (None, 17.5),
])
def test_outlier_year_uses_normalized_earnings(pattern, expected):
    assert _current_eps(INCOME, 10, pattern) == expected


def test_unknown_income_stays_unknown_even_with_a_pattern():
    pattern = {'latest_is_outlier': True, 'normalized_earnings': 75.0}
    assert _current_eps({'common_income_latest': None}, 10, pattern) is None
