/**
 * Sign-up is invite-only, by email and by Google. A missing code setting closes
 * sign-up rather than opening it.
 */

import { createHash, timingSafeEqual } from 'node:crypto'

/** Holds the invite code while a new person is away at Google. */
export const INVITE_COOKIE = 'mosee_invite'

// Hash both sides so timingSafeEqual gets equal-length buffers.
const digest = (value: string) => createHash('sha256').update(value.trim()).digest()

/** Why this code cannot open an account, or null when it can. */
export function inviteProblem(given: unknown): string | null {
  const expected = process.env.SIGNUP_INVITE_CODE?.trim()
  if (!expected) return 'Sign-up is currently closed'
  if (typeof given === 'string' && timingSafeEqual(digest(given), digest(expected))) return null
  return 'That invite code is not valid'
}
