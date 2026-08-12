// DenseTable — shared fixed-layout table shell (T10).
// Provides: table-fixed <colgroup>, border-separate/border-spacing-0 (sticky
// header prerequisite), and overflow-x-auto wrapper.
// Sticky-header classes (sticky top-0 z-30 bg-bg) remain in the caller's
// <thead> cells — this shell does not own per-cell stickiness.
// The overflow-x-auto div has no explicit height so it never creates a vertical
// scroll context; position:sticky within it resolves to the page viewport.

import type { ReactNode } from 'react'

/** Text alignment — informational; applied by the caller on each cell. */
export type ColAlign = 'left' | 'right' | 'center'

/** Column specification for DenseTable. */
export interface ColSpec {
  /**
   * CSS width as a percentage string (e.g. '26%') or rem string (e.g. '2.5rem').
   * Percentages are of the REMAINING width after all fixed-rem columns.
   */
  width: string
  /** Informational alignment; the caller applies per-cell text-align classes. */
  align: ColAlign
}

interface DenseTableProps {
  cols: readonly ColSpec[]
  'aria-label': string
  children: ReactNode
  className?: string
  'data-testid'?: string
  preserveFixedWidths?: boolean
}

/**
 * Compute the CSS width for a single column.
 * Percentage columns become calc(pct/100 * (100% - totalFixed rem)) so
 * they fill the space that remains after all fixed-rem columns are placed.
 */
function computeWidth(spec: ColSpec, fixedRem: number): string {
  if (spec.width.endsWith('rem')) return spec.width
  const pct = parseFloat(spec.width)
  if (fixedRem > 0) return `calc(${pct / 100} * (100% - ${fixedRem}rem))`
  return spec.width
}

/**
 * DenseTable — one fixed-layout table shell shared by all 7 tables (T10).
 *
 * Usage:
 * ```tsx
 * <DenseTable cols={MY_COLS} aria-label="My table">
 *   <thead>…</thead>
 *   <tbody>…</tbody>
 * </DenseTable>
 * ```
 */
export function DenseTable({
  cols,
  'aria-label': ariaLabel,
  children,
  className = '',
  'data-testid': testId,
  preserveFixedWidths = false,
}: DenseTableProps) {
  const fixedRem = cols
    .filter((c) => c.width.endsWith('rem'))
    .reduce((sum, c) => sum + parseFloat(c.width), 0)

  return (
    <div className="overflow-x-auto">
      <table
        className={`w-full text-sm table-fixed border-separate border-spacing-0${className ? ` ${className}` : ''}`}
        aria-label={ariaLabel}
        data-testid={testId}
        style={preserveFixedWidths && cols.every((column) => column.width.endsWith('rem'))
          ? { minWidth: `${fixedRem}rem` }
          : undefined}
      >
        <colgroup>
          {cols.map((c, i) => (
            <col key={i} style={{ width: computeWidth(c, fixedRem) }} />
          ))}
        </colgroup>
        {children}
      </table>
    </div>
  )
}
