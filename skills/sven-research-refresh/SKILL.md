---
name: sven-research-refresh
description: Refresh the TradingAgents Sven Carlin website from newly dropped private PDFs or workbooks, including source detection, page and image inspection, change history, derived JSON updates, and post-update verification.
---

# Sven Research Refresh

Use this skill for the end-to-end refresh job. Do not build or invoke a separate
LLM CLI pipeline: Codex is the reasoning and publication agent. The bundled
script is only the deterministic source ledger.

## Fixed boundaries

- Repository: `/Users/yagotobi/Documents/Code/GitHub/Projects/TradingAgents-yagotobi`
- Private inbox: `sven_research_platform/private/inbox/`
- Private ledger: `sven_research_platform/private/state/source-ledger.json`
- Website data: `news/sven_carlin/`
- Website API: `web/backend/router_sven_carlin.py`
- Website UI: `web/frontend/src/components/sven-carlin/`

Paid source files, extracted text, page renders, and source images must remain
under the ignored private workspace. Never stage or commit them. Publish only
compact derived facts, source filename/date/page references, and original
summaries. Before sending source content to a third-party model or exposing
source visuals beyond the user's local authenticated environment, make the
privacy boundary explicit and obtain any authorization that is actually needed.

## Refresh workflow

1. Inspect `git status` and preserve unrelated user changes.
2. Run:

   ```bash
   python skills/sven-research-refresh/scripts/source_state.py scan
   ```

   The JSON response lists `pending` sources. A file is pending until a
   successful website update is validated and explicitly marked complete.
   Renaming identical bytes does not create a new source.
3. If nothing is pending, report that the website is current and stop.
4. Read [references/website-schema.md](references/website-schema.md) before
   editing data.
5. For every pending PDF:

   - extract page-aware text with `pdftotext -layout`;
   - inspect `pdfimages -list`;
   - render decision-useful or image-heavy pages with `pdftoppm`;
   - visually inspect portfolio screenshots, valuation tables, and charts when
     they carry facts unavailable in text.

   For workbooks, inspect sheet names, used ranges, formulas, and values with an
   available spreadsheet library. Do not silently skip a pending format.
6. Compare the source against the current stock, portfolio, coverage, timeline,
   valuation, and changelog records. Classify every supported delta as one or
   more of:

   - new company or research document;
   - company opinion/rating change;
   - stated price or valuation level;
   - portfolio membership/weight change;
   - portfolio transaction;
   - full portfolio snapshot;
   - general timeline event;
   - useful private visual.

   “Not mentioned” is not “unchanged.” Do not infer exact numbers from an
   unreadable screenshot or turn a conditional level into an instruction.
7. Edit the derived website data directly. Preserve history and append new
   dated records rather than replacing prior states. Update
   `news/sven_carlin/meta/change-log.json` with a concise per-source audit entry.
8. Validate every edited JSON file, run focused backend/frontend tests for the
   touched surfaces, and inspect the final diff. If source-derived images are
   displayed, verify that the application reads them from the ignored private
   path and that no paid image entered Git.
9. Only after validation succeeds, mark all completed hashes:

   ```bash
   python skills/sven-research-refresh/scripts/source_state.py complete \
     --run-id YYYY-MM-DD-description \
     --sha <sha256> \
     --changed-file news/sven_carlin/path.json
   ```

   Repeat `--sha` and `--changed-file` as needed. If validation fails, leave the
   source pending.
10. Report observed source changes, website files changed, private visuals
    retained, verification performed, and any uncertainty that still needs a
    human judgment. Do not create a Git commit unless the user asks.

## Publication judgment

Use source citations and the existing site schema as guardrails, but make the
actual editorial decisions in the Codex session. Prefer a reviewable data diff
over broad application-code changes. Modify frontend/backend code only when a
new data category or private-visual capability genuinely requires it.
