import { describe, expect, it } from 'vitest'
import { sanitizeInstrumentKey } from '../sanitizeInstrumentKey'

describe('sanitizeInstrumentKey — valid formats', () => {
  it.each([
    ['US ISIN', 'US0378331005'],
    ['GB ISIN', 'GB0002634946'],
    ['DE ISIN', 'DE0005140008'],
    ['SYM equity', 'SYM:AAPL'],
    ['SYM with dot', 'SYM:BRK.B'],
    ['SYM with dash', 'SYM:BRK-B'],
    ['SYM exchange suffix', 'SYM:0700.HK'],
    ['SYM futures', 'SYM:GC=F'],
    ['bare ticker', 'AAPL'],
    ['max-length 40-char key', 'A'.repeat(40)],
  ])('%s: returns value unchanged', (_label, key) => {
    expect(sanitizeInstrumentKey(key)).toBe(key)
  })
})

describe('sanitizeInstrumentKey — path-traversal rejection', () => {
  it.each([
    ['forward slash traversal', '../etc'],
    ['absolute path', '/etc/passwd'],
    ['backslash traversal', '..\\..\\x'],
    ['encoded slash in key string', '../etc/passwd'],
  ])('%s: returns null', (_label, key) => {
    expect(sanitizeInstrumentKey(key)).toBeNull()
  })
})

describe('sanitizeInstrumentKey — dangerous character rejection', () => {
  it.each([
    ['null byte', 'AAPL\x00'],
    ['newline', 'AAPL\n'],
    ['tab', '\tAAPL'],
    ['space', 'AAPL MSFT'],
    ['semicolon', 'AAPL;DROP'],
    ['angle bracket', 'AAPL<script>'],
    ['hash fragment', 'AAPL#anchor'],
    ['question mark', 'AAPL?q=1'],
  ])('%s: returns null', (_label, key) => {
    expect(sanitizeInstrumentKey(key)).toBeNull()
  })
})

describe('sanitizeInstrumentKey — dot-only rejection', () => {
  it.each([
    ['single dot', '.'],
    ['double dot', '..'],
    ['triple dot', '...'],
    ['four dots', '....'],
  ])('%s: returns null', (_label, key) => {
    expect(sanitizeInstrumentKey(key)).toBeNull()
  })
})

describe('sanitizeInstrumentKey — invalid input types', () => {
  it('returns null for empty string', () => {
    expect(sanitizeInstrumentKey('')).toBeNull()
  })
  it('returns null for null', () => {
    expect(sanitizeInstrumentKey(null)).toBeNull()
  })
  it('returns null for undefined', () => {
    expect(sanitizeInstrumentKey(undefined)).toBeNull()
  })
  it('returns null for key longer than 40 chars', () => {
    expect(sanitizeInstrumentKey('A'.repeat(41))).toBeNull()
  })
})

describe('sanitizeInstrumentKey — safe value stays within base path', () => {
  it('sanitized ISIN joined to a base prefix contains no traversal', () => {
    const base = '/var/data/'
    const key = sanitizeInstrumentKey('US0378331005')!
    const joined = base + key
    expect(joined.includes('../')).toBe(false)
    expect(joined.startsWith(base)).toBe(true)
  })
})
