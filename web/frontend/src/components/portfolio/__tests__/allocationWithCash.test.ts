import { allocationWithCash } from '../portfolioTypes'
import type { PieSlice } from '../portfolioTypes'

const BASE: PieSlice[] = [
  { name: 'STK', value: 2000 },
  { name: 'ETF', value: 500 },
]

function sumPct(slices: PieSlice[]): number {
  const total = slices.reduce((s, d) => s + d.value, 0)
  return slices.reduce((s, d) => s + (total > 0 ? (d.value / total) * 100 : 0), 0)
}

describe('allocationWithCash', () => {
  it('appends a Cash slice carrying the base cash total', () => {
    const out = allocationWithCash(BASE, 3239111.54)
    expect(out).toHaveLength(3)
    expect(out.find((s) => s.name === 'Cash')?.value).toBe(3239111.54)
  })

  it('makes the cash-inclusive slices normalize to 100% within tolerance', () => {
    const out = allocationWithCash(BASE, 3239111.54)
    expect(Math.abs(sumPct(out) - 100)).toBeLessThan(0.01)
  })

  it('normalizes to 100% for a modest cash amount too', () => {
    const out = allocationWithCash(BASE, 1450)
    expect(Math.abs(sumPct(out) - 100)).toBeLessThan(0.01)
    const total = out.reduce((s, d) => s + d.value, 0)
    expect((1450 / total) * 100).toBeCloseTo(36.7, 0)
  })

  it('returns the base slices unchanged when cash is null/undefined/zero/negative', () => {
    expect(allocationWithCash(BASE, null)).toBe(BASE)
    expect(allocationWithCash(BASE, undefined)).toBe(BASE)
    expect(allocationWithCash(BASE, 0)).toBe(BASE)
    expect(allocationWithCash(BASE, -5)).toBe(BASE)
  })

  it('does not mutate the input array', () => {
    const copy = [...BASE]
    allocationWithCash(BASE, 1000)
    expect(BASE).toEqual(copy)
  })
})
