# TradingAgents Web Astryx Design Contract

This document is binding for Wave 4 page redesign work. It converts every visual decision into a lookup. Executors must implement the page inventory tables exactly, using only backend fields already returned by the routers cited here.

Verification notation for Astryx APIs: a component name followed by tier A means `npx astryx component <Name> --json` exited 0 and resolved to the canonical name shown after the colon. A component name followed by tier B means the CLI could not resolve it, but the package export map plus a throwaway `tsc` import proved it exists. No untagged Astryx component name is intentional; add a verification tag before using a new one.

## 1. Per-page template choice + rationale

Template names below were confirmed from `npx astryx template --list --json`; use the exact slug in the Template column. Each choice was also checked with `npx astryx build "<use case>"`; if build recommended a WIP template, the ready template in the list wins.

| Surface | Template slug | Build cross-check | Rationale |
|---|---|---|---|
| Global shell | `shell-side-nav` | `build "portfolio analytics shell with collapsible side navigation"` starts with `shell-side-nav` | Replaces the bespoke cockpit frame with `AppShell [A:AppShell]` + `SideNav [A:SideNav]`; the app is route-first and benefits from persistent side navigation plus a stable content well. |
| SetupPage | `form-two-column` | `build "two column analysis setup form with recent report history"` starts with `form-two-column` | Multi-step data collection plus recent reports: form content receives the primary column; recent analyses and model defaults become the secondary/context column. |
| DashboardPage | `incident-console` | `build "live incident console for streaming multi-agent analysis progress"` starts with `incident-console` | Live SSE status, agent teams, event feed, and report inspector are an incident-console pattern: dense rows, status dots, timeline/feed, inspector panel. The template is marked WIP in the list, so implement only its pattern using verified components. |
| ReportViewerPage | `documentation-technical` | `build "technical documentation report viewer with outline body metadata"` starts with `documentation-technical` and recommends `Outline [A:Outline]` + `MetadataList [A:MetadataList]` | Saved reports are long technical documents with metadata, section navigation, markdown, debates, and a recommendation card; documentation layout prevents dashboard-card sprawl. |
| DigestPage | `table-page` | `build "digest table page with videos articles filters and pagination"` recommends `table`; `table` is WIP, while `table-page` is ready and present in the list | Digest is a searchable/paged content table/list surface. Use ready `table-page` vocabulary with card/list media rows, filters, and refresh feedback. |
| PortfolioPage | `dashboard-portfolio` | `build "portfolio dashboard with allocation positions recommendations risk metrics"` starts with `dashboard-portfolio` | Portfolio already has allocation, NAV, grouped holdings, row expansion, and bucket management; the template is the direct portfolio dashboard match. |

## 2. Navigation pattern

Replace `CockpitLayout` (`src/components/layout/CockpitLayout.tsx:13-62`) and the page-local `DashboardLayout` shell (`src/components/layout/DashboardLayout.tsx:28-103`) with a single `AppShell [A:AppShell]` containing a collapsible `SideNav [A:SideNav]`. The side navigation uses the package's actual nav exports: `NavHeadingMenu [A:NavHeadingMenu]` for grouped navigation and the `NavMenuItem` variant resolved by the CLI as `NavHeadingMenu [A:NavHeadingMenu; asked NavMenuItem]` for route rows. Do not specify a non-existent standalone nav menu component.

Allowed route destinations are exactly the frozen routes in `src/App.tsx:20-46`:

| Destination label | Route | Current source | Astryx rendering |
|---|---|---|---|
| Portfolio | `/` | `src/App.tsx:29-30`, current nav `CockpitLayout.tsx:28-31` | `NavMenuItem` variant `[A:NavHeadingMenu; asked NavMenuItem]` inside `SideNav [A:SideNav]` |
| TradingAgents setup | `/tradingagents` | `src/App.tsx:32-33`, current nav `CockpitLayout.tsx:32-35` | `NavMenuItem` variant `[A:NavHeadingMenu; asked NavMenuItem]` inside `SideNav [A:SideNav]` |
| Analyst Digest | `/digest` | `src/App.tsx:37-38`, current nav `CockpitLayout.tsx:36-39` | `NavMenuItem` variant `[A:NavHeadingMenu; asked NavMenuItem]` inside `SideNav [A:SideNav]` |
| Dashboard detail | `/tradingagents/dashboard/:jobId` | `src/App.tsx:34`, legacy redirect `src/App.tsx:40-42` | Not a nav destination; render as active contextual content when reached by job navigation. |
| Report detail | `/tradingagents/report/:ticker/:tradeDate` | `src/App.tsx:35`, legacy redirect `src/App.tsx:40-42` | Not a nav destination; render as active contextual content when reached by report links. |

The theme toggle from `CockpitLayout.tsx:42-51` remains in the shell footer as `Button [A:Button]` or `IconButton [A:IconButton]` with the existing `aria-label="Toggle theme"` contract preserved.

## 3. Semantic colour mapping table

Colour verification is split by token family. UI status tokens are in `node_modules/@astryxdesign/theme-neutral/dist/theme.css`; `--color-info` is absent there. The info mapping uses the core data-token family, verified in `node_modules/@astryxdesign/core/dist/theme/domainTokens/dataTokens.d.ts` and resolved at runtime with `resolveThemeToken(neutralTheme, '--color-data-categorical-blue', {mode})` returning `#0171E3` in light and dark.

| Semantic meaning | Required token | Verified source | Use for |
|---|---|---|---|
| positive | `--color-success` | theme-neutral CSS contains `--color-success` | gains, completed states, successful refresh/count feedback |
| negative | `--color-error` | theme-neutral CSS contains `--color-error` | failed states, losses, destructive errors |
| warning | `--color-warning` | theme-neutral CSS contains `--color-warning` | unreconciled positions, partial summaries, caution badges |
| info | `--color-data-categorical-blue` | core data token definition plus runtime resolver; theme-neutral CSS has no `--color-info` | live indicators, neutral informational chips, metadata emphasis |

Status colouring in migrated code must flow through the later `semanticColors.ts` module. Until that module exists, this document is the source of truth; do not invent temporary literals.

## 4. Spacing and typography rule

- Layout spacing: use `Stack [A:Stack]`, `Grid [A:Grid]`, `Section [A:Section]`, `Card [A:Card]`, `Table [A:Table]`, and component spacing props. If a utility is unavoidable during migration, it must be backed by Astryx spacing tokens from `npx astryx docs spacing --dense` / `npx astryx docs tokens --dense`; no raw pixel utilities or arbitrary values.
- Typography: visible text uses `Heading [A:Heading]` and `Text [A:Text]`. Do not use raw `text-xs`, `text-[10px]`, `font-mono`, or font-size utilities in migrated Wave 4 code.
- Allowed exceptions: Recharts internals that require numeric SVG props; backend-provided `color_hex` values and fixtures carrying them; user-entered colour values in the bucket-management colour input; `MarkdownRenderer`'s third-party parser/highlighter internals, retained by the todo 21 decision below until an Astryx markdown path can satisfy the existing GFM + highlight regression contract.
- Dense data: rows are `Table [A:Table]` or `List [A:List]`/`Item [A:Item]`, edge-to-edge. `Card [A:Card]` is only for dashboard widgets, form groups, recommendation summaries, and media cards.

### Todo 21 markdown renderer decision

Decision: **B — KEEP** the current `ReactMarkdown` + `remark-gfm` + `rehype-highlight` + `highlight.js` renderer for report markdown. This is a functional compatibility exception, not a style preference: `ReportViewerPage`, `DebateView`, and `ReportSection` render agent reports that rely on GFM tables and syntax-highlighted fenced code, while `DigestPage` remains plain list/card content and has no markdown renderer consumer.

Captured Astryx prop evidence from `npx astryx component Markdown --json`:

