'use client'

import { useEffect, useState } from 'react'
import Image from 'next/image'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { AuthButton } from './AuthButton'
import { AskFafButton } from './faf/AskFafButton'
import { InstallApp } from './InstallApp'
import { SearchBar } from './SearchBar'
import { countPageView } from '@/lib/page-views'

interface NavItem {
  href: string
  label: string
  icon: string
  signInNeeded?: boolean
}

const TABS: NavItem[] = [
  { href: '/', label: 'Home', icon: 'M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6' },
  { href: '/stocks', label: 'Stocks', icon: 'M4 6h16M4 10h16M4 14h16M4 18h16' },
  { href: '/screener', label: 'Screener', icon: 'M3 4a1 1 0 011-1h16a1 1 0 011 1v2.586a1 1 0 01-.293.707l-6.414 6.414a1 1 0 00-.293.707V17l-4 4v-6.586a1 1 0 00-.293-.707L3.293 7.293A1 1 0 013 6.586V4z' },
  { href: '/picks', label: 'Picks', icon: 'M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z' },
  { href: '/faf', label: 'FAF', icon: 'M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z', signInNeeded: true },
]

const MORE: NavItem[] = [
  { href: '/wealth-tree/money', label: 'My Money', icon: 'M3 6h18v12H3zM15 12h6M12 6V4H5a2 2 0 00-2 2', signInNeeded: true },
  { href: '/wealth-tree', label: 'Wealth Tree', icon: 'M12 21v-8m0 0c-4 0-7-2.5-7-6 0-2 1.5-4 4-4 1.2 0 2.3.5 3 1.3C12.7 3.5 13.8 3 15 3c2.5 0 4 2 4 4 0 3.5-3 6-7 6z', signInNeeded: true },
  { href: '/knowledge', label: 'Knowledge Base', icon: 'M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253', signInNeeded: true },
  { href: '/about', label: 'About', icon: 'M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z' },
]

const MORE_ICON = 'M5 12h.01M12 12h.01M19 12h.01M6 12a1 1 0 11-2 0 1 1 0 012 0zm7 0a1 1 0 11-2 0 1 1 0 012 0zm7 0a1 1 0 11-2 0 1 1 0 012 0z'

// Coming back to an app left open this long reloads the page's figures.
const STALE_MS = 15 * 60 * 1000

function Icon({ d }: { d: string }) {
  return (
    <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d={d} />
    </svg>
  )
}

function isCurrent(pathname: string, href: string) {
  if (href === '/') return pathname === '/'
  // A stock's own page belongs to the Stocks tab.
  if (href === '/stocks' && pathname.startsWith('/stock/')) return true
  return pathname === href || pathname.startsWith(`${href}/`)
}

export function SiteNav() {
  const pathname = usePathname()
  const router = useRouter()
  const [openOn, setOpenOn] = useState<string | null>(null)
  // The menu belongs to the page it was opened on, so moving to another page closes it.
  const moreOpen = openOn === pathname

  useEffect(() => countPageView(), [pathname])

  useEffect(() => {
    let hiddenAt = 0
    const onChange = () => {
      if (document.visibilityState === 'hidden') hiddenAt = Date.now()
      else if (hiddenAt && Date.now() - hiddenAt > STALE_MS) router.refresh()
    }
    document.addEventListener('visibilitychange', onChange)
    return () => document.removeEventListener('visibilitychange', onChange)
  }, [router])

  useEffect(() => {
    if (!moreOpen) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpenOn(null)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [moreOpen])

  return (
    <>
      <header className="bg-white border-b border-gray-200 sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between h-14 xl:h-16">
            <Link href="/" className="flex items-center gap-2 shrink-0">
              <Image src="/mosee-logo.png" alt="" width={36} height={24} />
              <span className="font-bold text-xl text-gray-900">MOSEE</span>
            </Link>
            <div className="flex items-center gap-4">
              <SearchBar />
              <nav className="hidden xl:flex items-center gap-1" aria-label="Main">
                {[...TABS, ...MORE].map(item => (
                  <Link
                    key={item.href}
                    href={item.href}
                    prefetch={item.signInNeeded ? false : null}
                    aria-current={isCurrent(pathname, item.href) ? 'page' : undefined}
                    className={`px-3 py-2 rounded-md text-sm font-medium whitespace-nowrap ${
                      item.href === '/wealth-tree'
                        ? 'text-green-600 hover:text-green-700'
                        : 'text-gray-600 hover:text-gray-900 aria-[current=page]:text-gray-900'
                    }`}
                  >
                    {item.href === '/picks' ? 'Weekly Picks' : item.label}
                  </Link>
                ))}
              </nav>
              <AskFafButton inHeader />
              <AuthButton />
            </div>
          </div>
        </div>
      </header>

      {moreOpen && (
        <div className="xl:hidden fixed inset-0 z-[60]">
          <button className="absolute inset-0 w-full bg-black/40" aria-label="Close menu" onClick={() => setOpenOn(null)} />
          <div
            role="dialog"
            aria-label="More"
            className="absolute inset-x-0 bottom-0 bg-white rounded-t-2xl shadow-2xl px-4 pt-3 pb-[calc(5rem+env(safe-area-inset-bottom))]"
          >
            <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-gray-300" />
            <nav aria-label="More pages">
              {MORE.map(item => (
                <Link
                  key={item.href}
                  href={item.href}
                  prefetch={false}
                  onClick={() => setOpenOn(null)}
                  className="flex items-center gap-4 px-2 py-3 rounded-lg text-gray-800 active:bg-gray-100"
                >
                  <Icon d={item.icon} />
                  <span className="font-medium">{item.label}</span>
                </Link>
              ))}
            </nav>
            <InstallApp />
          </div>
        </div>
      )}

      <nav
        aria-label="Tabs"
        className="xl:hidden fixed inset-x-0 bottom-0 z-[70] bg-white border-t border-gray-200 pb-[env(safe-area-inset-bottom)]"
      >
        <div className="grid grid-cols-6 h-16">
          {TABS.map(item => (
            <Link
              key={item.href}
              href={item.href}
              prefetch={item.signInNeeded ? false : null}
              onClick={() => setOpenOn(null)}
              aria-current={isCurrent(pathname, item.href) ? 'page' : undefined}
              className="flex flex-col items-center justify-center gap-0.5 text-gray-500 aria-[current=page]:text-blue-600"
            >
              <Icon d={item.icon} />
              <span className="text-[11px] font-medium">{item.label}</span>
            </Link>
          ))}
          <button
            onClick={() => setOpenOn(moreOpen ? null : pathname)}
            aria-expanded={moreOpen}
            className={`flex flex-col items-center justify-center gap-0.5 ${
              moreOpen || MORE.some(item => isCurrent(pathname, item.href)) ? 'text-blue-600' : 'text-gray-500'
            }`}
          >
            <Icon d={MORE_ICON} />
            <span className="text-[11px] font-medium">More</span>
          </button>
        </div>
      </nav>
    </>
  )
}
