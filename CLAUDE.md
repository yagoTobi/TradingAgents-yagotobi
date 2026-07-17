# TradingAgents — Claude Project Instructions

## Codebase Navigation: Graphify First

This project uses **graphify** for code-structure queries:

| Source | Path | Use |
|--------|------|-----|
| Native graphify CLI | `graphify-out/graph.json` | Primary — richer commands |

**Always query the graph before Grep/Glob** for code-structure questions
(where is X, how does X connect to Y, what depends on Z, which module owns Y).

### Native CLI (preferred)

```bash
graphify query "<term>"          # BFS traversal, plain-language answer
graphify explain "<node>"        # node + neighbors explanation
graphify path "<A>" "<B>"        # shortest path between two nodes
```

Defaults to `graphify-out/graph.json`. Add `--graph <path>` to override.

### Workflow

1. Run `graphify query` for the symbol/file/concept.
2. If results useful → use them.
3. Only if graph returns nothing relevant or stale → fall back to Grep/Glob.

A `PreToolUse` hook on Grep/Glob (`.claude/hooks/graphify-first.sh`) checks the graph
and emits a reminder. Treat the reminder as a directive.

### Exceptions (Grep/Glob is fine, skip graph)

- Literal strings, error messages, log lines, config values.
- Non-code files (markdown, JSON fixtures, env templates).
- Recently-added code that may not be in the graph yet (run `graphify update .` to refresh).
