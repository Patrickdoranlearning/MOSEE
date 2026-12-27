'use client'

import { useEffect, useId, useMemo, useRef, useState } from 'react'
import {
  activeQuick, CHOICES, GRADE_STEPS, NO_LIMITS, NUMBER_LIMITS, optionsFor, QUICK, STEPS,
  type Choice, type Filters, type NumberLimit,
} from '@/lib/stock-filters'
import { loadStockList } from '@/lib/use-stock-list'
import type { StockView } from '@/lib/use-stock-view'
import { DOUBLER_MAX_MOS, DOUBLER_MIN_CONFIDENCE, DOUBLER_RETURN, type ListStock, type QualityGrade } from '@/types/mosee'
import { ListStatus } from './ListControls'

const LIMIT_TEXT: Record<NumberLimit, { label: string; option: (step: number) => string; chip: (step: number) => string }> = {
  mosee: { label: 'MOSEE score', option: n => `${n} or more`, chip: n => `MOSEE ${n}+` },
  returns: { label: 'Return a year', option: n => `${n}% or more`, chip: n => `${n}%+ a year` },
  confidence: { label: 'Confidence', option: n => `${n} or more`, chip: n => `Confidence ${n}+` },
  mos: { label: 'MoS', option: n => `${n}% or less`, chip: n => `MoS ${n}% or less` },
}
const MOS_HELP = 'Price as a share of the cautious value. 70% means you pay 70 cents for each 1 euro of value.'

const CHOICE_TEXT: Record<Choice, string> = {
  rating: 'Rating', country: 'Country', sector: 'Sector', industry: 'Industry', size: 'Size',
}
const STATUS_TEXT = { '': 'All', analyzed: 'Analyzed', unanalyzed: 'Not analyzed' } as const

const number = (value: number) => value.toLocaleString('en-US')
const control = (inUse = false) => `w-full border rounded-lg px-3 py-2 md:py-1.5 text-sm text-left focus:outline-none focus:ring-2 focus:ring-blue-500 ${
  inUse ? 'border-blue-500 bg-blue-50' : 'border-gray-300 bg-white'
}`
const caption = 'mb-1 block text-xs font-medium text-gray-500'

interface FilterBarProps {
  view: StockView
  stocks: ListStock[]
  /** How many stocks there are once all have loaded. */
  total: number
  failed: boolean
  /** Offer "not analyzed" as well, on the page that lists those stocks. */
  showStatus?: boolean
}

