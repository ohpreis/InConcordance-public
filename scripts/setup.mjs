#!/usr/bin/env node
/**
 * First-time setup: venv, pip, npm, .env
 */
import { execSync } from 'node:child_process'
import { copyFileSync, existsSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
process.chdir(root)

execSync('node scripts/check-prerequisites.mjs', { stdio: 'inherit' })

const pythonCmd = execSync('node scripts/check-prerequisites.mjs --print-python', {
  encoding: 'utf8'
}).trim()

const venvDir = path.join(root, '.venv')
const venvPython =
  process.platform === 'win32'
    ? path.join(venvDir, 'Scripts', 'python.exe')
    : path.join(venvDir, 'bin', 'python')

if (!existsSync(venvPython)) {
  console.log('Creating Python virtual environment (.venv)...')
  execSync(`${pythonCmd} -m venv .venv`, { stdio: 'inherit' })
}

console.log('Installing Python dependencies...')
execSync(`"${venvPython}" -m pip install --upgrade pip`, { stdio: 'inherit' })
execSync(`"${venvPython}" -m pip install -r requirements.txt`, { stdio: 'inherit' })

console.log('Installing Node dependencies...')
execSync('npm install', { stdio: 'inherit' })

const envPath = path.join(root, '.env')
const envExample = path.join(root, '.env.example')
if (!existsSync(envPath) && existsSync(envExample)) {
  copyFileSync(envExample, envPath)
  console.log('Created .env from .env.example')
}

console.log('')
console.log('Setup complete.')
console.log('  Development:  npm run dev:all   → UI http://127.0.0.1:5173')
console.log('  Production:   npm run start     → http://127.0.0.1:8000')
console.log('  See docs/self-host.md for details.')
