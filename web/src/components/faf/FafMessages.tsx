import { useEffect, useState } from 'react'
import type { FafMessage, FafSteps } from '@/lib/faf-chat'
import { replyBlocks, type Piece } from '@/lib/faf-reply'
import { FafOrb } from './FafOrb'
import { Icon } from './icons'

function Words({ pieces, unseen }: { pieces: Piece[]; unseen: string[] }) {
  return pieces.map((piece, i) => {
    const text = piece.bold ? <strong className="font-semibold">{piece.text}</strong> : piece.text
    if (!piece.url) return <span key={i}>{text}</span>
    // A link FAF did not get from anywhere may be made up, so it is not one to tap.
    if (unseen.includes(piece.url)) return <span key={i}>{text} <span className="text-amber-800">(source not found)</span></span>
    return (
      <a key={i} href={piece.url} target="_blank" rel="noopener noreferrer nofollow" className="text-indigo-700 underline underline-offset-2">
        {text}
      </a>
    )
  })
}

const times = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`
const done = ({ lookups, searches, pagesOpened }: FafSteps) => [
  ...(lookups > 0 ? ["Checked MOSEE's figures"] : []),
  ...(searches > 0 ? [`Searched the web${searches > 1 ? ` ×${searches}` : ''}`] : []),
  ...(pagesOpened > 0 ? [`Opened ${times(pagesOpened, 'page', 'pages')}`] : []),
]

/** What FAF is doing now, with what it has done so far ticked off beneath. */
export function Thinking({ steps }: { steps: FafSteps }) {
  const [since] = useState(() => Date.now())
  const [now, setNow] = useState(since)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  const seconds = Math.floor((now - since) / 1000)
  const finished = done(steps)
  const doing = steps.pagesOpened > 0 ? 'Reading' : steps.searches > 0 ? 'Searching' : finished.length > 0 ? 'Putting it together' : 'Thinking'
  return (
    <div className="faf-fade-in flex flex-col gap-2">
      <div className="flex items-center gap-3">
        <FafOrb state="thinking" size={20} />
        <span role="status" className="faf-shimmer-text text-[15px]">{doing}…</span>
        {seconds >= 2 && <span className="text-xs tabular-nums text-gray-500">{seconds}s</span>}
      </div>
      <ul className="ml-8 space-y-1">
        {finished.map(step => (
          <li key={step} className="flex items-center gap-1.5 text-xs text-gray-500"><Icon name="check" className="h-3 w-3 text-indigo-600" />{step}</li>
        ))}
      </ul>
    </div>
  )
}

function Copy({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // Some browsers refuse. The words can still be selected.
    }
  }
  return (
    <button type="button" onClick={copy} aria-label={copied ? 'Copied' : 'Copy answer'} title="Copy answer" className="-ml-3 flex h-10 w-10 cursor-pointer items-center justify-center rounded-full text-gray-500 hover:bg-gray-100 hover:text-gray-900">
      <Icon name={copied ? 'check' : 'copy'} className="h-3.5 w-3.5" />
    </button>
  )
}

/** The reader's words sit in a bubble. FAF's take the whole width, as Herbie's do. */
export function Message({ message }: { message: FafMessage }) {
  if (message.from === 'reader') {
    return (
      <li className="faf-fade-in ml-auto w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-[20px] rounded-br-md bg-indigo-600 px-4 py-2.5 text-[15px] leading-6 text-white">
        <span className="sr-only">You: </span>{message.text}
      </li>
    )
  }
  const unseen = message.unseen ?? []
  const steps = message.steps ? done(message.steps) : []
  return (
    <li className="faf-fade-in min-w-0 break-words text-[15px] leading-7">
      <span className="sr-only">FAF: </span>
      {steps.length > 0 && (
        <p className="mb-2 flex items-center gap-1 text-xs text-gray-500"><Icon name="check" className="h-3 w-3 text-indigo-600" />{steps.join(' · ')}</p>
      )}
      <div className="space-y-2.5">
        {replyBlocks(message.text).map((block, i) => block.list ? (
          <ul key={i} className="list-disc space-y-1.5 pl-5 marker:text-gray-400">
            {block.lines.map((line, j) => <li key={j} className="pl-1"><Words pieces={line} unseen={unseen} /></li>)}
          </ul>
        ) : (
          <p key={i}>
            {block.lines.map((line, j) => <span key={j}>{j > 0 && <br />}<Words pieces={line} unseen={unseen} /></span>)}
          </p>
        ))}
      </div>
      <Copy text={message.text} />
    </li>
  )
}
