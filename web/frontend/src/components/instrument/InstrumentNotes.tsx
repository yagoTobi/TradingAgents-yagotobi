// InstrumentNotes — free-text analyst notes for this instrument.
// Skeleton: T24 will add note CRUD and render existing notes here.
// Long-term: T25+ will wire RAG/Q&A on this instrument's knowledge base.

interface Props {
  readonly instrumentKey: string
}

export function InstrumentNotes({ instrumentKey: _instrumentKey }: Props) {
  return (
    <section
      data-testid="instrument-notes"
      aria-label="Analyst notes"
      className="flex flex-col gap-2"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
        Notes
      </h2>
      <p className="text-sm text-muted">Analyst notes — populated in T24.</p>
    </section>
  )
}
