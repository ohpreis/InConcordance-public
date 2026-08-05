#!/usr/bin/env node
/**
 * Run the FastAPI backend (uses .venv Python).
 */
import { spawn } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const venvPython =
  process.platform === 'win32'
    ? path.join(root, '.venv', 'Scripts', 'python.exe')
    : path.join(root, '.venv', 'bin', 'python')

if (!existsSync(venvPython)) {
  console.error('Virtual environment not found. Run: npm run setup')
  process.exit(1)
}

function loadEnvFile() {
  const envPath = path.join(root, '.env')
  if (!existsSync(envPath)) return
  for (const line of readFileSync(envPath, 'utf8').split('\n')) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith('#')) continue
    const eq = trimmed.indexOf('=')
    if (eq <= 0) continue
    const key = trimmed.slice(0, eq).trim()
    let value = trimmed.slice(eq + 1).trim()
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1)
    }
    if (!(key in process.env)) {
      process.env[key] = value
    }
  }
}

loadEnvFile()

const host = process.env.RESEARCH_TOOL_HOST || '127.0.0.1'
const port = process.env.RESEARCH_TOOL_PORT || '8000'
const reload = process.argv.includes('--reload')

const args = [
  '-m',
  'uvicorn',
  'backend.app.main:app',
  '--host',
  host,
  '--port',
  port
]
if (reload) {
  args.push('--reload')
}

const child = spawn(venvPython, args, {
  cwd: root,
  stdio: 'inherit',
  env: process.env
})

child.on('exit', (code) => process.exit(code ?? 0))
