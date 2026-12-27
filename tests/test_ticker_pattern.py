import csv
import re
from pathlib import Path

import pytest

from MOSEE.constants import TICKER_PATTERN

ROOT = Path(__file__).parent.parent


def test_every_stock_in_the_universe_can_be_run_on_demand():
    with open(ROOT / 'data' / 'ticker_data_enhanced.csv', encoding='utf-8') as f:
        tickers = [row['ticker'] for row in csv.DictReader(f)]
    assert 'M&M.NS' in tickers and 'BOSCHLTD.NS' in tickers
    assert [t for t in tickers if not re.fullmatch(TICKER_PATTERN, t)] == []


@pytest.mark.parametrize('bad', ['', 'AA PL', 'AAPL;ls', '../etc', '-rf', 'AAPL\n', 'A' * 16])
def test_anything_else_is_refused(bad):
    assert not re.fullmatch(TICKER_PATTERN, bad)


def test_the_website_uses_the_same_rule():
    assert f'/^{TICKER_PATTERN}$/' in (ROOT / 'web/src/lib/ticker.ts').read_text()
