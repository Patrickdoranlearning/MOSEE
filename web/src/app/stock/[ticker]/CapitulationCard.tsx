/**
 * Quality Capitulation card.
 *
 * Shows whether the share price has fallen further than the business's
 * through-cycle earning power — and, just as importantly, shows what the screen
 * refused to conclude. A candidate is not a verdict, and the last ten points of
 * the score are deliberately not scored by machine.
 */

import { NarrativeAssessment } from './NarrativeAssessment'
import type { QCAssessment } from '@/types/mosee'

interface QCLeg {
  name: string
  points: number
  points_possible: number
  detail: string
}

export interface CapitulationBlock {
  qc_mechanical: number | null
  qc_low: number | null
  qc_high: number | null
  qc_total: number | null
  qc_status: string
  qc_band: string | null
  legs?: QCLeg[]
  points_assessed?: number
  points_possible?: number
  survival_factor?: number
  red_flags?: string[]
  exclusions?: string[]
  structural_decline_evidence?: string[]
  reason?: string | null
  notes?: string[]
  normalisation?: Record<string, unknown>
  capitulation?: Record<string, unknown>
}

function pct(v: unknown): string {
  return typeof v === 'number' && Number.isFinite(v) ? `${(v * 100).toFixed(0)}%` : '—'
}

function num(v: unknown, dp = 1): string {
  return typeof v === 'number' && Number.isFinite(v) ? v.toFixed(dp) : '—'
}

