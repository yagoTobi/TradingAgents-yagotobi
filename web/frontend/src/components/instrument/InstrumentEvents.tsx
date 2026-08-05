// InstrumentEvents — corporate actions, earnings dates, dividends.
// Skeleton: T24 will fetch relevant events and render a timeline here.

interface Props {
  readonly instrumentKey: string
}

export function InstrumentEvents({ instrumentKey: _instrumentKey }: Props) {
  return (
    <section
      data-testid="instrument-events"
      aria-label="Corporate events"
      className="flex flex-col gap-2"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
        Events
      </h2>
      <p className="text-sm text-muted">Corporate events — populated in T24.</p>
    </section>
  )
}
