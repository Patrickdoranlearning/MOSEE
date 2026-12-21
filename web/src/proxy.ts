/**
 * Proxy — Protect Wealth Tree and Knowledge Base pages.
 * Must stay proxy.ts (Node.js runtime): auth loads the pg driver, which cannot
 * run on the Edge runtime that middleware.ts uses.
 * Unauthenticated users are redirected to /login.
 */

import { auth } from '@/auth'
import { NextResponse } from 'next/server'

export default auth((req) => {
  const { pathname } = req.nextUrl
  const isProtected =
    pathname.startsWith('/wealth-tree') ||
    pathname.startsWith('/knowledge') ||
    pathname.startsWith('/api/wealth-tree')

  if (isProtected && !req.auth) {
    const loginUrl = new URL('/login', req.url)
    loginUrl.searchParams.set('callbackUrl', pathname)
    return NextResponse.redirect(loginUrl)
  }
})

export const config = {
  matcher: ['/wealth-tree/:path*', '/knowledge/:path*', '/api/wealth-tree/:path*'],
}
