/**
 * Reads a broker's CSV: a list of what is held, or a list of trades that is added up.
 * Columns are found by their headings, because every broker names and orders them differently.
 * Runs in the browser. Whatever cannot be read for certain is reported, never guessed.
 */

export type Rows = string[][]

export interface Columns {
  isin: number | null
  ticker: number | null
  name: number | null
  quantity: number | null
  /** What was paid per share. A list of holdings may only give today's price, which this is not. */
  paid: number | null
  /** What was paid for all the shares together. */
  cost: number | null
  currency: number | null
  /** 'Buy', 'Sell', 'Dividend'. Without it, sold shares have a minus. */
  action: number | null
  date: number | null
  /** The hour, when it has a column of its own. */
  time: number | null
  account: number | null
}

export type DecimalSign = '.' | ','

export interface BrokerStock {
  isin: string | null
  ticker: string | null
  name: string
  quantity: number
  paid: number | null
  /** Of `paid`, as written in the file: 'GBX' and 'GBp' are pence. */
  currency: string | null
  /** Why the number of shares may be wrong. */
  doubt: string | null
}

export interface BrokerFile {
  /** Headings first. */
  table: Rows
  columns: Columns
  /** Null when the file does not show whether 1,234 is a thousand or one and a bit. */
  decimal: DecimalSign | null
}

export interface BrokerStocks {
  trades: boolean
  stocks: BrokerStock[]
  /** Lines that name a stock but could not be used. */
  unread: string[]
  /** Lines found in more than one file, and counted once. */
  repeated: number
}

// ─── Text to rows ───────────────────────────────────────────

/** Excel files and brokers write CSV in several encodings. Null when it is not text at all. */
export function decodeFile(bytes: Uint8Array): string | null {
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return new TextDecoder('utf-16le').decode(bytes)
  if (bytes[0] === 0xfe && bytes[1] === 0xff) return new TextDecoder('utf-16be').decode(bytes)
  if (bytes.subarray(0, 4096).includes(0)) return null
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    return new TextDecoder('windows-1252').decode(bytes)
  }
}

function split(text: string, separator: string): Rows {
  const rows: Rows = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  const endCell = () => {
    row.push(cell.trim())
    cell = ''
  }
  const endRow = () => {
    endCell()
    if (row.some(Boolean)) rows.push(row)
    row = []
  }
  for (let i = 0; i < text.length; i++) {
    const letter = text[i]
    if (quoted) {
      if (letter !== '"') cell += letter
      else if (text[i + 1] === '"') cell += text[++i]
      else quoted = false
    } else if (letter === '"' && !cell.trim()) {
      cell = ''
      quoted = true
    } else if (letter === separator) endCell()
    else if (letter === '\n') endRow()
    else if (letter !== '\r') cell += letter
  }
  endRow()
  return rows
}

/** The separator that gives the most lines with the same number of columns, above one. */
export function parseCsv(text: string): Rows {
  const plain = text.replace(/^\uFEFF/, '').replace(/^sep=(.)\r?\n/i, '')
  let best: Rows = []
  let bestScore = -1
  for (const separator of [',', ';', '\t', '|']) {
    const rows = split(plain, separator)
    const widths = new Map<number, number>()
    for (const { length } of rows) if (length > 1) widths.set(length, (widths.get(length) ?? 0) + 1)
    const score = Math.max(0, ...[...widths].map(([width, count]) => count * 100 + width))
    if (score > bestScore) [best, bestScore] = [rows, score]
  }
  return best
}

// ─── Columns ────────────────────────────────────────────────

const HEADINGS: Record<keyof Columns, RegExp[]> = {
  isin: [/^isin( code)?$/, /^symbol ?\/ ?isin$/, /\bisin\b/],
  ticker: [/^(ticker|symbol|stock symbol|instrument code|epic|tidm|ticker symbol)$/, /\bticker\b/],
  name: [/^(name|product|produkt|producto|produit|prodotto|company|company name|stock|stock name|security|security name|investment|instrument|description|holding|fund name|naam)$/],
  quantity: [/^(quantity|qty|shares|units|aantal|anzahl|stück|quantité|quantita|quantità|cantidad|número|units held|shares held|quantity held)$/, /^qty\b/, /^(no|no\.|nr|number|amount) of (shares|units)$/, /^(share )?quantity\b/],
  paid: [/^(average|avg\.?|mean) (cost|price|buy price|purchase price|open price|price paid|cost per share|cost price|share price|unit cost|cost basis)( per share| paid)?$/, /^(purchase|buy|cost|open|opening|entry) price( per share)?$/, /^(price paid|unit cost|cost per share|price paid per share|cost basis per share|cost\/share|cost ?\/ ?share)$/],
  cost: [/^(cost|total cost|book cost|book value|cost basis|total cost basis|cost basis total|amount invested|invested)$/],
  currency: [/^currency ?\(price ?\/ ?share\)$/, /^(currency|ccy|currency code|price currency|currencyprimary|trading currency|instrument currency|local currency|valuta|währung|devise|divisa)$/],
  action: [/^(action|type|transaction type|trade type|side|buy ?\/ ?sell|activity|activity type|operation|direction)$/],
  date: [/^(date|datum|fecha|data|date ?\/ ?time|trade date|trade date\/time|transaction date|date and time|datetime|tradedate|order date|execution date)$/, /^(date|time|date\/time) ?\(utc\)$/, /^time$/],
  time: [/^(time|tijd|uhrzeit|hora|heure|ora)$/],
  account: [/^account( (number|name|id))?$/],
}

