/**
 * Wealth Tree Database Client
 *
 * Query functions for all Wealth Tree tables.
 * Follows the pattern established in db.ts for MOSEE stock analyses.
 */

import type { PoolClient, QueryResult } from 'pg'
import { inTransaction, sql } from '@/lib/pg'
import { convert, valueHolding, type UsdRates } from '@/lib/holdings'
import { getQuotes, getUsdRates } from '@/lib/quotes'
import { getRatings } from '@/lib/db'
import { datesDue, laterThisMonth, perMonth } from '@/lib/recurring'
import type {
  WealthProfile,
  IncomeEntry,
  ExpenseEntry,
  SavingsEntry,
  Investment,
  NetWorthSnapshot,
  WealthGoal,
  DebtEntry,
  SkillInvestment,
  WealthDashboard,
  TreeTier,
  CureNumber,
  RecurrenceFrequency,
  MyMoney,
  RegularEntry,
  RegularKind,
  SavingsAccount,
  ValuedInvestment,
} from '@/types/wealth-tree'

// ─── Numeric conversion helper ──────────────────────────────

function toNum(val: unknown): number | null {
  if (val === null || val === undefined) return null
  const n = Number(val)
  return isNaN(n) ? null : n
}

// ─── Profile ────────────────────────────────────────────────

export async function getWealthProfile(userId: string): Promise<WealthProfile | null> {
  const { rows } = await sql`
    SELECT * FROM wt_profiles WHERE user_id = ${userId} LIMIT 1
  `
  if (rows.length === 0) return null
  const r = rows[0]
  return {
    ...r,
    annual_income: toNum(r.annual_income),
    savings_rate_target: toNum(r.savings_rate_target) ?? 0.10,
    emergency_fund_target_months: Number(r.emergency_fund_target_months) || 6,
    retirement_age_target: Number(r.retirement_age_target) || 65,
    current_age: toNum(r.current_age),
  } as WealthProfile
}

/** The person's own currency. Everybody's until they choose: euro. */
export async function getCurrency(userId: string): Promise<string> {
  const { rows } = await sql`SELECT currency FROM wt_profiles WHERE user_id = ${userId}`
  return rows[0]?.currency || 'EUR'
}

export async function upsertWealthProfile(
  userId: string,
  data: Partial<Omit<WealthProfile, 'id' | 'user_id' | 'created_at' | 'updated_at'>>
): Promise<WealthProfile> {
  const { rows } = await sql`
    INSERT INTO wt_profiles (user_id, currency, annual_income, savings_rate_target,
      emergency_fund_target_months, retirement_age_target, current_age, risk_tolerance)
    VALUES (
      ${userId},
      ${data.currency || 'USD'},
      ${data.annual_income ?? null},
      ${data.savings_rate_target ?? 0.10},
      ${data.emergency_fund_target_months ?? 6},
      ${data.retirement_age_target ?? 65},
      ${data.current_age ?? null},
      ${data.risk_tolerance || 'moderate'}
    )
    ON CONFLICT (user_id) DO UPDATE SET
      currency = EXCLUDED.currency,
      annual_income = EXCLUDED.annual_income,
      savings_rate_target = EXCLUDED.savings_rate_target,
      emergency_fund_target_months = EXCLUDED.emergency_fund_target_months,
      retirement_age_target = EXCLUDED.retirement_age_target,
      current_age = EXCLUDED.current_age,
      risk_tolerance = EXCLUDED.risk_tolerance,
      updated_at = now()
    RETURNING *
  `
  return rows[0] as unknown as WealthProfile
}

// ─── Recurring generation helpers ───────────────────────────

function todayStr(): string {
  return new Date().toISOString().split('T')[0]
}

const REGULAR_TABLES = {
  income: { table: 'wt_income', label: 'source' },
  spending: { table: 'wt_expenses', label: 'category' },
} as const

/** Adds the repeats that have come due. Safe to run twice at once: each date exists once. */
async function addDueRepeats(
  userId: string,
  kind: RegularKind,
  onlyId: string | null = null,
  query: (text: string, params: unknown[]) => Promise<QueryResult> = sql.query,
): Promise<void> {
  const { table, label } = REGULAR_TABLES[kind]
  const { rows } = await query(`
    SELECT t.id, t.recurrence_frequency AS frequency, t.entry_date::text AS first, t.repeat_day,
           COALESCE((SELECT MAX(c.entry_date) FROM ${table} c WHERE c.recurring_parent_id = t.id), t.entry_date)::text AS latest
    FROM ${table} t
    WHERE t.user_id = $1 AND t.recurrence_frequency IS NOT NULL AND t.recurring_parent_id IS NULL
      AND ($2::uuid IS NULL OR t.id = $2)
  `, [userId, onlyId])

  for (const { id, frequency, first, latest, repeat_day } of rows) {
    const dates = datesDue(first, frequency, latest, todayStr(), repeat_day)
    if (dates.length === 0) continue
    await query(`
      INSERT INTO ${table} (user_id, entry_date, ${label}, amount, is_recurring, recurring_parent_id, notes)
      SELECT t.user_id, due.day, t.${label}, t.amount, true, t.id, t.notes
      FROM ${table} t, unnest($2::date[]) AS due(day)
      WHERE t.id = $1 AND t.recurrence_frequency IS NOT NULL
      -- Waits for changeRegular, which may be handing the repeating to a newer entry.
      FOR UPDATE OF t
      ON CONFLICT DO NOTHING
    `, [id, dates])
  }
}

