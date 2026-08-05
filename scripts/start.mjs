#!/usr/bin/env node
/**
 * Production self-host: build frontend, then serve UI + API on one port.
 */
import { execSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
process.chdir(root)

const venvPython =
  process.platform === 'win32'
    ? path.join(root, '.venv', 'Scripts', 'python.exe')
    : path.join(root, '.venv', 'bin', 'python')

if (!existsSync(venvPython)) {
  console.error('Run npm run setup first.')
  process.exit(1)
}

console.log('Building frontend (same-origin API)...')
execSync('npm run build', {
  stdio: 'inherit',
  env: { ...process.env, VITE_API_BASE_URL: '' }
})

console.log('Starting InConcordance...')
execSync('node scripts/run-api.mjs', { stdio: 'inherit' })