/** In a list of trades the plain price is the price paid. */
const TRADE_PRICE = [/^price ?\/ ?share$/, /^(price|price per share|share price|unit price|trade price|execution price|tradeprice|t\. price|koers|kurs|cours|precio|prezzo|fill price)$/]

const HEADING_CURRENCY = /[\s(]*(EUR|USD|GBP|GBX|GBp|CHF|SEK|NOK|DKK|PLN|CAD|AUD|JPY|HKD|SGD|€|£|pence|p(?=\)))\)?$/
const SIGNS: Record<string, string> = { '€': 'EUR', '£': 'GBP', pence: 'GBX', p: 'GBX' }

const heading = (written: string) => written.replace(HEADING_CURRENCY, '').toLowerCase().replace(/\s+/g, ' ').trim()

/** "Average price (EUR)" says which currency it is in. */
function headingCurrency(written: string | undefined): string | null {
  const found = written?.match(HEADING_CURRENCY)?.[1]
  return found ? SIGNS[found] ?? found : null
}

const isCurrency = (written: string) => /^([A-Z]{3}|GBp|ZAc)$/.test(written)
const isIsin = (written: string) => /^[A-Z]{2}[A-Z0-9]{9}\d$/.test(written)

function find(headings: string[], wanted: RegExp[]): number | null {
  for (const pattern of wanted) {
    const at = headings.findIndex(text => pattern.test(text))
    if (at >= 0) return at
  }
  return null
}

const BUY = /\b(buy|bought|purchase|purchased|bot|koop|kauf|achat|compra|acquisto)\b|^b$/i
const SELL = /\b(sell|sold|sale|sld|verkoop|verkauf|vente|venta|vendita)\b|^s$/i

export function findColumns([first, ...lines]: Rows): Columns {
  const headings = first.map(heading)
  const columns = Object.fromEntries(
    Object.entries(HEADINGS).map(([column, wanted]) => [column, find(headings, wanted)]),
  ) as unknown as Columns

  // DEGIRO's list of holdings calls the number of shares "Amount", elsewhere that is money.
  if (columns.quantity === null && headings.some(text => /^symbol ?\/ ?isin$/.test(text))) {
    columns.quantity = find(headings, [/^amount$/])
  }
  // "Type" may say Limit or Market while "Side" says buy or sell.
  const says = (at: number) => lines.some(line => BUY.test(line[at] ?? '') || SELL.test(line[at] ?? ''))
  const side = headings.findIndex((text, at) => HEADINGS.action.some(pattern => pattern.test(text)) && says(at))
  if (side >= 0) columns.action = side
  if (columns.action !== null) {
    // "Type" can also be the kind of investment, but "Side" cannot. A year with dividends alone is still a list of trades.
    const words = lines.map(line => line[columns.action!] ?? '')
    const isTrade = side >= 0 || !/type/.test(headings[columns.action]) || words.some(word => /\bsplit\b/i.test(word))
      || (columns.date !== null && words.some(word => /dividend|deposit|withdraw|interest|top-?up/i.test(word)))
    if (!isTrade) columns.action = null
  }
  // A date alone can be the day of today's price. A trade also shows an order, or shares sold.
  if (columns.date !== null && columns.action === null) {
    const order = headings.some(text => /^order ?id$/.test(text))
    const minus = columns.quantity !== null && lines.some(line => /^[-−]/.test(line[columns.quantity!] ?? ''))
    if (!order && !minus) columns.date = null
  }
  if (columns.action !== null || (columns.date !== null && columns.paid === null && columns.cost === null)) {
    columns.paid = find(headings, TRADE_PRICE) ?? columns.paid
  }
  if (columns.time === columns.date) columns.time = null

  const price = columns.paid ?? columns.cost
  if (price !== null) {
    // DEGIRO puts the currency beside the price, in a column without a heading.
    const beside = [price + 1, price - 1].find(at => headings[at] === ''
      && lines.some(line => line[at]) && lines.every(line => !line[at] || isCurrency(line[at])))
    if (beside !== undefined) columns.currency = beside
  }
  return columns
}

