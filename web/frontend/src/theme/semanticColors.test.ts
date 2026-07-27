import { describe, expect, it } from 'vitest'
import designContract from '../../DESIGN.md?raw'
import {
  AGENT_STATUS_COLOR_CSS_VARIABLES,
  AGENT_STATUS_COLOR_TOKEN_NAMES,
  RATING_COLOR_CSS_VARIABLES,
  RATING_COLOR_TOKEN_NAMES,
  RATING_FALLBACK_COLOR_CSS_VARIABLE,
  RATING_FALLBACK_COLOR_TOKEN_NAME,
  SEMANTIC_COLOR_CSS_VARIABLES,
  SEMANTIC_COLOR_TOKEN_NAMES,
  VERIFIED_ASTRYX_COLOR_TOKEN_NAMES,
} from './semanticColors'

type ColorExport = string | readonly string[] | Readonly<Record<string, string>>

const TOKEN_NAME_PATTERN = /^--color-[a-z0-9-]+$/
const CSS_VARIABLE_PATTERN = /^var\((--color-[a-z0-9-]+)\)$/
const LITERAL_COLOR_PATTERN = /^(#|rgb\(|rgba\(|hsl\(|hsla\()/i

const VERIFIED_TOKENS = new Set<string>(VERIFIED_ASTRYX_COLOR_TOKEN_NAMES)
const DESIGN_SEMANTIC_COLOR_TOKEN_NAMES = parseDesignSemanticColorTokens()

const COLOR_EXPORTS: Readonly<Record<string, ColorExport>> = {
  AGENT_STATUS_COLOR_CSS_VARIABLES,
  AGENT_STATUS_COLOR_TOKEN_NAMES,
  RATING_COLOR_CSS_VARIABLES,
  RATING_COLOR_TOKEN_NAMES,
  RATING_FALLBACK_COLOR_CSS_VARIABLE,
  RATING_FALLBACK_COLOR_TOKEN_NAME,
  SEMANTIC_COLOR_CSS_VARIABLES,
  SEMANTIC_COLOR_TOKEN_NAMES,
  VERIFIED_ASTRYX_COLOR_TOKEN_NAMES,
}

function flattenColorValues(value: ColorExport): readonly string[] {
  if (typeof value === 'string') return [value]
  if (Array.isArray(value)) return value
  return Object.values(value)
}

function tokenNameFor(value: string): string | null {
  const cssVariableMatch = CSS_VARIABLE_PATTERN.exec(value)
  if (cssVariableMatch?.[1]) return cssVariableMatch[1]
  if (TOKEN_NAME_PATTERN.test(value)) return value
  return null
}

function parseDesignSemanticColorTokens(): Readonly<Record<string, string>> {
  const sectionMatch = /## 3\. Semantic colour mapping table([\s\S]*?)\n## 4\./.exec(designContract)
  const section = sectionMatch?.[1] ?? ''
  const tokenNames: Record<string, string> = {}

  expect(section).not.toBe('')

  for (const line of section.split('\n')) {
    if (!line.startsWith('|')) continue

    const cells = line.split('|').slice(1, -1).map((cell) => cell.trim())
    const semanticName = cells[0] ?? ''
    const requiredToken = cells[1] ?? ''
    if (!semanticName || semanticName === 'Semantic meaning' || semanticName.startsWith('---')) continue

    tokenNames[semanticName] = requiredToken.replace(/`/g, '')
  }

  return tokenNames
}

function toCssVariableMap(tokenNames: Readonly<Record<string, string>>): Readonly<Record<string, string>> {
  const cssVariables: Record<string, string> = {}

  for (const [semanticName, tokenName] of Object.entries(tokenNames)) {
    cssVariables[semanticName] = `var(${tokenName})`
  }

  return cssVariables
}

describe('semanticColors', () => {
  it('exports the DESIGN.md section 3 semantic token mapping', () => {
    expect(SEMANTIC_COLOR_TOKEN_NAMES).toEqual(DESIGN_SEMANTIC_COLOR_TOKEN_NAMES)
    expect(SEMANTIC_COLOR_CSS_VARIABLES).toEqual(toCssVariableMap(DESIGN_SEMANTIC_COLOR_TOKEN_NAMES))
    expect([...VERIFIED_ASTRYX_COLOR_TOKEN_NAMES].sort()).toEqual(Object.values(DESIGN_SEMANTIC_COLOR_TOKEN_NAMES).sort())
  })

  it('exports rating and agent-status colour mappings through semantic tokens', () => {
    expect(RATING_COLOR_TOKEN_NAMES).toEqual({
      Buy: SEMANTIC_COLOR_TOKEN_NAMES.positive,
      Overweight: SEMANTIC_COLOR_TOKEN_NAMES.positive,
      Hold: SEMANTIC_COLOR_TOKEN_NAMES.warning,
      Underweight: SEMANTIC_COLOR_TOKEN_NAMES.warning,
      Sell: SEMANTIC_COLOR_TOKEN_NAMES.negative,
    })
    expect(RATING_COLOR_CSS_VARIABLES).toEqual({
      Buy: SEMANTIC_COLOR_CSS_VARIABLES.positive,
      Overweight: SEMANTIC_COLOR_CSS_VARIABLES.positive,
      Hold: SEMANTIC_COLOR_CSS_VARIABLES.warning,
      Underweight: SEMANTIC_COLOR_CSS_VARIABLES.warning,
      Sell: SEMANTIC_COLOR_CSS_VARIABLES.negative,
    })
    expect(RATING_FALLBACK_COLOR_TOKEN_NAME).toBe(SEMANTIC_COLOR_TOKEN_NAMES.info)
    expect(RATING_FALLBACK_COLOR_CSS_VARIABLE).toBe(SEMANTIC_COLOR_CSS_VARIABLES.info)
    expect(AGENT_STATUS_COLOR_TOKEN_NAMES).toEqual({
      pending: SEMANTIC_COLOR_TOKEN_NAMES.info,
      in_progress: SEMANTIC_COLOR_TOKEN_NAMES.info,
      completed: SEMANTIC_COLOR_TOKEN_NAMES.positive,
      error: SEMANTIC_COLOR_TOKEN_NAMES.negative,
    })
    expect(AGENT_STATUS_COLOR_CSS_VARIABLES).toEqual({
      pending: SEMANTIC_COLOR_CSS_VARIABLES.info,
      in_progress: SEMANTIC_COLOR_CSS_VARIABLES.info,
      completed: SEMANTIC_COLOR_CSS_VARIABLES.positive,
      error: SEMANTIC_COLOR_CSS_VARIABLES.negative,
    })
  })

  it('exports only CSS variable references or verified Astryx token names for colour values', () => {
    for (const [exportName, exportValue] of Object.entries(COLOR_EXPORTS)) {
      for (const value of flattenColorValues(exportValue)) {
        const tokenName = tokenNameFor(value)

        expect(value, exportName).not.toMatch(LITERAL_COLOR_PATTERN)
        expect(tokenName, `${exportName} -> ${value}`).not.toBeNull()
        expect(VERIFIED_TOKENS.has(tokenName ?? ''), `${exportName} -> ${value}`).toBe(true)
      }
    }
  })
})
