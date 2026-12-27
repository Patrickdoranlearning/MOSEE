'use client'

import { useEffect } from 'react'

/** Registers the worker that shows a clear page when there is no signal. See public/sw.js. */
export function OfflinePage() {
  useEffect(() => {
    if (process.env.NODE_ENV !== 'production' || !('serviceWorker' in navigator)) return
    navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).catch(error => {
      console.error('Offline page unavailable', error)
    })
  }, [])
  return null
}
