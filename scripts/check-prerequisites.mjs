#!/usr/bin/env node
/**
 * Verify Node.js and Python versions before setup.
 */
import { execSync } from 'node:child_process'

const MIN_NODE = 18
const MIN_PYTHON = [3, 10]

function parseVersion(raw) {
  const match = String(raw).trim().match(/(\d+)\.(\d+)/)
  if (!match) return null
  return [Number(match[1]), Number(match[2])]
}

function checkNode() {
  const version = parseVersion(process.version.slice(1))
  if (!version || version[0] < MIN_NODE) {
    console.error(`Node.js ${MIN_NODE}+ required (found ${process.version}).`)
    process.exit(1)
  }
}

function resolvePythonCommand() {
  const candidates = process.platform === 'win32' ? ['python', 'py -3'] : ['python3', 'python']
  for (const cmd of candidates) {
    try {
      const out = execSync(`${cmd} --version`, { encoding: 'utf8' })
      const version = parseVersion(out)
      if (
        version &&
        (version[0] > MIN_PYTHON[0] ||
          (version[0] === MIN_PYTHON[0] && version[1] >= MIN_PYTHON[1]))
      ) {
        return cmd
      }
    } catch {
      // try next candidate
    }
  }
  console.error(
    `Python ${MIN_PYTHON[0]}.${MIN_PYTHON[1]}+ required. Install from python.org or your package manager.`
  )
  process.exit(1)
}

checkNode()
const python = resolvePythonCommand()

if (process.argv.includes('--print-python')) {
  process.stdout.write(python)
  process.exit(0)
}
