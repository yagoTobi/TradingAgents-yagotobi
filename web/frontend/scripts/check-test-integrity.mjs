#!/usr/bin/env node
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const frontendRoot = path.resolve(scriptDir, '..')
const repoRoot = path.resolve(frontendRoot, '..', '..')
const defaultBaseline = path.join(repoRoot, '.omo/evidence/test-baseline-astryx-web-rebuild.json')
const bannedNames = ['skip', 'todo', 'fixme', 'only']
const cssPathSeparator = /\\/g

function parseArgs(argv) {
  const parsed = { baseline: defaultBaseline, overrides: new Map() }

  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index]
    if (arg === '--baseline') {
      index += 1
      parsed.baseline = path.resolve(process.cwd(), argv[index] ?? '')
      continue
    }
    if (arg === '--override-file') {
      index += 1
      addOverride(parsed.overrides, argv[index] ?? '')
      continue
    }
    if (arg.startsWith('--baseline=')) {
      parsed.baseline = path.resolve(process.cwd(), arg.slice('--baseline='.length))
      continue
    }
    if (arg.startsWith('--override-file=')) {
      addOverride(parsed.overrides, arg.slice('--override-file='.length))
      continue
    }
    throw new Error(`Unknown argument: ${arg}`)
  }

  return parsed
}

function addOverride(overrides, value) {
  const separatorIndex = value.indexOf('=')
  if (separatorIndex === -1) {
    throw new Error('--override-file expects <manifest-relative-file>=<replacement-path>')
  }

  const file = normalizeFile(value.slice(0, separatorIndex))
  const replacement = path.resolve(process.cwd(), value.slice(separatorIndex + 1))
  overrides.set(file, replacement)
}

function normalizeFile(file) {
  return file.replace(cssPathSeparator, '/').replace(/^web\/frontend\//, '').replace(/^\.\//, '')
}

async function listFiles(dir, acceptsFile) {
  const entries = await readdir(dir, { withFileTypes: true })
  const files = []

  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      files.push(...await listFiles(fullPath, acceptsFile))
      continue
    }
    if (entry.isFile() && acceptsFile(fullPath)) {
      files.push(normalizeFile(path.relative(frontendRoot, fullPath)))
    }
  }

  return files.sort()
}

async function readInventoryText(file, overrides) {
  const replacement = overrides.get(file)
  return readFile(replacement ?? path.join(frontendRoot, file), 'utf8')
}

function countMatches(text, regex) {
  return Array.from(text.matchAll(regex)).length
}

function countBannedModifiers(text, subjects) {
  const bannedModifiers = {}
  let bannedModifierCount = 0

  for (const name of bannedNames) {
    const escapedSubjects = subjects.join('|')
    const count = countMatches(text, new RegExp(String.raw`\b(?:${escapedSubjects})\s*\.\s*${name}\b`, 'g'))
    bannedModifiers[name] = count
    bannedModifierCount += count
  }

  return { bannedModifierCount, bannedModifiers }
}

