'use client'

import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import type { FafConversation } from '@/lib/faf-chat'
import { FafHistory } from './FafHistory'
import { Message, Thinking } from './FafMessages'
import { FafOrb, type OrbState } from './FafOrb'
import { closeFaf, nowAbout, openFaf, setFafBusy } from './faf-window'
import { Icon } from './icons'

const CHECK_EVERY_MS = 2_000
const GIVE_UP_MS = 20_000
const MAX_QUESTION = 1_000
/** Checks that fail in a row before the reader is told. */
const TROUBLE = 4
const NO_STEPS = { lookups: 0, searches: 0, pagesOpened: 0 }

const WITH_REPORT = ['What worries you most?', 'Is the problem temporary or lasting?', 'Why does MOSEE rate it this way?', 'What should I find out first?']
// The stock page itself answers what it does, what has changed and whether it is cheap.
const WITHOUT_REPORT = ['Why has the price moved so much?', 'Who are its main competitors?', 'What do customers say about it?', 'What am I missing?']
const ANYTHING = ['Compare two companies for me', 'What are the signs of a business in decline?', 'How do I tell if a cheap stock is a trap?']

const day = (date: string) => new Date(date).toLocaleDateString('en-IE', { day: 'numeric', month: 'long', year: 'numeric' })

function greeting(name: string) {
  const hour = new Date().getHours()
  return `Good ${hour < 12 ? 'morning' : hour < 18 ? 'afternoon' : 'evening'}${name ? `, ${name}` : ''}`
}

const headerButton = 'flex h-10 min-w-10 cursor-pointer items-center justify-center gap-1 rounded-lg px-2 text-xs text-gray-500 hover:bg-gray-100 hover:text-gray-900'

