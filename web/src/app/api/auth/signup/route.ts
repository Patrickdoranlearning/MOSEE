import { NextRequest, NextResponse } from 'next/server'
import bcrypt from 'bcryptjs'
import { getUserByEmail, createUser } from '@/lib/auth-db'
import { inviteProblem } from '@/lib/invite'

export async function POST(request: NextRequest) {
  try {
    const { email, password, name, inviteCode } = await request.json()

    // Checked first so strangers can't probe which emails exist.
    const problem = inviteProblem(inviteCode)
    if (problem) return NextResponse.json({ error: problem }, { status: 403 })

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
