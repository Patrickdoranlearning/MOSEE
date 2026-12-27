import assert from 'node:assert/strict'
import test from 'node:test'
import { googleRefusal } from '../src/lib/google-rules.ts'

const person = { emailConfirmed: true, hasAccount: false, linkedElsewhere: false, invited: false }

test('a new account needs the invite code', () => {
  assert.equal(googleRefusal(person), '/signup?error=NoAccount')
  assert.equal(googleRefusal({ ...person, invited: true }), null)
})

test('an existing account is opened by a confirmed email, without a code', () => {
  assert.equal(googleRefusal({ ...person, hasAccount: true }), null)
})

test('an unconfirmed email is refused, whatever else is true', () => {
  for (const hasAccount of [true, false]) {
    assert.equal(googleRefusal({ ...person, hasAccount, invited: true, emailConfirmed: false }), '/login?error=GoogleEmail')
  }
})

test('an account linked to another Google ID stays shut, even with the code', () => {
  assert.equal(googleRefusal({ ...person, hasAccount: true, linkedElsewhere: true, invited: true }), '/login?error=GoogleOther')
})