- Required prop: `children: string`.
- Rendering/shape props: `display: 'block' | 'inline'`, `density: 'default' | 'compact'`, `headingLevelStart: 1 | 2 | 3 | 4 | 5 | 6`, `contentWidth: number | string`, `contentAlign: 'start' | 'center'`, `className`, `style`, `xstyle`, and `data-testid`.
- Feature props: `isStreaming`, `onLinkClick`, `sources`, `citationStyle`, `inlinePlugins`, and `autolink: 'gfm'` for opt-in bare URL/email autolinks.
- The CLI usage text says Markdown handles headings, lists, tables, code blocks, and citations; the actual `dist/Markdown/parser.d.ts` also exposes `strikethrough`, `ListItemNode.checked`, `TableCellNode`, and `TableAlignment`, so the model includes strikethrough, task lists, and tables.

Captured Astryx prop evidence from `npx astryx component CodeBlock --json`:

- Required prop: `code: string`.
- Highlight/config props: `language: string` (default `'plaintext'`), `tokenizer`, `syntaxTheme`, `highlightLines`, `highlightMode` from the actual `dist/CodeBlock/CodeBlock.d.ts`, plus `title`, `hasLanguageLabel`, `hasLineNumbers`, `hasCopyButton`, `onCopy`, `isWrapped`, `maxHeight`, `size`, `width`, `container`, `isCollapsible`, and `collapsibleThreshold`.
- The actual tokenizer API supports `tokenize`, `tokenizeAsync`, `tokenizeStreaming`, `flatTokensToLines`, and `TOKEN_TYPES`, but DOM highlighting is emitted as CSS Highlight API ranges or fallback `astryx-token-*`/`xds-token-*` spans, not highlight.js `hljs` classes.

Evidence outcome: the existing todo-4 regression (`<table>`, `<th>`, `[class*="hljs"]`, and `.prose` ancestor) passes unchanged with the current renderer. The same assertions re-pointed at Astryx `Markdown [A:Markdown]` fail: first on the missing jsdom `window.matchMedia` dependency; with a minimal matchMedia shim, the GFM table and prose wrapper survive but `[class*="hljs"]` is `null` because `CodeBlock [A:CodeBlock]` does not emit highlight.js classes. Since option A was allowed only if that regression passed unchanged, Wave 4 ReportViewerPage redesign must keep `MarkdownRenderer` as the markdown boundary unless it deliberately updates the regression to a new semantic highlight contract.

## 5. Canonical reusable patterns

| Pattern | Canonical Astryx component | Binding rule |
|---|---|---|
| Card | `Card [A:Card]` | Use for KPI widgets, form panels, recommendation summaries, and digest media cards; never wrap every dense table row in a card. |
| Table | `Table [A:Table]` | Use for holdings, lot detail, report metadata when columnar, and digest data rows; use sortable/expandable table patterns rather than bespoke `<table>`. |
| Empty state | `EmptyState [A:EmptyState]` | Use for no portfolio, no digest videos, no reports, missing chart data, and no active report content. |
| Loading state | `Skeleton [A:Skeleton]` for known geometry; `Spinner [A:Spinner]` for indeterminate short actions | Portfolio initial load, report load, setup submit, digest pull, and chart load must choose one of these, never custom spinner markup. |
| Error state | `Banner [A:Banner]` | Page, fetch, refresh, assignment, and submit errors are persistent section/page banners with `role="alert"` where applicable. |
| Status indicator | `StatusDot [A:StatusDot]` for live/completion; `Token [A:Token]` for semantic status text; `Badge [A:Badge]` only for counts/enumerated states | Replace bespoke coloured spans and `StatusBadge`; rating labels remain badges/tokens using semantic status mapping. |
| Timestamp | `Timestamp [A:Timestamp]` | Use for `modified_at`, `published_at`, `updated_at`, `completed_at`, `as_of_date`, `first_bought`, and lot dates; relative display remains where source currently uses relative time. |
| Collapsible section | `Collapsible [A:Collapsible]` | Use for side-nav groups, debate sections at narrow widths, subcategory groups, lot details, and manage-bucket panel disclosure. |

## 6. Custom-component disposition list

Derived from a live scan of `src/components/**/*.tsx` excluding `__tests__`; evidence records the count and file list. Every production component is covered exactly once.

| Existing component | Disposition | Replacement / styling contract | Source reason |
|---|---|---|---|
| `src/components/common/MarkdownRenderer.tsx` | KEEP-FUNCTIONAL-BOUNDARY | Todo 21 chose option B: keep `ReactMarkdown` + `remark-gfm` + `rehype-highlight` + `highlight.js` for ReportViewerPage/DebateView/ReportSection because Astryx `Markdown [A:Markdown]` does not satisfy the unchanged highlight.js-token regression. Restyle only the wrapper later; do not remove these deps while this renderer remains. | Current `ReactMarkdown` + GFM + highlight at lines 10-18; task 21 evidence records the Astryx prop gap and fixture tests. |
| `src/components/common/PoweredByBadge.tsx` | REPLACE-WITH-`Badge [A:Badge]` | Provider/model chip becomes `Badge [A:Badge]` plus `Tooltip [A:Tooltip]` for full model IDs. | Fetches defaults and renders hero/chip variants at lines 35-74. |
| `src/components/common/StatusBadge.tsx` | REPLACE-WITH-`StatusDot [A:StatusDot]` | Agent status maps to `StatusDot [A:StatusDot]` + `Text [A:Text]` when label visible. | Only renders status icon with `role="status"` at lines 15-19. |
| `src/components/layout/CockpitLayout.tsx` | REPLACE-WITH-`AppShell [A:AppShell]` | Global shell becomes `AppShell [A:AppShell]` + `SideNav [A:SideNav]`; preserve routes/theme toggle. | Bespoke sidebar/nav at lines 13-62. |
| `src/components/layout/DashboardLayout.tsx` | DELETE | Dashboard shell vocabulary moves into DashboardPage inventory sections under `incident-console`. | It is page-local grid shell at lines 28-103. |
| `src/components/layout/Footer.tsx` | REPLACE-WITH-`MetadataList [A:MetadataList]` | Stats footer becomes compact `MetadataList [A:MetadataList]` row in the dashboard console. | Formats stats/cost/time at lines 27-48. |
| `src/components/messages/MessageFeed.tsx` | REPLACE-WITH-`List [A:List]` | Messages become `List [A:List]` of `Item [A:Item]` with `Badge [A:Badge]` type labels and `Timestamp [A:Timestamp]`. | Slices first 12 messages and renders type/time/content rows at lines 16-35. |
| `src/components/progress/AgentProgress.tsx` | REPLACE-WITH-`List [A:List]` | Team groups render as `Collapsible [A:Collapsible]` sections containing `List [A:List]` rows and `StatusDot [A:StatusDot]`. | Maps team/agent/status at lines 8-27. |
| `src/components/report/AnalysisPanel.tsx` | REPLACE-WITH-`TabList [A:TabList]` | Live report navigation becomes `TabList [A:TabList]`; content area uses `Section [A:Section]` and debate/markdown patterns. | Section tabs and live dot at lines 25-84. |
| `src/components/report/DebateView.tsx` | RESTYLE-WITH-TOKENS | Keep debate-specific composition; rebuild with `Grid [A:Grid]`, `Card [A:Card]`, `StatusDot [A:StatusDot]`, and `Collapsible [A:Collapsible]`; remove hardcoded/dark utility accents. | Debate role columns and manager/judge section at lines 118-211. |
| `src/components/report/RecommendationCard.tsx` | RESTYLE-WITH-TOKENS | Keep domain card and the bespoke `PriceLevelBar` SVG because there is no Astryx equivalent; replace hex marks with semantic tokens/resolved colours where not backend data. | Recommendation schema lines 52-70; `PriceLevelBar` SVG lines 128-174. |
| `src/components/report/ReportSection.tsx` | REPLACE-WITH-`Section [A:Section]` | Content wrapper becomes `Section [A:Section]` plus markdown renderer. | Thin wrapper around markdown at lines 8-12. |
| `src/components/setup/RecentReports.tsx` | REPLACE-WITH-`Table [A:Table]` | Recent analyses become compact `Table [A:Table]` or `List [A:List]` depending width; keep first 20 cap and report navigation. | Fetch/list rows at lines 38-114. |
| `src/components/setup/SetupForm.tsx` | REPLACE-WITH-`FormLayout [A:FormLayout]` | Multi-step wizard becomes `FormLayout [A:FormLayout]`, `Field [A:Field]`, `TextInput [A:TextInput]`, `DateInput [A:DateInput]`, `Selector [A:Selector]`, `MultiSelector [A:MultiSelector]`, and `SegmentedControl [A:SegmentedControl]`. | Wizard state and fields at lines 58-429. |

