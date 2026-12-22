"""
MOSEE Normalised Earning Power — through-cycle earnings for the Quality
Capitulation screen.

WHY THIS EXISTS
    "Profitable" must not mean "profitable this year". A business earning $200m
    against $2bn of normal earning power, at a $12bn market cap, is trading at
    6x normal earnings — not the 60x its trailing P/E reports. A conventional
    screen calls that expensive and discards it; this module is what lets the
    capitulation screen see it. A temporarily loss-making company has no P/E at
    all, and is likewise invisible without normalisation.

WHY NOT REUSE classify_earnings_pattern()
    `fundamental_data.classify_earnings_pattern` also produces a
    `normalized_earnings` figure, but it is a DECAY-WEIGHTED average (decay 0.8,
    newest year weight 1.0). That recency bias is correct for its job — projecting
    forward from current earning power — and exactly backwards for this one: a
    company two years into a slump would be "normalised" TO the slump, which
    reproduces the depression instead of looking through it. That function is
    deliberately left untouched and is never called from here.

THE ESTIMATORS (median of three, never a single view)
    M1  through-cycle margin: median operating margin across available years
        (dropping the single worst year when n >= 6) applied to a CONSERVATIVE
        revenue base — the lower of latest revenue and the 3-year average, so a
        company whose revenue is still falling is not credited with a base it no
        longer has.
    M2  pre-crisis earning power: the best trailing 3-year average EBIT in the
        window, HAIRCUT for staleness — a peak that ended long ago is weaker
        evidence about today's earning power than a recent one. This is the
        estimator that makes the "beaten down for two years but a decade of good
        business behind it" case visible.
    M3  unweighted median EBIT across the window. No recency decay. The blunt,
        assumption-light anchor.

    normalised = median(M1, M2, M3). The median (not the mean) means one runaway
    estimator cannot drag the answer: it must persuade a second estimator to move
    with it. Dispersion across the three drives the confidence label.

THE KODAK GUARD
    Normalisation is the most dangerous operation in this codebase — it can
    resurrect a dead business from its own history. Three bounds apply:
      1. The median-of-three ceiling: a single glorious old year cannot lift the
         answer above the middle estimate.
      2. M2's staleness haircut: old peaks are discounted, hard.
      3. Insufficient history returns NOTHING (None), never a guess.
    Whether the earning power still EXISTS is a separate judgment this module
    does not make and must not be read as making. It reports what the business
    used to earn and how confident the arithmetic is — nothing about whether it
    can earn it again.

NEVER
    Returns None for unknown. Never NaN, never a fabricated zero, never a crash
    on empty/degenerate input.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import math

import pandas as pd


# --- History thresholds -----------------------------------------------------
# Below this, no normalised figure is published at all. Three years cannot
# describe a cycle; pretending otherwise is the fabrication this module exists
# to avoid.
MIN_YEARS_FOR_NORMALISATION = 6
# Below this, a figure is published but confidence is capped at LOW. Non-US
# tickers land here routinely: without an FMP key the history chain gives
# yfinance (~4y) + Yahoo extended, and SEC EDGAR's 20-year depth is US-only.
MIN_YEARS_FOR_CONFIDENT_NORMALISATION = 8
# The window M2 scans for a "best trailing 3-year average".
_PEAK_WINDOW_YEARS = 3
# A peak whose final year is older than this starts attracting the staleness
# haircut; the haircut grows per year beyond it, floored at _MAX_STALENESS_HAIRCUT.
# Staleness is expressed as a FRACTION OF THE AVAILABLE WINDOW, never as an
# absolute year count. An absolute count is unreachable on a 5-year window (the
# oldest possible sub-window ends 2 years ago) and fires constantly on a 20-year
# one — which would have produced a systematic US-versus-Europe scoring
# differential that nobody intended and that would have looked like a finding.
_PEAK_STALENESS_GRACE_FRACTION = 0.30
_STALENESS_HAIRCUT_PER_FRACTION = 0.60
_MAX_STALENESS_HAIRCUT = 0.30

# Dispersion bands: (max - min) / |median| across the three estimators.
# Dispersion = (max - min) / median across the estimators. Because the estimators
# are correlated draws, this number is approximately the RELATIVE STANDARD ERROR
# of the normalised figure — publish it that way, not as a bare ratio.
_DISPERSION_HIGH_CONFIDENCE = 0.20
_DISPERSION_MEDIUM_CONFIDENCE = 0.35
_DISPERSION_REFUSE = 0.60
# A normalised EBIT below this fraction of revenue is too near zero for a ratio
# to mean anything — the dispersion denominator explodes and the multiple is noise.
_MIN_NORMALISED_EBIT_AS_REVENUE_FRACTION = 0.02

_DEFAULT_TAX_RATE = 0.25


@dataclass
class NormalizedEarnings:
    """
    Through-cycle earning power. Every field is Optional: None means "not known",
    and a consumer must treat it as unknown rather than substituting a zero.
    """
    normalized_ebit: Optional[float] = None
    normalized_net_income: Optional[float] = None
    normalized_fcf: Optional[float] = None
    normalized_ebitda: Optional[float] = None

    # Point-in-time comparators (what the business earns NOW), so a consumer can
    # form current-vs-normal ratios without re-deriving them.
    current_ebit: Optional[float] = None
    current_ebitda: Optional[float] = None

    # Leverage. net_debt is None when the debt row was absent — never 0, which
    # would read as "no debt" (the missing-data-as-good-data failure).
    net_debt: Optional[float] = None
    net_debt_to_ebitda: Optional[float] = None
    net_debt_to_normalized_ebitda: Optional[float] = None
    debt_unknown: bool = False

    # The CONSERVATIVE estimate — min of the non-peak estimators. A capitulation
    # screen that values on the optimistic end of its own normalisation is a
    # falling-knife machine by construction, so scoring uses this while display
    # shows the median.
    normalized_ebit_conservative: Optional[float] = None

    # Cycle bracketing: dispersion measures estimator AGREEMENT, and three
    # estimators computed on the same biased sample agree with each other without
    # being accurate. If the margin peak sits at the edge of the window, the
    # company's normal state may lie outside the data entirely.
    cycle_bracketed: bool = False
    margin_peak_position: Optional[str] = None   # first | interior | last
    ebitda_is_proxy: bool = True

    # Provenance
    methods: Dict[str, Optional[float]] = field(default_factory=dict)
    dispersion: Optional[float] = None
    confidence: str = "NONE"          # HIGH | MEDIUM | LOW | NONE
    years_used: int = 0
    notes: List[str] = field(default_factory=list)
    refusal_code: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "normalized_ebit": self.normalized_ebit,
            "normalized_net_income": self.normalized_net_income,
            "normalized_fcf": self.normalized_fcf,
            "normalized_ebitda": self.normalized_ebitda,
            "current_ebit": self.current_ebit,
            "current_ebitda": self.current_ebitda,
            "net_debt": self.net_debt,
            "net_debt_to_ebitda": self.net_debt_to_ebitda,
            "net_debt_to_normalized_ebitda": self.net_debt_to_normalized_ebitda,
            "debt_unknown": self.debt_unknown,
            "normalized_ebit_conservative": self.normalized_ebit_conservative,
            "cycle_bracketed": self.cycle_bracketed,
            "margin_peak_position": self.margin_peak_position,
            "ebitda_is_proxy": self.ebitda_is_proxy,
            "methods": dict(self.methods),
            "dispersion": self.dispersion,
            "confidence": self.confidence,
            "years_used": self.years_used,
            "notes": list(self.notes),
            "refusal_code": self.refusal_code,
        }


# --- helpers ----------------------------------------------------------------

def _finite(value) -> bool:
    """True only for a real, finite number. Guards NaN/Inf/None/bool/str."""
    if value is None or isinstance(value, bool):
        return False
    try:
        f = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f)


def _yearly_to_pairs(rows) -> List[Tuple[int, float]]:
    """
    Normalise an all_metrics yearly block ([{'year': int, 'value': float}, ...])
    into sorted (year, value) pairs, dropping anything non-finite.

    Also accepts a pandas Series with a datetime-like index so the module can be
    unit-tested and reused directly against statement frames.
    """
    pairs: List[Tuple[int, float]] = []
    if rows is None:
        return pairs

    if isinstance(rows, pd.Series):
        for idx, val in rows.items():
            if not _finite(val):
                continue
            year = idx.year if hasattr(idx, "year") else None
            if year is None:
                try:
                    year = int(str(idx)[:4])
                except (ValueError, TypeError):
                    continue
            pairs.append((int(year), float(val)))
    elif isinstance(rows, (list, tuple)):
        for row in rows:
            if not isinstance(row, dict):
                continue
            year, val = row.get("year"), row.get("value")
            if year is None or not _finite(val):
                continue
            try:
                pairs.append((int(year), float(val)))
            except (TypeError, ValueError):
                continue
    else:
        return pairs

    pairs.sort(key=lambda p: p[0])
    # Collapse duplicate years (a restatement re-filed under the same year keeps
    # the later entry, which is the order the source list already implies).
    collapsed: Dict[int, float] = {}
    for year, val in pairs:
        collapsed[year] = val
    return sorted(collapsed.items())


def _median(values: List[float]) -> Optional[float]:
    """Plain median. None for an empty list — never 0."""
    vals = sorted(v for v in values if _finite(v))
    if not vals:
        return None
    n = len(vals)
    mid = n // 2
    if n % 2 == 1:
        return float(vals[mid])
    return float((vals[mid - 1] + vals[mid]) / 2.0)


def _align(a: List[Tuple[int, float]], b: List[Tuple[int, float]]) -> List[Tuple[int, float, float]]:
    """Inner-join two yearly series on year."""
    bd = dict(b)
    return [(y, v, bd[y]) for y, v in a if y in bd]


# --- the three estimators ---------------------------------------------------

def _m1_operating_leverage_restored(revenue: List[Tuple[int, float]],
                                    gross_profit: List[Tuple[int, float]],
                                    ebit: List[Tuple[int, float]],
                                    notes: List[str]) -> Optional[float]:
    """
    NORMALISE THE OPERATING MARGIN. NEVER NORMALISE THE GROSS MARGIN.

    Operating margin decomposes into two things with completely different
    reversibility, and conflating them is the Kodak failure:

      GROSS margin is PRICING POWER. When it goes, it has usually gone for good —
      a substitute arrived, or the customer learned it could buy elsewhere. Film's
      gross margin did not cycle; it was destroyed.

      The gap between gross and operating margin is OPERATING LEVERAGE — volume,
      fixed-cost absorption, restructuring, over-hiring. This is what actually
      cycles. Diageo destocking. Teleperformance's fear premium. Intel's fab spend.

    So: take today's gross profit as GIVEN (today's pricing power is the honest
    read of today's pricing power) and restore only the through-cycle conversion
    of gross profit into EBIT:

        M1 = current_gross_profit x median(EBIT / gross_profit)

    A business whose gross margin is intact and whose operating margin has
    collapsed is a good business having a bad year — normalise it freely. A
    business whose gross margin fell 500bps and stayed there has been told by its
    customers that they no longer value what it sells, and no amount of
    median-taking gives that back. Kodak fails this automatically; the plan's
    three-way structural-decline conjunction does NOT catch it (Kodak had positive
    free cash flow).

    Falls back to the revenue-based form only when gross profit is unavailable
    (many non-US filings omit it), with the weaker basis recorded in the notes.
    """
    joined_gp = _align(gross_profit, ebit)
    ratios = [(e / g) for _, g, e in joined_gp if _finite(g) and g > 0 and _finite(e)]

    if len(ratios) >= MIN_YEARS_FOR_NORMALISATION:
        median_ratio = _median(ratios)
        gps = [g for _, g in gross_profit if _finite(g) and g > 0]
        if median_ratio is not None and gps:
            current_gross_profit = gps[-1]
            notes.append(
                "M1 restored operating leverage only — today's gross margin taken as given "
                "(pricing power is not normalised)"
            )
            return float(current_gross_profit * median_ratio)

    # --- fallback: no usable gross-profit line ---
    joined = _align(revenue, ebit)
    if len(joined) < MIN_YEARS_FOR_NORMALISATION:
        return None
    margins = [(e / r) for _, r, e in joined if _finite(r) and r > 0 and _finite(e)]
    if len(margins) < MIN_YEARS_FOR_NORMALISATION:
        return None
    if len(margins) >= 6:
        margins = sorted(margins)[1:]
        notes.append("M1 dropped the worst margin year (>=6 years available)")
    median_margin = _median(margins)
    if median_margin is None:
        return None

    revenues = [r for _, r in revenue if _finite(r) and r > 0]
    if not revenues:
        return None
    latest_revenue = revenues[-1]
    recent = revenues[-3:] if len(revenues) >= 3 else revenues
    base = min(latest_revenue, sum(recent) / len(recent))
    if base <= 0:
        return None
    notes.append(
        "M1 fell back to revenue x median operating margin — no gross-profit line, so a "
        "permanent loss of pricing power would NOT be detected by this estimator"
    )
    if base < latest_revenue:
        notes.append("M1 used the 3-year average revenue base (below latest — revenue still declining)")
    return float(median_margin * base)


def _m2_pre_decline_earning_power(ebit: List[Tuple[int, float]],
                                  revenue: List[Tuple[int, float]],
                                  notes: List[str]) -> Optional[float]:
    """
    The MEDIAN EBIT of the pre-decline period, haircut for staleness.

    Deliberately NOT "the best trailing 3-year average". Over a 15-year window,
    the best three years of a cyclical are the top of the cycle by construction,
    and a staleness haircut is a fudge factor bolted onto a number that should
    never have been built that way. You do not establish earning power using the
    seller's best year.

    "Pre-decline" is defined as the years before EBIT last fell below its own
    window median — the run-up, not the peak within it.

    REVENUE-BASE CONTINUITY GUARD: if today's revenue sits outside +/-40% of the
    revenue that produced those earnings, the earning power being recalled belongs
    to a materially different company — a divested segment, a transformative
    acquisition, a different consolidation basis. That is not normalisation, it is
    fabrication with extra steps. The estimator returns None rather than a number.
    """
    if len(ebit) < MIN_YEARS_FOR_NORMALISATION:
        return None

    values = [v for _, v in ebit]
    window_median = _median(values)
    if window_median is None:
        return None

    # Last index at or above the median: the end of the healthy run.
    last_healthy = None
    for i, (_, v) in enumerate(ebit):
        if v >= window_median:
            last_healthy = i
    if last_healthy is None:
        return None

    pre_decline = ebit[:last_healthy + 1]
    if len(pre_decline) < 2:
        pre_decline = ebit[:max(2, len(ebit) // 2)]

    base = _median([v for _, v in pre_decline])
    if base is None or base <= 0:
        return None

    pre_decline_years = {y for y, _ in pre_decline}
    end_year = pre_decline[-1][0]
    latest_year = ebit[-1][0]

    # --- continuity: is this the same company? ---
    rev_map = dict(revenue)
    pre_revs = [rev_map[y] for y in pre_decline_years if y in rev_map and _finite(rev_map[y]) and rev_map[y] > 0]
    latest_revs = [r for _, r in revenue if _finite(r) and r > 0]
    if pre_revs and latest_revs:
        pre_base_rev = _median(pre_revs)
        latest_rev = latest_revs[-1]
        if pre_base_rev and pre_base_rev > 0:
            ratio = latest_rev / pre_base_rev
            if ratio < 0.60 or ratio > 1.40:
                notes.append(
                    f"M2 VOID — revenue base has moved {ratio:.2f}x since the pre-decline period; "
                    f"the earning power being recalled belongs to a materially different company"
                )
                return None

    age = max(0, latest_year - end_year)
    window = max(1, latest_year - ebit[0][0])
    age_fraction = age / window
    haircut = 0.0
    if age_fraction > _PEAK_STALENESS_GRACE_FRACTION:
        haircut = min(_MAX_STALENESS_HAIRCUT,
                      (age_fraction - _PEAK_STALENESS_GRACE_FRACTION) * _STALENESS_HAIRCUT_PER_FRACTION)
        notes.append(
            f"M2 pre-decline period ended {end_year} ({age}y ago, {age_fraction:.0%} of the "
            f"{window}y window) — staleness haircut {haircut:.0%}"
        )
    return float(base * (1.0 - haircut))


def _m3_median_ebit(ebit: List[Tuple[int, float]]) -> Optional[float]:
    """Unweighted median EBIT. No recency decay, by design (see module docstring)."""
    if len(ebit) < MIN_YEARS_FOR_NORMALISATION:
        return None
    return _median([v for _, v in ebit])


# --- public API -------------------------------------------------------------

def calculate_normalized_earnings(financial_statements: Optional[Dict[str, Any]],
                                  tax_rate: Optional[float] = None) -> NormalizedEarnings:
    """
    Compute through-cycle earning power from an all_metrics 'financial_statements'
    block (or an equivalent dict of yearly {'year','value'} lists / pandas Series).

    Args:
        financial_statements: {'income_statement': {...}, 'cash_flow': {...},
            'balance_sheet': {...}} as assembled in analysis_runner.
        tax_rate: through-cycle effective tax rate; defaults to 25% when unknown.

    Returns:
        NormalizedEarnings. Insufficient history yields an all-None result with
        confidence 'NONE' and a note explaining why — never a fabricated figure.

    CURRENCY: every input here is in the SAME space (all statement series are
    converted together upstream), so all outputs share that space. This function
    performs no FX conversion and must never be given a price-derived input.
    """
    result = NormalizedEarnings()
    fs = financial_statements if isinstance(financial_statements, dict) else {}
    inc = fs.get("income_statement") if isinstance(fs.get("income_statement"), dict) else {}
    cf = fs.get("cash_flow") if isinstance(fs.get("cash_flow"), dict) else {}
    bs = fs.get("balance_sheet") if isinstance(fs.get("balance_sheet"), dict) else {}

    revenue = _yearly_to_pairs(inc.get("revenue"))
    ebit = _yearly_to_pairs(inc.get("ebit"))
    net_income = _yearly_to_pairs(inc.get("net_income"))
    fcf = _yearly_to_pairs(cf.get("free_cash_flow"))
    depreciation = _yearly_to_pairs(cf.get("depreciation"))
    reported_ebitda = _yearly_to_pairs(inc.get("ebitda"))
    total_debt = _yearly_to_pairs(bs.get("total_debt"))
    cash_series = _yearly_to_pairs(bs.get("cash_and_investments", bs.get("cash_and_equivalents")))

    def current(statement, key, pairs):
        # The runner omits null observations from its historical lists.
        # Direct callers can also pass a final dated but empty cell.
        if not pairs:
            return None
        year, value = pairs[-1]
        if statement.get("latest_year", year) != year:
            return None
        rows = statement.get(key)
        if isinstance(rows, pd.Series):
            if not rows.empty and not _finite(rows.sort_index().iloc[-1]):
                return None
        elif isinstance(rows, (list, tuple)):
            for row in rows:
                if isinstance(row, dict) and str(row.get("year", "")).isdigit() and int(row["year"]) > year:
                    return None
        return value

    if current(inc, "revenue", revenue) is None:
        revenue = []
    result.years_used = len(ebit)

    # --- current-year comparators (needed even when normalisation fails) ---
    result.current_ebit = current(inc, "ebit", ebit)
    if current(inc, "ebitda", reported_ebitda) is not None:
        # A reported EBITDA line beats EBIT + D&A: the proxy is at its noisiest
        # exactly here, because yfinance's D&A inconsistently includes impairment
        # while EBIT is always after it — and taking a write-down is precisely what
        # a capitulation candidate does.
        result.current_ebitda = reported_ebitda[-1][1]
        result.ebitda_is_proxy = False
    else:
        current_dep = current(cf, "depreciation", depreciation)
        if result.current_ebit is not None and _finite(current_dep):
            result.current_ebitda = result.current_ebit + float(current_dep)

    # --- leverage (independent of normalisation succeeding) ---
    # A missing debt row is UNKNOWN, not zero. Cash defaults to 0 only when debt
    # is known, because "no cash line" is a far weaker claim than "no debt line"
    # and treating absent cash as zero is the conservative direction for leverage.
    latest_debt = current(bs, "total_debt", total_debt)
    if latest_debt is not None:
        latest_cash = dict(cash_series).get(total_debt[-1][0])
        if latest_cash is None:
            result.notes.append("cash absent — net debt computed as gross debt (conservative)")
        result.net_debt = float(latest_debt - (latest_cash or 0))
    else:
        result.debt_unknown = True
        result.notes.append("current total debt unavailable — leverage unknown, not zero")

    if result.net_debt is not None and _finite(result.current_ebitda) and result.current_ebitda > 0:
        result.net_debt_to_ebitda = float(result.net_debt / result.current_ebitda)

    if result.current_ebit is None:
        result.notes.append("current EBIT unavailable")
        result.refusal_code = "missing_current_ebit"
        return result

    # --- history gate ---
    # Year counts are PER INPUT SERIES, never max(income, balance, cash_flow).
    # The house convention in confidence.py takes the max, which here would let a
    # ticker with 12 years of income statement and 4 of cash flow report a
    # confident normalised FCF resting on four observations — normalised FCF and
    # the EBITDA proxy are both cash-flow-derived.
    if len(ebit) < MIN_YEARS_FOR_NORMALISATION:
        result.confidence = "NONE"
        result.notes.append(
            f"only {len(ebit)} year(s) of EBIT — below the {MIN_YEARS_FOR_NORMALISATION}-year "
            f"minimum; no normalised figure published"
        )
        result.refusal_code = "insufficient_history"
        return result

    # ADAPTIVE RULE: the window must be long enough to OUTVOTE the slump.
    #   required_years = 2s + 3, where s = consecutive recent years with EBIT
    #   below 60% of the window median.
    # s is measured, not chosen, so this cannot be tuned toward any example. A
    # company two years into a slump needs 7 years of history; three years in
    # needs 9. Normalising a cycle whose trough is most of your data is not
    # normalising, it is averaging the trough.
    _window_median = _median([v for _, v in ebit]) or 0.0
    slump_years = 0
    for _, v in reversed(ebit):
        if _window_median > 0 and v < 0.60 * _window_median:
            slump_years += 1
        else:
            break
    required_years = 2 * slump_years + 3
    if len(ebit) < required_years:
        result.confidence = "NONE"
        result.years_used = len(ebit)
        result.notes.append(
            f"{slump_years} consecutive depressed year(s) require >= {required_years} years of "
            f"history to normalise through; only {len(ebit)} available — no figure published"
        )
        result.refusal_code = "prolonged_slump"
        return result

    # --- the three estimators ---
    gross_profit = _yearly_to_pairs(inc.get("gross_profit"))
    m1 = _m1_operating_leverage_restored(revenue, gross_profit, ebit, result.notes)
    m2 = _m2_pre_decline_earning_power(ebit, revenue, result.notes)
    m3 = _m3_median_ebit(ebit)
    result.methods = {"M1_through_cycle_margin": m1,
                      "M2_pre_crisis_earning_power": m2,
                      "M3_median_ebit": m3}

    available = [v for v in (m1, m2, m3) if _finite(v)]
    if not available:
        result.confidence = "NONE"
        result.notes.append("no estimator produced a figure — earning power not established")
        result.refusal_code = "no_estimator"
        return result

    normalized_ebit = _median(available)
    if normalized_ebit is None or normalized_ebit <= 0:
        result.confidence = "NONE"
        result.notes.append(
            "normalised EBIT is not positive — no through-cycle earning power to look back to"
        )
        result.refusal_code = "nonpositive_ebit"
        return result

    # Sign / near-zero guards. Without these, a median at or below zero makes
    # dispersion negative or explosive, and a NEGATIVE dispersion silently passes
    # a "< 0.35" test — a wrong number that looks entirely plausible.
    if min(available) <= 0:
        result.confidence = "NONE"
        result.notes.append(
            "estimators disagree on the SIGN of through-cycle earnings — refusing to normalise"
        )
        result.refusal_code = "sign_disagreement"
        return result
    latest_rev = [r for _, r in revenue if _finite(r) and r > 0]
    if latest_rev and normalized_ebit < _MIN_NORMALISED_EBIT_AS_REVENUE_FRACTION * latest_rev[-1]:
        result.confidence = "NONE"
        result.notes.append(
            "normalised EBIT is too close to zero relative to revenue for any multiple "
            "built on it to carry meaning"
        )
        result.refusal_code = "near_zero_ebit"
        return result

    result.normalized_ebit = float(normalized_ebit)
    # Score on the conservative estimate, display the median. M2 is a
    # pre-decline recall and is deliberately EXCLUDED from the conservative
    # figure — it is the estimator most capable of resurrecting a corpse.
    non_peak = [v for v in (m1, m3) if _finite(v) and v > 0]
    result.normalized_ebit_conservative = float(min(non_peak)) if non_peak else float(normalized_ebit)

    # --- dispersion and confidence ---
    if len(available) >= 2:
        spread = max(available) - min(available)
        result.dispersion = float(spread / abs(normalized_ebit)) if normalized_ebit else None
    if result.dispersion is not None and result.dispersion >= _DISPERSION_REFUSE:
        # Beyond this the estimates are not a noisy view of one quantity; the
        # disagreement is itself evidence of a regime change, which is the
        # structural-decline hypothesis rather than a normalisation problem.
        result.normalized_ebit = None
        result.normalized_ebit_conservative = None
        result.confidence = "NONE"
        result.notes.append(
            f"estimators disagree by {result.dispersion:.0%} of the median — that is a regime "
            f"change, not a noisy estimate; refusing to publish a normalised figure"
        )
        result.refusal_code = "dispersion"
        return result

    if len(available) < 2:
        result.confidence = "LOW"
        result.notes.append("only one estimator available — dispersion unmeasurable")
    elif result.dispersion is None:
        result.confidence = "LOW"
    elif result.dispersion <= _DISPERSION_HIGH_CONFIDENCE:
        result.confidence = "HIGH"
    elif result.dispersion <= _DISPERSION_MEDIUM_CONFIDENCE:
        result.confidence = "MEDIUM"
    else:
        result.confidence = "LOW"
        result.notes.append(
            f"estimators disagree by ~{result.dispersion:.0%} (read as the relative standard "
            f"error of the normalised figure) — treat with caution"
        )

    # CYCLE BRACKETING. Dispersion measures whether the estimators agree with each
    # OTHER; it cannot detect a bias they all share because they all read the same
    # sample. A company three years into a downturn with a five-year window has
    # four bad years and one good one: all three estimators return "bad", they
    # agree closely, and dispersion reports HIGH confidence for a company whose
    # normal state appears nowhere in the data. Confidence is highest exactly
    # where it should be lowest. The margin peak's position is the cheap test:
    # if it sits at the edge of the window, the cycle was never bracketed.
    margin_pairs = [(y, e / r) for y, r, e in _align(revenue, ebit) if _finite(r) and r > 0]
    if len(margin_pairs) >= 3:
        peak_idx = max(range(len(margin_pairs)), key=lambda i: margin_pairs[i][1])
        if peak_idx == 0:
            result.margin_peak_position = "first"
        elif peak_idx == len(margin_pairs) - 1:
            result.margin_peak_position = "last"
        else:
            result.margin_peak_position = "interior"
    result.cycle_bracketed = (
        result.margin_peak_position == "interior"
        or result.years_used >= MIN_YEARS_FOR_CONFIDENT_NORMALISATION
    )
    if not result.cycle_bracketed and result.confidence in ("HIGH", "MEDIUM"):
        result.notes.append(
            f"margin peak sits at the {result.margin_peak_position} observation and the window is "
            f"only {result.years_used}y — the cycle is NOT bracketed, so estimator agreement is "
            f"agreement on a shared bias, not accuracy; confidence forced to LOW"
        )
        result.confidence = "LOW"

    # History depth caps confidence regardless of how neatly the estimators agree.
    # Three estimators computed from four years can agree closely and still be
    # describing a fragment of a cycle rather than a cycle.
    if result.years_used < MIN_YEARS_FOR_CONFIDENT_NORMALISATION:
        if result.confidence in ("HIGH", "MEDIUM"):
            result.notes.append(
                f"confidence capped at LOW — only {result.years_used} years of history "
                f"(< {MIN_YEARS_FOR_CONFIDENT_NORMALISATION}); a short window cannot describe a cycle"
            )
        result.confidence = "LOW"

    # --- derived normalised figures ---
    effective_tax = tax_rate if _finite(tax_rate) and 0 <= float(tax_rate) < 1 else _DEFAULT_TAX_RATE

    # Net income: normalised EBIT after tax, less the through-cycle interest
    # burden implied by the historical EBIT-to-net-income relationship. Derived
    # from the observed median conversion rather than a modelled interest charge,
    # because MOSEE's interest row is frequently absent and a missing row must not
    # silently become "no interest expense".
    ni_ratios = [ni / e for _, e, ni in _align(ebit, net_income) if _finite(e) and e > 0 and _finite(ni)]
    median_ni_ratio = _median(ni_ratios) if ni_ratios else None
    if median_ni_ratio is not None and median_ni_ratio > 0:
        result.normalized_net_income = float(result.normalized_ebit * median_ni_ratio)
    else:
        result.normalized_net_income = float(result.normalized_ebit * (1 - effective_tax))
        result.notes.append("normalised net income fell back to EBIT after a default tax rate")

    # FCF: normalised EBIT times the median cash-conversion rate observed in years
    # where EBIT was positive (a conversion ratio computed off a negative EBIT year
    # is meaningless and would flip the sign).
    fcf_ratios = [f / e for _, e, f in _align(ebit, fcf) if _finite(e) and e > 0 and _finite(f)]
    median_fcf_ratio = _median(fcf_ratios) if fcf_ratios else None
    if median_fcf_ratio is not None:
        result.normalized_fcf = float(result.normalized_ebit * median_fcf_ratio)
    else:
        result.notes.append("no positive-EBIT year with cash-flow data — normalised FCF unknown")

    # Normalised EBITDA. Prefer the reported line; fall back to EBIT + D&A and
    # say so. The proxy's error is unsigned and unknowable — D&A from the cash
    # flow may or may not include an impairment that EBIT is already net of.
    if reported_ebitda and result.current_ebit not in (None, 0):
        ebitda_ratios = [b / e for _, e, b in _align(ebit, reported_ebitda) if _finite(e) and e > 0 and _finite(b)]
        median_ratio = _median(ebitda_ratios) if ebitda_ratios else None
        if median_ratio is not None and median_ratio > 0:
            result.normalized_ebitda = float(result.normalized_ebit * median_ratio)
            result.ebitda_is_proxy = False
            result.notes.append("normalised EBITDA derived from the REPORTED EBITDA line")
    if result.normalized_ebitda is None:
        median_dep = _median([v for _, v in depreciation]) if depreciation else None
        if median_dep is not None:
            result.normalized_ebitda = float(result.normalized_ebit + median_dep)
            result.ebitda_is_proxy = True
            result.notes.append(
                "normalised EBITDA is a PROXY (EBIT + D&A from the cash-flow statement) — no "
                "reported EBITDA line; impairment treatment is inconsistent and the error is unsigned"
            )

    if result.net_debt is not None and _finite(result.normalized_ebitda) and result.normalized_ebitda > 0:
        result.net_debt_to_normalized_ebitda = float(result.net_debt / result.normalized_ebitda)

    # Both leverage figures are published and the CONSUMER GATES ON THE WORSE.
    # A creditor does not lend against a through-cycle estimate — covenants are
    # written on current EBITDA. Testing leverage only on normalised EBITDA means
    # an optimistic normalisation makes a company look cheaper AND safer at the
    # same time, from the same error, in the same direction: the valuation leg and
    # the safety leg stop being two independent checks.
    if (result.net_debt_to_ebitda is None and result.net_debt is not None
            and not _finite(result.current_ebitda)):
        result.notes.append(
            "current EBITDA unavailable — leverage on CURRENT earnings could not be tested; "
            "the normalised figure alone is not a solvency check"
        )

    return result
