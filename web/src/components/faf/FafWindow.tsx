'use client'

import { useEffect, useRef, useState, useSyncExternalStore, type KeyboardEvent } from 'react'
import dynamic from 'next/dynamic'
import { usePathname } from 'next/navigation'
import { useSession } from 'next-auth/react'
import { closeFaf, tickerOn, useFafWindow } from './faf-window'

const FafChat = dynamic(() => import('./FafChat').then(module => module.FafChat), { ssr: false })

const WIDE = '(min-width: 64rem)'
const watchWidth = (listener: () => void) => {
  const query = window.matchMedia(WIDE)
  query.addEventListener('change', listener)
  return () => query.removeEventListener('change', listener)
}

/** The height left above a phone's keyboard, which otherwise covers the box to type in. */
function useVisibleHeight(watching: boolean): number | undefined {
  const [height, setHeight] = useState<number>()
  useEffect(() => {
    const screen = window.visualViewport
    if (!watching || !screen) return
    const measure = () => setHeight(screen.height)
    const first = setTimeout(measure, 0)
    screen.addEventListener('resize', measure)
    screen.addEventListener('scroll', measure)
    return () => {
      clearTimeout(first)
      screen.removeEventListener('resize', measure)
      screen.removeEventListener('scroll', measure)
    }
  }, [watching])
  return watching ? height : undefined
}

/**
 * FAF's window, shaped like Herbie's in HortiTrack: beside the page on a computer, so the
 * page can still be used, and over the whole screen on a phone.
 */
export function FafWindow() {
  const { open, ticker, visit } = useFafWindow()
  const { data, status } = useSession()
  const pageTicker = tickerOn(usePathname())
  const wide = useSyncExternalStore(watchWidth, () => window.matchMedia(WIDE).matches, () => false)
  const height = useVisibleHeight(open && !wide)
  const dialog = useRef<HTMLDialogElement>(null)
  const signedIn = status === 'authenticated'
  const reader = data?.user?.id ?? data?.user?.email ?? ''

  // Stays once it has been opened, so a closed window keeps its place in the chat.
  const [opened, setOpened] = useState(false)
  if (open && !opened) setOpened(true)
  const there = opened && signedIn
  // Kept here, so opening the chat about another stock does not lose what was being typed.
  const [draft, setDraft] = useState({ reader, text: '' })

  useEffect(() => {
    const box = dialog.current
    if (!there || !open || !box) return
    if (wide) box.show()
    else box.showModal()
    // Not the box to type in on a phone: its keyboard would cover the suggestions.
    if (!wide) box.focus()
    return () => box.close()
  }, [there, open, wide])

  if (!there) return null
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== 'Escape' || event.defaultPrevented) return
    event.preventDefault()
    closeFaf()
  }
  return (
    <dialog
      ref={dialog}
      tabIndex={-1}
      id="faf-window"
      aria-label="FAF"
      onKeyDown={onKeyDown}
      // Android's Back closes it without a key. Changing shape also closes it, for a moment.
      onClose={() => { if (!dialog.current?.open) closeFaf() }}
      style={height ? { height } : undefined}
      className={`fixed z-[80] m-0 max-h-none max-w-none flex-col overflow-hidden border-gray-200 bg-white p-0 text-gray-900 outline-none open:flex ${
        wide ? 'top-0 right-0 bottom-0 left-auto h-dvh w-[380px] border-l shadow-2xl'
          : 'inset-x-0 top-0 h-dvh w-full transition-transform duration-200 open:starting:translate-y-4 motion-reduce:transition-none'
      }`}
    >
      <FafChat
        key={`${reader} ${visit}`}
        ticker={ticker}
        pageTicker={pageTicker}
        firstName={data?.user?.name?.trim().split(/\s+/)[0] ?? ''}
        draft={draft.reader === reader ? draft.text : ''}
        onDraft={change => setDraft(now => ({ reader, text: change(now.reader === reader ? now.text : '') }))}
        wide={wide}
        open={open}
      />
    </dialog>
  )
}