// ─── Regular income and spending (My Money) ─────────────────

export async function getRegular(userId: string, kind: RegularKind): Promise<RegularEntry[]> {
  const { table, label } = REGULAR_TABLES[kind]
  const { rows } = await sql.query(`
    SELECT id, ${label} AS label, amount, recurrence_frequency AS frequency FROM ${table}
    WHERE user_id = $1 AND recurrence_frequency IS NOT NULL AND recurring_parent_id IS NULL
    ORDER BY created_at
  `, [userId])
  return rows.map(row => ({ ...row, amount: Number(row.amount) }) as RegularEntry)
}

export async function addRegular(
  userId: string,
  kind: RegularKind,
  data: { label: string; amount: number; frequency: RecurrenceFrequency },
): Promise<void> {
  const { table, label } = REGULAR_TABLES[kind]
  // A monthly amount belongs to the whole month, so it counts from the 1st.
  const first = data.frequency === 'monthly' ? `${todayStr().slice(0, 7)}-01` : todayStr()
  await sql.query(`
    INSERT INTO ${table} (user_id, entry_date, ${label}, amount, is_recurring, recurrence_frequency)
    VALUES ($1, $2, $3, $4, true, $5)
  `, [userId, first, data.label, data.amount, data.frequency])
}

type LockedRegular = { first: string; frequency: RecurrenceFrequency; repeat_day: number; just_added: boolean }

/** Holds a repeating entry and its repeats, and adds what is due, so nothing can change them meanwhile. */
async function lockRegular(client: PoolClient, userId: string, kind: RegularKind, id: string): Promise<LockedRegular | null> {
  const { table } = REGULAR_TABLES[kind]
  const { rows } = await client.query(`
    SELECT entry_date::text AS first, recurrence_frequency AS frequency, 
           -- repeat_day is only set on an entry that took over from an older one.
           repeat_day IS NULL AND created_at > now() - interval '1 day' AS just_added,
           COALESCE(repeat_day, EXTRACT(DAY FROM entry_date))::int AS repeat_day FROM ${table}
    WHERE id = $1 AND user_id = $2 AND recurrence_frequency IS NOT NULL AND recurring_parent_id IS NULL
    FOR UPDATE
  `, [id, userId])
  if (rows.length === 0) return null
  await client.query(`SELECT id FROM ${table} WHERE recurring_parent_id = $1 FOR UPDATE`, [id])
  await addDueRepeats(userId, kind, id, (text, params) => client.query(text, params))
  return rows[0]
}

/** Past repeats become entries of their own: deleting the first one must not take the others with it. */
async function endRepeating(client: PoolClient, kind: RegularKind, id: string): Promise<void> {
  const { table } = REGULAR_TABLES[kind]
  await client.query(`UPDATE ${table} SET recurrence_frequency = NULL WHERE id = $1`, [id])
  await client.query(`UPDATE ${table} SET recurring_parent_id = NULL WHERE recurring_parent_id = $1`, [id])
}

/**
 * A new amount counts from the current month or week, and earlier entries keep the old one:
 * the current entry takes over the repeating, and the old one stops.
 */
export async function changeRegular(userId: string, kind: RegularKind, id: string, amount: number): Promise<boolean> {
  const { table, label } = REGULAR_TABLES[kind]
  return inTransaction(async client => {
    const regular = await lockRegular(client, userId, kind, id)
    if (!regular) return false
    const { rows: [newest] } = await client.query(`
      SELECT id, entry_date::text AS day FROM ${table} WHERE id = $1 OR recurring_parent_id = $1 ORDER BY entry_date DESC LIMIT 1
    `, [id])

    const later = regular.frequency === 'monthly' && laterThisMonth(regular.first, newest.day, todayStr(), regular.repeat_day)
    if (later) {
      // This month's payment is still to come, so the newest entry is last month's.
      await endRepeating(client, kind, id)
      await client.query(`
        INSERT INTO ${table} (user_id, entry_date, ${label}, amount, is_recurring, recurrence_frequency, repeat_day, notes)
        SELECT user_id, $2, ${label}, $3, true, $4, $5, notes FROM ${table} WHERE id = $1
      `, [id, later, amount, regular.frequency, regular.repeat_day])
    } else if (newest.id === id) {
      await client.query(`UPDATE ${table} SET amount = $2 WHERE id = $1`, [id, amount])
    } else {
      await endRepeating(client, kind, id)
      await client.query(`
        UPDATE ${table} SET amount = $2, recurrence_frequency = $3, repeat_day = $4 WHERE id = $1
      `, [newest.id, amount, regular.frequency, regular.repeat_day])
    }
    return true
  })
}

