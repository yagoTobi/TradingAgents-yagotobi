#!/usr/bin/env node
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const frontendRoot = path.resolve(scriptDir, '..')
const srcRoot = path.join(frontendRoot, 'src')

const TOKENIZED_PX_VALUES = new Set([
  1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 20, 24, 28,
  32, 36, 40, 44, 48, 56, 64, 80, 96, 112, 128,
])

const STATUS_COLOUR_PATTERN =
  /\b(?:text|bg|border|fill|stroke)-(?:green|emerald|red|rose|yellow|amber|orange)-\d+/

const HEX_COLOUR_PATTERN = /#[0-9a-fA-F]{3,8}\b/

const TOKENIZED_PX_PATTERN = /\[(\d+(?:\.\d+)?)px\]/g

function normalisePath(f) {
  return f.replace(/\\/g, '/')
}

function isTestFile(relFile) {
  return relFile.includes('/__tests__/') || /\.test\.[jt]sx?$/.test(relFile)
}

async function listFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true })
  const files = []
  for (const entry of entries) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) files.push(...(await listFiles(full)))
    else if (entry.isFile()) files.push(full)
  }
  return files.sort()
}

function countPureLoc(text) {
  let count = 0
  for (const rawLine of text.split(/\r?\n/)) {
    const t = rawLine.trim()
    if (!t) continue
    if (t.startsWith('//')) continue
    if (t.startsWith('/*')) continue
    if (t.startsWith('*')) continue
    if (t.startsWith('{/*')) continue
    count++
  }
  return count
}

async function check() {
  const allFiles = await listFiles(srcRoot)
  const hits = []

  for (const file of allFiles) {
    const ext = path.extname(file)
    const isTsLike = ext === '.ts' || ext === '.tsx'
    const isCss = ext === '.css'
    if (!isTsLike && !isCss) continue

    const relFile = normalisePath(path.relative(frontendRoot, file))
    const isTest = isTestFile(relFile)
    const text = await readFile(file, 'utf8')
    const lines = text.split(/\r?\n/)

    for (const [idx, line] of lines.entries()) {
      const lineNum = idx + 1

      if (!isTest) {
        // Rule 2: dark: Tailwind utility — applies to all files (TS and CSS)
        if (/\bdark:/.test(line))
          hits.push({ rule: 2, file: relFile, line: lineNum, detail: line.trim() })

        // Rule 3: --legacy-* reference — applies to all files (TS and CSS)
        if (/--legacy-/.test(line))
          hits.push({ rule: 3, file: relFile, line: lineNum, detail: line.trim() })

        // Rule 1: hardcoded colour literal — applies to TS AND CSS files.
        // For CSS, custom-property definitions (lines beginning with --) are exempt:
        // those lines are token DEFINITIONS (the authoritative hex source), not
        // direct colour usages. Every other line in src/**/*.css that carries a
        // hex/rgb/hsl literal is a design violation and must use a token.
        if (isTsLike || isCss) {
          const isCssPropDef = isCss && /^\s*--[a-zA-Z]/.test(line)
          if (!isCssPropDef && !line.includes('color_hex')) {
            const hexMatch = HEX_COLOUR_PATTERN.exec(line)
            if (hexMatch)
              hits.push({ rule: 1, file: relFile, line: lineNum, detail: `${line.trim()} [found: ${hexMatch[0]}]` })
            if (/\brgb\s*\(/.test(line) || /\bhsl\s*\(/.test(line))
              hits.push({ rule: 1, file: relFile, line: lineNum, detail: line.trim() })
          }
        }
      }

      // Rules 4 and 5 apply to TypeScript/TSX only (Tailwind utility classes live there)
      if (!isTsLike) continue

      if (!isTest) {
        if (STATUS_COLOUR_PATTERN.test(line))
          hits.push({ rule: 4, file: relFile, line: lineNum, detail: line.trim() })

        TOKENIZED_PX_PATTERN.lastIndex = 0
        let m
        while ((m = TOKENIZED_PX_PATTERN.exec(line)) !== null) {
          const val = parseFloat(m[1])
          if (TOKENIZED_PX_VALUES.has(val))
            hits.push({ rule: 5, file: relFile, line: lineNum, detail: `${line.trim()} [${m[1]}px has a spacing token]` })
        }
      }
    }

    if (isTsLike && !isTest) {
      const loc = countPureLoc(text)
      if (loc > 250)
        hits.push({ rule: 6, file: relFile, line: 0, detail: `${loc} pure LOC (limit 250)` })
    }
  }

  if (hits.length === 0) {
    console.log('uniformity: PASS (0 violations)')
    return 0
  }

  const RULE_DESC = {
    1: 'hardcoded design colour literal (hex/rgb/hsl) — use a token from semanticColors.ts or useChartColors()',
    2: 'dark: Tailwind utility — dark mode is data-theme only; remove this class',
    3: '--legacy-* CSS variable reference — shim was removed in todo 29; use an astryx token',
    4: 'raw Tailwind status/financial colour — route through semanticColors.ts token instead',
    5: 'tokenized px spacing — a Tailwind spacing token exists for this value; replace [Npx]',
    6: 'production module exceeds 250 pure LOC — split into smaller files',
  }

  console.error(`uniformity: FAIL (${hits.length} violation${hits.length === 1 ? '' : 's'})`)
  for (const hit of hits) {
    const loc = hit.line > 0 ? `:${hit.line}` : ''
    console.error(`  [rule${hit.rule}] ${hit.file}${loc}`)
    console.error(`         ${RULE_DESC[hit.rule]}`)
    console.error(`         ${hit.detail}`)
  }
  return 1
}

process.exitCode = await check()