## 7. Uniformity invariants for later mechanical enforcement

- Zero hardcoded DESIGN colour literals in styling code: no hex/rgb/hsl literals for visual design. Exemptions: backend `color_hex` payloads and fixtures carrying them; those are API data, not design.
- Zero `dark:` utilities. Dark mode is solely `data-theme` driven by the Astryx `Theme` mount.
- Zero `--legacy-*` references in migrated Wave 4 styling. Legacy variables may remain only in not-yet-migrated code until the relevant Wave 5 removal todo.
- All status colour must be sourced from the later `semanticColors.ts` module using the Section 3 mapping. Do not scatter status-to-token logic across pages.
- No new routes, destinations, or backend response fields. If a UI idea needs data absent from `src/types.ts:1-137` and `web/backend/router_*.py`, it is excluded before implementation.

## 8. Per-page redesign inventory

Derivation method: each page and its production child components were read in full. Rows below count distinct existing data fields, states, actions, and accessibility/keyboard affordances. Row count is stated per page; assertions are the tests or source-level checks that prove the item survived.

### SetupPage inventory — 35 rows

| Thing | Current file:line | New section | Astryx component | Position/order | Density/responsive rule | Survival assertion |
|---|---|---|---|---|---|---|
| Initial ticker from query string | `src/pages/SetupPage.tsx:10-12` | Form context | `TextInput [A:TextInput]` | Step 1 default value | Full-width on mobile; primary column on desktop | `SetupPagePrefill` still sees the ticker prefilled. |
| Submit request payload: ticker | `src/pages/SetupPage.tsx:22-23` | Submission contract | `FormLayout [A:FormLayout]` | Included in POST body first | Hidden in UI after review; never removed from payload | POST `/api/analysis` body contains `ticker`. |
| Submit request payload: analysis date | `src/pages/SetupPage.tsx:23-24` | Submission contract | `DateInput [A:DateInput]` | Included after ticker | Native/calendar control collapses to full width | POST body contains `analysis_date`. |
| Submit request payload: analysts | `src/pages/SetupPage.tsx:25` | Submission contract | `MultiSelector [A:MultiSelector]` | Analysts step | Wrap selected tags; min one enforced | POST body contains non-empty `analysts`. |
| Submit request payload: LLM provider | `src/pages/SetupPage.tsx:26` | Submission contract | `Selector [A:Selector]` | Provider step if multiple configured | Two-column options collapse to one column | POST body contains `llm_provider`. |
| Submit request payload: deep model | `src/pages/SetupPage.tsx:27` | Submission contract | `Selector [A:Selector]` | Models step, second model field | Full-width select/input | POST body contains `deep_think_llm`. |
| Submit request payload: quick model | `src/pages/SetupPage.tsx:28` | Submission contract | `Selector [A:Selector]` | Models step, first model field | Full-width select/input | POST body contains `quick_think_llm`. |
| Debate/risk depth mirroring | `src/pages/SetupPage.tsx:29-30` | Submission contract | `SegmentedControl [A:SegmentedControl]` | Depth step | Three options stay visible; stack at narrow width | POST body maps depth to both max fields. |
| Output language | `src/pages/SetupPage.tsx:31` and `SetupForm.tsx:220-230` | Language step | `Selector [A:Selector]` | Step 3 | Full-width select | POST body contains `output_language`. |
| Optional backend URL | `src/pages/SetupPage.tsx:33` and `SetupForm.tsx:377-385` | Models step advanced field | `TextInput [A:TextInput]` | Last field in Models | Wrap below model selectors | Empty value posts `null`. |
| Successful navigation to dashboard | `src/pages/SetupPage.tsx:40-47` | Submit action outcome | `Button [A:Button]` | Final action | Full-width on mobile footer | Route becomes `/tradingagents/dashboard/:jobId` with state. |
| Page-level submit error toast | `src/pages/SetupPage.tsx:48-58` | Form error banner | `Banner [A:Banner]` | Above form | Full-width within form column | Failed POST shows error text. |
| Loading flag during submit | `src/pages/SetupPage.tsx:12,16,50` | Submit action | `Spinner [A:Spinner]` | Inside final button | Button retains width; spinner before label | Button label changes to starting state. |
| Languages list | `src/components/setup/SetupForm.tsx:9` | Language step | `Selector [A:Selector]` | Options in declared order | Dropdown remains one control | All listed languages remain selectable. |
| Analyst options labels/descriptions | `src/components/setup/SetupForm.tsx:10-15` | Analysts step | `MultiSelector [A:MultiSelector]` | Market, Social, News, Fundamentals | Chips/cards wrap; descriptions truncate after two lines | Four options and descriptions visible. |
| Provider list | `src/components/setup/SetupForm.tsx:16-18` | Provider step | `Selector [A:Selector]` | Provider order from constant | Disabled providers remain visible with reason | Configured provider filtering preserved. |
| Depth options | `src/components/setup/SetupForm.tsx:19-23` | Depth step | `SegmentedControl [A:SegmentedControl]` | Shallow, Medium, Deep | Three equal segments; stack if <375px | Values 1/3/5 preserved. |
| Default form values | `src/components/setup/SetupForm.tsx:40-50` | Form initialization | `FormLayout [A:FormLayout]` | Applied before catalog fetch | No visual row; state contract | Initial state matches defaults. |
| Backend model catalog fetch | `src/components/setup/SetupForm.tsx:68-97` | Provider/model loading | `Skeleton [A:Skeleton]` | Before provider/model fields resolve | Preserve form layout geometry | `/api/config/models` and `/api/config/defaults` still called. |
| Backend unreachable error | `src/components/setup/SetupForm.tsx:96,160-164` | Provider/model error | `Banner [A:Banner]` | Inline above progress | Full-width alert | Error text includes backend origin. |
| Step sequence and conditional provider step | `src/components/setup/SetupForm.tsx:110-121` | Stepper | `ProgressBar [A:ProgressBar]` | Above active field card | Horizontal segments; label below on mobile | Total step count changes when one provider. |
| Step label text | `src/components/setup/SetupForm.tsx:176-179` | Stepper metadata | `Text [A:Text]` | Under progress | Wrap label after dash if narrow | Displays current step and total. |
| Ticker input Enter keyboard affordance | `src/components/setup/SetupForm.tsx:188-195` | Ticker step | `TextInput [A:TextInput]` | Single field | Full width | Enter advances when valid. |
| Ticker prefill warning | `src/components/setup/SetupForm.tsx:197-201` | Ticker step warning | `Banner [A:Banner]` | Under ticker field | Full-width compact | Warning names initial ticker. |
| Date max=today validation | `src/components/setup/SetupForm.tsx:208-216` | Date step | `DateInput [A:DateInput]` | Single field | Full width | Future date remains blocked. |
| Analyst min-one guard | `src/components/setup/SetupForm.tsx:233-257` | Analysts step | `MultiSelector [A:MultiSelector]` | Analyzer choices | Two columns desktop, one column mobile | Cannot unselect last analyst. |
| Provider disabled reasons | `src/components/setup/SetupForm.tsx:280-318` | Provider step | `Selector [A:Selector]` | Provider cards/list | Disabled entries show reason in tooltip/detail | Unconfigured providers cannot be selected. |
| Provider summary when step hidden | `src/components/setup/SetupForm.tsx:322-328` | Models step summary | `Badge [A:Badge]` | Above model fields | Inline, wraps | Provider shown when only one configured. |
| Quick model catalog fallback | `src/components/setup/SetupForm.tsx:329-351` | Models step | `Selector [A:Selector]` or `TextInput [A:TextInput]` | First model control | Select if options; input if none | Quick model can be chosen or typed. |
| Deep model catalog fallback | `src/components/setup/SetupForm.tsx:353-375` | Models step | `Selector [A:Selector]` or `TextInput [A:TextInput]` | Second model control | Select if options; input if none | Deep model can be chosen or typed. |
| Back button | `src/components/setup/SetupForm.tsx:392-401` | Wizard footer | `Button [A:Button]` | Footer left | Same row desktop; stacked mobile | Disabled on first step. |
| Next button | `src/components/setup/SetupForm.tsx:403-411` | Wizard footer | `Button [A:Button]` | Footer right before final | Same row desktop; stacked mobile | Disabled until `canNext` passes. |
| Run Analysis button | `src/components/setup/SetupForm.tsx:413-424` | Wizard footer | `Button [A:Button]` | Final primary action | Full-width on mobile | Label toggles `Run Analysis`/`Starting...`. |
| Recent reports container | `src/components/setup/RecentReports.tsx:38-64` | Secondary column history | `Table [A:Table]` | Below/side of form | Becomes full-width below form on mobile | Hidden while loading or empty. |
| Recent report row fields/actions | `src/components/setup/RecentReports.tsx:69-109` | Secondary column history | `Table [A:Table]` + `Timestamp [A:Timestamp]` | Rows newest first, capped at first 20 | Ticker/date fixed columns; provider/model truncates | Clicking row navigates to report route. |

