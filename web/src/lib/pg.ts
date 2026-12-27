/**
 * PostgreSQL connection for the web app (Supabase, via its shared pooler).
 *
 * `sql` is a tagged template: every interpolated value becomes a bound
 * parameter, never SQL text. `sql.query(text, params)` runs a prepared string.
 */

import { Pool, type PoolClient, type QueryResult, type QueryResultRow } from 'pg'
import { SUPABASE_CA } from './supabase-ca'

let pool: Pool | undefined

// Created on first use so that builds do not need a database address.
function getPool(): Pool {
  if (pool) return pool

  const address = process.env.POSTGRES_URL
  if (!address) throw new Error('POSTGRES_URL is not set')

  // sslmode in the address would override the ssl option below.
  const url = new URL(address)
  url.searchParams.delete('sslmode')
  const isLocal = url.hostname === 'localhost' || url.hostname === '127.0.0.1'
  const isSupabase = /\.supabase\.(com|co)$/.test(url.hostname)

  pool = new Pool({
    connectionString: url.toString(),
    // Supabase signs its database certificates with its own authority.
    ssl: isLocal ? false : isSupabase ? { ca: SUPABASE_CA } : true,
    // Each serverless instance keeps its own pool, so keep it small.
    max: 5,
    idleTimeoutMillis: 5_000,
    connectionTimeoutMillis: 10_000,
  })
  // An idle connection dropped by the server must not crash the process.
  pool.on('error', error => console.error('Idle database connection failed:', error.message))
  return pool
}

async function query<Row extends QueryResultRow = QueryResultRow>(
  text: string,
  params: unknown[] = [],
): Promise<QueryResult<Row>> {
  try {
    return await getPool().query<Row>(text, params)
  } catch (error) {
    // The pooler shares its connections between programs, and a session-wide read-only
    // setting left by another one stays behind. The refused write changed nothing, so
    // repeat it in a transaction that states what it needs.
    if ((error as { code?: string })?.code !== READ_ONLY_TRANSACTION) throw error
    return inTransaction(client => client.query<Row>(text, params))
  }
}

const READ_ONLY_TRANSACTION = '25006'

/** Runs several statements as one: all of them are saved, or none. */
export async function inTransaction<Result>(work: (client: PoolClient) => Promise<Result>): Promise<Result> {
  const client = await getPool().connect()
  let failure: Error | undefined
  try {
    await client.query('BEGIN READ WRITE')
    const result = await work(client)
    await client.query('COMMIT')
    return result
  } catch (error) {
    failure = error as Error
    throw error
  } finally {
    // Passing the error closes the connection, which also ends the transaction.
    client.release(failure)
  }
}

function tag<Row extends QueryResultRow = QueryResultRow>(
  strings: TemplateStringsArray,
  ...values: unknown[]
): Promise<QueryResult<Row>> {
  const text = strings.reduce((out, part, i) => `${out}$${i}${part}`)
  return query<Row>(text, values)
}

export const sql = Object.assign(tag, { query })