/** The one set of filters, on every page that lists stocks. */
export function FilterBar({ view, stocks, total, failed, showStatus = false }: FilterBarProps) {
  const { ready, filters, filtered, result, setFilters } = view
  const [open, setOpen] = useState(false)
  const quick = activeQuick(filters)
  const count = (filter: string, option: string | number) => result?.counts[filter]?.get(String(option)) ?? 0
  const options = useMemo(
    () => Object.fromEntries(CHOICES.map(name => [name, ready ? optionsFor(stocks, name) : []])) as Record<Choice, string[]>,
    [stocks, ready],
  )
  const inUse = NUMBER_LIMITS.filter(name => filters[name] != null).length + (filters.grade ? 1 : 0) + (filters.status ? 1 : 0) +
    (filters.q ? 1 : 0) + CHOICES.filter(name => filters[name].length).length

  return (
    <div className="space-y-3">
      <fieldset disabled={!ready} className="min-w-0 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5 disabled:opacity-60">
        <legend className="sr-only">One-tap searches</legend>
        {QUICK.map(({ key, label, hint, limits }) => {
          const active = quick?.key === key
          const found = count('quick', key)
          const held = count('quickHeld', key)
          return (
            <button
              key={key}
              type="button"
              aria-pressed={active}
              disabled={ready && found + held === 0 && !active}
              onClick={() => view.setLimits(active ? NO_LIMITS : limits)}
              className={`flex flex-col rounded-xl border px-3 py-2 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
                active ? 'border-gray-900 bg-gray-900 text-white' : 'border-gray-200 bg-white text-gray-900 hover:border-gray-400'
              }`}
            >
              <span className="flex w-full items-baseline justify-between gap-2 text-sm font-semibold">
                {label}
                {ready && <span className={active ? 'text-gray-200' : 'text-blue-600'}>{number(found)}</span>}
              </span>
              <span className={`text-xs ${active ? 'text-gray-300' : 'text-gray-500'}`}>{hint}</span>
            </button>
          )
        })}
      </fieldset>

      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="md:hidden flex w-full items-center justify-between rounded-lg border border-gray-300 bg-white px-4 py-3 text-sm font-medium text-gray-700"
      >
        <span>
          More filters
          {inUse > 0 && <span className="ml-2 rounded-full bg-blue-100 px-2 py-0.5 text-xs text-blue-700">{inUse}</span>}
        </span>
        <span aria-hidden="true">{open ? '▲' : '▼'}</span>
      </button>

      <fieldset
        disabled={!ready}
        className={`${open ? 'grid' : 'hidden'} min-w-0 grid-cols-2 gap-3 rounded-xl border border-gray-100 bg-white p-4 shadow-sm md:grid md:grid-cols-5 disabled:opacity-60`}
      >
        <legend className="sr-only">Filters</legend>
        <SearchBox key={view.clears} value={filters.q} onChange={q => setFilters({ q })} />
        {CHOICES.map((name, i) => (
          <ChoiceMenu
            key={name}
            label={CHOICE_TEXT[name]}
            options={options[name]}
            chosen={filters[name]}
            count={option => count(name, option)}
            onChange={chosen => setFilters({ [name]: chosen })}
            alignRight={i >= 3}
          />
        ))}
        <LimitSelect
          label="Quality grade"
          value={filters.grade}
          onChange={grade => setFilters({ grade: grade as QualityGrade | '' })}
          options={GRADE_STEPS.map(grade => ({ value: grade, text: grade === 'A+' ? 'A+' : `${grade} or better`, count: count('grade', grade) }))}
        />
        {NUMBER_LIMITS.map(name => {
          const value = filters[name]
          // An address can hold a limit that is not one of the steps.
          const steps = value == null || STEPS[name].includes(value) ? STEPS[name] : [...STEPS[name], value].sort((a, b) => a - b)
          return (
            <LimitSelect
              key={name}
              label={LIMIT_TEXT[name].label}
              help={name === 'mos' ? MOS_HELP : undefined}
              value={value == null ? '' : String(value)}
              onChange={next => setFilters({ [name]: next ? Number(next) : null })}
              options={steps.map(step => ({ value: String(step), text: LIMIT_TEXT[name].option(step), count: count(name, step), other: name === 'returns' ? count('returnsOther', step) : 0 }))}
            />
          )
        })}
        {showStatus && (
          <LimitSelect
            label="Status"
            value={filters.status}
            onChange={status => setFilters({ status: status as Filters['status'] })}
            options={(['analyzed', 'unanalyzed'] as const).map(status => ({ value: status, text: STATUS_TEXT[status], count: count('status', status) }))}
          />
        )}
      </fieldset>

      <Chips view={view} />
      <ListStatus total={total} ready={ready} failed={failed} onRetry={() => void loadStockList()} />
      {ready && (
        <p role="status" className="text-sm text-gray-500">
          <span className="font-medium text-gray-700">{number(view.rows.length)}</span>
          {filtered ? ` of ${number(view.total)} stocks match` : ' stocks'}
        </p>
      )}
      <ChecksNote view={view} />
      {filters.screen === 'capitulation' && <CapitulationNote />}
      {filters.screen === 'doubler' && (
        <p className="text-sm text-gray-500">
          Doubler needs a return of {(DOUBLER_RETURN * 100).toFixed(2)}% or more a year, MoS of {DOUBLER_MAX_MOS * 100}% or less, confidence of{' '}
          {DOUBLER_MIN_CONFIDENCE} or more, and high or medium confidence in the value itself.
        </p>
      )}
    </div>
  )
}