/** Stops the repeating. What was already paid stays; one still to come, or for this month and added in the last day, is removed. */
export async function stopRegular(userId: string, kind: RegularKind, id: string): Promise<boolean> {
  const { table } = REGULAR_TABLES[kind]
  return inTransaction(async client => {
    const regular = await lockRegular(client, userId, kind, id)
    if (!regular) return false
    const { rowCount: repeats } = await client.query(`SELECT 1 FROM ${table} WHERE recurring_parent_id = $1 LIMIT 1`, [id])
    const today = todayStr()
    const justAdded = regular.just_added && regular.first >= `${today.slice(0, 7)}-01`
    if (!repeats && (regular.first > today || justAdded)) {
      await client.query(`DELETE FROM ${table} WHERE id = $1`, [id])
    } else {
      await endRepeating(client, kind, id)
    }
    return true
  })
}

/**
 * Deletes one entry. Deleting the repeating one also stops it, and its past repeats stay.
 * `repeats` is what the page showed: an entry that has since started or stopped repeating is kept.
 */
async function deleteEntry(userId: string, kind: RegularKind, id: string, repeats: boolean): Promise<boolean> {
  const { table } = REGULAR_TABLES[kind]
  return inTransaction(async client => {
    const { rowCount } = await client.query(`
      SELECT 1 FROM ${table} WHERE id = $1 AND user_id = $2 AND (recurrence_frequency IS NOT NULL) = $3 FOR UPDATE
    `, [id, userId, repeats])
    if (!rowCount) return false
    await endRepeating(client, kind, id)
    await client.query(`DELETE FROM ${table} WHERE id = $1`, [id])
    return true
  })
}

// ─── Income ─────────────────────────────────────────────────

export async function getIncomeEntries(
  userId: string,
  startDate?: string,
  endDate?: string
): Promise<IncomeEntry[]> {
  // Auto-generate any missing recurring entries before fetching
  await addDueRepeats(userId, 'income')

  if (startDate && endDate) {
    const { rows } = await sql`
      SELECT * FROM wt_income
      WHERE user_id = ${userId} AND entry_date BETWEEN ${startDate} AND ${endDate}
      ORDER BY entry_date DESC
    `
    return rows as unknown as IncomeEntry[]
  }
  const { rows } = await sql`
    SELECT * FROM wt_income WHERE user_id = ${userId} ORDER BY entry_date DESC LIMIT 1000
  `
  return rows as unknown as IncomeEntry[]
}

export async function createIncomeEntry(
  userId: string,
  data: {
    entry_date: string; source: string; amount: number;
    is_recurring?: boolean; recurrence_frequency?: RecurrenceFrequency | null; notes?: string
  }
): Promise<IncomeEntry> {
  const isRecurring = data.recurrence_frequency ? true : (data.is_recurring ?? false)
  const { rows } = await sql`
    INSERT INTO wt_income (user_id, entry_date, source, amount, is_recurring, recurrence_frequency, notes)
    VALUES (${userId}, ${data.entry_date}, ${data.source}, ${data.amount},
            ${isRecurring}, ${data.recurrence_frequency || null}, ${data.notes || null})
    RETURNING *
  `
  return rows[0] as unknown as IncomeEntry
}

export async function deleteIncomeEntry(userId: string, id: string, repeats: boolean): Promise<boolean> {
  return deleteEntry(userId, 'income', id, repeats)
}

// ─── Expenses ───────────────────────────────────────────────

export async function getExpenseEntries(
  userId: string,
  startDate?: string,
  endDate?: string
): Promise<ExpenseEntry[]> {
  // Auto-generate any missing recurring entries before fetching
  await addDueRepeats(userId, 'spending')

  if (startDate && endDate) {
    const { rows } = await sql`
      SELECT * FROM wt_expenses
      WHERE user_id = ${userId} AND entry_date BETWEEN ${startDate} AND ${endDate}
      ORDER BY entry_date DESC
    `
    return rows as unknown as ExpenseEntry[]
  }
  const { rows } = await sql`
    SELECT * FROM wt_expenses WHERE user_id = ${userId} ORDER BY entry_date DESC LIMIT 1000
  `
  return rows as unknown as ExpenseEntry[]
}

export async function createExpenseEntry(
  userId: string,
  data: {
    entry_date: string; category: string; amount: number;
    is_recurring?: boolean; recurrence_frequency?: RecurrenceFrequency | null; notes?: string
  }
): Promise<ExpenseEntry> {
  const isRecurring = data.recurrence_frequency ? true : (data.is_recurring ?? false)
  const { rows } = await sql`
    INSERT INTO wt_expenses (user_id, entry_date, category, amount, is_recurring, recurrence_frequency, notes)
    VALUES (${userId}, ${data.entry_date}, ${data.category}, ${data.amount},
            ${isRecurring}, ${data.recurrence_frequency || null}, ${data.notes || null})
    RETURNING *
  `
  return rows[0] as unknown as ExpenseEntry
}

