import { notFound, redirect } from 'next/navigation'
import { auth } from '@/auth'
import { getAccess, getPeople } from '@/lib/access'
import { ApproveButton } from './ApproveButton'

export const metadata = { title: 'People | MOSEE' }
export const dynamic = 'force-dynamic'

/** The owner's list of accounts, and who may use the AI. To anybody else it is not there. */
export default async function PeoplePage() {
  const session = await auth()
  if (!session?.user?.id) redirect(`/login?callbackUrl=${encodeURIComponent('/people')}`)
  if (await getAccess(session.user.id) !== 'owner') notFound()
  const people = await getPeople()

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <h1 className="text-3xl font-bold text-gray-900">People</h1>
      <p className="mt-1 text-gray-600">
        Approved people can ask FAF, re-analyse stocks, write assessments and update the market data. Everybody else can still read MOSEE and keep their own picks and money.
      </p>
      <ul className="mt-6 space-y-3">
        {people.map(person => (
          <li key={person.id} className="flex flex-col gap-3 rounded-xl border border-gray-100 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0">
              <p className="font-semibold text-gray-900 break-words">{person.name || 'No name'}</p>
              <p className="text-sm text-gray-600 break-all">{person.email}</p>
              <p className="mt-1 text-xs text-gray-500">
                Joined {person.created_at.toLocaleDateString('en-IE', { day: 'numeric', month: 'long', year: 'numeric' })}
              </p>
              {!person.email_confirmed && (
                <p className="mt-1 text-xs text-amber-800">Email not confirmed.{person.access_level === 'basic' && ' Check it is really them before you approve.'}</p>
              )}
            </div>
            {person.access_level === 'owner'
              ? <span className="text-sm font-medium text-gray-600">Owner</span>
              : <ApproveButton id={person.id} who={person.email} approved={person.access_level === 'approved'} />}
          </li>
        ))}
      </ul>
    </div>
  )
}
