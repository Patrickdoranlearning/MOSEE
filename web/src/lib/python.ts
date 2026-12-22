import { NextResponse } from 'next/server'
import { spawn } from 'child_process'
import path from 'path'
import fs from 'fs'

// On Vercel, single-stock analysis runs in its own Python project (api/analyze.py at
// the repo root), because this one has no Python runtime.
export function analysisService(): { url: string; key: string } | null {
  const url = process.env.ANALYSIS_SERVICE_URL
  const key = process.env.ANALYSIS_SERVICE_KEY
  return url && key ? { url, key } : null
}

export function canAnalyse(): boolean {
  return !process.env.VERCEL || analysisService() !== null
}

// Vercel functions have neither a Python runtime nor persistent local writes.
export function pythonUnavailable(feature: 'analysis' | 'knowledge' = 'analysis') {
  if (!process.env.VERCEL) return null
  const error = feature === 'knowledge'
    ? "The knowledge base is read-only on the website. You can still browse saved documents."
    : "Live analysis isn't available on the website yet. Stocks are updated in the scheduled analysis run."
  return NextResponse.json({ status: 'error', error }, { status: 503 })
}

// Resolve the Python interpreter that has MOSEE's dependencies installed.
// Bare 'python' breaks whenever the dev shell's active environment lacks
// yfinance et al. Priority: MOSEE_PYTHON env var -> repo venv311 -> 'python'.
export function moseePython(projectRoot: string): string {
  if (process.env.MOSEE_PYTHON) return process.env.MOSEE_PYTHON
  const venv = path.join(projectRoot, 'venv311', 'bin', 'python')
  if (fs.existsSync(venv)) return venv
  return 'python'
}

// Spawn a MOSEE Python script and collect its output. Resolves on process
// `close` with the exit code plus captured stdout/stderr — never rejects on a
// non-zero exit, so each caller decides how to interpret failure. Rejects only
// when the process fails to start (`error`). Mirrors the resolution the API
// routes previously duplicated inline (projectRoot one level up from web/,
// scripts under projectRoot/scripts, interpreter via moseePython).
export function runPythonScript(
  scriptName: string,
  args: string[],
  opts: { timeoutMs: number },
): Promise<{ code: number; stdout: string; stderr: string }> {
  return new Promise((resolve, reject) => {
    const projectRoot = path.resolve(process.cwd(), '..')
    const scriptPath = path.join(projectRoot, 'scripts', scriptName)

    const proc = spawn(moseePython(projectRoot), [scriptPath, ...args], {
      cwd: projectRoot,
      env: { ...process.env },
      timeout: opts.timeoutMs,
    })

    let stdout = ''
    let stderr = ''

    proc.stdout.on('data', (data: Buffer) => { stdout += data.toString() })
    proc.stderr.on('data', (data: Buffer) => { stderr += data.toString() })

    proc.on('close', (code) => {
      // code is null when the process is killed by a signal (e.g. timeout);
      // surface that as a non-zero exit so callers stay on their failure path.
      resolve({ code: code ?? 1, stdout, stderr })
    })

    proc.on('error', (err) => {
      reject(err)
    })
  })
}
