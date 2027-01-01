import assert from 'node:assert/strict'
import test from 'node:test'
import { chatBrief, FAF_AGENT, fafForChat, fafRequest, SUBMIT_TOOL } from '../src/lib/faf-agent.ts'
import { replyBlocks, unseenLinks } from '../src/lib/faf-reply.ts'
import { checkQuotes, readReport } from '../src/lib/faf-report.ts'

const claim = (over = {}) => ({
  text: 'Fares fell 14%.', source_kind: 'company', source_name: 'Half-year report',
  url: 'https://www.example.com/results', date: '18 November 2026',
  quote: 'flight-only ticket yield per passenger sector was 14% lower', ...over,
})
const report = (over = {}) => ({
  signal: 'mixed', headline: 'Profit is down.', reasons_against: [claim()], reasons_for: [], mosee_may_miss: [],
  unknowns: ['Staff reviews'], who_to_ring: [{ who: 'A travel agent', question: 'Are customers moving?' }], ...over,
})
const page = (text, url = 'https://example.com/results/') => ({ url, text })
const check = (over, pages) => checkQuotes(report({ reasons_against: [claim(over)] }), pages)

test('a quote on the page is kept, whatever the layout, dashes and capitals', () => {
  const { report: kept, failures } = check({}, [page('Revenue.\nFlight–only ticket\n yield per passenger   sector was 14% lower at £104.82')])
  assert.deepEqual(failures, [])
  assert.equal(kept.reasons_against[0].quote_checked, true)
  assert.equal(kept.dropped, 0)
})

test('an invented quote is dropped, and the headline that rested on it goes too', () => {
  const { report: kept, failures } = check({}, [page('Flight-only ticket yield per passenger sector was 4% lower')])
  assert.equal(failures.length, 1)
  assert.equal(kept.reasons_against.length, 0)
  assert.equal(kept.dropped, 1)
  assert.equal(kept.signal, 'not_enough_found')
  assert.doesNotMatch(kept.headline, /Profit is down/)
})

test('a real quote credited to a page FAF never opened is dropped', () => {
  const { failures } = check({}, [page(claim().quote, 'https://other.example/results')])
  assert.match(failures[0], /did not open/)
})

test('part of a word or number does not count as the quote', () => {
  const { failures } = check({ quote: 'sales fell by 5' }, [page('sales fell by 50 per cent')])
  assert.equal(failures.length, 1)
})

test('a minus sign or a decimal point is part of the number', () => {
  const quote = 'profit before tax changed by 14% on the year'
  assert.equal(check({ quote }, [page('Profit before tax changed by -14% on the year')]).failures.length, 1)
  assert.equal(check({ quote }, [page('Profit before tax changed by −£14% on the year')]).failures.length, 1)
  for (const loss of ['− 14%', '- 14%', '(14%)', '( 14% )', '<14%', '.14%', '(£14m)', '1,4%', '1.4%']) {
    assert.equal(check({ quote }, [page(`Profit before tax changed by ${loss} on the year`)]).failures.length, 1, loss)
  }
  assert.equal(check({ quote: '5% on the year overall' }, [page('up 14.5% on the year overall')]).failures.length, 1)
  assert.deepEqual(check({ quote: 'a loss of -£1,014.5m in the year' }, [page('A loss of –£1014.5m in the year')]).failures, [])
})

test('one currency is not another', () => {
  const quote = 'profit for the year came to £14m'
  assert.deepEqual(check({ quote }, [page('Profit for the year came to £14m.')]).failures, [])
  for (const other of ['$14m', '€14m', '14m', '-£14m', '<£14m']) {
    assert.equal(check({ quote }, [page(`Profit for the year came to ${other}.`)]).failures.length, 1, other)
  }
})