function scanVitestFile(file, text, overridePath) {
  const banned = countBannedModifiers(text, ['describe', 'it', 'test'])
  return {
    file,
    overridePath,
    testCount: countMatches(text, /(^|[^\w$.])(?:it|test)\s*\(/gm),
    expectCount: countMatches(text, /\bexpect\s*\(/g),
    skippedTodoCount: banned.bannedModifierCount,
    bannedModifierCount: banned.bannedModifierCount,
    bannedModifiers: banned.bannedModifiers,
  }
}

function scanPlaywrightFile(file, text, overridePath) {
  const banned = countBannedModifiers(text, ['test'])
  return {
    file,
    overridePath,
    testCount: countMatches(text, /(^|[^\w$.])test\s*\(/gm),
    expectCount: countMatches(text, /\bexpect\s*\(/g),
    bannedModifierCount: banned.bannedModifierCount,
    bannedModifiers: {
      'test.fixme': banned.bannedModifiers.fixme,
      'test.only': banned.bannedModifiers.only,
      'test.skip': banned.bannedModifiers.skip,
      'test.todo': banned.bannedModifiers.todo,
    },
  }
}

async function currentInventory(overrides) {
  const vitestFiles = await listFiles(path.join(frontendRoot, 'src'), (file) => /\.(test|spec)\.[jt]sx?$/.test(file))
  const playwrightFiles = await listFiles(path.join(frontendRoot, 'e2e'), (file) => /\.spec\.ts$/.test(file))
  const vitest = await Promise.all(vitestFiles.map(async (file) => scanVitestFile(file, await readInventoryText(file, overrides), overrides.get(file))))
  const playwright = await Promise.all(playwrightFiles.map(async (file) => scanPlaywrightFile(file, await readInventoryText(file, overrides), overrides.get(file))))

  return { vitest, playwright }
}

function baselineVitestFiles(baseline) {
  return [...baseline.vitest.files, ...(baseline.vitest.addedFiles ?? [])]
}

function baselineBannedCount(file) {
  return file.bannedModifierCount ?? file.skippedTodoCount ?? 0
}

function compareSection({ sectionName, baselineFiles, currentFiles, toManifestEntry }) {
  const baselineByFile = new Map(baselineFiles.map((file) => [file.file, file]))
  const currentByFile = new Map(currentFiles.map((file) => [file.file, file]))
  const failures = []
  const manifestUpdates = []

  for (const [file, expected] of baselineByFile.entries()) {
    const current = currentByFile.get(file)
    if (!current) {
      failures.push(`${sectionName}: ${file} disappeared entirely`)
      continue
    }
    const suffix = current.overridePath ? ` (overridden by ${current.overridePath})` : ''
    if (current.testCount < expected.testCount) {
      failures.push(`${sectionName}: ${file}${suffix} lost tests ${expected.testCount} -> ${current.testCount}`)
    }
    if (current.expectCount < expected.expectCount) {
      failures.push(`${sectionName}: ${file}${suffix} lost expect( calls ${expected.expectCount} -> ${current.expectCount}`)
    }
    if (current.bannedModifierCount > baselineBannedCount(expected)) {
      failures.push(`${sectionName}: ${file}${suffix} gained banned modifiers ${baselineBannedCount(expected)} -> ${current.bannedModifierCount}`)
    }
    if (current.testCount > expected.testCount || current.expectCount > expected.expectCount) {
      manifestUpdates.push(toManifestEntry(current))
    }
  }

  for (const [file, current] of currentByFile.entries()) {
    if (!baselineByFile.has(file)) {
      failures.push(`${sectionName}: ${file} is new and must be recorded in the baseline manifest`)
      manifestUpdates.push(toManifestEntry(current))
    }
  }

  return { failures, manifestUpdates }
}

function vitestManifestEntry(file) {
  return {
    expectCount: file.expectCount,
    expectCountSource: 'static regex count of \\bexpect\\s*\\( in file text',
    file: file.file,
    skippedTodoCount: file.bannedModifierCount,
    skippedTodoCountSource: 'static regex count of describe/it/test .skip/.todo/.fixme/.only in file text',
    testCount: file.testCount,
    testCountSource: 'static regex count of non-member it(...)/test(...) calls in file text',
  }
}

function playwrightManifestEntry(file) {
  return {
    bannedModifierCount: file.bannedModifierCount,
    bannedModifierSource: 'static regex counts for test.skip/test.fixme/test.only/test.todo',
    bannedModifiers: file.bannedModifiers,
    expectCount: file.expectCount,
    expectCountSource: 'static regex count of \\bexpect\\s*\\( in file text; Playwright not executed for manifest',
    file: file.file,
    testCount: file.testCount,
    testCountSource: 'static regex count of non-member test(...) calls in file text; Playwright not executed for manifest',
  }
}

function printResult(results) {
  const failures = [...results.vitest.failures, ...results.playwright.failures]
  const manifestUpdates = {
    vitest: results.vitest.manifestUpdates,
    playwrightStatic: results.playwright.manifestUpdates,
  }

  if (failures.length === 0 && manifestUpdates.vitest.length === 0 && manifestUpdates.playwrightStatic.length === 0) {
    console.log('test-integrity: PASS')
    return 0
  }

  console.error('test-integrity: FAIL')
  for (const failure of failures) {
    console.error(`- ${failure}`)
  }
  if (manifestUpdates.vitest.length > 0 || manifestUpdates.playwrightStatic.length > 0) {
    console.error('\nManifest delta to apply:')
    console.error(JSON.stringify(manifestUpdates, null, 2))
  }
  return 1
}

const args = parseArgs(process.argv.slice(2))
const baseline = JSON.parse(await readFile(args.baseline, 'utf8'))
const inventory = await currentInventory(args.overrides)
const results = {
  vitest: compareSection({
    sectionName: 'vitest',
    baselineFiles: baselineVitestFiles(baseline),
    currentFiles: inventory.vitest,
    toManifestEntry: vitestManifestEntry,
  }),
  playwright: compareSection({
    sectionName: 'playwrightStatic',
    baselineFiles: baseline.playwrightStatic.files,
    currentFiles: inventory.playwright,
    toManifestEntry: playwrightManifestEntry,
  }),
}

process.exitCode = printResult(results)
