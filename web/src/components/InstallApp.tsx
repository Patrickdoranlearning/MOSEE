'use client'

import { useSyncExternalStore } from 'react'

// Chrome and Edge offer this event; Safari has no equivalent, so iPhones get instructions.
interface InstallPrompt extends Event {
  prompt(): Promise<unknown>
}

let installPrompt: InstallPrompt | null = null
const listeners = new Set<() => void>()

function setPrompt(next: InstallPrompt | null) {
  installPrompt = next
  listeners.forEach(listener => listener())
}

// The browser fires this once, early, and long before anybody opens the menu.
if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', event => {
    event.preventDefault()
    setPrompt(event as InstallPrompt)
  })
  window.addEventListener('appinstalled', () => setPrompt(null))
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function isInstalled() {
  return window.matchMedia('(display-mode: standalone)').matches
    || (navigator as Navigator & { standalone?: boolean }).standalone === true
}

function isApplePhone() {
  return /iPhone|iPad|iPod/.test(navigator.userAgent)
    // An iPad reports itself as a Mac.
    || (navigator.userAgent.includes('Macintosh') && navigator.maxTouchPoints > 1)
}

export function InstallApp() {
  const prompt = useSyncExternalStore(subscribe, () => installPrompt, () => null)
  if (typeof window === 'undefined' || isInstalled()) return null

  if (prompt) {
    return (
      <button
        onClick={() => {
          void prompt.prompt()
          // The browser lets each prompt be used once.
          setPrompt(null)
        }}
        className="mt-2 w-full rounded-xl bg-blue-600 py-3 font-semibold text-white active:bg-blue-700"
      >
        Install MOSEE on this phone
      </button>
    )
  }

  return (
    <div className="mt-2 rounded-xl bg-gray-50 border border-gray-200 px-4 py-3 text-sm text-gray-600">
      <p className="font-semibold text-gray-900">Put MOSEE on your home screen</p>
      <p className="mt-1">
        {isApplePhone()
          ? 'Tap the Share button, then “Add to Home Screen”.'
          : 'Open your browser menu, then “Install app” or “Add to Home screen”.'}
      </p>
    </div>
  )
}