### DashboardPage inventory — 33 rows

| Thing | Current file:line | New section | Astryx component | Position/order | Density/responsive rule | Survival assertion |
|---|---|---|---|---|---|---|
| Job ID route param | `src/pages/DashboardPage.tsx:10-26` | Console data source | `Section [A:Section]` | Nonvisual source for stream | No display unless error | SSE opens `/api/analysis/:jobId/stream`. |
| Location state ticker | `src/pages/DashboardPage.tsx:15-23` | Console header | `Heading [A:Heading]` | Header primary label | Truncate after symbol | Shows supplied ticker or `UNKNOWN`. |
| Location state analysis date | `src/pages/DashboardPage.tsx:15-23` | Console header | `Timestamp [A:Timestamp]` | Header metadata after ticker | Wrap below ticker on mobile | Displays analysis date if supplied. |
| Location state analysts default | `src/pages/DashboardPage.tsx:15-25` | Agent progress | `List [A:List]` | Seeds team rows | Groups collapse on mobile | Default analyst set preserved. |
| SSE connection error | `src/pages/DashboardPage.tsx:26,65-70` | Console alert rail | `Banner [A:Banner]` | Top-right/inline warning | Inline below header on mobile | Error text visible when SSE fails. |
| Active section auto-follow | `src/pages/DashboardPage.tsx:28-33` | Report inspector | `TabList [A:TabList]` | Active tab follows live unless pinned | Horizontal scroll tabs | Live section selected until user pins. |
| Final decision auto-jump | `src/pages/DashboardPage.tsx:34-41` | Report inspector | `TabList [A:TabList]` | On stream end | No responsive change | `final_trade_decision` becomes active when present. |
| Manual section selection | `src/pages/DashboardPage.tsx:43-45` | Report inspector | `TabList [A:TabList]` | User-selected tab | Preserve active state | Clicking tab pins section. |
| Cancel analysis confirm | `src/pages/DashboardPage.tsx:47-55` | Header actions | `Button [A:Button]` | Right action while running | Moves to overflow on mobile | Confirm appears and POST cancel fires. |
| New analysis confirm | `src/pages/DashboardPage.tsx:57-62` | Header actions | `Button [A:Button]` | Left/back action | Stacks below header on mobile | Running state confirm preserved. |
| Header frame | `src/components/layout/DashboardLayout.tsx:35-51` | Console header | `Section [A:Section]` | First row | Ticker/date wrap; actions remain reachable | Header contains New, app label, ticker, date. |
| Running ANALYZING status | `src/components/layout/DashboardLayout.tsx:53-58` | Console status strip | `StatusDot [A:StatusDot]` + `Token [A:Token]` | Header right before Halt | Dot remains visible in compact header | Running status renders as live indicator. |
| Halt button | `src/components/layout/DashboardLayout.tsx:59-65` | Header actions | `Button [A:Button]` | Right of running status | Icon-only optional under 375px with tooltip | Clicking invokes cancel. |
| Error status | `src/components/layout/DashboardLayout.tsx:68-72` | Console status strip | `StatusDot [A:StatusDot]` + `Token [A:Token]` | Header right | Inline compact | Error state visible. |
| Decision badge | `src/components/layout/DashboardLayout.tsx:74-78` | Header outcome | `Badge [A:Badge]` | Header far right | Moves below status on mobile | Decision text uppercased. |
| Agent progress side rail | `src/components/layout/DashboardLayout.tsx:82-86` | Left rail | `Collapsible [A:Collapsible]` + `List [A:List]` | Left column before feed | Rail becomes top accordion under 768px | All teams listed. |
| Message feed top pane | `src/components/layout/DashboardLayout.tsx:85-86` | Event stream | `List [A:List]` | Top of main column | Height auto; messages truncate one line | First 12 messages visible. |
| Analysis panel bottom pane | `src/components/layout/DashboardLayout.tsx:87-95` | Report inspector | `TabList [A:TabList]` + `Section [A:Section]` | Below feed | Tabs horizontal scroll | Sections/debates selectable. |
| Stats footer | `src/components/layout/Footer.tsx:27-48` | Console metrics footer | `MetadataList [A:MetadataList]` | Bottom row | Wrap into two lines on mobile | Agents, LLM, Tools, Tokens, Cost, Time visible. |
| Agent team names | `src/components/progress/AgentProgress.tsx:14-18` | Left rail | `Collapsible [A:Collapsible]` | Team group headers | Accordion collapsed by default on mobile | Each `TeamGroup.team` shown. |
| Agent row status | `src/components/progress/AgentProgress.tsx:19-23` | Left rail | `StatusDot [A:StatusDot]` | End of each agent row | Agent name truncates | Status aria preserved via status dot label. |
| Message empty state | `src/components/messages/MessageFeed.tsx:24-26` | Event stream | `EmptyState [A:EmptyState]` | Feed body when empty | Centered compact | Shows waiting message. |
| Message timestamp | `src/components/messages/MessageFeed.tsx:28-30` | Event stream | `Timestamp [A:Timestamp]` | First column | Fixed width desktop; hidden in tooltip mobile | Timestamp preserved. |
| Message type | `src/components/messages/MessageFeed.tsx:30-31` | Event stream | `Badge [A:Badge]` | Second column | Compact badge | User/Agent/Data/Control/System/Tool visible. |
| Message content | `src/components/messages/MessageFeed.tsx:33` | Event stream | `Text [A:Text]` | Main column | Truncate one line; full in tooltip/detail | Content preserved. |
| Report section order | `src/components/report/AnalysisPanel.tsx:25-30` | Report inspector tabs | `TabList [A:TabList]` | Fixed order from source | Horizontal scroll | Seven report keys remain ordered. |
| Live report indicator | `src/components/report/AnalysisPanel.tsx:41-46,53-66` | Report inspector tabs | `StatusDot [A:StatusDot]` | Header and live tab | Dot remains visible | Live section dot appears until stream done. |
| In-progress report empty state | `src/components/report/AnalysisPanel.tsx:80-83` | Report inspector body | `EmptyState [A:EmptyState]` | Body when no section/current | Centered | Waiting/select messages preserved. |
| Research debate route | `src/components/report/AnalysisPanel.tsx:32,74-75` | Debate inspector | `Grid [A:Grid]` + `Card [A:Card]` | Replaces markdown body for investment plan | Columns stack below 1024px | Research debate content shown. |
| Risk debate route | `src/components/report/AnalysisPanel.tsx:33,76-77` | Debate inspector | `Grid [A:Grid]` + `Card [A:Card]` | Replaces final decision body when active | Columns stack below 1024px | Risk debate content shown. |
| Markdown report body | `src/components/report/ReportSection.tsx:8-12` | Report inspector body | `Markdown [A:Markdown]` or current renderer | Body after tabs | Scrolls within panel | Markdown text survives. |
| Debate round/speaker/final state | `src/components/report/DebateView.tsx:155-177` | Debate inspector header | `MetadataList [A:MetadataList]` + `StatusDot [A:StatusDot]` | Above debate cards | Wrap metadata | Round, speaker, live/final shown. |
| Debate columns and judge decision | `src/components/report/DebateView.tsx:136-153,181-209` | Debate inspector body | `Grid [A:Grid]`, `Card [A:Card]`, `Collapsible [A:Collapsible]` | Speaker cards, judge last | Research 2 columns; risk 3 columns; stack mobile | All speaker and judge markdown visible. |

