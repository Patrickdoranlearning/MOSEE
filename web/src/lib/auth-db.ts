/**
 * Auth Database Queries
 *
 * User CRUD operations for the Wealth Tree authentication system.
 */

import { sql } from '@/lib/pg'

export interface DBUser {
  id: string
  email: string
  name: string | null
  password_hash: string | null
  email_verified: string | null
  image: string | null
  created_at: string
  updated_at: string
}

export async function getUserByEmail(email: string): Promise<DBUser | null> {
  const { rows } = await sql`
    SELECT * FROM mosee_users
    WHERE LOWER(email) = LOWER(${email})
    LIMIT 1
  `
  return rows.length > 0 ? (rows[0] as unknown as DBUser) : null
}

export async function getUserById(id: string): Promise<DBUser | null> {
  const { rows } = await sql`
    SELECT * FROM mosee_users
    WHERE id = ${id}
    LIMIT 1
  `
  return rows.length > 0 ? (rows[0] as unknown as DBUser) : null
}

export async function getUserByGoogleId(googleId: string): Promise<DBUser | null> {
  const { rows } = await sql`
    SELECT u.* FROM mosee_users u
    JOIN mosee_accounts a ON a.user_id = u.id
    WHERE a.provider = 'google' AND a.provider_account_id = ${googleId}
  `
  return rows.length > 0 ? (rows[0] as unknown as DBUser) : null
}

export async function hasGoogleLink(userId: string): Promise<boolean> {
  const { rows } = await sql`
    SELECT 1 FROM mosee_accounts WHERE provider = 'google' AND user_id = ${userId} LIMIT 1
  `
  return rows.length > 0
}

export async function createUser(
  email: string,
  passwordHash: string,
  name?: string
): Promise<DBUser> {
  // Normalize at the write boundary — uniqueness is enforced case-insensitively
  // (getUserByEmail uses LOWER(email)), so store the canonical lowercased form.
  const normalizedEmail = email.trim().toLowerCase()
  const { rows } = await sql`
    INSERT INTO mosee_users (email, password_hash, name)
    VALUES (${normalizedEmail}, ${passwordHash}, ${name || null})
    RETURNING *
  `
  return rows[0] as unknown as DBUser
}

export async function findOrCreateOAuthUser(
  email: string,
  name: string | null,
  image: string | null,
  provider: string,
  providerAccountId: string
): Promise<DBUser> {
  // Check if user exists
  let user = await getUserByEmail(email)

  if (!user) {
    // Create user — store the canonical lowercased email (see createUser).
    const normalizedEmail = email.trim().toLowerCase()
    const { rows } = await sql`
      INSERT INTO mosee_users (email, name, image, email_verified)
      VALUES (${normalizedEmail}, ${name}, ${image}, NOW())
      RETURNING *
    `
    user = rows[0] as unknown as DBUser
  }

  // Upsert account link
  await sql`
    INSERT INTO mosee_accounts (user_id, type, provider, provider_account_id)
    VALUES (${user.id}, 'oauth', ${provider}, ${providerAccountId})
    ON CONFLICT (provider, provider_account_id) DO NOTHING
  `

  return user
}