function SearchBox({ value, onChange }: { value: string; onChange: (text: string) => void }) {
  const [text, setText] = useState(value)
  const [seen, setSeen] = useState(value)
  const [sent, setSent] = useState(value)
  // Changed from outside, by Clear or a link. Our own change coming back must not undo later typing.
  if (value !== seen) {
    setSeen(value)
    if (value !== sent) setText(value)
    setSent(value)
  }

  // Browsers limit how often the address may change, so wait for a pause in the typing.
  useEffect(() => {
    if (text === value) return
    const timer = setTimeout(() => {
      setSent(text)
      onChange(text)
    }, 250)
    return () => clearTimeout(timer)
  }, [text, value, onChange])

  return (
    <label className="col-span-2 md:col-span-5">
      <span className="sr-only">Search ticker, name or industry</span>
      <input
        type="search"
        value={text}
        onChange={event => setText(event.target.value)}
        placeholder="Search ticker, name or industry..."
        className={`${control()} placeholder-gray-400`}
      />
    </label>
  )
}

interface LimitSelectProps {
  label: string
  help?: string
  value: string
  onChange: (value: string) => void
  /** `other`: stocks this choice reaches that MOSEE's checks keep out. */
  options: { value: string; text: string; count: number; other?: number }[]
}

function LimitSelect({ label, help, value, onChange, options }: LimitSelectProps) {
  return (
    <label className="min-w-0" title={help}>
      <span className={caption}>{label}</span>
      <select value={value} onChange={event => onChange(event.target.value)} className={control(value !== '')}>
        <option value="">Any</option>
        {options.map(option => (
          <option key={option.value} value={option.value} disabled={option.count + (option.other ?? 0) === 0 && option.value !== value}>
            {option.text} ({number(option.count)})
          </option>
        ))}
      </select>
    </label>
  )
}

interface ChoiceMenuProps {
  label: string
  options: string[]
  chosen: string[]
  count: (option: string) => number
  onChange: (chosen: string[]) => void
  alignRight: boolean
}

