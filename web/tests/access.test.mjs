import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import test from 'node:test'

const API = new URL('../src/app/api/', import.meta.url)
// Each of these spends money or starts a long analysis.
const COSTLY = /\b(startFaf|askInChat|runAIAnalysis|runRemoteAnalysis)\(/

test('what changes the ratings for everybody needs approval too', () => {
  for (const [file, work] of [['qc-assessment/[ticker]/route.ts', 'INSERT INTO'], ['deep-dive/trigger/route.ts', 'await triggerDeepDive(']]) {
    const code = readFileSync(new URL(file, API), 'utf8')
    const post = code.slice(code.indexOf('export async function POST'))
    const check = post.indexOf('if (refusal) return refusal')
    assert.ok(post.includes('await aiRefusal(') && check > 0 && check < post.indexOf(work), `${file} works before it checks`)
  }
})

test('every route that spends money checks approval first', () => {
  const costly = readdirSync(API, { recursive: true })
    .filter(file => file.endsWith('route.ts'))
    .map(file => ({ file, code: readFileSync(new URL(file, API), 'utf8') }))
    .filter(({ code }) => COSTLY.test(code))
  assert.deepEqual(costly.map(({ file }) => file).sort(),
    ['ai-analysis/[ticker]/route.ts', 'analyze/[ticker]/route.ts', 'faf-chat/route.ts', 'faf/[ticker]/route.ts'])
  for (const { file, code } of costly) {
    const post = code.slice(code.indexOf('export async function POST'))
    const check = post.indexOf('await aiRefusal(')
    assert.ok(check > 0 && post.includes('if (refusal) return refusal'), `${file} has no approval check`)
    assert.ok(check < post.search(COSTLY), `${file} spends before it checks`)
  }
})
