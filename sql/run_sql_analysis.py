"""
Execute every query in the sql/ directory against the project database.

Each .sql file is a sequence of named queries introduced by a header comment:

    -- name: churn_by_contract
    -- question: Which contract type leaks customers?
    SELECT ...;

This runner parses those headers, executes each query, exports the result to
outputs/tables/, and assembles outputs/sql_analysis_report.md so the SQL findings are
readable on GitHub without anyone needing to install a database.

Queries that depend on model output (04_retention_priority.sql joins `customer_scores`)
are reported as SKIPPED rather than crashing the run if the scoring stage has not run yet.

Run:  python sql/run_sql_analysis.py
Out:  outputs/tables/sql_*.csv
      outputs/sql_analysis_report.md
"""

from __future__ import annotations

import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import DATABASE, OUTPUTS_DIR, SQL_DIR, TABLES_DIR, ensure_dirs  # noqa: E402
from utils import banner, get_logger, save_table, update_metrics  # noqa: E402

LOG = get_logger("sql_analysis")

HEADER_RE = re.compile(r"^--\s*name:\s*(?P<name>\S+)\s*$", re.MULTILINE)
QUESTION_RE = re.compile(r"^--\s*question:\s*(?P<question>.+?)\s*$", re.MULTILINE)

# Rows shown per query in the markdown report. Full results always go to CSV.
PREVIEW_ROWS = 12


@dataclass
class Query:
    file: str
    name: str
    question: str
    sql: str


def parse_sql_file(path: Path) -> list[Query]:
    """Split a .sql file into its named queries."""
    text = path.read_text(encoding="utf-8")
    matches = list(HEADER_RE.finditer(text))
    queries: list[Query] = []

    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[start:end]

        question_match = QUESTION_RE.search(block)
        question = question_match.group("question") if question_match else ""

        # Strip the leading comment lines, keep the statement, drop the trailing semicolon.
        body_lines = [
            line for line in block.splitlines()
            if not line.strip().startswith("--") or "SELECT" in line.upper()
        ]
        sql = "\n".join(body_lines).strip()
        # Remove any trailing comment-only tail and the statement terminator.
        sql = sql.rstrip().rstrip(";").strip()

        if not sql:
            LOG.warning("%s: query '%s' has no statement body", path.name, match.group("name"))
            continue

        queries.append(Query(path.name, match.group("name"), question, sql))

    return queries


def missing_table(error: Exception) -> str | None:
    """Return the table name if the error is a missing-table error, else None."""
    message = str(error)
    found = re.search(r"no such table:\s*(\S+)", message)
    return found.group(1) if found else None


def run_all() -> tuple[list[tuple[Query, pd.DataFrame]], list[tuple[Query, str]]]:
    """Execute every query, returning successes and skips."""
    if not DATABASE.exists():
        raise FileNotFoundError(
            f"{DATABASE} not found. Run `python src/build_database.py` first."
        )

    sql_files = sorted(p for p in SQL_DIR.glob("*.sql"))
    if not sql_files:
        raise FileNotFoundError(f"No .sql files found in {SQL_DIR}")

    results: list[tuple[Query, pd.DataFrame]] = []
    skipped: list[tuple[Query, str]] = []

    with sqlite3.connect(DATABASE) as conn:
        for path in sql_files:
            queries = parse_sql_file(path)
            LOG.info("%s: %d queries", path.name, len(queries))

            for query in queries:
                try:
                    frame = pd.read_sql_query(query.sql, conn)
                except Exception as exc:  # noqa: BLE001 - report and continue
                    table = missing_table(exc)
                    if table:
                        reason = (
                            f"requires table `{table}`, which is created by the scoring "
                            f"stage - run `python src/run_all.py`"
                        )
                        LOG.warning("  SKIP %-34s %s", query.name, reason)
                        skipped.append((query, reason))
                    else:
                        LOG.error("  FAIL %-34s %s", query.name, exc)
                        skipped.append((query, f"SQL error: {exc}"))
                    continue

                stem = f"sql_{path.stem.split('_')[0]}_{query.name}"
                save_table(frame, stem)
                LOG.info("  ok   %-34s %d rows", query.name, len(frame))
                results.append((query, frame))

    return results, skipped


def frame_to_markdown(frame: pd.DataFrame, limit: int = PREVIEW_ROWS) -> list[str]:
    """Render a result frame as a GitHub markdown table."""
    preview = frame.head(limit)
    if preview.empty:
        return ["_Query returned no rows._", ""]

    def fmt(value: object) -> str:
        if isinstance(value, float):
            return f"{value:,.2f}"
        if isinstance(value, int):
            return f"{value:,}"
        return str(value)

    header = "| " + " | ".join(str(c) for c in preview.columns) + " |"
    divider = "|" + "|".join("---" for _ in preview.columns) + "|"
    rows = [
        "| " + " | ".join(fmt(v) for v in record) + " |"
        for record in preview.itertuples(index=False, name=None)
    ]
    out = [header, divider, *rows]
    if len(frame) > limit:
        out.append(f"| _... {len(frame) - limit:,} more rows in the CSV export_ |"
                   + " |" * (len(preview.columns) - 1))
    out.append("")
    return out


def write_report(results: list[tuple[Query, pd.DataFrame]],
                 skipped: list[tuple[Query, str]]) -> None:
    """Assemble the readable SQL findings report."""
    lines = [
        "# SQL Analysis Report",
        "",
        "> Generated by `sql/run_sql_analysis.py`. Do not edit by hand.",
        "",
        f"**Queries executed:** {len(results)}  ",
        f"**Queries skipped:** {len(skipped)}  ",
        f"**Database:** `data/processed/{DATABASE.name}` (SQLite)",
        "",
        "Full results for every query are exported to `outputs/tables/` as CSV. The tables "
        "below show the leading rows.",
        "",
    ]

    current_file = None
    for query, frame in results:
        if query.file != current_file:
            current_file = query.file
            lines += [f"## `{current_file}`", ""]
        lines += [f"### {query.name}", ""]
        if query.question:
            lines += [f"**{query.question}**", ""]
        lines += frame_to_markdown(frame)

    if skipped:
        lines += ["## Skipped queries", ""]
        for query, reason in skipped:
            lines += [f"- `{query.file}` / **{query.name}** - {reason}"]
        lines.append("")

    path = OUTPUTS_DIR / "sql_analysis_report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    LOG.info("Wrote %s", path.name)


def main() -> None:
    ensure_dirs()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    banner(LOG, "SQL analysis")

    results, skipped = run_all()
    write_report(results, skipped)

    update_metrics("sql", {
        "queries_executed": len(results),
        "queries_skipped": len(skipped),
        "sql_files": len(sorted(SQL_DIR.glob("*.sql"))),
    })

    LOG.info("%d queries executed, %d skipped", len(results), len(skipped))


if __name__ == "__main__":
    main()
