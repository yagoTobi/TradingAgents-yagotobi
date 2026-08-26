import type { SleeveSignal } from './svenCarlinTypes'

export interface SleeveMetadata {
  label: string
  reason: string
  variant: 'success' | 'warning' | 'orange' | 'neutral'
}

export const SLEEVE_META: Record<SleeveSignal, SleeveMetadata> = {
  eligible: {
    label: 'Eligible now',
    reason: 'Positive documented source view; continue through valuation, thesis, and risk checks.',
    variant: 'success',
  },
  watch: {
    label: 'Watch / wait',
    reason: 'The documented source view says to wait, watch, or hold rather than add now.',
    variant: 'warning',
  },
  outside: {
    label: 'Outside core',
    reason: 'The documented source view excludes, sold, or treats this as speculative.',
    variant: 'orange',
  },
  review: {
    label: 'Needs review',
    reason: 'No sufficiently clear current sleeve instruction is captured.',
    variant: 'neutral',
  },
}