export async function deleteExpenseEntry(userId: string, id: string, repeats: boolean): Promise<boolean> {
  return deleteEntry(userId, 'spending', id, repeats)
}

// ─── Savings ────────────────────────────────────────────────
// An entry is an account's balance on a day, so the newest one per account is what it holds.
// One dated ahead does not count until its day comes.

export async function getSavingsAccounts(userId: string): Promise<SavingsAccount[]> {
  const { rows } = await sql`
    SELECT DISTINCT ON (account_type) account_type AS name, amount AS balance, entry_date::text AS day
    FROM wt_savings WHERE user_id = ${userId} AND entry_date <= ${todayStr()}
    ORDER BY account_type, entry_date DESC
  `
  return rows.map(row => ({ name: row.name, balance: Number(row.balance), day: row.day }))
}

export async function setSavingsBalance(userId: string, name: string, balance: number): Promise<void> {
  await sql`
    INSERT INTO wt_savings (user_id, entry_date, amount, account_type)
    VALUES (${userId}, ${todayStr()}, ${balance}, ${name})
    ON CONFLICT (user_id, entry_date, account_type) DO UPDATE SET amount = EXCLUDED.amount
  `
}

/** Removes the account with its earlier balances. */
export async function deleteSavingsAccount(userId: string, name: string): Promise<boolean> {
  const { rowCount } = await sql`DELETE FROM wt_savings WHERE user_id = ${userId} AND account_type = ${name}`
  return (rowCount ?? 0) > 0
}

export async function getSavingsEntries(userId: string): Promise<SavingsEntry[]> {
  const { rows } = await sql`
    SELECT * FROM wt_savings WHERE user_id = ${userId} ORDER BY entry_date DESC LIMIT 1000
  `
  return rows as unknown as SavingsEntry[]
}

export async function createSavingsEntry(
  userId: string,
  data: { entry_date: string; amount: number; account_type?: string; notes?: string }
): Promise<SavingsEntry> {
  const { rows } = await sql`
    INSERT INTO wt_savings (user_id, entry_date, amount, account_type, notes)
    VALUES (${userId}, ${data.entry_date}, ${data.amount},
            ${data.account_type || 'general'}, ${data.notes || null})
    ON CONFLICT (user_id, entry_date, account_type) DO UPDATE SET
      amount = EXCLUDED.amount,
      notes = EXCLUDED.notes
    RETURNING *
  `
  return rows[0] as unknown as SavingsEntry
}

export async function deleteSavingsEntry(userId: string, id: string): Promise<boolean> {
  const { rowCount } = await sql`
    DELETE FROM wt_savings WHERE id = ${id} AND user_id = ${userId}
  `
  return (rowCount ?? 0) > 0
}

// ─── Investments ────────────────────────────────────────────

/** Every holding with what it is worth now, in the person's own currency. */
export async function getInvestments(userId: string): Promise<{ currency: string; rates: UsdRates; investments: ValuedInvestment[] }> {
  const [{ rows }, currency] = await Promise.all([
    sql`SELECT * FROM wt_investments WHERE user_id = ${userId} ORDER BY created_at`,
    getCurrency(userId),
  ])
  const holdings = rows.map(row => ({
    ...row,
    purchase_price: toNum(row.purchase_price),
    quantity: toNum(row.quantity),
    current_value: toNum(row.current_value),
  }) as Investment)

  const quotes = await getQuotes(holdings.flatMap(holding => holding.ticker ?? []))
  const rates = await getUsdRates([
    currency,
    ...holdings.flatMap(holding => holding.currency ?? []),
    ...[...quotes.values()].map(quote => quote.currency),
  ])
  return {
    currency,
    rates,
    investments: holdings.map(holding => {
      const quote = holding.ticker ? quotes.get(holding.ticker) : undefined
      return { ...holding, quote: quote ?? null, ...valueHolding(holding, quote, rates, currency) }
    }),
  }
}

export async function createInvestment(
  userId: string,
  data: {
    asset_type: string; name: string; ticker?: string | null; purchase_date?: string | null;
    purchase_price?: number | null; quantity?: number | null; current_value?: number | null;
    currency?: string | null; account?: string; notes?: string | null
  }
): Promise<Investment> {
  const { rows } = await sql`
    INSERT INTO wt_investments (user_id, asset_type, name, ticker, purchase_date,
      purchase_price, quantity, current_value, currency, account, notes)
    VALUES (${userId}, ${data.asset_type}, ${data.name}, ${data.ticker || null},
      ${data.purchase_date || null}, ${data.purchase_price ?? null},
      ${data.quantity ?? null}, ${data.current_value ?? null}, ${data.currency ?? null},
      ${data.account || 'taxable'}, ${data.notes || null})
    RETURNING *
  `
  return rows[0] as unknown as Investment
}

