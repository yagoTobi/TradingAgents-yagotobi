#!/usr/bin/env node
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const frontendRoot = path.resolve(scriptDir, '..')
const testRoots = [
  path.join(frontendRoot, 'src'),
  path.join(frontendRoot, 'e2e'),
]
const testFilePattern = /\.(?:test|spec)\.[cm]?[jt]sx?$/
const bannedModifierPattern =
  /\b(?:describe|it|test)\s*\.\s*(?:skip|todo|fixme|only)\b/g

async function listTestFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true })
  const files = []

  for (const entry of entries) {
    const fullPath = path.join(directory, entry.name)
    if (entry.isDirectory()) {
      files.push(...await listTestFiles(fullPath))
    } else if (entry.isFile() && testFilePattern.test(entry.name)) {
      files.push(fullPath)
    }
  }

  return files
}

function lineNumber(text, offset) {
  return text.slice(0, offset).split('\n').length
}

async function findBannedModifiers(file) {
  const text = await readFile(file, 'utf8')
  return Array.from(text.matchAll(bannedModifierPattern), (match) => ({
    line: lineNumber(text, match.index ?? 0),
    modifier: match[0].replace(/\s+/g, ''),
  }))
}

const files = (
  await Promise.all(testRoots.map((root) => listTestFiles(root)))
).flat().sort()
const failures = []

for (const file of files) {
  const relativeFile = path.relative(frontendRoot, file).replaceAll(path.sep, '/')
  for (const match of await findBannedModifiers(file)) {
    failures.push(`${relativeFile}:${match.line} uses ${match.modifier}`)
  }
}

if (failures.length > 0) {
  console.error('test-integrity: FAIL')
  console.error('Focused or disabled tests must not be committed:')
  for (const failure of failures) {
    console.error(`- ${failure}`)
  }
  process.exitCode = 1
} else {
  console.log(`test-integrity: PASS (${files.length} test files scanned)`)
}
