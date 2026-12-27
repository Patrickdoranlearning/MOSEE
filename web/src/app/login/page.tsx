'use client'

import { signIn } from 'next-auth/react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { useState, useEffect, Suspense } from 'react'
import { GoogleButton } from '@/components/GoogleButton'

function LoginForm() {
  const searchParams = useSearchParams()
  // Same-site paths only: the value comes from the URL, so an absolute,
  // protocol-relative or javascript: target must never be followed.
  const requested = searchParams.get('callbackUrl') || ''
  const callbackUrl = /^\/(?![\/\\])[^\s\\]*$/.test(requested) ? requested : '/wealth-tree'
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  // Show error from URL params (e.g. after a failed redirect-based login)
  useEffect(() => {
    const urlError = searchParams.get('error')
    if (urlError === 'CredentialsSignin') {
      setError('Invalid email or password')
    } else if (urlError === 'GoogleEmail') {
      setError('Google has not confirmed that email address, so it cannot be used here.')
    } else if (urlError === 'GoogleOther') {
      setError('That email belongs to a MOSEE account linked to a different Google account. Use that one, or your password.')
    } else if (urlError) {
      setError('Sign-in failed. Please try again.')
    }
  }, [searchParams])

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      const result = await signIn('credentials', {
        email,
        password,
        redirect: false,
      })

      // No answer at all means the sign-in was never sent.
      if (!result) throw new Error('Sign-in was not sent')
      if (result.error) {
        setError(result.code === 'too_many_tries'
          ? 'Too many tries. Wait 15 minutes, or continue with Google.'
          : 'Invalid email or password')
        setLoading(false)
        return
      }

      // Success — do a full page navigation to ensure the session is picked up
      window.location.href = callbackUrl
    } catch (err) {
      console.error('Login error:', err)
      setError('Something went wrong. Please try again.')
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 px-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-gray-900">Welcome Back</h1>
          <p className="mt-2 text-gray-600">Sign in to carry on</p>
        </div>

        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-8">
          <GoogleButton label="Continue with Google" onClick={() => signIn('google', { callbackUrl })} />

          {/* Email/Password Form */}
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="bg-red-50 text-red-700 px-4 py-3 rounded-lg text-sm">
                {error}
              </div>
            )}

            <div>
              <label htmlFor="email" className="block text-sm font-medium text-gray-700 mb-1">
                Email
              </label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="w-full px-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none text-sm"
                placeholder="you@example.com"
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium text-gray-700 mb-1">
                Password
              </label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full px-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none text-sm"
                placeholder="At least 8 characters"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 px-4 bg-green-600 hover:bg-green-700 text-white rounded-lg font-medium text-sm transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? 'Signing in...' : 'Sign In'}
            </button>
          </form>
        </div>

        <p className="text-center mt-6 text-sm text-gray-600">
          Don&apos;t have an account?{' '}
          <Link href="/signup" className="text-green-600 hover:text-green-700 font-medium">
            Create one
          </Link>
        </p>
      </div>
    </div>
  )
}

export default function LoginPage() {
  return (
    <Suspense fallback={
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="animate-spin h-8 w-8 border-4 border-green-600 border-t-transparent rounded-full" />
      </div>
    }>
      <LoginForm />
    </Suspense>
  )
}
