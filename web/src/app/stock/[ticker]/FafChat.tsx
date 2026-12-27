'use client'

import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import type { FafConversation, FafMessage } from '@/lib/faf-chat'
import { replyBlocks, type Piece } from '@/lib/faf-reply'

const CHECK_EVERY_MS = 2_500
const MAX_QUESTION = 1_000
/** Checks that fail in a row before the reader is told. */
const TROUBLE = 4
const STARTERS = [
  'What worries you most?',
  'Is the problem temporary or lasting?',
  'Why does MOSEE rate it this way?',
  'What should I find out first?',
]

function Words({ pieces, unseen }: { pieces: Piece[]; unseen: string[] }) {
  return pieces.map((piece, i) => {
    const text = piece.bold ? <strong className="font-semibold text-gray-900">{piece.text}</strong> : piece.text
    if (!piece.url) return <span key={i}>{text}</span>
    // A link FAF did not get from anywhere may be made up, so it is not one to tap.
    if (unseen.includes(piece.url)) return <span key={i}>{text} <span className="text-amber-800">(source not found)</span></span>
    return (
      <a key={i} href={piece.url} target="_blank" rel="noopener noreferrer nofollow" className="text-blue-600 underline hover:text-blue-700">
        {text}
      </a>
    )
  })
}

function Message({ message }: { message: FafMessage }) {
  if (message.from === 'reader') {
    return (
      <li className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-indigo-600 px-4 py-2 text-sm text-white whitespace-pre-wrap break-words">
        <span className="sr-only">You: </span>{message.text}
      </li>
    )
  }
  return (
    <li className="mr-auto max-w-[95%] sm:max-w-[85%] rounded-2xl rounded-bl-sm bg-gray-100 px-4 py-3 text-sm text-gray-800 space-y-2 break-words">
      <span className="sr-only">FAF: </span>
      {replyBlocks(message.text).map((block, i) => block.list ? (
        <ul key={i} className="list-disc pl-5 space-y-1">
          {block.lines.map((line, j) => <li key={j}><Words pieces={line} unseen={message.unseen ?? []} /></li>)}
        </ul>
      ) : (
        <p key={i}>
          {block.lines.map((line, j) => <span key={j}>{j > 0 && <br />}<Words pieces={line} unseen={message.unseen ?? []} /></span>)}
        </p>
      ))}
    </li>
  )
}

function doing({ searches, pagesOpened }: { searches: number; pagesOpened: number }) {
  if (pagesOpened > 0) return `FAF is reading: ${pagesOpened} ${pagesOpened === 1 ? 'page' : 'pages'} opened`
  return searches > 0 ? 'FAF is searching the web' : 'FAF is thinking'
}

