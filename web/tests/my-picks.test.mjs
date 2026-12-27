import assert from 'node:assert/strict'
import test from 'node:test'
import { currentPicks, forgetMyPicks, isPicked, loadMyPicks, setPicksOwner, togglePick } from '../src/lib/use-my-picks.ts'

// Each request waits here until the test answers it.
let asked = []
globalThis.fetch = (url, { method = 'GET' } = {}) => new Promise((resolve, reject) => asked.push({ url, method, resolve, reject }))
const list = tickers => new Response(JSON.stringify(tickers))
const saved = () => new Response(null, { status: 204 })
const settle = () => new Promise(resolve => setTimeout(resolve, 5))
const tickers = () => [...currentPicks().tickers].sort()

async function startWith(held) {
  asked = []
  forgetMyPicks()
  const load = loadMyPicks()
  asked[0].resolve(list(held))
  await load
  asked = []
}

test('a list asked for during a save cannot undo it by arriving late', async () => {
  await startWith([])
  const save = togglePick('KO')
  const load = loadMyPicks()
  asked[0].resolve(saved())
  await save
  asked[1].resolve(list([]))
  await load
  assert.deepEqual(tickers(), ['KO'])
})

test('a star shows at once, and a second tap is sent after the first', async () => {
  await startWith(['AAPL'])
  const save = togglePick('m&m.ns')
  assert.deepEqual(tickers(), ['AAPL', 'M&M.NS'])
  await togglePick('M&M.NS')
  assert.deepEqual(tickers(), ['AAPL'])
  asked[0].resolve(saved())
  await settle()
  assert.deepEqual(asked.map(({ method, url }) => [method, url]), [
    ['PUT', '/api/my-picks?ticker=M%26M.NS'], ['DELETE', '/api/my-picks?ticker=M%26M.NS'],
  ])
  asked[1].resolve(saved())
  await save
  assert.deepEqual(tickers(), ['AAPL'])
})

test('a change that was not saved is undone, said, and checked again', async () => {
  await startWith(['AAPL'])
  const save = togglePick('AAPL')
  assert.deepEqual(tickers(), [])
  asked[0].reject(new Error('no signal'))
  assert.equal(await save, 'done')
  assert.deepEqual(tickers(), ['AAPL'])
  assert.match(currentPicks().problem, /AAPL was not removed/)
  assert.equal(asked[1].method, 'GET')
  asked[1].resolve(list(['AAPL']))
  await settle()
})

test('signed out: the star is undone and the caller is told', async () => {
  await startWith([])
  const save = togglePick('KO')
  asked[0].resolve(new Response('{}', { status: 401 }))
  assert.equal(await save, 'signed-out')
  assert.equal(isPicked('KO'), false)
  assert.equal(currentPicks().signedOut, true)
})

test('a star tapped before the list has loaded stays on, even if the list then fails', async () => {
  asked = []
  forgetMyPicks()
  const save = togglePick('KO')
  assert.equal(isPicked('KO'), true)
  asked[0].resolve(saved())
  await save
  asked[1].reject(new Error('no signal'))
  await settle()
  assert.equal(isPicked('KO'), true)
  const load = loadMyPicks()
  asked[2].resolve(list(['AAPL', 'KO']))
  await load
  assert.deepEqual(tickers(), ['AAPL', 'KO'])
})

test('of two loads the newer one counts, whichever answers last', async () => {
  await startWith([])
  const [older, newer] = [loadMyPicks(), loadMyPicks()]
  asked[1].resolve(list(['KO']))
  await newer
  asked[0].resolve(list([]))
  await older
  assert.deepEqual(tickers(), ['KO'])

  forgetMyPicks()
  asked = []
  const [failing, working] = [loadMyPicks(), loadMyPicks()]
  asked[0].resolve(new Response('{}', { status: 500 }))
  await failing
  assert.equal(currentPicks().failed, false)
  asked[1].resolve(list(['KO']))
  await working
  assert.equal(currentPicks().failed, false)
  assert.deepEqual(tickers(), ['KO'])
})

test('one person never sees another person\'s stars', async () => {
  await startWith(['KO'])
  const late = loadMyPicks()
  forgetMyPicks()
  asked[0].resolve(list(['KO']))
  await late
  assert.equal(currentPicks().tickers, null)
  assert.equal(isPicked('KO'), false)

  await startWith(['KO'])
  const expired = loadMyPicks()
  asked[0].resolve(new Response('{}', { status: 401 }))
  await expired
  assert.equal(currentPicks().signedOut, true)
  assert.equal(isPicked('KO'), false)
})

test('a star tapped before the app knows who is signed in is kept; a change of person clears it', async () => {
  setPicksOwner(null)
  asked = []
  const save = togglePick('KO')
  setPicksOwner('first')
  assert.equal(isPicked('KO'), true)
  asked[0].resolve(saved())
  await save
  asked[1].resolve(list([]))
  await settle()
  assert.equal(isPicked('KO'), true)
  asked[2].resolve(list(['KO']))
  await settle()
  assert.deepEqual(tickers(), ['KO'])
  setPicksOwner('second')
  assert.equal(isPicked('KO'), false)
  asked[3].resolve(list([]))
  await settle()
  assert.deepEqual(tickers(), [])
})

test('a save in doubt is checked once the other saves are done', async () => {
  await startWith([])
  const [first, second] = [togglePick('KO'), togglePick('AAPL')]
  asked[0].reject(new Error('timed out, but it reached the database'))
  await first
  assert.equal(asked.length, 2) // not yet: AAPL would be missing from the answer
  asked[1].resolve(saved())
  await second
  asked[2].resolve(list(['AAPL', 'KO']))
  await settle()
  assert.deepEqual(tickers(), ['AAPL', 'KO'])
})

test('a list that arrives during a save is put aside and asked for again', async () => {
  await startWith([])
  const save = togglePick('KO')
  const load = loadMyPicks()
  asked[1].resolve(list(['AAPL']))
  await load
  assert.deepEqual(tickers(), ['KO'])
  asked[0].resolve(saved())
  await save
  asked[2].resolve(list(['AAPL', 'KO']))
  await settle()
  assert.deepEqual(tickers(), ['AAPL', 'KO'])
  assert.equal(asked.length, 3)
})

test("a late answer about the last person's sign-in or save leaves the new person alone", async () => {
  setPicksOwner(null)
  setPicksOwner('first')
  asked = []
  const oldLoad = loadMyPicks()
  const oldSave = togglePick('KO')
  setPicksOwner('second')
  const newSave = togglePick('KO')
  assert.deepEqual(asked.map(({ method }) => method), ['GET', 'PUT', 'GET', 'PUT'])
  asked[0].resolve(new Response('{}', { status: 401 }))
  asked[1].reject(new Error('no signal'))
  await Promise.all([oldLoad, oldSave])
  assert.equal(currentPicks().signedOut, false)
  assert.equal(currentPicks().problem, null)
  assert.equal(isPicked('KO'), true)
  asked[3].resolve(saved())
  await newSave
  asked[2].resolve(list([]))
  await settle()
  asked[4].resolve(list(['KO']))
  await settle()
  assert.deepEqual(tickers(), ['KO'])
})
