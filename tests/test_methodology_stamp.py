"""Every script that writes ratings must stamp its run: the website shows an
unstamped rating as "Old rules, awaiting refresh"."""

from pathlib import Path

from MOSEE.constants import METHODOLOGY_VERSION

ROOT = Path(__file__).parent.parent


def test_stamp_is_one_the_website_treats_as_current():
    assert METHODOLOGY_VERSION and not METHODOLOGY_VERSION.startswith("bagger")


def test_nightly_and_single_stock_runs_both_write_the_stamp():
    for script, text in (
        ("run_weekly_analysis.py", '"methodology": METHODOLOGY_VERSION'),
        ("run_on_demand.py", "'methodology': METHODOLOGY_VERSION"),
    ):
        assert text in (ROOT / "scripts" / script).read_text()