/** The chat under FAF's report. `report` is the report's date, which says which one it is about. */
export function FafChat({ ticker, report }: { ticker: string; report: string }) {
  const [chat, setChat] = useState<FafConversation | null>(null)
  const [question, setQuestion] = useState('')
  /** The question on its way, shown at once. */
  const [sending, setSending] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [fresh, setFresh] = useState(false)
  const [missed, setMissed] = useState(0)
  const end = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  const address = `/api/faf/${encodeURIComponent(ticker)}/chat`

  const check = useCallback(async () => {
    try {
      const response = await fetch(address)
      if (!response.ok) throw new Error(String(response.status))
      setChat(await response.json())
      setMissed(0)
    } catch {
      // Often only a moment offline, and the next check picks it up.
      setMissed(count => count + 1)
    }
  }, [address])

  const working = Boolean(chat?.working)
  const loaded = chat !== null
  useEffect(() => {
    const first = setTimeout(check, 0)
    const timer = working || !loaded ? setInterval(check, CHECK_EVERY_MS) : undefined
    return () => {
      clearTimeout(first)
      clearInterval(timer)
    }
  }, [working, loaded, check])

  const messages = fresh ? [] : chat?.messages ?? []
  const shown = messages.length + (sending ? 1 : 0)
  // Follows the talk once this person has said something, but never moves the page by itself on arrival.
  const spoke = useRef(false)
  useEffect(() => {
    if (spoke.current) end.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [shown])

  const startsNew = fresh || Boolean(chat?.ended) || !chat?.messages.length
  const send = async (text: string) => {
    const words = text.trim()
    if (!words || sending || working) return
    spoke.current = true
    setSending(words)
    setError(null)
    setQuestion('')
    let sent = false
    try {
      const response = await fetch(address, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: words, report, replace: fresh || chat?.ended ? chat?.id : null }),
      })
      sent = response.ok
      if (!sent) setError((await response.json().catch(() => null))?.error ?? 'FAF did not get that. Please try again.')
    } catch {
      setError('MOSEE could not be reached. Check whether your question is there before you ask again.')
    }
    if (sent) {
      // FAF has it, so it stays on the page and the checks go on even if the next one fails.
      setChat(now => now && {
        ...now, problem: null, ended: null, working: { searches: 0, pagesOpened: 0 },
        messages: [...(startsNew ? [] : now.messages), { id: 'sent', from: 'reader', text: words }],
      })
      setFresh(false)
    } else setQuestion(words)
    setSending(null)
    await check()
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

  if (!chat) return missed < TROUBLE ? null : <p className="mt-6 text-sm text-gray-600">The chat with FAF could not be opened. Reload the page to try again.</p>
  const closed = startsNew && chat.left === 0
  return (
    <section aria-label="Talk to FAF" className="mt-6 border-t border-gray-100 pt-5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="font-semibold text-gray-900">Talk to FAF about this</h3>
        {messages.length > 0 && !working && !sending && !chat.ended && chat.left > 0 && (
          <button type="button" onClick={() => { setFresh(true); setError(null); box.current?.focus() }} className="min-h-11 cursor-pointer text-sm text-blue-600 hover:text-blue-700">
            Start again
          </button>
        )}
      </div>

      {shown > 0 && (
        <ul className="mt-3 space-y-3" aria-live="polite">
          {messages.map(message => <Message key={message.id} message={message} />)}
          {sending && <Message message={{ id: 'sending', from: 'reader', text: sending }} />}
          {(working || sending) && (
            <li className="mr-auto w-fit rounded-2xl rounded-bl-sm bg-gray-100 px-4 py-3 text-sm text-gray-600 motion-safe:animate-pulse">
              {doing(!sending && chat.working ? chat.working : { searches: 0, pagesOpened: 0 })}
            </li>
          )}
        </ul>
      )}
      {!fresh && (chat.problem || chat.ended) && !sending && (
        <p className="mt-3 text-sm text-amber-800">{chat.problem ?? `${chat.ended}${closed ? '' : ' Your next question starts a new chat.'}`}</p>
      )}
      {working && missed >= TROUBLE && (
        <p className="mt-3 text-sm text-amber-800">MOSEE cannot reach FAF at the moment. It keeps trying, and your question is safe.</p>
      )}
      {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}

      {closed ? (
        <p className="mt-3 text-sm text-gray-600">No new chats left this month.</p>
      ) : (
        <>
          {shown === 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {STARTERS.map(starter => (
                <button key={starter} type="button" onClick={() => void send(starter)} className="min-h-11 cursor-pointer rounded-full border border-gray-300 px-4 text-sm text-gray-700 hover:bg-gray-50">
                  {starter}
                </button>
              ))}
            </div>
          )}
          <form onSubmit={onSubmit} className="mt-3 flex items-end gap-2">
            <textarea
              ref={box}
              value={question}
              onChange={event => setQuestion(event.target.value)}
              onKeyDown={onKeyDown}
              rows={2}
              maxLength={MAX_QUESTION}
              aria-label="Your question for FAF"
              placeholder="Ask FAF anything about this company"
              className="min-w-0 flex-1 resize-y rounded-lg border border-gray-300 px-3 py-2 text-base text-gray-900 sm:text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
            <button
              type="submit"
              disabled={!question.trim() || working || sending !== null}
              className="min-h-11 cursor-pointer rounded-lg bg-indigo-600 px-5 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </>
      )}
      <div ref={end} className="scroll-mb-24">
        <p className="mt-2 text-xs text-gray-500">
          Written by AI. MOSEE checks that FAF saw the pages it links to, but not what it says about them. Only you see this chat.
        </p>
      </div>
    </section>
  )
}