export function CapitulationCard({
  qc,
  ticker,
  assessment,
}: {
  qc: CapitulationBlock | null
  ticker: string
  assessment: QCAssessment | null
}) {
  if (!qc || qc.qc_status === 'not_assessed') {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
        <h3 className="text-lg font-semibold text-gray-900">Quality Capitulation</h3>
        <p className="mt-2 text-sm text-gray-500">
          Not assessed — this analysis predates the screen. It will appear after the next run.
        </p>
      </div>
    )
  }

  const norm = (qc.normalisation ?? {}) as Record<string, unknown>
  const cap = (qc.capitulation ?? {}) as Record<string, unknown>
  const refused = qc.qc_status === 'insufficient_data'
  const excluded = qc.qc_status === 'excluded'

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 className="text-lg font-semibold text-gray-900">Quality Capitulation</h3>
          <p className="text-sm text-gray-500">Has the price fallen further than the earning power?</p>
        </div>
        {!refused && (
          <div className="text-right">
            <div className="text-2xl font-bold text-gray-900">
              {qc.qc_total != null ? num(qc.qc_total, 0) : num(qc.qc_low, 0)}
              {qc.qc_total == null && qc.qc_mechanical != null && qc.qc_low != null
                && qc.qc_mechanical > qc.qc_low && (
                <span className="text-gray-400 text-lg">–{num(qc.qc_mechanical, 0)}</span>
              )}
              <span className="text-gray-400 text-base font-normal">
                {qc.qc_total != null ? ' / 100' : ' / 90'}
              </span>
            </div>
            {qc.qc_band && <div className="text-xs text-gray-500">{qc.qc_band}</div>}
          </div>
        )}
      </div>

      {/* Why the screen declined to score, when it did. */}
      {refused && (
        <div className="mt-4 rounded-lg border border-gray-200 bg-gray-50 p-3 text-sm text-gray-700">
          <span className="font-medium">Not scored.</span>{' '}
          {qc.reason === 'debt_unknown'
            ? 'The debt row is missing, so leverage is unknown. For a screen whose main failure mode is leverage, that is insufficient data — not a safe balance sheet.'
            : qc.reason === 'normalisation_unavailable'
            ? 'There is not enough statement history to establish through-cycle earning power. A short window cannot describe a cycle.'
            : qc.reason === 'legacy_row_no_business_quality'
            ? 'This row predates the price-free business-quality score, and the old composite is a different quantity that will not be substituted for it.'
            : qc.reason}
        </div>
      )}

      {excluded && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          <span className="font-medium">Excluded.</span> {qc.exclusions?.[0]}
        </div>
      )}

      {/* Headline evidence */}
      <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
        <div>
          <div className="text-gray-500 text-xs">Drawdown</div>
          <div className="font-medium text-gray-900">
            {cap.drawdown_from_high != null ? `−${pct(cap.drawdown_from_high)}` : '—'}
          </div>
          <div className="text-gray-400 text-xs">
            {cap.window_years != null ? `vs ${String(cap.window_years)}y high` : ''}
          </div>
        </div>
        <div>
          <div className="text-gray-500 text-xs">Normal EBIT</div>
          <div className="font-medium text-gray-900">
            {norm.normalized_ebit != null
              ? Number(norm.normalized_ebit).toLocaleString(undefined, { maximumFractionDigits: 0 })
              : '—'}
          </div>
          <div className="text-gray-400 text-xs">
            {norm.years_used != null ? `${String(norm.years_used)}y · ${String(norm.confidence ?? '')}` : ''}
          </div>
        </div>
        <div>
          <div className="text-gray-500 text-xs">Net debt / EBITDA</div>
          <div className="font-medium text-gray-900">
            {norm.net_debt_to_ebitda != null ? `${num(norm.net_debt_to_ebitda)}×` : '—'}
            {norm.net_debt_to_normalized_ebitda != null && (
              <span className="text-gray-400 font-normal">
                {' '}/ {num(norm.net_debt_to_normalized_ebitda)}× norm
              </span>
            )}
          </div>
          <div className="text-gray-400 text-xs">
            {norm.ebitda_is_proxy ? 'EBITDA is a proxy' : 'reported EBITDA'}
          </div>
        </div>
        <div>
          <div className="text-gray-500 text-xs">Own-history discount</div>
          <div className="font-medium text-gray-900">{pct(cap.historic_pe_discount)}</div>
          <div className="text-gray-400 text-xs">
            {cap.band_unavailable_reason ? 'band unavailable' : 'vs its median P/E'}
          </div>
        </div>
      </div>

      {/* Leg breakdown with honest denominators */}
      {qc.legs && qc.legs.length > 0 && (
        <div className="mt-5">
          <div className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
            Score breakdown · {num(qc.points_assessed, 1)} of {num(qc.points_possible, 1)} assessable points
          </div>
          <div className="space-y-1.5">
            {qc.legs.map(leg => (
              <div key={leg.name} className="flex items-baseline justify-between gap-3 text-sm">
                <span className="text-gray-700">{leg.name}</span>
                <span className="flex-1 border-b border-dotted border-gray-200" />
                <span className="text-gray-500 text-xs max-w-[45%] truncate" title={leg.detail}>
                  {leg.detail}
                </span>
                <span className="font-medium text-gray-900 tabular-nums">
                  {leg.points.toFixed(1)}
                  <span className="text-gray-400 font-normal">/{leg.points_possible.toFixed(0)}</span>
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {typeof qc.survival_factor === 'number' && qc.survival_factor < 1 && (
        <div className="mt-4 rounded-lg border border-orange-200 bg-orange-50 p-3 text-sm text-orange-900">
          <span className="font-medium">Solvency multiplier {qc.survival_factor.toFixed(2)}×.</span>{' '}
          Balance-sheet risk is not a leg that good business quality can outvote — it multiplies the
          whole score, because a recapitalisation hands the recovery to whoever buys the rescue paper.
        </div>
      )}

      {qc.red_flags && qc.red_flags.length > 0 && (
        <div className="mt-4">
          <div className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">Red flags</div>
          <ul className="list-disc list-inside space-y-1 text-sm text-red-700">
            {qc.red_flags.map((f, i) => <li key={i}>{f}</li>)}
          </ul>
        </div>
      )}

      {qc.structural_decline_evidence && qc.structural_decline_evidence.length > 0 && (
        <div className="mt-4">
          <div className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">
            Evidence pointing at structural decline
          </div>
          <ul className="list-disc list-inside space-y-1 text-sm text-gray-700">
            {qc.structural_decline_evidence.map((f, i) => <li key={i}>{f}</li>)}
          </ul>
        </div>
      )}

      {/* The reserved ten points — written by hand, never computed. */}
      {qc.legs && qc.legs.length > 0 && (
        <NarrativeAssessment
          ticker={ticker}
          existing={assessment}
          currentDrawdown={
            typeof cap.drawdown_from_high === 'number' ? cap.drawdown_from_high : null
          }
          qcMechanical={qc.qc_mechanical}
        />
      )}

      {qc.notes && qc.notes.length > 0 && (
        <ul className="mt-4 space-y-1 text-xs text-gray-500">
          {qc.notes.map((n, i) => <li key={i}>· {n}</li>)}
        </ul>
      )}
    </div>
  )
}
