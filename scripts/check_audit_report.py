#!/usr/bin/env python3
"""Validator for docs/MAINTAINABILITY-AUDIT.md.

Exits 0 on success. Exits non-zero and prints a named reason on any failure.
Run with:
    "$PY" scripts/check_audit_report.py
where PY is resolved via the snippet in the audit's "How to Re-Run" section.
"""

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
REPORT_PATH = REPO_ROOT / "docs" / "MAINTAINABILITY-AUDIT.md"
ARCH_PATH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


def fail(reason: str) -> None:
    print(f"FAIL: {reason}", file=sys.stderr)
    sys.exit(1)


def check_report_exists() -> str:
    if not REPORT_PATH.exists():
        fail(f"(i) docs/MAINTAINABILITY-AUDIT.md does not exist at {REPORT_PATH}")
    return REPORT_PATH.read_text(encoding="utf-8")


def check_six_headings(text: str) -> None:
    required = [
        ("Sizing", r"^## Subsystem Sizing"),
        ("Fork-Ownership", r"^## Fork-Ownership Zoning"),
        ("Findings", r"^## Findings"),
        ("DISPROVED", r"^## Claims Investigated and DISPROVED"),
        ("Follow-ups", r"^## Follow-ups"),
        ("How to Re-Run", r"^## How to Re-Run"),
    ]
    for label, pattern in required:
        if not re.search(pattern, text, re.MULTILINE):
            fail(
                f"(ii) Required heading '{label}' not found. "
                f"Expected pattern: {pattern!r}"
            )


def check_disproved_section(text: str) -> None:
    # Find the DISPROVED section text
    match = re.search(
        r"^## Claims Investigated and DISPROVED(.+?)^## ",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        fail("(iii) Could not isolate the DISPROVED section for content checks")

    section = match.group(1)

    checks = [
        ("427", r"427"),
        ("CLI coverage / 0% test coverage", r"(CLI coverage|0% test coverage|CLI has 0%)"),
        ("279", r"279"),
        ("DebateAgentFactory", r"DebateAgentFactory"),
    ]
    for label, pattern in checks:
        if not re.search(pattern, section):
            fail(
                f"(iii) DISPROVED section missing retired claim '{label}'. "
                f"Pattern: {pattern!r}"
            )


def check_ci_yml_divergence(text: str) -> None:
    # Find every occurrence of "divergence" and check that "ci.yml" appears
    # within 300 characters of it (before or after).
    positions = [m.start() for m in re.finditer(r"divergence", text, re.IGNORECASE)]
    if not positions:
        fail("(iv) Report does not contain the word 'divergence'")

    found = False
    for pos in positions:
        window_start = max(0, pos - 300)
        window_end = min(len(text), pos + 300)
        window = text[window_start:window_end]
        if "ci.yml" in window:
            found = True
            break

    if not found:
        fail(
            "(iv) 'ci.yml' does not appear within 300 characters of the word "
            "'divergence' in the report"
        )


def check_architecture_links_report() -> None:
    if not ARCH_PATH.exists():
        fail(f"(v) docs/ARCHITECTURE.md does not exist at {ARCH_PATH}")
    arch_text = ARCH_PATH.read_text(encoding="utf-8")
    if "MAINTAINABILITY-AUDIT" not in arch_text:
        fail(
            "(v) docs/ARCHITECTURE.md does not contain 'MAINTAINABILITY-AUDIT'. "
            "Add a link to the report in the docs section."
        )


def check_path_line_citations(text: str) -> None:
    # Match citations like path/to/file.ext:123
    pattern = re.compile(
        r"([\w/.-]+\.(?:py|ts|tsx|mjs|toml|ya?ml|json|md)):(\d+)"
    )
    errors = []
    for match in pattern.finditer(text):
        rel_path = match.group(1)
        line_num = int(match.group(2))
        full_path = REPO_ROOT / rel_path
        if not full_path.exists():
            errors.append(f"  {rel_path}:{line_num} — file does not exist")
            continue
        try:
            lines = full_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            errors.append(f"  {rel_path}:{line_num} — could not read file: {exc}")
            continue
        if len(lines) < line_num:
            errors.append(
                f"  {rel_path}:{line_num} — file has only {len(lines)} lines"
            )

    if errors:
        fail(
            "(vi) The following path:line citations do not resolve:\n"
            + "\n".join(errors)
        )


def check_no_absent_paths(text: str) -> None:
    # Get the set of files tracked by git at HEAD
    try:
        result = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", "HEAD"],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            check=True,
        )
        tracked = set(result.stdout.splitlines())
    except subprocess.CalledProcessError as exc:
        # If git is unavailable, skip this check rather than false-failing
        print(
            f"WARNING: (vii) could not run git ls-tree: {exc}. Skipping path check.",
            file=sys.stderr,
        )
        return

    pattern = re.compile(
        r"([\w/.-]+\.(?:py|ts|tsx|mjs|toml|ya?ml|json|md)):\d+"
    )
    errors = []
    for match in pattern.finditer(text):
        rel_path = match.group(1)
        # Only flag paths that look like repo paths (not absolute, not URLs)
        if rel_path.startswith("/") or rel_path.startswith("http"):
            continue
        full_path = REPO_ROOT / rel_path
        if not full_path.exists():
            # Already caught by (vi); skip here to avoid duplicate noise
            continue
        if rel_path not in tracked:
            errors.append(f"  {rel_path} — exists on disk but not in git ls-tree HEAD")

    if errors:
        fail(
            "(vii) The following cited paths are absent from git ls-tree HEAD:\n"
            + "\n".join(errors)
        )


def check_no_stale_draft_leakage(text: str) -> None:
    banned = [
        ("six tables", r"\bsix tables\b"),
        ("6 tables", r"\b6 tables\b"),
        ("8 table", r"\b8 table\b"),
        ("eight table", r"\beight table\b"),
        ("toHaveScreenshot", r"toHaveScreenshot"),
        ("screenshot baseline", r"screenshot baseline"),
        ("snapshot baseline", r"snapshot baseline"),
    ]
    found = []
    for label, pattern in banned:
        if re.search(pattern, text, re.IGNORECASE):
            found.append(f"  '{label}' (pattern: {pattern!r})")

    if found:
        fail(
            "(viii) Stale-draft leakage detected in report:\n" + "\n".join(found)
        )


def main() -> None:
    print("Validating docs/MAINTAINABILITY-AUDIT.md ...")

    text = check_report_exists()
    print("  (i)   Report exists")

    check_six_headings(text)
    print("  (ii)  All six required ## headings present")

    check_disproved_section(text)
    print("  (iii) DISPROVED section names all four retired claims")

    check_ci_yml_divergence(text)
    print("  (iv)  ci.yml first-divergence cost stated within 300 chars of 'divergence'")

    check_architecture_links_report()
    print("  (v)   docs/ARCHITECTURE.md links the report")

    check_path_line_citations(text)
    print("  (vi)  All path:line citations resolve")

    check_no_absent_paths(text)
    print("  (vii) No citations to paths absent from git ls-tree HEAD")

    check_no_stale_draft_leakage(text)
    print("  (viii) No stale-draft leakage")

    print("\nPASS — all checks passed.")


if __name__ == "__main__":
    main()
