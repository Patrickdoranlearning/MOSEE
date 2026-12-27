import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { amount, BadInput, forSignedIn, found, readBody, rowId } from '@/lib/wealth-api'
import { getGoals, createGoal, deleteGoal, updateGoal } from '@/lib/wealth-tree-db'
import type { GoalStatus } from '@/types/wealth-tree'

export async function GET() {
  try {
    const session = await auth()
    if (!session?.user?.id) {
      return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
    }

    const goals = await getGoals(session.user.id)
    return NextResponse.json(goals)
  } catch (e) {
    console.error('GET /api/wealth-tree/goals error:', e)
    return NextResponse.json(
      { error: e instanceof Error ? e.message : 'Failed to fetch goals' },
      { status: 500 }
    )
  }
}

export async function POST(request: NextRequest) {
  try {
    const session = await auth()
    if (!session?.user?.id) {
      return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
    }

    const body = await request.json()

    if (body.cure_number == null || !body.title || !body.tree_tier) {
      return NextResponse.json(
        { error: 'cure_number, title, and tree_tier are required' },
        { status: 400 }
      )
    }

    const goal = await createGoal(session.user.id, body)
    return NextResponse.json(goal, { status: 201 })
  } catch (e) {
    console.error('POST /api/wealth-tree/goals error:', e)
    return NextResponse.json(
      { error: e instanceof Error ? e.message : 'Failed to create goal' },
      { status: 500 }
    )
  }
}

const STATUSES: unknown[] = ['active', 'completed', 'paused'] satisfies GoalStatus[]

export const PATCH = forSignedIn(async (request, userId) => {
  const body = await readBody(request)
  if (body.status !== undefined && !STATUSES.includes(body.status)) throw new BadInput('That status does not exist.')
  found(Boolean(await updateGoal(userId, rowId(body.id), {
    status: body.status as GoalStatus | undefined,
    current_amount: body.current_amount === undefined ? undefined : amount(body.current_amount, 'Amount'),
  })))
})

export const DELETE = forSignedIn(async (request, userId) => {
  found(await deleteGoal(userId, rowId(request.nextUrl.searchParams.get('id'))))
})
