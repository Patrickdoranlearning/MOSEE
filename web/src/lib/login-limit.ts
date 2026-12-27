/**
 * Limits password tries. Table mosee_login_attempts, created by MOSEE/db_client.py.
 *
 * A try is counted before the password is checked, so many at once cannot slip through.
 * The email limit applies to unknown emails too, so it does not reveal who has an account.
 */

import { sql } from '@/lib/pg'

const WINDOW_MINUTES = 15
const PER_EMAIL = 10
const PER_ADDRESS = 50 // a household or office shares one address

const emailKey = (email: string) => `email:${email.trim().toLowerCase()}`

async function count(key: string): Promise<number> {
  const { rows } = await sql`
    INSERT INTO mosee_login_attempts AS a (key, tries) VALUES (${key}, 1)
    ON CONFLICT (key) DO UPDATE SET
      tries = CASE WHEN a.window_start < now() - make_interval(mins => ${WINDOW_MINUTES}) THEN 1 ELSE a.tries + 1 END,
      window_start = CASE WHEN a.window_start < now() - make_interval(mins => ${WINDOW_MINUTES}) THEN now() ELSE a.window_start END
    RETURNING tries
  `
  return Number(rows[0].tries)
}

/** Counts this try. False when there were too many, and the password must not be checked. */
export async function mayTryPassword(email: string, address: string | null): Promise<boolean> {
  // The address first: one that is blocked must not use up somebody's own tries.
  if (address && (await count(`address:${address}`)) > PER_ADDRESS) return false
  return (await count(emailKey(email))) <= PER_EMAIL
}

/** After a correct password. Also clears out old rows, so the table stays small. */
export async function forgetTries(email: string): Promise<void> {
  await sql`
    DELETE FROM mosee_login_attempts
    WHERE key = ${emailKey(email)} OR window_start < now() - interval '1 day'
  `
}
