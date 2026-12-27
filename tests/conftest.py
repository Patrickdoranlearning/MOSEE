"""Shared fixtures."""
import dataclasses

import pytest

from MOSEE import mosee_intelligence


@pytest.fixture
def good_company(monkeypatch):
    """Made-up metrics carry no quality data, and only grade C or better can be a
    buy. Tests about the other caps use this so that quality is never the reason."""
    real = mosee_intelligence.calculate_business_quality_score
    monkeypatch.setattr(mosee_intelligence, 'calculate_business_quality_score',
                        lambda metrics: dataclasses.replace(real(metrics), total_score=70.0))