### ReportViewerPage inventory — 45 rows

| Thing | Current file:line | New section | Astryx component | Position/order | Density/responsive rule | Survival assertion |
|---|---|---|---|---|---|---|
| Route ticker/tradeDate | `src/pages/ReportViewerPage.tsx:210-220` | Report identity | `Heading [A:Heading]` + `Timestamp [A:Timestamp]` | Header title/subtitle | Wrap title then date | Fetch uses both route params. |
| Saved state fields | `src/pages/ReportViewerPage.tsx:51-64` | Backend contract | `Section [A:Section]` | Nonvisual data source | No responsive effect | All state keys represented in report nav/content. |
| Run meta fields | `src/pages/ReportViewerPage.tsx:22-49` | Metadata rail | `MetadataList [A:MetadataList]` | Under header | Horizontal scroll desktop; stacked mobile | Every meta key in rows below has display slot. |
| Team/section map | `src/pages/ReportViewerPage.tsx:82-134` | Outline navigation | `Outline [A:Outline]` | Left rail | Rail collapses above content on mobile | Teams and items appear only when content exists. |
| Decision extraction fallback | `src/pages/ReportViewerPage.tsx:136-143` | Outcome badge | `Badge [A:Badge]` | Header right | Inline compact | Meta decision or markdown rating shown. |
| Duration formatting | `src/pages/ReportViewerPage.tsx:145-150` | Metadata rail | `MetadataList [A:MetadataList]` | Runtime group | Compact value | `—`, seconds, or minutes/seconds preserved. |
| Token formatting | `src/pages/ReportViewerPage.tsx:152-157` | Metadata rail | `MetadataList [A:MetadataList]` | Token group | Compact value | k/M formatting preserved. |
| Cost formatting | `src/pages/ReportViewerPage.tsx:159-163` | Metadata rail | `MetadataList [A:MetadataList]` | Cost group | Compact value | `$0`, cents, and fractional cents preserved. |
| Research debate reconstruction | `src/pages/ReportViewerPage.tsx:165-180` | Debate body | `Grid [A:Grid]` + `Card [A:Card]` | Research Debate section | Stack mobile | Bull/bear/manager fields preserved. |
| Risk debate reconstruction | `src/pages/ReportViewerPage.tsx:182-199` | Debate body | `Grid [A:Grid]` + `Card [A:Card]` | Risk Debate section | Stack mobile | Aggressive/conservative/neutral/judge fields preserved. |
| Completed timestamp formatting | `src/pages/ReportViewerPage.tsx:201-208` | Metadata rail | `Timestamp [A:Timestamp]` | Completed field | Locale format; wrap if needed | Completed time shown or em dash. |
| Report fetch by key | `src/pages/ReportViewerPage.tsx:218-267` | Data loading | `Skeleton [A:Skeleton]` | Before content | Preserve doc layout skeleton | `/api/reports/by-key` called and summary merged. |
| Card fetch by run_id | `src/pages/ReportViewerPage.tsx:226-232` | Recommendation summary | `Card [A:Card]` | Before final markdown | Hidden if unavailable | `/api/reports/:run_id/card` still attempted. |
| Summary/meta merge | `src/pages/ReportViewerPage.tsx:233-263` | Metadata rail | `MetadataList [A:MetadataList]` | All metadata slots | No new fields | DB summary fields override stale meta. |
| Populated teams filter | `src/pages/ReportViewerPage.tsx:269-274` | Outline navigation | `Outline [A:Outline]` | Left rail groups | Empty groups omitted | Only non-empty sections appear. |
| Default active PM decision | `src/pages/ReportViewerPage.tsx:276-283` | Outline navigation | `Outline [A:Outline]` | Initial active item | No responsive change | Portfolio Manager selected first when present. |
| Error state | `src/pages/ReportViewerPage.tsx:285-293` | Page alert | `Banner [A:Banner]` | Center/page top | Full-width page banner mobile | Failed load text preserved. |
| Loading state | `src/pages/ReportViewerPage.tsx:295-302` | Page loading | `Spinner [A:Spinner]` | Center skeleton | Full-width | Loading report text preserved. |
| Back action | `src/pages/ReportViewerPage.tsx:316-322` | Header actions | `Button [A:Button]` | Header start | Icon-only under 375px with tooltip | Navigates `/tradingagents`. |
| App label | `src/pages/ReportViewerPage.tsx:323` | Header identity | `Text [A:Text]` | After Back | Truncate if needed | TradingAgents label visible. |
| Company/ticker display | `src/pages/ReportViewerPage.tsx:325` | Header identity | `Heading [A:Heading]` | Primary title | Truncate | Company of interest shown. |
| Trade date display | `src/pages/ReportViewerPage.tsx:326` | Header identity | `Timestamp [A:Timestamp]` | After title | Wrap under title | Trade date shown. |
| Saved label | `src/pages/ReportViewerPage.tsx:327` | Header metadata | `Badge [A:Badge]` | After date | Inline | Saved state marked. |
| Backfilled indicator | `src/pages/ReportViewerPage.tsx:328-335` | Header metadata | `Badge [A:Badge]` | After saved label | Inline compact | Tooltip text preserved. |
| Powered-by chip | `src/pages/ReportViewerPage.tsx:337-338` | Header metadata | `Badge [A:Badge]` + `Tooltip [A:Tooltip]` | Header right | Wrap below on mobile | Provider/model chip visible when defaults load. |
| Decision badge | `src/pages/ReportViewerPage.tsx:339-343` | Header outcome | `Badge [A:Badge]` | Header far right | Wrap below | Decision uppercased. |
| Price target | `src/pages/ReportViewerPage.tsx:349-353` | Metadata rail | `MetadataList [A:MetadataList]` | First financial metric | Hide label only never value | Target price shown if present. |
| Horizon | `src/pages/ReportViewerPage.tsx:355-359` | Metadata rail | `MetadataList [A:MetadataList]` | After target | Wrap | Horizon raw shown. |
| Realized return | `src/pages/ReportViewerPage.tsx:364-369` | Metadata rail | `MetadataList [A:MetadataList]` | Performance group first | Positive/negative semantic token | Signed percent shown. |
| Alpha vs market | `src/pages/ReportViewerPage.tsx:370-376` | Metadata rail | `MetadataList [A:MetadataList]` | Performance group second | Positive/negative semantic token | Signed alpha shown. |
| Provider/deep/quick | `src/pages/ReportViewerPage.tsx:381-386` | Metadata rail | `MetadataList [A:MetadataList]` | Model group | Truncate model IDs | Provider and model IDs shown or `—`. |
| Runtime duration | `src/pages/ReportViewerPage.tsx:388-389` | Metadata rail | `MetadataList [A:MetadataList]` | Runtime group | Icon removed; label retained | Duration shown. |
| Completed time | `src/pages/ReportViewerPage.tsx:390-391` | Metadata rail | `Timestamp [A:Timestamp]` | Runtime group | Wrap | Completed timestamp shown. |
| LLM/tool calls | `src/pages/ReportViewerPage.tsx:393-396` | Metadata rail | `MetadataList [A:MetadataList]` | Usage group | Compact | LLM and tool counts shown. |
| Tokens in/out | `src/pages/ReportViewerPage.tsx:397-399` | Metadata rail | `MetadataList [A:MetadataList]` | Usage group | Compact | Input/output tokens shown. |
| Cost | `src/pages/ReportViewerPage.tsx:400-401` | Metadata rail | `MetadataList [A:MetadataList]` | Usage group last | Compact | Cost shown. |
| Team grouped sidebar | `src/pages/ReportViewerPage.tsx:404-445` | Outline navigation | `Outline [A:Outline]` | Left rail | Collapses to top drawer on mobile | Groups/items/empty state preserved. |
| Active item button | `src/pages/ReportViewerPage.tsx:420-435` | Outline navigation | `Outline [A:Outline]` | Item rows | Active indicator track | Clicking updates active key. |
| Content section header | `src/pages/ReportViewerPage.tsx:449-457` | Document body | `Section [A:Section]` | Above body | Sticky under mobile outline | Team and label shown. |
| Final decision recommendation card | `src/pages/ReportViewerPage.tsx:467-469` | Recommendation summary | `Card [A:Card]` | Before final decision markdown | Full-width; subsections stack | Card appears only for final decision and card data. |
| Markdown body | `src/pages/ReportViewerPage.tsx:465-471` | Document body | `Markdown [A:Markdown]` or current renderer | Main content | Readable width; scroll body | Markdown content shown. |
| No content fallback | `src/pages/ReportViewerPage.tsx:472-474` | Document body empty | `EmptyState [A:EmptyState]` | Body | Centered | No content text preserved. |
| Footer report identity | `src/pages/ReportViewerPage.tsx:480-490` | Document footer | `MetadataList [A:MetadataList]` | Footer bottom | Hidden behind details on mobile if space constrained | Saved analysis and job prefix shown. |
| Recommendation card schema | `src/components/report/RecommendationCard.tsx:52-70` | Recommendation summary | `Card [A:Card]` | Final decision first block | Internal sections stack | All card fields below have slots. |
| PriceLevelBar SVG | `src/components/report/RecommendationCard.tsx:128-174` | Recommendation price levels | Custom SVG inside `Card [A:Card]` | After executive summary | Legend wraps 2/3/4 columns | Marks/labels/prices preserved with token colours. |
| Recommendation details | `src/components/report/RecommendationCard.tsx:188-317` | Recommendation summary | `Card [A:Card]`, `Table [A:Table]`, `List [A:List]`, `Badge [A:Badge]` | Header, metrics, TL;DR, levels, tranches, catalysts/risks, stop/hedge | Two-column sections collapse to one | Rating/action/horizon/PT/metrics/summary/levels/tranches/catalysts/risks/stop/hedge visible when present. |

