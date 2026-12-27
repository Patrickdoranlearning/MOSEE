import { NextResponse, type NextRequest } from 'next/server'
import { auth } from '@/auth'

/** Something wrong with what was sent, in words for the person. */
export class BadInput extends Error {}

type Handler = (request: NextRequest, userId: string) => Promise<unknown>

/** A Wealth Tree route: signed-in people only, own data only, no database errors shown. */
export function forSignedIn(handler: Handler) {
  return async (request: NextRequest) => {
    try {
      const userId = (await auth())?.user?.id
      if (!userId) return NextResponse.json({ error: 'Please sign in again.' }, { status: 401 })
      const result = await handler(request, userId)
      return NextResponse.json(result ?? { success: true }, { headers: { 'Cache-Control': 'private, no-store' } })
    } catch (error) {
      if (error instanceof BadInput) return NextResponse.json({ error: error.message }, { status: 400 })
      console.error(`${request.method} ${request.nextUrl.pathname} failed:`, error)
      return NextResponse.json({ error: 'That did not work. Please try again.' }, { status: 500 })
    }
  }
}

export async function readBody(request: NextRequest): Promise<Record<string, unknown>> {
  const body = await request.json().catch(() => null)
  if (!body || typeof body !== 'object') throw new BadInput('Nothing was sent.')
  return body
}

export function amount(value: unknown, what: string): number {
  const number = typeof value === 'number' ? value : NaN
  if (!Number.isFinite(number) || number < 0 || number > 1e12) throw new BadInput(`${what} must be a number, 0 or more.`)
  return number
}

export function text(value: unknown, what: string, longest = 80): string {
  const written = typeof value === 'string' ? value.trim() : ''
  if (!written || written.length > longest) throw new BadInput(`${what} is missing or too long.`)
  return written
}

export function rowId(value: unknown): string {
  if (typeof value !== 'string' || !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value)) {
    throw new BadInput('That entry does not exist.')
  }
  return value
}

export function found(done: boolean): void {
  if (!done) throw new BadInput('That entry no longer exists.')
}
