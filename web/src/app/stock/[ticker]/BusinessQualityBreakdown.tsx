'use client'

import { useState } from 'react'
import { BusinessQualityBreakdown as BusinessQualityBreakdownData, BusinessQualityDimension } from '@/types/mosee'

interface Props {
  breakdown: BusinessQualityBreakdownData | null | undefined
}

function DimensionBar({ dim }: { dim: BusinessQualityDimension }) {
  const color = dim.score >= 70 ? 'bg-emerald-500' : dim.score >= 50 ? 'bg-amber-500' : 'bg-rose-500'
  return (
    <div className="border border-gray-100 rounded-lg p-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 min-w-0">
          <span className="font-medium text-sm text-gray-900 truncate">{dim.name}</span>
          {!dim.has_data && (
            <span className="text-[10px] uppercase tracking-wide text-gray-400 bg-gray-100 rounded px-1.5 py-0.5">
              no data · neutral
            </span>
          )}
        </div>
        <div className="flex items-center gap-3 flex-shrink-0">
          <span className="text-sm font-semibold text-gray-700">{dim.score.toFixed(0)}/100</span>
          <span className="text-xs text-gray-400">×{(dim.weight * 100).toFixed(0)}%</span>
        </div>
      </div>
      <div className="mt-2 h-2 bg-gray-100 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.min(100, Math.max(0, dim.score))}%` }} />
      </div>
      <div className="mt-1 text-xs text-gray-500">{dim.detail}</div>
    </div>
  )
}

export function BusinessQualityBreakdown({ breakdown }: Props) {
  const [open, setOpen] = useState(false)

  // Legacy rows have no business_quality_breakdown — render nothing here; the
  // Composite card carries the (legacy) quality signal under its own label.
  if (!breakdown || !breakdown.dimensions || breakdown.dimensions.length === 0) return null

  const p = breakdown.persistence || {}
  const persistenceBits: string[] = []
  if (p.roe_total_years != null) persistenceBits.push(`ROE ≥15% in ${p.roe_years_above_15pct ?? 0}/${p.roe_total_years} yrs`)
  if (p.roic_total_years != null) persistenceBits.push(`ROIC ≥10% in ${p.roic_years_above_10pct ?? 0}/${p.roic_total_years} yrs`)

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <button onClick={() => setOpen(!open)} className="w-full flex items-center justify-between text-left">
        <div>
          <h2 className="text-xl font-bold text-gray-900">Business Quality</h2>
          <p className="text-sm text-gray-500 mt-0.5">
            Score: {breakdown.total_score.toFixed(0)}/100 ({breakdown.grade}) — price-free durable economics
          </p>
          {persistenceBits.length > 0 && (
            <p className="text-xs text-gray-400 mt-0.5">{persistenceBits.join(' · ')}</p>
          )}
        </div>
        <span className="text-gray-400 text-lg">{open ? '−' : '+'}</span>
      </button>

      {open && (
        <div className="mt-4 space-y-3">
          <p className="text-xs text-gray-500 bg-gray-50 rounded-lg p-3">
            Business Quality measures the company&apos;s economics alone — returns persistence, margins,
            durable growth, capital stewardship — with <span className="font-semibold">no price inputs</span>.
            It is separate from the Composite score, which blends value (cheapness) with quality.
          </p>
          {breakdown.dimensions.map((dim, i) => (
            <DimensionBar key={i} dim={dim} />
          ))}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-4">
            {breakdown.strengths.length > 0 && (
              <div className="bg-green-50 rounded-lg p-3">
                <div className="text-xs font-semibold text-green-700 uppercase tracking-wide mb-1">Strengths</div>
                {breakdown.strengths.map((s, i) => (
                  <div key={i} className="text-sm text-green-800">+ {s}</div>
                ))}
              </div>
            )}
            {breakdown.weaknesses.length > 0 && (
              <div className="bg-red-50 rounded-lg p-3">
                <div className="text-xs font-semibold text-red-700 uppercase tracking-wide mb-1">Weaknesses</div>
                {breakdown.weaknesses.map((w, i) => (
                  <div key={i} className="text-sm text-red-800">- {w}</div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
