"""Units of the price series every valuation and the price warehouse are built on."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from MOSEE.data_retrieval import market_data  # noqa: E402


@pytest.fixture
def fetch(monkeypatch):
    def _fetch(closes, currency="USD", splits=None, shares=10, market_cap=None):
        frame = pd.DataFrame(
            {column: closes for column in ("Open", "High", "Low", "Close")},
            index=pd.date_range("2024-06-05", periods=len(closes)), dtype=float)
        frame["Stock Splits"] = splits or [0.0] * len(closes)
        monkeypatch.setattr(market_data, "rl_download_stock_data", lambda *a, **k: frame)
        monkeypatch.setattr(market_data, "rl_get_fast_info", lambda t: {
            "shares": shares, "currency": currency, "market_cap": market_cap})
        return market_data.get_stock_data("X", "2024-06-05", "2024-06-10")
    return _fetch


def test_prices_before_a_split_are_not_adjusted_twice(fetch):
    # Yahoo already returns NVDA's pre-split closes divided by its 10:1 split.
    data, _, _ = fetch([120.9, 121.8, 120.9], splits=[0, 0, 10])
    assert data["Close"].tolist() == [120.9, 121.8, 120.9]


@pytest.mark.parametrize("quoted,major,divisor", [
    ("KWF", "KWD", 1000), ("GBp", "GBP", 100), ("USD", "USD", 1)])
def test_minor_units_become_major_for_price_and_market_cap(fetch, quoted, major, divisor):
    data, market_cap, currency = fetch([776.0], currency=quoted)
    assert currency == major
    assert data["Close"].iloc[-1] == pytest.approx(776 / divisor)
    assert market_cap == pytest.approx(7760 / divisor)

    # Same answer when only Yahoo's own market cap is available.
    _, market_cap, _ = fetch([776.0], currency=quoted, shares=None, market_cap=7760)
    assert market_cap == pytest.approx(7760 / divisor)


@pytest.mark.parametrize("closes", [[770.0, 776.0, None], [770.0, 776.0, None, None]])
def test_a_blank_newest_price_does_not_lose_the_market_value(fetch, closes):
    # Yahoo often has the newest day's row before it has its price.
    data, market_cap, _ = fetch(closes, currency="GBp")
    assert market_cap == pytest.approx(77.6)
    assert market_cap == pytest.approx(10 * data["Close"].dropna().iloc[-1])  # the runner's price


def test_no_price_at_all_gives_no_market_value(fetch):
    assert pd.isna(fetch([None, None])[1])