### DigestPage inventory — 38 rows

| Thing | Current file:line | New section | Astryx component | Position/order | Density/responsive rule | Survival assertion |
|---|---|---|---|---|---|---|
| Video ticker tag fields | `src/pages/DigestPage.tsx:9-16` | Video row tickers | `Badge [A:Badge]` | Under bullets | Wrap chips | Ticker, stance, held, matched symbol, verification metadata retained. |
| Video report fields | `src/pages/DigestPage.tsx:18-28` | Video row summary | `List [A:List]` | Under title | Bullets wrap | Status, partial, bullets, stance retained. |
| Video item fields | `src/pages/DigestPage.tsx:30-40` | Video rows | `Card [A:Card]` or `Table [A:Table]` row | Per-video item | Cards two columns desktop, one mobile | Title/channel/date/report/tickers/wallet/freshness retained. |
| Analyst rolling view fields | `src/pages/DigestPage.tsx:42-47` | Analyst section | `List [A:List]` | After video section | One column; summary wraps | Channel, window, updated, summary retained. |
| Dataroma fields | `src/pages/DigestPage.tsx:49-57` | Dataroma section | `List [A:List]` | After analysts | One column; source link at end | Investor, summary, URL, dates, lag retained. |
| Pull result fields | `src/pages/DigestPage.tsx:59-65` | Refresh feedback | `Banner [A:Banner]` | Under header | Full-width | Job, status, sources, counts, errors retained. |
| Stance chip mapping | `src/pages/DigestPage.tsx:69-75` | Video row tickers | `Badge [A:Badge]` | Ticker chip | Semantic colours only | Bullish/bearish/mixed/neutral variants preserved. |
| Relative time helper | `src/pages/DigestPage.tsx:77-85` | Timestamps | `Timestamp [A:Timestamp]` | Published/updated fields | Relative text allowed | Relative labels remain. |
| Held wallet badge | `src/pages/DigestPage.tsx:89-104` | Video row tickers | `Badge [A:Badge]` | Inside ticker badge | Inline, no star glyph as icon in final; use text `Wallet` | Wallet matched symbol visible. |
| External YouTube link fallback | `src/pages/DigestPage.tsx:111-122` | Video media | `Link [A:Link]` | Media slot | Full width link if no ID | Link opens video URL. |
| Embedded iframe playing state | `src/pages/DigestPage.tsx:125-136` | Video media | `Card [A:Card]` media slot | Replaces thumbnail after play | Aspect ratio retained | iframe title/allowFullScreen preserved. |
| Thumbnail play button aria | `src/pages/DigestPage.tsx:139-165` | Video media | `Button [A:Button]` or `IconButton [A:IconButton]` | Media slot | Aspect ratio; no layout shift | `aria-label="Play: ..."` preserved. |
| Video card container | `src/pages/DigestPage.tsx:169-225` | Per-video reports | `Card [A:Card]` | Grid row | 2 columns desktop, 1 mobile | `data-testid="video-card"` equivalent item remains. |
| Video title/channel/published | `src/pages/DigestPage.tsx:177-184` | Video card header | `Heading [A:Heading]` + `Timestamp [A:Timestamp]` | Above summary | Title two lines; channel truncates | Title/channel/relative time visible. |
| Wallet relevance badge | `src/pages/DigestPage.tsx:185-189` | Video card header | `Badge [A:Badge]` | Header right | Wrap below title on mobile | Wallet badge visible. |
| Summary error state | `src/pages/DigestPage.tsx:192-196` | Video card summary | `Banner [A:Banner]` | Summary slot | Compact inline alert | Test `summary-error` survives. |
| Bullets list | `src/pages/DigestPage.tsx:197-205` | Video card summary | `List [A:List]` | Summary slot | Bullets wrap | Bullets render in order. |
| Partial badge | `src/pages/DigestPage.tsx:208-215` | Video card metadata | `Badge [A:Badge]` | After bullets | Inline | Test `partial-badge` survives. |
| Tickers row | `src/pages/DigestPage.tsx:217-223` | Video card metadata | `List [A:List]` + `Badge [A:Badge]` | Card footer | Wrap chips | Test `tickers-row` survives. |
| Videos state array | `src/pages/DigestPage.tsx:231` | Data source | `Table [A:Table]`/`Card [A:Card]` | First section | No direct UI | Items populate Per-video reports. |
| Analysts state array | `src/pages/DigestPage.tsx:232` | Data source | `List [A:List]` | Second section | No direct UI | Items populate Analyst rolling views. |
| Dataroma state array | `src/pages/DigestPage.tsx:233` | Data source | `List [A:List]` | Third section | No direct UI | Items populate Dataroma aggregates. |
| Loading state | `src/pages/DigestPage.tsx:234,418-422` | Page body | `Spinner [A:Spinner]` or `Skeleton [A:Skeleton]` | Body before sections | Skeleton rows preferred | Loading digest text visible. |
| Local-only state/reason | `src/pages/DigestPage.tsx:236-238,333-354` | Page unavailable | `EmptyState [A:EmptyState]` | Full page | Centered | Test `local-only-message` survives. |
| Wallet filter state/action | `src/pages/DigestPage.tsx:239,285-289,365-377` | Toolbar filters | `Switch [A:Switch]` or `SegmentedControl [A:SegmentedControl]` | Header right first | Moves below title on mobile | `aria-pressed`/wallet query preserved. |
| Pull now state/action | `src/pages/DigestPage.tsx:240-242,291-331,379-390` | Toolbar actions | `Button [A:Button]` | Header right second | Full-width on mobile | POST, polling, disabled state, labels preserved. |
| Refresh 409 error | `src/pages/DigestPage.tsx:300-303,395-403` | Refresh feedback | `Banner [A:Banner]` | Under header | Full-width alert | Test `pull-error` survives. |
| Refresh unavailable error | `src/pages/DigestPage.tsx:304-307,395-403` | Refresh feedback | `Banner [A:Banner]` | Under header | Full-width alert | Reason displayed. |
| Refresh done counts | `src/pages/DigestPage.tsx:406-414` | Refresh feedback | `Banner [A:Banner]` | Under header after error slot | Full-width success | Test `pull-counts` survives. |
| Page heading | `src/pages/DigestPage.tsx:356-363` | Page header | `Heading [A:Heading]` | Header left | Wrap actions below | Analyst Digest heading remains. |
| No video reports state | `src/pages/DigestPage.tsx:425-439` | Per-video reports | `EmptyState [A:EmptyState]` | Section body | Full section width | Text `No video reports yet.` preserved. |
| Wallet-only section marker | `src/pages/DigestPage.tsx:427-430` | Per-video heading | `Badge [A:Badge]` | Heading suffix | Inline | Marker appears when filter active. |
| Analyst empty state | `src/pages/DigestPage.tsx:442-467` | Analyst rolling views | `EmptyState [A:EmptyState]` | Section body | Full section width | Text `No analyst summaries yet.` preserved. |
| Analyst card fields | `src/pages/DigestPage.tsx:451-464` | Analyst rolling views | `Card [A:Card]` or `List [A:List]` | Rows in section | One column | Channel/window/updated/summary visible. |
| Dataroma empty state | `src/pages/DigestPage.tsx:470-515` | Dataroma aggregates | `EmptyState [A:EmptyState]` | Section body | Full section width | Text `No Dataroma data yet.` preserved. |
| Dataroma investor/summary | `src/pages/DigestPage.tsx:479-510` | Dataroma aggregates | `List [A:List]` | Rows in section | Summary wraps | Investor and summary visible. |
| Dataroma lag note | `src/pages/DigestPage.tsx:488-495` | Dataroma aggregates | `Badge [A:Badge]` | Row right | Wrap before source link | Test `lag-note` survives. |
| Dataroma source link | `src/pages/DigestPage.tsx:496-506` | Dataroma aggregates | `Link [A:Link]` | Row right after lag | Moves to row footer on mobile | Test `dataroma-citation` href survives. |
| VideoEmbed component (folded in) | `src/components/digest/DigestVideoEmbed.tsx:1-63` | Video media slot | `Link [A:Link]` (URL fallback); native `<button>` for thumbnail overlay (no astryx component maps to a full-area clickable overlay); `Card [A:Card]` media slot in VideoCard | Thumbnail renders before play; iframe renders after click | Aspect ratio retained | `data-testid="video-embed"` survives; `<img src>` contains `video_id`; test `renders video embed thumbnail with src containing the video_id` passes. |
| Test-proven behavior fixtures | `src/pages/__tests__/DigestPage.test.tsx:148-397` | Regression contract | `Section [A:Section]` | Applies across page | Tests remain read-only | Existing behavior tests continue to pass. |