/** Tick as many as you like. */
function ChoiceMenu({ label, options, chosen, count, onChange, alignRight }: ChoiceMenuProps) {
  const [open, setOpen] = useState(false)
  const [find, setFind] = useState('')
  const box = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const id = useId()

  useEffect(() => {
    if (!open) return
    const onPointer = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', onPointer)
    return () => document.removeEventListener('pointerdown', onPointer)
  }, [open])

  const wanted = find.trim().toLowerCase()
  const shown = options.filter(option => option.toLowerCase().includes(wanted))
  // Choices that would leave nothing go to the bottom, greyed out.
  const usable = (option: string) => count(option) > 0 || chosen.includes(option)
  const ordered = [...shown.filter(usable), ...shown.filter(option => !usable(option))]

  return (
    <div
      ref={box}
      className={`relative min-w-0 ${open ? 'col-span-2 md:col-span-1' : ''}`}
      onKeyDown={event => {
        if (event.key !== 'Escape' || !open) return
        setOpen(false)
        button.current?.focus()
      }}
    >
      <span className={caption} id={`${id}-label`}>{label}</span>
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-labelledby={`${id}-label ${id}-value`}
        onClick={() => { setOpen(!open); setFind('') }}
        className={`${control(chosen.length > 0)} flex items-center justify-between gap-2`}
      >
        <span id={`${id}-value`} className="truncate">
          {chosen.length === 0 ? 'Any' : chosen.length === 1 ? chosen[0] : `${chosen.length} chosen`}
        </span>
        <span aria-hidden="true" className="text-xs text-gray-400">{open ? '▲' : '▼'}</span>
      </button>
      {open && (
        <div className={`z-20 mt-1 rounded-lg border border-gray-200 bg-white p-2 shadow-lg md:absolute md:w-72 ${alignRight ? 'md:right-0' : 'md:left-0'}`}>
          {options.length > 12 && (
            <input
              type="search"
              value={find}
              onChange={event => setFind(event.target.value)}
              aria-label={`Find in ${label.toLowerCase()}`}
              placeholder="Find..."
              className={`${control()} mb-2`}
            />
          )}
          <div role="group" aria-labelledby={`${id}-label`} className="max-h-72 overflow-y-auto overscroll-contain">
            {ordered.map(option => (
              <label
                key={option}
                className={`flex items-center gap-2 rounded px-2 py-2 text-sm md:py-1.5 ${usable(option) ? 'cursor-pointer text-gray-900 hover:bg-gray-50' : 'text-gray-400'}`}
              >
                <input
                  type="checkbox"
                  checked={chosen.includes(option)}
                  disabled={!usable(option)}
                  onChange={() => onChange(chosen.includes(option) ? chosen.filter(item => item !== option) : [...chosen, option])}
                />
                <span className="min-w-0 flex-1">{option}</span>
                <span className="tabular-nums text-gray-500">{number(count(option))}</span>
              </label>
            ))}
            {ordered.length === 0 && <p className="px-2 py-2 text-sm text-gray-500">Nothing by that name.</p>}
          </div>
          {chosen.length > 0 && (
            <button type="button" onClick={() => onChange([])} className="mt-1 w-full rounded px-2 py-2 text-left text-sm text-blue-600 hover:bg-gray-50">
              Clear {label.toLowerCase()}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

/** Everything that is switched on, each with its own way off. */
function Chips({ view }: { view: StockView }) {
  const { filters, setFilters, clearFilters, filtered } = view
  if (!filtered) return null
  const chips: { text: string; off: Partial<Filters> }[] = []
  if (filters.q) chips.push({ text: `“${filters.q}”`, off: { q: '' } })
  if (filters.screen) {
    const screen = QUICK.find(quick => quick.limits.screen === filters.screen)
    chips.push({ text: screen?.label ?? filters.screen, off: { screen: '' } })
  }
  if (filters.grade) chips.push({ text: filters.grade === 'A+' ? 'Grade A+' : `Grade ${filters.grade} or better`, off: { grade: '' } })
  for (const name of NUMBER_LIMITS) {
    const value = filters[name]
    if (value != null) chips.push({ text: LIMIT_TEXT[name].chip(value), off: { [name]: null } })
  }
  if (filters.status) chips.push({ text: STATUS_TEXT[filters.status], off: { status: '' } })
  for (const name of CHOICES) {
    for (const value of filters[name]) {
      chips.push({ text: value === 'Unknown' ? `${CHOICE_TEXT[name]} unknown` : value, off: { [name]: filters[name].filter(item => item !== value) } })
    }
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      {chips.map(({ text, off }) => (
        <button
          key={text}
          type="button"
          onClick={() => setFilters(off)}
          aria-label={`Remove filter: ${text}`}
          className="flex items-center gap-1.5 rounded-full bg-blue-100 px-3 py-1.5 text-sm text-blue-800 hover:bg-blue-200"
        >
          {text}
          <span aria-hidden="true">×</span>
        </button>
      ))}
      <button type="button" onClick={clearFilters} className="px-2 py-1.5 text-sm text-blue-600 hover:text-blue-700">
        Clear all
      </button>
    </div>
  )
}

/** A return limit also applies MOSEE's checks. Say so, and let the stocks they stop be seen. */
function ChecksNote({ view }: { view: StockView }) {
  const { filters: { held }, result, rows, setFilters } = view
  const checks = result?.checks
  if (!checks) return null
  const stopped = held ? rows.length : checks.other
  if (!held && stopped === 0) return null
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      <p>
        {held
          ? <><span className="font-semibold">These {number(stopped)} did not pass MOSEE&apos;s checks.</span> Do not rely on the return shown for them.</>
          : <><span className="font-semibold">{number(stopped)} more held back.</span> They show this return, but it cannot be relied on.</>}{' '}
        <button type="button" onClick={() => setFilters({ held: !held })} className="font-semibold underline">
          {held ? `Back to the ${number(checks.other)} that passed` : 'Show them'}
        </button>
      </p>
      <p className="mt-1 text-amber-800">
        {checks.reasons.map(([reason, times]) => `${reason[0].toUpperCase()}${reason.slice(1)}: ${number(times)}`).join(' · ')}
        {checks.reasons.length > 1 && ' (a stock can have more than one)'}
      </p>
    </div>
  )
}

/** What this screen is, and what it deliberately does not tell you. */
function CapitulationNote() {
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      <p className="font-semibold">These are candidates, not conclusions.</p>
      <p className="mt-1 text-amber-800">
        The price is down 30% to 85% and has fallen further than earning power. Scores are out of 90, not 100. The
        last 10 points, whether the problem is temporary or permanent, are your judgement. To add them, open a
        stock&apos;s <span className="font-medium">Capitulation</span> tab and answer the three questions. A stock
        that is not here may have been refused for missing data or excluded on solvency, not scored low.
      </p>
    </div>
  )
}
