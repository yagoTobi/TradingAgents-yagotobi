#!/usr/bin/env node
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const frontendRoot = path.resolve(scriptDir, '..')
const srcRoot = path.join(frontendRoot, 'src')
const forbiddenNames = [
  '--color-bg',
  '--color-surface',
  '--color-border',
  '--color-fg',
  '--color-muted',
  '--color-accent',
  '--color-scrollbar-track',
  '--color-scrollbar-thumb',
  '--color-scrollbar-thumb-hover',
  '--rgb-bg',
  '--rgb-surface',
  '--rgb-border',
  '--rgb-fg',
  '--rgb-muted',
  '--rgb-accent',
  '--rgb-positive',
  '--rgb-negative',
  '--rgb-warning',
  '--rgb-info',
]
const cssPathSeparator = /\\/g

function normalizeFile(file) {
  return file.replace(cssPathSeparator, '/')
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

async function listFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true })
  const files = []

  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      files.push(...await listFiles(fullPath))
      continue
    }
    if (entry.isFile()) {
      files.push(fullPath)
    }
  }

  return files.sort()
}

function matchForbiddenLine(line, name) {
  const escapedName = escapeRegExp(name)
  const declaration = new RegExp(String.raw`^\s*${escapedName}\s*:`)
  const use = new RegExp(String.raw`var\(\s*${escapedName}(?=\s*[,\)])`)

  return {
    declaration: declaration.test(line),
    use: use.test(line),
  }
}

async function scanFile(file) {
  const text = await readFile(file, 'utf8')
  const lines = text.split(/\r?\n/)
  const hits = []

  for (const [lineIndex, line] of lines.entries()) {
    for (const name of forbiddenNames) {
      const match = matchForbiddenLine(line, name)
      if (match.declaration) {
        hits.push({ file, line: lineIndex + 1, name, type: 'declaration', text: line.trim() })
      }
      if (match.use) {
        hits.push({ file, line: lineIndex + 1, name, type: 'use', text: line.trim() })
      }
    }
  }

  return hits
}

const files = await listFiles(srcRoot)
const hits = (await Promise.all(files.map(scanFile))).flat()

if (hits.length === 0) {
  console.log('legacy-css-vars: PASS')
} else {
  console.error('legacy-css-vars: FAIL')
  for (const hit of hits) {
    const rel = normalizeFile(path.relative(frontendRoot, hit.file))
    console.error(`- ${rel}:${hit.line} ${hit.type} ${hit.name} :: ${hit.text}`)
  }
  process.exitCode = 1
}
