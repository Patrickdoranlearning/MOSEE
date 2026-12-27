import assert from 'node:assert/strict'
import test from 'node:test'
import { inviteProblem } from '../src/lib/invite.ts'

test('only the right invite code opens an account', () => {
  process.env.SIGNUP_INVITE_CODE = ' oak-tree\n'
  assert.equal(inviteProblem('oak-tree '), null)
  for (const wrong of ['Oak-tree', '', undefined, null, 5, ['oak-tree']]) {
    assert.equal(inviteProblem(wrong), 'That invite code is not valid')
  }
})

test('a missing code setting closes sign-up, even for a blank code', () => {
  for (const unset of ['', '  ']) {
    process.env.SIGNUP_INVITE_CODE = unset
    assert.equal(inviteProblem(unset), 'Sign-up is currently closed')
  }
  delete process.env.SIGNUP_INVITE_CODE
  assert.equal(inviteProblem(undefined), 'Sign-up is currently closed')
})
