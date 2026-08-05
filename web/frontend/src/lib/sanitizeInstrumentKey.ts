/**
 * Instrument-key sanitizer.
 *
 * Mirrors the intent of Python `safe_ticker_component()` in
 * tradingagents/dataflows/utils.py, adapted for the two formats this
 * codebase produces via `ledger_store.make_instrument_key`:
 *
 *   • ISIN  — 12 alphanumeric chars, e.g. "US0378331005"
 *   • SYM   — "SYM:" prefix + ticker chars, e.g. "SYM:AAPL", "SYM:BRK.B"
 *
 * Allowed chars: A–Z a–z 0–9 . - _ ^ = + :
 * The colon is permitted for the SYM: prefix; it cannot traverse directories.
 *
 * Rejected unconditionally:
 *   • path separators  /  \
 *   • whitespace, null bytes, shell metacharacters
 *   • dot-only values  .  ..  (directory traversal when joined into a path)
 *   • empty string, non-string, length > 40 chars
 *
 * The return value is safe to:
 *   • Use as a JavaScript === lookup key against position.instrument_key
 *   • Interpolate as a URL path segment or query-string parameter
 *
 * It must NOT be interpolated into a filesystem path or SQL string without
 * further validation at the call site.
 */

const INSTRUMENT_KEY_RE = /^[A-Za-z0-9._\-\^=+:]+$/

/**
 * Returns the sanitized key unchanged when valid, or null when rejected.
 * Never throws.
 */
export function sanitizeInstrumentKey(value: string | null | undefined): string | null {
  if (value == null || typeof value !== 'string' || value.length === 0) return null
  if (value.length > 40) return null
  if (!INSTRUMENT_KEY_RE.test(value)) return null
  // Dot-only values (e.g. '.', '..') traverse directory paths when joined
  if (/^\.+$/.test(value)) return null
  return value
}
