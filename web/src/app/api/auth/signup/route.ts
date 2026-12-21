import { NextRequest, NextResponse } from 'next/server'
import { createHash, timingSafeEqual } from 'crypto'
import bcrypt from 'bcryptjs'
import { getUserByEmail, createUser } from '@/lib/auth-db'

// Hash both sides so timingSafeEqual gets equal-length buffers.
function inviteCodeMatches(given: unknown, expected: string): boolean {
  if (typeof given !== 'string') return false
  const digest = (v: string) => createHash('sha256').update(v.trim()).digest()
  return timingSafeEqual(digest(given), digest(expected))
}

export async function POST(request: NextRequest) {
  try {
    const { email, password, name, inviteCode } = await request.json()

    // Signup is invite-only. A missing code setting closes signup rather than
    // opening it. Checked first so strangers can't probe which emails exist.
    const expectedCode = process.env.SIGNUP_INVITE_CODE?.trim()
    if (!expectedCode) {
      return NextResponse.json(
        { error: 'Sign-up is currently closed' },
        { status: 403 }
      )
    }
    if (!inviteCodeMatches(inviteCode, expectedCode)) {
      return NextResponse.json(
        { error: 'That invite code is not valid' },
        { status: 403 }
      )
    }

    if (typeof email !== 'string' || typeof password !== 'string' || !email || !password) {
      return NextResponse.json(
        { error: 'Email and password are required' },
        { status: 400 }
      )
    }

    if (password.length < 8) {
      return NextResponse.json(
        { error: 'Password must be at least 8 characters' },
        { status: 400 }
      )
    }

    const existing = await getUserByEmail(email)
    if (existing) {
      return NextResponse.json(
        { error: 'An account with this email already exists' },
        { status: 409 }
      )
    }

    const passwordHash = await bcrypt.hash(password, 12)
    const user = await createUser(email, passwordHash, name)

    return NextResponse.json(
      { id: user.id, email: user.email, name: user.name },
      { status: 201 }
    )
  } catch (e) {
    console.error('Signup error:', e)
    return NextResponse.json(
      { error: 'Failed to create account' },
      { status: 500 }
    )
  }
}