export async function updateShares(
  userId: string,
  id: string,
  shares: { quantity: number; purchase_price: number | null },
): Promise<boolean> {
  const { rowCount } = await sql`
    UPDATE wt_investments
    SET quantity = ${shares.quantity}, purchase_price = ${shares.purchase_price}, updated_at = now()
    WHERE id = ${id} AND user_id = ${userId}
  `
  return (rowCount ?? 0) > 0
}

export interface ImportedShares {
  ticker: string
  name: string
  quantity: number
  paid: number | null
  currency: string
  /** What the page showed before. Null for a stock that was not there. */
  had: { quantity: number; paid: number | null; currency: string } | null
}

/** Saves all of them or none. Gives the ticker that is no longer as the page showed it, if any. */
export async function importShares(userId: string, shares: ImportedShares[]): Promise<string | null> {
  class Changed extends Error {}
  const home = await getCurrency(userId)
  try {
    await inTransaction(async client => {
      // One import at a time: the same file sent twice must not add everything twice.
      await client.query('SELECT 1 FROM mosee_users WHERE id = $1 FOR NO KEY UPDATE', [userId])
      const { rows } = await client.query(`
        SELECT id, ticker, quantity, purchase_price, currency FROM wt_investments WHERE user_id = $1 AND ticker = ANY($2) FOR UPDATE
      `, [userId, shares.map(stock => stock.ticker)])
      for (const { ticker, name, quantity, paid, currency, had } of shares) {
        const saved = rows.filter(row => row.ticker === ticker)
        const same = had === null ? saved.length === 0 : saved.length === 1
          && toNum(saved[0].quantity) === had.quantity && toNum(saved[0].purchase_price) === had.paid
          && (saved[0].currency ?? home) === had.currency
        if (!same) throw new Changed(ticker)
        if (had === null) {
          await client.query(`
            INSERT INTO wt_investments (user_id, asset_type, name, ticker, purchase_price, quantity, currency)
            VALUES ($1, 'stock', $2, $3, $4, $5, $6)
          `, [userId, name, ticker, paid, quantity, currency])
        } else {
          await client.query(`
            UPDATE wt_investments SET quantity = $2, purchase_price = $3, currency = $4, updated_at = now() WHERE id = $1
          `, [saved[0].id, quantity, paid, currency])
        }
      }
    })
    return null
  } catch (error) {
    if (error instanceof Changed) return error.message
    throw error
  }
}

export async function deleteInvestment(userId: string, id: string): Promise<boolean> {
  const { rowCount } = await sql`
    DELETE FROM wt_investments WHERE id = ${id} AND user_id = ${userId}
  `
  return (rowCount ?? 0) > 0
}

// ─── Debts ──────────────────────────────────────────────────

export async function getDebts(userId: string): Promise<DebtEntry[]> {
  const { rows } = await sql`
    SELECT * FROM wt_debts WHERE user_id = ${userId} ORDER BY current_balance DESC
  `
  return rows as unknown as DebtEntry[]
}

export async function createDebt(
  userId: string,
  data: {
    name: string; debt_type: string; original_amount?: number; current_balance: number;
    interest_rate?: number; minimum_payment?: number; monthly_payment?: number;
    payoff_date?: string; notes?: string
  }
): Promise<DebtEntry> {
  const { rows } = await sql`
    INSERT INTO wt_debts (user_id, name, debt_type, original_amount, current_balance,
      interest_rate, minimum_payment, monthly_payment, payoff_date, notes)
    VALUES (${userId}, ${data.name}, ${data.debt_type}, ${data.original_amount ?? null},
      ${data.current_balance}, ${data.interest_rate ?? null},
      ${data.minimum_payment ?? null}, ${data.monthly_payment ?? null},
      ${data.payoff_date || null}, ${data.notes || null})
    RETURNING *
  `
  return rows[0] as unknown as DebtEntry
}

export async function updateDebt(
  userId: string,
  id: string,
  data: Partial<DebtEntry>
): Promise<DebtEntry | null> {
  const { rows } = await sql`
    UPDATE wt_debts SET
      current_balance = COALESCE(${data.current_balance ?? null}, current_balance),
      monthly_payment = COALESCE(${data.monthly_payment ?? null}, monthly_payment),
      notes = COALESCE(${data.notes ?? null}, notes),
      updated_at = now()
    WHERE id = ${id} AND user_id = ${userId}
    RETURNING *
  `
  return rows.length > 0 ? (rows[0] as unknown as DebtEntry) : null
}

export async function deleteDebt(userId: string, id: string): Promise<boolean> {
  const { rowCount } = await sql`
    DELETE FROM wt_debts WHERE id = ${id} AND user_id = ${userId}
  `
  return (rowCount ?? 0) > 0
}

// ─── Net Worth ──────────────────────────────────────────────

export async function getNetWorthHistory(userId: string, limit: number = 24): Promise<NetWorthSnapshot[]> {
  const { rows } = await sql`
    SELECT * FROM wt_net_worth
    WHERE user_id = ${userId}
    ORDER BY snapshot_date DESC
    LIMIT ${limit}
  `
  return rows as unknown as NetWorthSnapshot[]
}