test('the reader is sent to the address that was checked', () => {
  const { report: kept } = check({ url: 'http://example.com/results?utm_source=x' }, [page(claim().quote)])
  assert.equal(kept.reasons_against[0].url, 'https://example.com/results/')
  assert.equal(check({ url: 'https://example.com:8443/results' }, [page(claim().quote)]).failures.length, 1)
  assert.equal(check({}, [page(claim().quote, 'ftp://example.com/results')]).failures.length, 1)
})

test('a clean signal with no evidence is shown as not enough found', () => {
  const { report: kept } = checkQuotes(report({ signal: 'clean', reasons_against: [] }), [])
  assert.equal(kept.signal, 'not_enough_found')
  assert.doesNotMatch(kept.headline, /Profit is down/)
})

test('skipped words are allowed only in the order they appear', () => {
  const pages = [page('Customers rose sharply in June. Fares were cut to fill the seats.')]
  assert.deepEqual(check({ quote: 'Customers rose sharply ... to fill the seats' }, pages).failures, [])
  assert.equal(check({ quote: 'to fill the seats ... Customers rose sharply' }, pages).failures.length, 1)
})

test('a very short quote proves nothing', () => {
  assert.equal(check({ quote: 'was lower' }, [page('it was lower')]).failures.length, 1)
})

test('a quote from a file MOSEE cannot read is kept but marked unchecked', () => {
  const { report: kept, failures } = check({}, [page(null)])
  assert.deepEqual(failures, [])
  assert.equal(kept.reasons_against[0].quote_checked, false)
})

test('other claims survive when one is dropped, and keep the headline', () => {
  const { report: kept } = checkQuotes(
    report({ reasons_for: [claim({ quote: 'words that are nowhere on the page' })] }), [page(claim().quote)])
  assert.equal(kept.reasons_against.length, 1)
  assert.equal(kept.reasons_for.length, 0)
  assert.equal(kept.headline, 'Profit is down.')
})

test('a report with missing parts or a script for a link is refused', () => {
  assert.ok('report' in readReport(report()))
  for (const bad of [
    null, [], {}, report({ signal: 'BUY' }), report({ headline: ' ' }), report({ unknowns: 'none' }),
    report({ who_to_ring: [{ who: 'Agent' }] }), report({ who_to_ring: [] }), report({ signal: '__proto__' }), report({ reasons_for: null }),
    report({ reasons_against: [claim({ url: 'javascript:alert(1)' })] }),
    report({ reasons_against: [claim({ source_kind: 'friend' })] }),
    report({ reasons_against: [claim({ quote: undefined })] }),
  ]) assert.ok('problems' in readReport(bad), JSON.stringify(bad))
})

test('FAF can search, read and hand in, and nothing else', () => {
  const [web, submit, ...others] = FAF_AGENT.tools
  assert.equal(others.length, 0)
  assert.equal(web.default_config.enabled, false)
  assert.deepEqual(web.configs.map(tool => tool.name), ['web_search', 'web_fetch'])
  assert.equal(submit.name, SUBMIT_TOOL)
})

test('unknown figures are called unknown, never zero', () => {
  const text = fafRequest({
    ticker: 'JET2.L', companyName: null, industry: null, country: null,
    accountsYear: null, priceToEarnings: null, netCashPerShareUsd: null, priceUsd: null,
  }, '2026-12-27')
  assert.match(text, /Price: unknown a share/)
  assert.doesNotMatch(text, /null|NaN|0\.00/)
})

test('a chat answer is read into paragraphs, lists, bold and links', () => {
  const blocks = replyBlocks('**Cash is thin.** See [the **results**](https://a.com/x_(1)?b=2).\nStill here.\n\n- one\n\n- **two [b](https://b.com)**\n\n## Last')
  assert.deepEqual(blocks, [
    { list: false, lines: [
      [{ text: 'Cash is thin.', bold: true }, { text: ' See ' }, { text: 'the results', url: 'https://a.com/x_(1)?b=2' }, { text: '.' }],
      [{ text: 'Still here.' }],
    ] },
    { list: true, lines: [[{ text: 'one' }], [{ text: 'two ', bold: true }, { text: 'b', bold: true, url: 'https://b.com' }]] },
    { list: false, lines: [[{ text: 'Last' }]] },
  ])
  assert.deepEqual(replyBlocks('a\n\nb').length, 2)
  // Nothing but a web address can become a link, and code stays as text.
  const plain = '[x](javascript:alert(1)) <img src=x onerror=alert(1)> 2 * 3 ** 4'
  assert.equal(replyBlocks(plain)[0].lines[0].map(piece => piece.text).join(''), plain)
  assert.ok(replyBlocks(plain)[0].lines[0].every(piece => !piece.url))
})

