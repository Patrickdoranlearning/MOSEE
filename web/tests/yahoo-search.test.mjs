import assert from 'node:assert/strict'
import test from 'node:test'
import { listingsOfGermanCode, sameCompany, searchYahoo } from '../src/lib/yahoo-search.ts'

const TYPES = ['EQUITY']
const YAHOO = {
  NOV1: [['NOV1.F', 'Novo-Nordisk AS               Na']],
  'Novo-Nordisk': [['NOV1.F', 'Novo-Nordisk AS               Na'], ['NVO', 'Novo Nordisk A/S'], ['NOV.DE', 'Novo-Nordisk AS'], ['NVZ', 'Novozymes'], ['NVOS', 'Novo Integrated Sciences, Inc.']],
  PER: [['PR', 'Permian Resources Corporation']],
  'PER.DE': [['PER.DE', 'Pernod Ricard S.A.             A']],
  'Pernod Ricard': [['RI.PA', 'PERNOD RICARD']],
  SAP: [['SAP', 'SAP SE'], ['SAP.DE', 'SAP SE']],
  ZZZ: [],
  BAD1: [['BAD1.F', 'Bad Luck AG']],
  'Bad Luck': null,
  'ZZZ.DE': [],
}

function withYahoo(run) {
  return async () => {
    const real = globalThis.fetch
    const asked = []
    globalThis.fetch = async url => {
      const q = new URL(url).searchParams.get('q')
      asked.push(q)
      if (YAHOO[q] === null) return { ok: false }
      const quotes = (YAHOO[q] ?? []).map(([symbol, shortname]) => ({ symbol, shortname, quoteType: 'EQUITY' }))
      return { ok: true, json: async () => ({ quotes }) }
    }
    try {
      await run(asked)
    } finally {
      globalThis.fetch = real
    }
  }
}
const symbols = async code => (await listingsOfGermanCode(code, await searchYahoo(code, TYPES), TYPES)).map(l => l.symbol)

test('a German broker code finds the main listings of that company first', withYahoo(async () => {
  assert.deepEqual(await symbols('NOV1'), ['NVO', 'NOV.DE', 'NOV1.F'])
}))

test('a code Yahoo only knows with .DE is found too', withYahoo(async () => {
  assert.deepEqual(await symbols('PER'), ['RI.PA', 'PER.DE'])
}))

test('a normal ticker asks nothing more', withYahoo(async asked => {
  assert.deepEqual(await symbols('SAP'), [])
  assert.deepEqual(asked, ['SAP'])
}))

test('an unknown code and a company name find nothing extra', withYahoo(async () => {
  assert.deepEqual(await symbols('ZZZ'), [])
  assert.deepEqual(await listingsOfGermanCode('novo nordisk', [], TYPES), [])
}))

test('no answer from Yahoo is not the same as not found', withYahoo(async () => {
  assert.equal(await listingsOfGermanCode('BAD1', await searchYahoo('BAD1', TYPES), TYPES), null)
}))

test('names of the same company match, and a shared first word is not enough', () => {
  for (const [a, b] of [['Novo-Nordisk AS               Na', 'Novo Nordisk A/S'], ['EXOR N.V.', 'Exor NV'], ['The Coca-Cola Company', 'Coca-Cola Co'], ['Apple', 'Apple Inc.']]) assert.ok(sameCompany(a, b), a)
  for (const [a, b] of [['Novo Nordisk A/S', 'Novo Integrated Sciences'], ['AntarChile S.A.', 'ANT Group'], ['Apple Inc.', 'Apple Hospitality REIT, Inc.'], ['', 'Apple']]) assert.ok(!sameCompany(a, b), a)
})