export async function upsertNetWorthSnapshot(
  userId: string,
  data: { snapshot_date: string; total_assets: number; total_liabilities: number; breakdown?: Record<string, number> }
): Promise<NetWorthSnapshot> {
  const netWorth = data.total_assets - data.total_liabilities
  const { rows } = await sql`
    INSERT INTO wt_net_worth (user_id, snapshot_date, total_assets, total_liabilities, net_worth, breakdown)
    VALUES (${userId}, ${data.snapshot_date}, ${data.total_assets}, ${data.total_liabilities},
            ${netWorth}, ${JSON.stringify(data.breakdown || {})})
    ON CONFLICT (user_id, snapshot_date) DO UPDATE SET
      total_assets = EXCLUDED.total_assets,
      total_liabilities = EXCLUDED.total_liabilities,
      net_worth = EXCLUDED.net_worth,
      breakdown = EXCLUDED.breakdown
    RETURNING *
  `
  return rows[0] as unknown as NetWorthSnapshot
}

// ─── Goals ──────────────────────────────────────────────────

export async function getGoals(userId: string): Promise<WealthGoal[]> {
  const { rows } = await sql`
    SELECT * FROM wt_goals WHERE user_id = ${userId} ORDER BY cure_number, created_at
  `
  return rows as unknown as WealthGoal[]
}

export async function createGoal(
  userId: string,
  data: {
    cure_number: number; title: string; description?: string; target_amount?: number;
    target_date?: string; tree_tier: string
  }
): Promise<WealthGoal> {
  const { rows } = await sql`
    INSERT INTO wt_goals (user_id, cure_number, title, description, target_amount, target_date, tree_tier)
    VALUES (${userId}, ${data.cure_number}, ${data.title}, ${data.description || null},
            ${data.target_amount ?? null}, ${data.target_date || null}, ${data.tree_tier})
    RETURNING *
  `
  return rows[0] as unknown as WealthGoal
}

export async function updateGoal(
  userId: string,
  id: string,
  data: Partial<WealthGoal>
): Promise<WealthGoal | null> {
  const { rows } = await sql`
    UPDATE wt_goals SET
      current_amount = COALESCE(${data.current_amount ?? null}, current_amount),
      status = COALESCE(${data.status ?? null}, status),
      title = COALESCE(${data.title ?? null}, title),
      description = COALESCE(${data.description ?? null}, description),
      updated_at = now()
    WHERE id = ${id} AND user_id = ${userId}
    RETURNING *
  `
  return rows.length > 0 ? (rows[0] as unknown as WealthGoal) : null
}

export async function deleteGoal(userId: string, id: string): Promise<boolean> {
  const { rowCount } = await sql`
    DELETE FROM wt_goals WHERE id = ${id} AND user_id = ${userId}
  `
  return (rowCount ?? 0) > 0
}

// ─── Skills ─────────────────────────────────────────────────

export async function getSkills(userId: string): Promise<SkillInvestment[]> {
  const { rows } = await sql`
    SELECT * FROM wt_skills WHERE user_id = ${userId} ORDER BY created_at DESC
  `
  return rows as unknown as SkillInvestment[]
}

export async function createSkill(
  userId: string,
  data: {
    name: string; category?: string; cost?: number; expected_income_increase?: number;
    start_date?: string; completion_date?: string; status?: string; notes?: string
  }
): Promise<SkillInvestment> {
  const { rows } = await sql`
    INSERT INTO wt_skills (user_id, name, category, cost, expected_income_increase,
      start_date, completion_date, status, notes)
    VALUES (${userId}, ${data.name}, ${data.category || null}, ${data.cost ?? 0},
      ${data.expected_income_increase ?? null}, ${data.start_date || null},
      ${data.completion_date || null}, ${data.status || 'planned'}, ${data.notes || null})
    RETURNING *
  `
  return rows[0] as unknown as SkillInvestment
}

export async function deleteSkill(userId: string, id: string): Promise<boolean> {
  const { rowCount } = await sql`
    DELETE FROM wt_skills WHERE id = ${id} AND user_id = ${userId}
  `
  return (rowCount ?? 0) > 0
}

// ─── My Money ───────────────────────────────────────────────

