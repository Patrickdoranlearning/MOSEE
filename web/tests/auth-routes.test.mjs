import assert from 'node:assert/strict'
import { readdirSync } from 'node:fs'
import test from 'node:test'

// next-auth answers these itself. A MOSEE route at the same address is served instead, and
// one at "providers" made every password sign-in fail without an error.
const LIBRARY_PATHS = ['providers', 'session', 'csrf', 'signin', 'signout', 'callback', 'error', 'verify-request']

test('no MOSEE route takes an address that next-auth needs', () => {
  const ours = readdirSync(new URL('../src/app/api/auth', import.meta.url))
  assert.ok(ours.includes('[...nextauth]'))
  assert.deepEqual(ours.filter(name => LIBRARY_PATHS.includes(name)), [])
})
