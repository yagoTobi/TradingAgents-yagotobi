// InstrumentTransactions — full trade history for this instrument.
// Skeleton: T24 will fetch from the ledger endpoint and render the table.

interface Props {
  readonly instrumentKey: string
}

export function InstrumentTransactions({ instrumentKey: _instrumentKey }: Props) {
  return (
    <section
      data-testid="instrument-transactions"
      aria-label="Transactions"
      className="flex flex-col gap-2"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
        Transactions
      </h2>
      <p className="text-sm text-muted">Transaction history — populated in T24.</p>
    </section>
  )
}
