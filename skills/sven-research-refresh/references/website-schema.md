# Sven website data contract

Read this reference before changing `news/sven_carlin/`.

## Current data surfaces

- `stocks/<TICKER>.json`: company profile, current opinion, dated opinion
  history, valuation, risks, portfolio membership, and source list.
- `stocks/<TICKER>.mdx`: long-form evergreen write-up. Update only when a source
  materially changes the thesis; routine quarterly deltas belong in JSON and
  the timeline.
- `portfolios/<id>.json`: portfolio metadata plus chronological `snapshots` and
  `transactions`.
- `meta/coverage.json`: cross-company reference table and latest compact rating.
  Each row may include `stockKey`, the canonical stock JSON filename without
  its extension, and must include the reviewed `sleeveSignal` used by the
  website (`eligible`, `watch`, `outside`, or `review`).
- `meta/quadrant.json`: dated risk/reward map. A point linked to a stock detail
  page includes the same canonical `stockKey`; benchmarks and unlinked
  references omit it.
- `timeline/events.json`: dated research, transaction, and portfolio events.
- `valuations/excel.json`: derived workbook values.
- `meta/change-log.json`: source-to-site audit history maintained by this skill.

Valid portfolio ids are `model`, `diversified`, `personal`, and
`old-educational`.

Use the existing stock JSON filename as the canonical ticker. Source documents
sometimes use listing symbols that differ from the site key. Resolve aliases by
company identity and current records; do not create a duplicate company merely
because the source used another exchange symbol.

## Merge rules

### Stock updates

- Set `ratingCurrent` only when the source clearly states a latest opinion.
- Append a unique `ratingHistory` entry with `date`, `rating`, `source`, and
  `pages`.
- Store newly stated conditional price levels without erasing older valuation
  scenarios. A phrase such as “interesting below $30” is a level, not an order.
- Update `portfolioMembership` by portfolio id when the source explicitly gives
  a weight or status.
- Append a unique `sources` record. Do not duplicate identical filename/date
  pairs.
- A useful optional `latestUpdate` object may contain `date`, `summary`,
  `thesisUpdate`, `risks`, `priceLevels`, `source`, `pages`, and
  `privateVisualPages`.

### Portfolio updates

- Snapshots are chronological and unique by portfolio id plus date. Record a
  full snapshot only when the source supports the complete state. Do not publish
  a partial screenshot as if it were complete.
- Transactions are chronological and deduplicated using date, action, ticker,
  quantity, and price.
- Preserve source wording for currency in transaction `price`; normalized
  numeric fields belong in snapshot positions.
- If text supports transactions but the resulting snapshot is unreadable,
  publish the transactions and flag the snapshot as unresolved in the
  changelog.

### Timeline and coverage

- Add a timeline event for a meaningful dated analysis, update, transaction, or
  portfolio overview. Keep the summary original and concise.
- Timeline events must carry source filename and supporting page numbers.
- Update coverage only when the source provides a compact current rating or a
  comparable reference-table value. Do not force narrative commentary into
  numeric fields.

## Changelog

`meta/change-log.json` is a JSON array, newest first. Each entry should follow:

```json
{
  "runId": "2026-08-23-august-refresh",
  "completedAt": "2026-08-23T12:00:00+00:00",
  "sources": [
    {
      "filename": "Example.pdf",
      "sha256": "...",
      "sourceDate": "2026-08-20",
      "pagesUsed": [1, 2]
    }
  ],
  "changes": [
    {
      "kind": "stock-opinion",
      "target": "JD",
      "summary": "Added the Q2 update and retained the long-term good-buy view."
    }
  ],
  "unresolved": []
}
```

Never place extracted source text or source-image bytes in this file.

## Private visuals

Page renders and extracted images stay under
`sven_research_platform/private/`. Derived JSON may reference a source hash and
page number. If the website exposes them, the backend must resolve that
reference from a configurable private root and prevent path traversal. Do not
copy paid visuals into `news/`, frontend assets, test fixtures, or other tracked
paths.