/** FAF's chat, laid out like Herbie's in HortiTrack. */
export function FafChat({ ticker, pageTicker, firstName, draft: question, onDraft, wide, open }: {
  /** The stock the window was opened on. */
  ticker: string | null
  /** The stock on the page behind it. */
  pageTicker: string | null
  firstName: string
  /** What is typed and not yet sent. */
  draft: string
  onDraft: (change: (draft: string) => string) => void
  wide: boolean
  open: boolean
}) {
  const [chat, setChat] = useState<FafConversation | null>(null)
  /** The question on its way, shown at once. */
  const [sending, setSending] = useState<string | null>(null)
  const [stopping, setStopping] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [missed, setMissed] = useState(0)
  const [history, setHistory] = useState(false)
  const body = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  /** Goes up when the chat on show changes, so an answer about the last one is not put in it. */
  const turn = useRef(0)

  const firstAbout = useRef(ticker)
  const id = chat?.id ?? null
  const check = useCallback(async () => {
    const mine = turn.current
    const which = id ? `?id=${id}` : firstAbout.current ? `?ticker=${encodeURIComponent(firstAbout.current)}` : ''
    try {
      const response = await fetch(`/api/faf-chat${which}`, { signal: AbortSignal.timeout(GIVE_UP_MS) })
      if (!response.ok) throw new Error(String(response.status))
      const found: FafConversation = await response.json()
      if (mine !== turn.current) return
      setChat(found)
      setMissed(0)
    } catch {
      // Often only a moment offline, and the next check picks it up.
      if (mine === turn.current) setMissed(count => count + 1)
    }
  }, [id])

  const working = Boolean(chat?.working)
  const loaded = chat !== null
  useEffect(() => {
    if (loaded && !working) return
    // One at a time: a slow check that came back after a newer one would undo it.
    let over = false
    const next = async () => {
      await check()
      if (!over) timer = setTimeout(next, CHECK_EVERY_MS)
    }
    let timer = setTimeout(next, 0)
    return () => {
      over = true
      clearTimeout(timer)
    }
  }, [working, loaded, check])

  const busy = working || sending !== null
  useEffect(() => {
    setFafBusy(busy)
    return () => setFafBusy(false)
  }, [busy])

  const messages = chat?.messages ?? []
  const shown = messages.length + (sending ? 1 : 0)
  useEffect(() => {
    if (open) body.current?.scrollTo({ top: shown > 0 ? body.current.scrollHeight : 0 })
  }, [shown, busy, open])

  // On a computer the box is ready to type in. On a phone that would bring up the keyboard.
  const ready = loaded && open && wide && !history
  useEffect(() => {
    if (ready) box.current?.focus()
  }, [ready])

  useEffect(() => {
    if (!box.current) return
    box.current.style.height = 'auto'
    box.current.style.height = `${box.current.scrollHeight}px`
  }, [question, loaded, open])

  /** Puts another chat on show. Checks already on their way were about the last one. */
  const show = (next: FafConversation) => {
    turn.current++
    setChat(next)
  }

  const startNew = () => {
    const about = chat?.about?.ticker === pageTicker ? chat?.about ?? null
      : pageTicker ? { ticker: pageTicker, name: null, reportedOn: null } : null
    show({ id: null, about, messages: [], working: null, stopped: false, problem: null, ended: null, left: chat?.left ?? 1 })
    setError(null)
    setHistory(false)
    nowAbout(pageTicker)
    box.current?.focus()
  }

  const pick = async (wanted: string) => {
    setHistory(false)
    if (wanted === id) return
    const mine = ++turn.current
    setError(null)
    try {
      const response = await fetch(`/api/faf-chat?id=${wanted}`)
      if (!response.ok) throw new Error(String(response.status))
      const found: FafConversation = await response.json()
      if (mine !== turn.current) return
      show(found)
      nowAbout(found.about?.ticker ?? null)
    } catch {
      if (mine === turn.current) setError('That chat could not be opened. Please try again.')
    }
  }

  const goesOn = chat?.id && !chat.ended ? chat.id : null
  const send = async (text: string) => {
    const words = text.trim()
    if (!chat || !words || busy) return
    const to = goesOn ?? crypto.randomUUID()
    const mine = ++turn.current
    setSending(words)
    setError(null)
    // A suggestion leaves what was being typed where it is.
    const typed = text === question
    if (typed) onDraft(() => '')
    // A suggestion disappears once it is pressed, and would take the focus with it.
    if (wide) box.current?.focus()
    let sent = false
    let problem = 'MOSEE could not be reached. Check whether your question is there before you ask again.'
    try {
      const response = await fetch('/api/faf-chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: to, question: words, questionId: crypto.randomUUID(), ticker: chat.about?.ticker ?? null }),
      })
      sent = response.ok
      if (!sent) problem = (await response.json().catch(() => null))?.error ?? 'FAF did not get that. Please try again.'
    } catch {
      // The words above say it.
    }
    setSending(null)
    if (!sent && typed) onDraft(now => (now ? `${words}\n${now}` : words))
    if (mine !== turn.current) return
    if (sent) {
      // FAF has it, so it stays on show and the checks go on even if the next one fails.
      show({
        ...chat, id: to, problem: null, ended: null, stopped: false, working: NO_STEPS,
        messages: [...(goesOn ? messages : []), { id: 'sent', from: 'reader', text: words }],
      })
    } else setError(problem)
  }

  const stop = async () => {
    if (!id) return
    setStopping(true)
    try {
      const response = await fetch('/api/faf-chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, stop: true }),
      })
      if (!response.ok) throw new Error(String(response.status))
    } catch {
      setError('FAF could not be stopped. Please try again.')
    } finally {
      setStopping(false)
    }
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    void send(question)
  }
  const onKeyDown = (event: KeyboardEvent) => {
    // Return sends on a computer. On a phone it starts a new line, as there is a button.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing || matchMedia('(pointer: coarse)').matches) return
    event.preventDefault()
    void send(question)
  }

  const about = chat?.about ?? null
  const unwell = !busy && Boolean(chat?.problem || error)
  const orb: OrbState = busy ? 'thinking' : unwell ? 'error' : 'idle'
  const closed = Boolean(chat) && !goesOn && chat!.left === 0
  const starters = !about ? ANYTHING : about.reportedOn ? WITH_REPORT : WITHOUT_REPORT
  const last = messages.findLast(message => message.from === 'reader')

  return (
    <>
      <div inert={history} className="flex min-h-0 flex-1 flex-col">
      <header className="flex items-center justify-between gap-2 border-b border-gray-200 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <FafOrb state={orb} size={22} />
          <div className="flex min-w-0 flex-col leading-tight">
            <h2 className="text-sm font-semibold">FAF</h2>
            <span className="truncate text-[11px] text-gray-500">{busy ? 'Working on it…' : 'Your scuttlebutt researcher'}</span>
          </div>
        </div>
        <div className="flex shrink-0 items-center">
          <button type="button" onClick={() => setHistory(true)} disabled={sending !== null} aria-label="Recent chats" title="Recent chats" className={`${headerButton} disabled:cursor-default disabled:opacity-50`}><Icon name="history" /></button>
          {shown > 0 && !sending && <button type="button" onClick={startNew} className={headerButton}><Icon name="fresh" className="h-3.5 w-3.5" />New</button>}
          <button type="button" onClick={closeFaf} aria-label="Close FAF" title="Close" className={headerButton}><Icon name="close" /></button>
        </div>
      </header>

      {chat && (about || pageTicker) && (
        <div className="flex items-center justify-between gap-3 border-b border-gray-200 bg-gray-50 px-3 text-xs text-gray-600">
          <p className="min-w-0 truncate py-2">
            {about ? `About ${about.name && about.name !== about.ticker ? `${about.name} (${about.ticker})` : about.ticker}` : 'Not about one stock'}
            {about?.reportedOn && ` · report of ${day(about.reportedOn)}`}
          </p>
          {pageTicker && pageTicker !== about?.ticker && !sending && (
            <button type="button" onClick={() => openFaf(pageTicker)} className="min-h-9 shrink-0 cursor-pointer font-medium text-indigo-700 hover:text-indigo-900">Ask about {pageTicker}</button>
          )}
        </div>
      )}

      <div ref={body} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-5">
        {!chat ? (
          <p className="flex h-full items-center justify-center text-center text-sm text-gray-600">
            {missed < TROUBLE ? 'Opening your chat…' : 'The chat with FAF cannot be opened right now. It keeps trying.'}
          </p>
        ) : shown === 0 ? (
          <div className="mx-auto flex min-h-full max-w-md flex-col items-center justify-center gap-5 text-center">
            <FafOrb state={question.trim() ? 'speaking' : 'idle'} size={56} />
            <div className="faf-fade-in space-y-2">
              <h3 className="text-2xl font-semibold tracking-tight">{greeting(firstName)}</h3>
              <p className="mx-auto max-w-sm text-sm leading-relaxed text-gray-600">
                {about
                  ? `Ask me anything about ${about.name ?? about.ticker}.${about.reportedOn ? ' I have my report to hand.' : ' I can look things up as we talk.'}`
                  : 'Ask me about any company, or about investing. I can check MOSEE and look things up on the web.'}
              </p>
            </div>
            {!closed && (
              <div className="grid w-full gap-2">
                {starters.map((starter, i) => (
                  <button
                    key={starter}
                    type="button"
                    onClick={() => void send(starter)}
                    style={{ animationDelay: `${120 + i * 60}ms` }}
                    className="faf-fade-in group flex min-h-12 cursor-pointer items-center justify-between gap-2 rounded-2xl border border-gray-200 bg-white px-4 py-2.5 text-left text-[15px] shadow-sm transition hover:border-indigo-300 hover:shadow-md"
                  >
                    {starter}
                    <Icon name="send" className="h-3.5 w-3.5 rotate-45 text-gray-400 group-hover:text-indigo-600" />
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="mx-auto flex min-h-full max-w-2xl flex-col justify-end gap-6">
            <ul className="space-y-6" aria-live="polite">
              {/* A sent question gets its real id a moment later, so ids would draw it twice. */}
              {messages.map((message, i) => <Message key={i} message={message} />)}
              {sending && <Message key={messages.length} message={{ id: 'sending', from: 'reader', text: sending }} />}
            </ul>
            {busy && <Thinking steps={sending ? NO_STEPS : chat.working ?? NO_STEPS} />}
            {!busy && chat.stopped && <p className="text-xs text-gray-500">Stopped.</p>}
            {!busy && (chat.problem || chat.ended) && (
              <div className="faf-fade-in rounded-2xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                <p>{chat.problem ?? `${chat.ended}${closed ? '' : ' Your next question starts a new chat.'}`}</p>
                {chat.problem && last && (
                  <button type="button" onClick={() => void send(last.text)} className="mt-2 h-10 cursor-pointer rounded-full border border-amber-300 bg-white px-4 font-medium hover:bg-amber-100">Try again</button>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="px-3 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className="mx-auto max-w-2xl">
          {working && missed >= TROUBLE && <p className="mb-2 text-xs text-amber-800">MOSEE cannot reach FAF at the moment. It keeps trying, and your question is safe.</p>}
          {error && <p role="alert" className="mb-2 text-xs text-red-700">{error}</p>}
          {closed ? <p className="py-3 text-sm text-gray-600">No new chats left this month. You can still go on with a recent one.</p> : (
            <form
              onSubmit={onSubmit}
              className={`flex items-end gap-1 rounded-[26px] border bg-white p-1.5 pl-3 shadow-sm ${busy ? 'faf-glow-ring border-transparent' : 'border-gray-300 focus-within:border-gray-400 focus-within:shadow-md'}`}
            >
              <textarea
                ref={box}
                value={question}
                onChange={event => onDraft(() => event.target.value)}
                onKeyDown={onKeyDown}
                rows={1}
                maxLength={MAX_QUESTION}
                disabled={!chat}
                aria-label="Message FAF"
                placeholder={busy ? 'FAF is working…' : 'Ask FAF anything…'}
                className="max-h-40 min-h-11 min-w-0 flex-1 resize-none bg-transparent px-1 py-2.5 text-base leading-6 outline-none placeholder:text-gray-500 lg:text-sm lg:leading-6"
              />
              {busy ? (
                <button type="button" onClick={stop} disabled={!working || stopping} aria-label="Stop" title="Stop" className="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-full bg-gray-900 text-white hover:bg-gray-700 disabled:opacity-50">
                  <span className="h-3 w-3 rounded-[2px] bg-current" />
                </button>
              ) : (
                <button type="submit" disabled={!chat || !question.trim()} aria-label="Send" title="Send" className="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center rounded-full bg-indigo-600 text-white transition-transform hover:bg-indigo-700 active:scale-90 disabled:cursor-not-allowed disabled:opacity-50">
                  <Icon name="send" className="h-5 w-5" />
                </button>
              )}
            </form>
          )}
          <p className="mt-2 text-center text-[11px] leading-snug text-gray-500">Written by AI, so open the link before you rely on a fact. Only you see your chats.</p>
        </div>
      </div>

      </div>
      {history && <FafHistory current={id} onPick={pick} onNew={startNew} onClose={() => setHistory(false)} />}
    </>
  )
}