export const canRead = (columns: Columns) =>
  columns.quantity !== null && (columns.isin !== null || columns.ticker !== null || columns.name !== null)

/** Interactive Brokers puts many tables in one file, each line starting with the table's name. */
function interactiveBrokers(rows: Rows): Rows | null {
  const table = (name: string) => rows.filter(row => row[0] === name)
  const open = table('Open Positions')
  const first = open.find(row => row[1] === 'Header')
  if (!first) return null
  const at = (name: string) => first.indexOf(name)
  const [kind, level, symbol] = [at('Asset Category'), at('DataDiscriminator'), at('Symbol')]

  const isins = new Map<string, string>()
  const names = new Map<string, string>()
  let headings: string[] = []
  for (const row of table('Financial Instrument Information')) {
    if (row[1] === 'Header') headings = row
    if (row[1] !== 'Data') continue
    for (const one of (row[headings.indexOf('Symbol')] ?? '').split(',')) {
      const id = row[headings.indexOf('Security ID')] ?? ''
      if (isIsin(id)) isins.set(one.trim(), id)
      names.set(one.trim(), row[headings.indexOf('Description')] ?? '')
    }
  }
  const lines = open.filter(row => row[1] === 'Data'
    && (level < 0 || row[level] === 'Summary') && (kind < 0 || /^stocks/i.test(row[kind])))
  return [
    ['ISIN', 'Name', ...first],
    ...lines.map(row => [isins.get(row[symbol]) ?? '', names.get(row[symbol]) ?? '', ...row]),
  ]
}

/** Finds the table in the file. The columns may still need the person's help: see canRead. */
export function openBrokerFile(text: string): BrokerFile | null {
  const rows = parseCsv(text)
  const ib = interactiveBrokers(rows)
  const table = ib ?? rows.slice(headingRow(rows))
  if (table.length < 2) return null
  const columns = findColumns(table)
  return { table, columns, decimal: findDecimal(table, columns) }
}

function headingRow(rows: Rows): number {
  const start = rows.slice(0, 40)
  const found = start.findIndex((_, at) => canRead(findColumns(rows.slice(at))))
  if (found >= 0) return found
  const widest = Math.max(0, ...start.map(row => row.length))
  return Math.max(0, start.findIndex(row => row.length === widest))
}

// ─── Numbers and dates ──────────────────────────────────────

