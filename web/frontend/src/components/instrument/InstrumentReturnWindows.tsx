// InstrumentReturnWindows — return windows table (1W 1M 3M 6M YTD 1Y).
// Skeleton: T24 will fetch from GET /api/portfolio/returns and render the table.

interface Props {
  readonly instrumentKey: string
}

export function InstrumentReturnWindows({ instrumentKey: _instrumentKey }: Props) {
  return (
    <section
      data-testid="instrument-return-windows"
      aria-label="Return windows"
      className="flex flex-col gap-2"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
        Returns
      </h2>
      <p className="text-sm text-muted">Return windows — populated in T24.</p>
    </section>
  )
}