test('a link FAF never saw is found out', () => {
  const seen = ['https://www.jet2plc.com/results/', 'https://b.com/?id=1']
  assert.deepEqual(unseenLinks('[a](https://jet2plc.com/results?utm_source=x#p2) [b](https://b.com/?id=1)', seen), [])
  for (const near of ['http://b.com/?id=1', 'https://jet2plc.com/results//', 'https://b.com:8080/?id=1', 'https://b.com/?ID=1', 'https://jet2plc.com/Results']) assert.deepEqual(unseenLinks(`[a](${near})`, seen), [near])
  assert.deepEqual(unseenLinks('[a](https://jet2plc.com/invented) [b](https://b.com/?id=2)', seen), ['https://jet2plc.com/invented', 'https://b.com/?id=2'])
})

test('in a chat FAF can read the web and MOSEE, and nothing else', () => {
  const chat = fafForChat('agent_1')
  assert.deepEqual(chat.tools.map(tool => tool.type), ['agent_toolset_20260401', 'custom'])
  assert.equal(chat.tools[0].default_config.enabled, false)
  assert.deepEqual(chat.tools[0].configs.map(tool => tool.name), ['web_search', 'web_fetch'])
  assert.equal(chat.tools[1].name, 'mosee_stock')
  assert.match(chat.system, /mosee_stock/)
  assert.match(chat.system, /Never tell the reader to buy, sell, hold or wait/)
  // It looked up the chat's own company every time, though it had been told all of it.
  assert.match(chat.system, /Never use it for the company this chat is about/)
  assert.match(chat.system, /an average year's profit/)
})

test('a chat starts with what MOSEE has, and says what it does not have', () => {
  const subject = { ticker: 'JET2.L', companyName: 'Jet2 plc', industry: null, country: null, accountsYear: 2026, priceToEarnings: 6.1, netCashPerShareUsd: 12.3, priceUsd: 17.2 }
  const rating = { verdict: 'WATCHLIST', summary: 'Wait', buyBelowUsd: null, middleValueUsd: 30, held: ['Survival: not known'] }
  const brief = chatBrief({ subject, rating, report: { headline: 'Fares are falling.' }, reportedOn: '2026-12-27' }, '2026-12-28')
  for (const part of [/Jet2 plc/, /WATCHLIST \(Wait\)/, /Buys below: none/, /30\.00 a share/, /Survival: not known/, /Fares are falling/, /2026-12-27/]) assert.match(brief, part)
  assert.ok(!brief.startsWith('Research this company'))
  assert.match(brief, /still includes any money customers have paid/)
  assert.match(fafRequest({ ...subject, prepaidTakenOut: true }, '2026-12-28'), /already taken out/)
  assert.match(fafRequest({ ...subject, facts: ['Shares: 12.0 million'] }, '2026-12-28'), /average year's profit: 6\.10[\s\S]*\nShares: 12\.0 million$/)

  assert.match(chatBrief({ subject, rating, report: null, reportedOn: null }, '2026-12-28'), /have not written a report/)
  const unknown = chatBrief({ subject: { ticker: 'ZZZ' }, rating: null, report: null, reportedOn: null }, '2026-12-28')
  assert.match(unknown, /Ticker: ZZZ\nMOSEE has not analysed this company/)
  assert.doesNotMatch(unknown, /undefined|null|rating:/)
  assert.match(chatBrief(null, '2026-12-28'), /not about one company/)
})