const bare = (written: string) => written
  .replace(/−/g, '-').replace(/[\s\u00a0'’€$£]/g, '').replace(/^[A-Z]{3}(?=[-\d])|(?<=\d)[A-Z]{3}$/, '')

export function findDecimal(table: Rows, { quantity, paid, cost }: Columns): DecimalSign | null {
  const seen = new Set<DecimalSign>()
  let unclear = false
  for (const line of table.slice(1)) {
    for (const at of [quantity, paid, cost]) {
      const number = at === null ? '' : bare(line[at] ?? '').replace(/^[-+]/, '')
      if (!/^\d[\d.,]*$|^[.,]\d+$/.test(number) || !/[.,]/.test(number)) continue
      const signs = number.match(/[.,]/g)!
      const last = signs[signs.length - 1] as DecimalSign
      const other = last === '.' ? ',' : '.'
      const after = number.length - number.lastIndexOf(last) - 1
      if (new Set(signs).size === 2) seen.add(last)
      else if (signs.length > 1) seen.add(other)
      else if (after !== 3 || /^0?[.,]/.test(number)) seen.add(last)
      else unclear = true
    }
  }
  if (seen.size === 1) return [...seen][0]
  return seen.size === 0 && !unclear ? '.' : null
}

export function readNumber(written: string, decimal: DecimalSign): number | null {
  const plain = bare(written)
  const thousands = decimal === '.' ? ',' : '.'
  const shape = decimal === '.'
    ? /^[-+]?(\d+|\d{1,3}(,\d{3})+)?(\.\d+)?(e-?\d+)?$/i
    : /^[-+]?(\d+|\d{1,3}(\.\d{3})+)?(,\d+)?$/
  if (!/\d/.test(plain) || !shape.test(plain)) return null
  const number = Number(plain.replaceAll(thousands, '').replace(decimal, '.'))
  return Number.isFinite(number) ? number : null
}

/** Something that sorts by time, for each line. Null when day and month cannot be told apart. */
function timesOf(written: string[]): string[] | null {
  const parts = written.map(text => text.match(/^(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})(.*)$/))
  if (parts.some(part => !part)) return null
  const numbers = parts as RegExpMatchArray[]
  const pad = (text: string) => text.padStart(2, '0')
  if (numbers.every(part => part[1].length === 4)) return numbers.map(part => `${part[1]}${pad(part[2])}${pad(part[3])}${clock(part[4])}`)
  if (numbers.some(part => part[1].length > 2)) return null
  const dayFirst = numbers.some(part => Number(part[1]) > 12)
  const monthFirst = numbers.some(part => Number(part[2]) > 12)
  if (dayFirst === monthFirst) return null
  return numbers.map(part => `${part[3]}${pad(part[dayFirst ? 2 : 1])}${pad(part[dayFirst ? 1 : 2])}${clock(part[4])}`)
}

/** '9:30' as '09:30' and '1:05 PM' as '13:05', so that hours sort. */
function clock(written: string): string {
  return written.replace(/(\d{1,2}):(\d{2})(:[\d.]+)?(\s*[ap]\.?m\.?)?/i, (_, hour, minute, rest = '', half = '') => {
    const twelve = half ? (Number(hour) % 12) + (/p/i.test(half) ? 12 : 0) : Number(hour)
    return `${String(twelve).padStart(2, '0')}:${minute}${rest}`
  })
}

// ─── Rows to stocks ─────────────────────────────────────────

const TINY = 1e-6
const tidy = (number: number) => Number(number.toFixed(8))

const NO_TRADE = /dividend|interest|deposit|withdraw|top-?up|cash|fee|tax|conversion|charge|custody|currency|lending|cashback|spending/i

interface Line {
  isin: string | null
  ticker: string | null
  name: string
  quantity: number
  paid: number | null
  currency: string | null
  action: 'buy' | 'sell' | 'other'
  /** Why the line cannot be counted. */
  trouble: string | null
}

/** Several files of one kind, such as one a year. A line that is in two of them counts once. */
export function readStocks(files: BrokerFile[]): BrokerStocks {
  const trades = files.some(({ columns }) => columns.action !== null || columns.date !== null)
  const unread: string[] = []
  let repeated = 0
  const lines: Line[] = []
  const counted = new Map<string, number>()
  const dates: string[] = []

  for (const { table, columns, decimal } of files) {
    const here = new Map<string, number>()
    for (const row of table.slice(1)) {
      const cell = (at: number | null) => (at === null ? '' : row[at] ?? '')
      const number = (at: number | null) => (decimal && at !== null ? readNumber(cell(at), decimal) : null)
      // The same trade may be written 10 in one file and 10.0 in the next.
      const key = JSON.stringify([
        ...[columns.account, columns.isin, columns.ticker, columns.name, columns.action].map(cell),
        clock(cell(columns.date)), clock(cell(columns.time)),
        ...[columns.quantity, columns.paid, columns.cost].map(at => number(at) ?? cell(at)),
      ])
      const times = (here.get(key) ?? 0) + 1
      here.set(key, times)
      // Twice in one file is two trades. The same line in another file is the same trade.
      if (times <= (counted.get(key) ?? 0)) {
        repeated++
        continue
      }
      counted.set(key, times)

      const isin = cell(columns.isin).toUpperCase()
      const ticker = cell(columns.ticker).toUpperCase()
      const name = cell(columns.name)
      const known = isIsin(isin)
      const coded = columns.isin !== null || columns.ticker !== null
      // Cash, deposits and totals.
      if (!known && !ticker && (!name || (coded && !cell(columns.quantity)))) continue
      if (!known && /^(grand |sub)?total\b/i.test(ticker || name)) continue

      const action = cell(columns.action)
      const words = action.toLowerCase()
      const quantity = number(columns.quantity)
      // Shares moved in or out, or paid as a dividend, are not money.
      const moved = /deposit|withdraw|stock|scrip|bonus/.test(words) && quantity !== null && quantity !== 0
      if (columns.action !== null && !moved && NO_TRADE.test(words) && !BUY.test(words) && !SELL.test(words) && !/reinvest|split/.test(words)) continue
      const title = name || ticker || isin
      const kind = columns.action === null ? ((quantity ?? 0) >= 0 ? 'buy' : 'sell')
        : /split/i.test(action) ? 'other' : SELL.test(action) ? 'sell' : BUY.test(action) ? 'buy' : 'other'
      let trouble: string | null = null
      if (kind === 'other') {
        trouble = /split/i.test(action) ? 'This stock was split. Check the number of shares.' : `The file has a line "${action || 'without a type'}" that was not counted.`
      } else if (quantity === null) {
        const written = cell(columns.quantity)
        trouble = written ? `"${written}" in the file is not a number of shares.` : 'A line in the file has no number of shares.'
      }
      if (quantity === 0 && !trouble) continue

      // The heading says more about the price than a currency column does.
      const priceIn = (at: number) => headingCurrency(table[0][at]) ?? (isCurrency(cell(columns.currency)) ? cell(columns.currency) : null)
      let paid = number(columns.paid)
      let currency = columns.paid === null ? null : priceIn(columns.paid)
      const cost = number(columns.cost)
      if (paid === null && cost !== null && quantity) {
        paid = Math.abs(cost / quantity)
        currency = priceIn(columns.cost!)
      }
      lines.push({
        isin: known ? isin : null,
        ticker: ticker || null,
        name: title,
        quantity: quantity ?? 0,
        paid: paid !== null && paid > 0 ? paid : null,
        currency,
        action: kind,
        trouble,
      })
      dates.push(`${cell(columns.date)} ${cell(columns.time)}`.trim())
    }
  }

  const times = trades ? timesOf(dates) : null
  const order = lines.map((_, at) => at)
  // Newest first: turned round, so that two trades of one day are in order too.
  if (times && times[0] > times[times.length - 1]) order.reverse()
  if (times) order.sort((a, b) => (times[a] < times[b] ? -1 : times[a] > times[b] ? 1 : 0))

  const groups = new Map<string, Line[]>()
  for (const at of order) {
    const line = lines[at]
    const key = line.isin ?? line.ticker ?? line.name.toLowerCase()
    groups.set(key, [...(groups.get(key) ?? []), line])
  }
  const stocks: BrokerStock[] = []
  for (const group of groups.values()) {
    const stock = trades ? addUpTrades(group, times !== null) : addUpHoldings(group)
    if (stock.quantity > TINY) stocks.push(stock)
    else if (stock.quantity > -TINY && stock.doubt) unread.push(`${stock.name}: ${stock.doubt}`)
    else if (stock.quantity < -TINY) {
      unread.push(`${stock.name}: ${trades ? 'more shares sold than bought, so the file starts after your first purchase' : 'fewer than 0 shares'}`)
    }
  }
  return { trades, stocks, unread, repeated }
}

const about = (group: Line[]) => ({
  isin: group[0].isin,
  ticker: group.findLast(line => line.ticker)?.ticker ?? null,
  name: group[group.length - 1].name,
})

const oneCurrency = (group: Line[]) => {
  const all = new Set(group.map(line => line.currency))
  return all.size === 1 ? [...all][0] : undefined
}

function addUpHoldings(group: Line[]): BrokerStock {
  const quantity = tidy(group.reduce((sum, line) => sum + line.quantity, 0))
  const currency = oneCurrency(group)
  const known = currency !== undefined && group.every(line => line.paid !== null && line.quantity > 0)
  const paid = known ? group.reduce((sum, line) => sum + line.paid! * line.quantity, 0) / quantity : null
  return { ...about(group), quantity, paid: paid && tidy(paid), currency: currency ?? null, doubt: group.find(line => line.trouble)?.trouble ?? null }
}

/** Shares sold leave at the average price paid so far. */
function addUpTrades(group: Line[], inOrder: boolean): BrokerStock {
  let quantity = 0
  let cost: number | null = 0
  let doubt: string | null = null
  for (const line of group) {
    const count = Math.abs(line.quantity)
    if (line.trouble) {
      doubt = line.trouble
    } else if (line.action === 'buy') {
      cost = cost === null || line.paid === null ? null : cost + line.paid * count
      quantity += count
    } else {
      if (inOrder && count > quantity + TINY) doubt ??= 'More was sold than bought before it, so the file may start after your first purchase.'
      if (cost !== null) cost = quantity > 0 ? cost * Math.max(0, 1 - count / quantity) : 0
      quantity -= count
      if (inOrder && Math.abs(quantity) <= TINY) [quantity, cost] = [0, 0]
    }
  }
  const currency = oneCurrency(group.filter(line => line.action === 'buy' && !line.trouble))
  const sold = group.some(line => line.action === 'sell')
  const known = cost !== null && cost > 0 && quantity > TINY && currency !== undefined && doubt === null && (inOrder || !sold)
  return { ...about(group), quantity: tidy(quantity), paid: known ? tidy(cost! / quantity) : null, currency: currency ?? null, doubt }
}
