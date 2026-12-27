/**
 * Who may use what costs money, or changes what everybody sees. An account starts as 'basic'; an owner approves it on /people.
 * Nothing on the website makes an owner: that is set in the database.
 *
 * Read from the database each time and never kept in the sign-in cookie, so taking approval
 * away works at once and not when the cookie runs out.
 */
import { NextResponse } from 'next/server'
import { sql } from '@/lib/pg'

export type Access = 'basic' | 'approved' | 'owner'

export const NOT_APPROVED = 'Your account is not approved for this yet. Ask Patrick for access.'

/** Null when the account is gone, although its cookie may still work. */
export async function getAccess(userId: string): Promise<Access | null> {
  const { rows } = await sql`SELECT access_level FROM mosee_users WHERE id = ${userId}`
  return rows.length > 0 ? (rows[0].access_level as Access) : null
}

export const mayUseAi = (access: Access | null) => access === 'approved' || access === 'owner'

/** The answer for somebody who is not approved, or null to go ahead. A check that fails is a no. */
export async function aiRefusal(userId: string): Promise<NextResponse | null> {
  const refuse = (error: string, status: number) => NextResponse.json({ status: 'error', error }, { status })
  try {
    return mayUseAi(await getAccess(userId)) ? null : refuse(NOT_APPROVED, 403)
  } catch (error) {
    console.error('Access check failed:', error)
    return refuse('MOSEE could not check your access. Please try again.', 503)
  }
}

export interface Person {
  id: string
  email: string
  name: string | null
  created_at: Date
  access_level: Access
  /** Google vouches for the email. MOSEE itself never checks the one given with a password. */
  email_confirmed: boolean
}

/** Every account, those waiting for approval first. */
export async function getPeople(): Promise<Person[]> {
  const { rows } = await sql<Person>`
    SELECT u.id, u.email, u.name, u.created_at, u.access_level,
           EXISTS (SELECT 1 FROM mosee_accounts a WHERE a.user_id = u.id AND a.provider = 'google') AS email_confirmed
    FROM mosee_users u
    ORDER BY u.access_level <> 'basic', u.created_at DESC
  `
  return rows
}

/** False when there is no such account, or it is an owner's, which only the database can change. */
export async function setApproved(userId: string, approved: boolean): Promise<boolean> {
  const { rowCount } = await sql`
    UPDATE mosee_users SET access_level = ${approved ? 'approved' : 'basic'}, updated_at = now()
    WHERE id = ${userId} AND access_level <> 'owner'
  `
  return rowCount === 1
}