### PortfolioPage inventory — 62 rows

| Thing | Current file:line | New section | Astryx component | Position/order | Density/responsive rule | Survival assertion |
|---|---|---|---|---|---|---|
| Position identity fields | `src/pages/PortfolioPage.tsx:22-42` | Holdings table | `Table [A:Table]` | Row primary columns | Name truncates; symbol secondary | Symbol/name/class/exchange/ISIN/key/subcategory retained. |
| Position numeric fields | `src/pages/PortfolioPage.tsx:24-31,36-38` | Holdings table | `Table [A:Table]` | Quantity/cost/value/weight/P&L columns | Numeric columns right-aligned; hide least-critical columns on mobile behind details | All numeric fields displayed or in expansion. |
| Allocation slices | `src/pages/PortfolioPage.tsx:44-68` | Allocation summary | `Card [A:Card]` + chart custom renderer | Before holdings | Chart stacks above legend mobile | Asset/sector/subcategory labels, values, weights, colours retained. |
| Subcategory taxonomy | `src/pages/PortfolioPage.tsx:70-77` | Bucket manager | `Table [A:Table]` | Manage panel list | One row per bucket | id/label/color/order/seed/deletable retained. |
| Portfolio summary fields | `src/pages/PortfolioPage.tsx:79-89` | NAV summary | `MetadataList [A:MetadataList]` | Header summary strip | Wrap into two lines | Reconciled/account/as-of/nav/positions/allocation retained. |
| Refresh status fields | `src/pages/PortfolioPage.tsx:91-94` | Refresh feedback | `Banner [A:Banner]` | Under header | Full width | status/error retained. |
| AllocationPie total | `src/pages/PortfolioPage.tsx:106-117` | Allocation summary | `Card [A:Card]` | Chart center | Chart full width mobile | Total label remains. |
| Allocation legend rows | `src/pages/PortfolioPage.tsx:123-141` | Allocation summary | `Table [A:Table]` | Left of chart | Moves below chart mobile | Category name and percent retained. |
| Donut chart slices | `src/pages/PortfolioPage.tsx:145-176` | Allocation summary | Custom chart inside `Card [A:Card]` | Right of legend | Full width with fixed height | Slice values/tooltips retained; backend `color_hex` allowed. |
| Sort state and keys | `src/pages/PortfolioPage.tsx:205-252` | Holdings table | `Table [A:Table]` | Header controls | Sort controls remain accessible | Sort aria-label and asc/desc/none cycle preserved. |
| Lot grouping | `src/pages/PortfolioPage.tsx:256-278` | Position detail lots | `Table [A:Table]` | Expanded row detail | Horizontally scroll if needed | Same-day weighted average rows retained. |
| Sparkline fetch parameters | `src/pages/PortfolioPage.tsx:291-321` | Position detail chart | Custom chart inside `Card [A:Card]` | Expanded row left | Chart before details mobile | Ticker/from/ISIN query preserved. |
| Full chart link | `src/pages/PortfolioPage.tsx:323-334` | Position detail chart | `Link [A:Link]` | Sparkline header/right | Moves below chart title mobile | Yahoo Finance URL preserved. |
| Sparkline loading state | `src/pages/PortfolioPage.tsx:336-341` | Position detail chart | `Skeleton [A:Skeleton]` or `Spinner [A:Spinner]` | Chart slot | Fixed height | Test `sparkline-loading` survives. |
| Sparkline empty state | `src/pages/PortfolioPage.tsx:342-347` | Position detail chart | `EmptyState [A:EmptyState]` | Chart slot | Link stays visible | Test `sparkline-empty` survives. |
| Sparkline performance values | `src/pages/PortfolioPage.tsx:349-369` | Position detail chart | `MetadataList [A:MetadataList]` | Chart header | Wrap metrics | 6M change and last close retained. |
| Sparkline axes/tooltips/buy lines | `src/pages/PortfolioPage.tsx:370-385` | Position detail chart | Custom chart inside `Card [A:Card]` | Chart body | Responsive width | Price history and buy reference lines retained. |
| Page cache | `src/pages/PortfolioPage.tsx:391-405` | Runtime behavior | `Section [A:Section]` | Nonvisual contract | No layout impact | Return-to-tab stale-while-revalidate behavior preserved. |
| Portfolio loading/error state | `src/pages/PortfolioPage.tsx:411-419,791-801` | Page body | `Skeleton [A:Skeleton]`, `Banner [A:Banner]` | Body before content | Full-width | Loading and failed portfolio states visible. |
| Refresh availability | `src/pages/PortfolioPage.tsx:415-419,483-490` | Header action | `Button [A:Button]` + `Tooltip [A:Tooltip]` | Header actions | Tooltip supplies reason; disabled button visible | Availability and reason fetched/displayed. |
| Expanded row state | `src/pages/PortfolioPage.tsx:420-421,523-533` | Holdings table | `Collapsible [A:Collapsible]` | Per holding | Expansion opens below row | Detail row toggles. |
| Collapsed subcategory state | `src/pages/PortfolioPage.tsx:423-424,535-542` | Holdings groups | `Collapsible [A:Collapsible]` | Per group header | Group collapse button visible | Section headers collapse/expand. |
| Sticky header measurement | `src/pages/PortfolioPage.tsx:425-438` | Holdings table | `Table [A:Table]` | Header mechanics | Use component sticky/pinned support; no magic pixel constants except measured offset | Header offset remains correct. |
| Taxonomy fetch/order | `src/pages/PortfolioPage.tsx:439-480` | Bucket manager and groups | `Table [A:Table]` | Source for groups/options | No direct UI | Group order follows taxonomy. |
| Assign subcategory state/action | `src/pages/PortfolioPage.tsx:442-445,544-563` | Position detail assignment | `Selector [A:Selector]` + `FieldStatus [A:FieldStatus]` | Expanded row detail | Wrap below first-bought metrics | PUT endpoint and saving/error states retained. |
| Manage panel state | `src/pages/PortfolioPage.tsx:447-452,695-767` | Bucket manager | `Collapsible [A:Collapsible]` + `Dialog [A:Dialog]` if narrow | Under header | Inline panel desktop; dialog/drawer mobile | Show/hide, edit, add, errors retained. |
| Create bucket action | `src/pages/PortfolioPage.tsx:566-583,743-764` | Bucket manager create row | `TextInput [A:TextInput]`, native colour input, `Button [A:Button]` | After bucket list | Inputs stack under 480px | POST and duplicate/create errors preserved. |
| Update bucket action | `src/pages/PortfolioPage.tsx:585-602,704-718` | Bucket manager edit row | `TextInput [A:TextInput]`, native colour input, `Button [A:Button]` | Inline editing row | Save/cancel wrap | PATCH and duplicate/update errors preserved. |
| Delete bucket action | `src/pages/PortfolioPage.tsx:604-619,728-737` | Bucket manager edit row | `Button [A:Button]` | Row end | Destructive action moves to overflow on mobile | Confirm and protected state preserved. |
| Positions sorting/grouping | `src/pages/PortfolioPage.tsx:621-650` | Holdings table | `Table [A:Table]` | Table data order | No visual change | Sort and group order preserved. |
| Pie data fallback | `src/pages/PortfolioPage.tsx:652-665` | Allocation summary | `Card [A:Card]` | Before holdings | Heading identifies source | Subcategory > sector > asset fallback preserved. |
| Page header | `src/pages/PortfolioPage.tsx:667-693` | Page header | `Heading [A:Heading]`, `Button [A:Button]` | Top | Actions wrap below title | Portfolio title, last pulled, manage, refresh retained. |
| Manage buckets toggle | `src/pages/PortfolioPage.tsx:675-682` | Header actions | `Button [A:Button]` | First action | Full width mobile | Label toggles Done/Manage buckets. |
| Refresh from IBKR button | `src/pages/PortfolioPage.tsx:683-691` | Header actions | `Button [A:Button]` | Second action | Full width mobile | Disabled/title/loading label retained. |
| Taxonomy colour swatch | `src/pages/PortfolioPage.tsx:700-703` | Bucket manager | `Badge [A:Badge]` or custom swatch inside `Table [A:Table]` | First cell | Backend `color_hex` exempt | Swatch colour matches payload. |
| Bucket edit fields | `src/pages/PortfolioPage.tsx:704-718` | Bucket manager | `Field [A:Field]` + `TextInput [A:TextInput]` | Inline row | Stack mobile | Label and colour editable. |
| Bucket read row | `src/pages/PortfolioPage.tsx:720-737` | Bucket manager | `Table [A:Table]` | List row | Actions right/overflow | Label, edit, delete/protected visible. |
| Manage error | `src/pages/PortfolioPage.tsx:765` | Bucket manager | `Banner [A:Banner]` | Panel footer | Full width | Error text visible. |
| NAV summary strip | `src/pages/PortfolioPage.tsx:769-782` | NAV summary | `MetadataList [A:MetadataList]` + `Badge [A:Badge]` | Below header | Wrap | NAV, basis, as-of, count, reconciled retained. |
| Refresh error | `src/pages/PortfolioPage.tsx:785-789` | Feedback | `Banner [A:Banner]` | Under summary | Full width | Refresh failed text preserved. |
| Empty portfolio state | `src/pages/PortfolioPage.tsx:803-810` | Empty body | `EmptyState [A:EmptyState]` | Body center | Centered | No positions message retained. |
| Allocation chart placement | `src/pages/PortfolioPage.tsx:812-815` | Allocation summary | `Card [A:Card]` | First content block | Above holdings | Chart appears when pie data exists. |
| Unreconciled warning | `src/pages/PortfolioPage.tsx:817-822` | Feedback | `Banner [A:Banner]` | Before holdings table | Full width | Warning includes as-of date. |
| Holdings table headers | `src/pages/PortfolioPage.tsx:824-838` | Holdings table | `Table [A:Table]` | Header row | Horizontal scroll below 1024px; key columns pinned | All columns preserved. |
| Subcategory group header | `src/pages/PortfolioPage.tsx:846-875` | Holdings table groups | `Collapsible [A:Collapsible]` + `Table [A:Table]` group row | Before each group | Sticky group header; no dark utility | Label/count/value/weight/chevron retained. |
| Row expansion toggle aria | `src/pages/PortfolioPage.tsx:884-895` | Holdings table row | `IconButton [A:IconButton]` | First column | Hit target stays accessible | `aria-label` preserved. |
| Holding name/symbol | `src/pages/PortfolioPage.tsx:897-902` | Holdings table row | `Table [A:Table]` | Instrument column | Name truncates; symbol secondary | Name and symbol visible. |
| Holding class/quantity/cost/value | `src/pages/PortfolioPage.tsx:903-910` | Holdings table row | `Table [A:Table]` | Class, Qty, Avg Cost, Value | Hide lower priority behind detail on mobile | Values visible or in detail. |
| Value basis token | `src/pages/PortfolioPage.tsx:911-920` | Holdings table row | `Badge [A:Badge]` | Basis column | Tooltip explains M/C in final implementation | M/C status visible. |
| Weight and realized P&L | `src/pages/PortfolioPage.tsx:922-928` | Holdings table row | `Table [A:Table]` | Weight, YTD P&L | Positive/negative semantic token | Signed P&L visible. |
| Analyse action | `src/pages/PortfolioPage.tsx:929-937` | Holdings table row action | `Button [A:Button]` | Last column | Moves to row overflow/mobile detail | Navigates to setup ticker prefill; unverified title preserved. |
| Detail row layout | `src/pages/PortfolioPage.tsx:941-1043` | Holding detail | `Collapsible [A:Collapsible]` | Under row | Chart first, details second; stack mobile | Test detail row survives. |
| First bought | `src/pages/PortfolioPage.tsx:957-961` | Holding detail metadata | `Timestamp [A:Timestamp]` | Detail right top | Inline wrap | First bought displayed or `—`. |
| Unrealized P&L | `src/pages/PortfolioPage.tsx:962-970` | Holding detail metadata | `MetadataList [A:MetadataList]` | Detail right top | Positive/negative semantic token | P&L or cost-basis fallback shown. |
| Subcategory selector | `src/pages/PortfolioPage.tsx:974-994` | Holding detail assignment | `Selector [A:Selector]` + `FieldStatus [A:FieldStatus]` | After metadata | Wrap | Current bucket, saving, assignment error retained. |
| No lot detail | `src/pages/PortfolioPage.tsx:997-999` | Holding detail lots | `EmptyState [A:EmptyState]` | Lot section | Compact | No lot detail text preserved. |
| Lot detail table | `src/pages/PortfolioPage.tsx:1000-1039` | Holding detail lots | `Table [A:Table]` | After assignment | Horizontal scroll if needed | Date/Qty/Avg Price/Cost rows and totals retained. |

## Backend data cross-check result

- SetupPage uses only `/api/config/models`, `/api/config/defaults`, and POST `/api/analysis` fields available in `router_config.py:61-89`, `router_analysis.py:15-23`, and `src/types.ts:105-118`.
- DashboardPage uses only SSE event state in `src/types.ts:72-103` and cancel endpoint `router_analysis.py:26-30`.
- ReportViewerPage uses `/api/reports/by-key/{ticker}/{trade_date}` and `/api/reports/{run_id}/card` shapes from `router_reports.py:51-158`.
- DigestPage uses `/api/digest/videos`, `/api/digest/analysts`, `/api/digest/dataroma`, and refresh responses from `router_digest.py:30-130,380-446`.
- PortfolioPage uses `/api/portfolio`, refresh, history, subcategories, assignment, create/update/delete endpoints from `router_portfolio.py:41-301`.
- No inventory row requires a backend field that these routers do not already return.