/** Everything on the My Money page. */
export async function getMyMoney(userId: string): Promise<MyMoney> {
  const [{ currency, rates, investments }, savings, income, spending] = await Promise.all([
    getInvestments(userId),
    getSavingsAccounts(userId),
    getRegular(userId, 'income'),
    getRegular(userId, 'spending'),
  ])
  const shares = investments.filter(holding => holding.ticker)
  const ratings = await getRatings(shares.map(holding => holding.ticker!))
  const worth = (some: ValuedInvestment[]) => some.reduce((sum, holding) => sum + (holding.value ?? 0), 0)
  const monthly = (entries: RegularEntry[]) => entries.reduce((sum, entry) => sum + perMonth(entry.amount, entry.frequency), 0)

  return {
    currency,
    shares: shares.map(holding => {
      const rating = ratings.get(holding.ticker!)
      const buyBelow = rating?.buy_below_price ?? null
      return {
        id: holding.id,
        ticker: holding.ticker!,
        name: holding.name,
        quantity: holding.quantity,
        paid: holding.purchase_price,
        paid_in: holding.currency ?? currency,
        quote: holding.quote,
        value: holding.value,
        gain: holding.gain,
        verdict: rating?.verdict ?? null,
        // MOSEE keeps its buy prices in dollars; shown beside the price, so in the same currency.
        buy_below: buyBelow !== null && holding.quote ? convert(buyBelow, 'USD', holding.quote.currency, rates) : null,
      }
    }),
    savings,
    income,
    spending,
    totals: {
      shares: worth(shares),
      shares_without_value: shares.filter(holding => holding.value === null).length,
      savings: savings.reduce((sum, account) => sum + account.balance, 0),
      other: worth(investments.filter(holding => !holding.ticker)),
      income: monthly(income),
      spending: monthly(spending),
    },
  }
}

// ─── Dashboard Aggregation ──────────────────────────────────

