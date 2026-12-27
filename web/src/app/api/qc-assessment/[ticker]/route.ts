import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { aiRefusal } from '@/lib/access'
import { sql } from '@/lib/pg'
import { getQCAssessment } from '@/lib/db'
import { ASSESSMENT_QUESTIONS, MIN_ANSWER_CHARS } from '@/types/mosee'

const VERDICTS = ['TEMPORARY', 'UNCERTAIN', 'PERMANENT']
const CONVICTIONS = ['HIGH', 'MEDIUM', 'LOW']

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ ticker: string }> }
) {
  // Somebody's own words, so not for visitors.
  const session = await auth()
  if (!session?.user?.id) {
    return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
  }

  const { ticker: raw } = await params
  const ticker = decodeURIComponent(raw).toUpperCase()
  try {
    const assessment = await getQCAssessment(ticker)
    return NextResponse.json({ assessment }, { headers: { 'Cache-Control': 'private, no-store' } })
  } catch (e) {
    console.error(`GET /api/qc-assessment/${ticker} error:`, e)
    return NextResponse.json({ error: 'Failed to load assessment' }, { status: 500 })
  }
}

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ ticker: string }> }
) {
  // An assessment counts towards the stock's score for everybody, so writing one
  // needs an approved person — see FIXED-REGISTRY.
  const session = await auth()
  if (!session?.user?.id) {
    return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
  }
  const refusal = await aiRefusal(session.user.id)
  if (refusal) return refusal

  const { ticker: raw } = await params
  const ticker = decodeURIComponent(raw).toUpperCase()

  try {
    const body = await request.json().catch(() => ({}))
    const verdict = String(body?.verdict ?? '').toUpperCase()
    const conviction = String(body?.conviction ?? '').toUpperCase()
    const answers = (body?.answers ?? {}) as Record<string, unknown>
    const notes = body?.notes ? String(body.notes) : null
    const drawdown = body?.drawdown_at_assessment
    const qcMechanical = body?.qc_mechanical_at_assessment

    // Validation mirrors MOSEE/qc_assessment.py. It is not bureaucracy: it is the
    // mechanism that stops a 100-point score being reached without the work.
    const problems: string[] = []
    if (!VERDICTS.includes(verdict)) problems.push(`verdict must be one of ${VERDICTS.join(', ')}`)
    if (!CONVICTIONS.includes(conviction)) problems.push(`conviction must be one of ${CONVICTIONS.join(', ')}`)

    const clean: Record<string, string> = {}
    for (const q of ASSESSMENT_QUESTIONS) {
      const text = String(answers[q.key] ?? '').trim()
      if (!text) {
        problems.push(`Stage ${q.stage} unanswered: “${q.prompt}”`)
      } else if (text.length < MIN_ANSWER_CHARS) {
        problems.push(
          `Stage ${q.stage} answer is too short to be a judgement (${text.length} characters; at least ${MIN_ANSWER_CHARS} expected)`
        )
      } else {
        clean[q.key] = text
      }
    }

    if (problems.length > 0) {
      return NextResponse.json({ error: 'Assessment incomplete', problems }, { status: 400 })
    }

    await sql`
      INSERT INTO mosee_qc_assessments (
        ticker, assessed_at, author, verdict, conviction, answers, notes,
        drawdown_at_assessment, qc_mechanical_at_assessment
      ) VALUES (
        ${ticker}, CURRENT_DATE, ${session.user.email ?? session.user.id},
        ${verdict}, ${conviction}, ${JSON.stringify(clean)}::jsonb, ${notes},
        ${typeof drawdown === 'number' ? drawdown : null},
        ${typeof qcMechanical === 'number' ? qcMechanical : null}
      )
      ON CONFLICT (ticker, assessed_at) DO UPDATE SET
        author = EXCLUDED.author,
        verdict = EXCLUDED.verdict,
        conviction = EXCLUDED.conviction,
        answers = EXCLUDED.answers,
        notes = EXCLUDED.notes,
        drawdown_at_assessment = EXCLUDED.drawdown_at_assessment,
        qc_mechanical_at_assessment = EXCLUDED.qc_mechanical_at_assessment
    `

    const assessment = await getQCAssessment(ticker)
    return NextResponse.json({ assessment }, { status: 200 })
  } catch (e) {
    console.error(`POST /api/qc-assessment/${ticker} error:`, e)
    return NextResponse.json(
      { error: e instanceof Error ? e.message : 'Failed to save assessment' },
      { status: 500 }
    )
  }
}
