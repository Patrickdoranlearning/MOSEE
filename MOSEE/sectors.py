_UNMODELED_FINANCIAL_EXACT = frozenset({
    'Real Estate Services',
    'Capital Markets',
    'Financial Conglomerates',
    'Financial Data & Stock Exchanges',
    'Asset Management',
    'Credit Services',
    'Mortgage Finance',
})


def _is_unmodeled_financial(industry) -> bool:
    """Financial and property industries outside the industrial model."""
    if not industry or not isinstance(industry, str):
        return False
    name = industry.strip()
    if name.startswith(('Banks', 'Insurance', 'REIT - ', 'Real Estate - ')):
        return True
    return name in _UNMODELED_FINANCIAL_EXACT


def outside_model(metrics):
    return bool(metrics.get('is_unmodeled_financial') or _is_unmodeled_financial(metrics.get('industry')))
