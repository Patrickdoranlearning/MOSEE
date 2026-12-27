/**
 * Auth.js (NextAuth v5) Configuration
 *
 * Supports email/password credentials and Google OAuth.
 * Uses JWT sessions stored in HTTP-only cookies.
 */

import NextAuth, { CredentialsSignin } from 'next-auth'
import type { Provider } from 'next-auth/providers'
import Credentials from 'next-auth/providers/credentials'
import Google from 'next-auth/providers/google'
import bcrypt from 'bcryptjs'
import { cookies } from 'next/headers'
import { getUserByEmail, getUserByGoogleId, hasGoogleLink, findOrCreateOAuthUser } from '@/lib/auth-db'
import { googleRefusal } from '@/lib/google-rules'
import { INVITE_COOKIE, inviteProblem } from '@/lib/invite'
import { forgetTries, mayTryPassword } from '@/lib/login-limit'

/** The login page reads this code to say why. */
class TooManyTries extends CredentialsSignin {
  code = 'too_many_tries'
}

// Build providers list — only include Google if credentials are configured
const providers: Provider[] = [
  Credentials({
    name: 'Email',
    credentials: {
      email: { label: 'Email', type: 'email' },
      password: { label: 'Password', type: 'password' },
    },
    async authorize(credentials, request) {
      try {
        if (!credentials?.email || !credentials?.password) return null

        const email = credentials.email as string
        const password = credentials.password as string

        // Vercel sets this header itself, so a visitor cannot make one up.
        const address = request.headers.get('x-forwarded-for')?.split(',')[0].trim() || null
        if (!(await mayTryPassword(email, address))) throw new TooManyTries()

        const user = await getUserByEmail(email)
        if (!user || !user.password_hash) return null

        const isValid = await bcrypt.compare(password, user.password_hash)
        if (!isValid) return null

        await forgetTries(email)
        return {
          id: user.id,
          email: user.email,
          name: user.name,
          image: user.image,
        }
      } catch (err) {
        if (err instanceof TooManyTries) throw err
        console.error('[auth] authorize error:', err)
        return null
      }
    },
  }),
]

if (process.env.GOOGLE_CLIENT_ID && process.env.GOOGLE_CLIENT_SECRET) {
  providers.push(
    Google({
      clientId: process.env.GOOGLE_CLIENT_ID,
      clientSecret: process.env.GOOGLE_CLIENT_SECRET,
    })
  )
}

export const { handlers, auth, signIn, signOut } = NextAuth({
  providers,
  session: {
    strategy: 'jwt',
  },
  pages: {
    signIn: '/login',
  },
  callbacks: {
    async signIn({ user, account, profile }) {
      if (account?.provider === 'google') {
        const store = await cookies()
        // Google's own ID decides who somebody is. An email can pass to another person.
        if (!(await getUserByGoogleId(account.providerAccountId))) {
          const known = user.email ? await getUserByEmail(user.email) : null
          const refusal = googleRefusal({
            emailConfirmed: Boolean(user.email) && profile?.email_verified === true,
            hasAccount: known !== null,
            linkedElsewhere: known !== null && (await hasGoogleLink(known.id)),
            invited: inviteProblem(store.get(INVITE_COOKIE)?.value) === null,
          })
          if (refusal) return refusal
          await findOrCreateOAuthUser(
            user.email!,
            user.name || null,
            user.image || null,
            account.provider,
            account.providerAccountId
          )
        }
        // One invite opens one account, also on a shared computer.
        store.delete({ name: INVITE_COOKIE, path: '/api/auth' })
      }
      return true
    },
    async jwt({ token, user, account }) {
      if (user) {
        // On initial sign-in, look up the DB user to get the UUID
        const dbUser = account?.provider === 'google'
          ? await getUserByGoogleId(account.providerAccountId)
          : await getUserByEmail(user.email!)
        if (dbUser) {
          token.userId = dbUser.id
        }
      }
      return token
    },
    async session({ session, token }) {
      if (token.userId) {
        session.user.id = token.userId as string
      }
      return session
    },
  },
})
