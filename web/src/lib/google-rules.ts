/**
 * What happens when somebody returns from Google whose Google ID is not linked to a
 * MOSEE account yet. Returns the page that explains a refusal, or null to go ahead.
 */
export function googleRefusal(person: {
  /** Google vouches that they own the email. */
  emailConfirmed: boolean
  /** A MOSEE account already has that email. */
  hasAccount: boolean
  /** That account is already linked to another Google ID, so the email changed hands. */
  linkedElsewhere: boolean
  /** They gave the right invite code. */
  invited: boolean
}): string | null {
  if (!person.emailConfirmed) return '/login?error=GoogleEmail'
  if (person.hasAccount) return person.linkedElsewhere ? '/login?error=GoogleOther' : null
  return person.invited ? null : '/signup?error=NoAccount'
}