export async function getWealthDashboard(userId: string): Promise<WealthDashboard> {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const monthStart = `${year}-${month}-01`
  const yearStart = `${year}-01-01`
  // A payment dated ahead counts from its day.
  const today = todayStr()

  await Promise.all([addDueRepeats(userId, 'income'), addDueRepeats(userId, 'spending')])

  // Run all queries in parallel
  const [
    profileResult,
    incomeMonthResult,
    incomeYtdResult,
    expensesMonthResult,
    expensesYtdResult,
    savingsAccounts,
    { investments },
    debtsResult,
    netWorthResult,
    goalsResult,
    mortgageResult,
    skillsResult,
  ] = await Promise.all([
    sql`SELECT * FROM wt_profiles WHERE user_id = ${userId} LIMIT 1`,
    sql`SELECT COALESCE(SUM(amount), 0) as total FROM wt_income WHERE user_id = ${userId} AND entry_date BETWEEN ${monthStart} AND ${today}`,
    sql`SELECT COALESCE(SUM(amount), 0) as total FROM wt_income WHERE user_id = ${userId} AND entry_date BETWEEN ${yearStart} AND ${today}`,
    sql`SELECT COALESCE(SUM(amount), 0) as total FROM wt_expenses WHERE user_id = ${userId} AND entry_date BETWEEN ${monthStart} AND ${today}`,
    sql`SELECT COALESCE(SUM(amount), 0) as total FROM wt_expenses WHERE user_id = ${userId} AND entry_date BETWEEN ${yearStart} AND ${today}`,
    getSavingsAccounts(userId),
    getInvestments(userId),
    sql`SELECT COALESCE(SUM(current_balance), 0) as total FROM wt_debts WHERE user_id = ${userId}`,
    sql`SELECT net_worth, snapshot_date::text AS day FROM wt_net_worth WHERE user_id = ${userId} ORDER BY snapshot_date DESC LIMIT 1`,
    sql`SELECT tree_tier, status, COUNT(*) as cnt FROM wt_goals WHERE user_id = ${userId} GROUP BY tree_tier, status`,
    // Cure 5 (home): mortgage debts — outstanding balance and original principal
    sql`SELECT COALESCE(SUM(current_balance), 0) as balance, COALESCE(SUM(original_amount), 0) as original, COUNT(*) as cnt FROM wt_debts WHERE user_id = ${userId} AND debt_type = 'mortgage'`,
    // Cure 7 (earning ability): skills grouped by status
    sql`SELECT status, COUNT(*) as cnt FROM wt_skills WHERE user_id = ${userId} GROUP BY status`,
  ])

  const profile = profileResult.rows.length > 0 ? (profileResult.rows[0] as unknown as WealthProfile) : null
  const incomeMonth = Number(incomeMonthResult.rows[0]?.total) || 0
  const incomeYtd = Number(incomeYtdResult.rows[0]?.total) || 0
  const expensesMonth = Number(expensesMonthResult.rows[0]?.total) || 0
  const expensesYtd = Number(expensesYtdResult.rows[0]?.total) || 0
  const totalSavings = savingsAccounts.reduce((sum, account) => sum + account.balance, 0)
  const worth = (some: ValuedInvestment[]) => some.reduce((sum, holding) => sum + (holding.value ?? 0), 0)
  const totalInvestments = worth(investments)
  const totalDebt = Number(debtsResult.rows[0]?.total) || 0
  const latestNetWorth = netWorthResult.rows.length > 0 ? Number(netWorthResult.rows[0]?.net_worth) || 0 : totalSavings + totalInvestments - totalDebt

  // Calculate savings rate
  const savingsRateActual = incomeMonth > 0 ? (incomeMonth - expensesMonth) / incomeMonth : 0
  const savingsRateTarget = profile ? Number(profile.savings_rate_target) || 0.10 : 0.10

  // Emergency fund progress
  const monthlyExpenses = expensesMonth || (expensesYtd / Math.max(now.getMonth() + 1, 1))
  const targetEmergencyFund = monthlyExpenses * (profile?.emergency_fund_target_months || 6)
  const emergencyFundProgress = targetEmergencyFund > 0 ? Math.min(totalSavings / targetEmergencyFund, 1) : 0

  // Goals by tier
  const tiers: TreeTier[] = ['roots', 'trunk', 'branches', 'canopy', 'fruits']
  const goalsByTier = {} as Record<TreeTier, { total: number; completed: number }>
  for (const tier of tiers) {
    goalsByTier[tier] = { total: 0, completed: 0 }
  }
  for (const row of goalsResult.rows) {
    const tier = row.tree_tier as TreeTier
    if (goalsByTier[tier]) {
      goalsByTier[tier].total += Number(row.cnt) || 0
      if (row.status === 'completed') {
        goalsByTier[tier].completed += Number(row.cnt) || 0
      }
    }
  }

  // ─── Cure scores 5/6/7: honest computation from existing data ────
  // Each clamps to [0, 100], guards divide-by-zero, and returns `null`
  // ("not tracked") rather than a fabricated 0 when the inputs are absent.

  // Cure 5 (home): home-equity ratio if real estate exists; else mortgage
  // paydown if a mortgage with a known original principal exists; else null.
  const reValue = worth(investments.filter(holding => holding.asset_type === 'real_estate'))
  const mortgageBalance = Number(mortgageResult.rows[0]?.balance) || 0
  const mortgageOriginal = Number(mortgageResult.rows[0]?.original) || 0
  const mortgageCount = Number(mortgageResult.rows[0]?.cnt) || 0
  let cure5: number | null
  if (reValue > 0) {
    // Equity ratio: how much of the home you actually own.
    cure5 = Math.max(0, Math.min(100, Math.round(((reValue - mortgageBalance) / reValue) * 100)))
  } else if (mortgageCount > 0 && mortgageOriginal > 0) {
    // No RE value tracked, but a mortgage is — score by how far it's paid down.
    cure5 = Math.max(0, Math.min(100, Math.round((1 - mortgageBalance / mortgageOriginal) * 100)))
  } else {
    cure5 = null
  }

  // Cure 6 (future income): retirement balance vs a 10x-income target.
  // 10x annual income is a common rule-of-thumb retirement goal (heuristic,
  // not advice). Null when there's no retirement balance OR no income to
  // measure against (UI hint: complete profile).
  const retirementTotal = worth(investments.filter(holding => ['ira', '401k', 'roth', 'hsa'].includes(holding.account)))
  const annualIncome = profile ? Number(profile.annual_income) || 0 : 0
  let cure6: number | null
  if (retirementTotal > 0 && annualIncome > 0) {
    cure6 = Math.min(100, Math.round((retirementTotal / (10 * annualIncome)) * 100))
  } else {
    cure6 = null
  }

  // Cure 7 (earning ability): skill-investment engagement heuristic.
  // 30 base for having any skill tracked, +20 per completed, +10 per in-progress,
  // capped at 100. Null when no skills are tracked at all.
  let skillsCompleted = 0
  let skillsInProgress = 0
  let skillsTotal = 0
  for (const row of skillsResult.rows) {
    const cnt = Number(row.cnt) || 0
    skillsTotal += cnt
    if (row.status === 'completed') skillsCompleted += cnt
    else if (row.status === 'in_progress') skillsInProgress += cnt
  }
  const cure7: number | null =
    skillsTotal === 0
      ? null
      : Math.min(100, 30 + skillsCompleted * 20 + skillsInProgress * 10)

  // Cures 1-4 unchanged.
  const cureScores: Record<CureNumber, number | null> = {
    1: Math.min(Math.round((savingsRateActual / savingsRateTarget) * 100), 100),
    2: incomeMonth > 0 ? Math.min(Math.round(((incomeMonth - expensesMonth) / incomeMonth) * 100), 100) : 0,
    3: totalInvestments > 0 ? Math.min(50 + Math.round((totalInvestments / (incomeYtd || 1)) * 50), 100) : 0,
    4: Math.round(emergencyFundProgress * 100),
    5: cure5,
    6: cure6,
    7: cure7,
  }

  return {
    profile,
    income_this_month: incomeMonth,
    income_ytd: incomeYtd,
    expenses_this_month: expensesMonth,
    expenses_ytd: expensesYtd,
    savings_rate_actual: savingsRateActual,
    savings_rate_target: savingsRateTarget,
    total_savings: totalSavings,
    total_investments: totalInvestments,
    investments_without_value: investments.filter(holding => holding.value === null).length,
    total_debt: totalDebt,
    net_worth: latestNetWorth,
    net_worth_day: netWorthResult.rows[0]?.day ?? null,
    emergency_fund_progress: emergencyFundProgress,
    goals_by_tier: goalsByTier,
    cure_scores: cureScores,
  }
}
