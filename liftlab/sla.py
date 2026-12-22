"""Freshness and quality checks on the marts, run after every refresh.

A marketing team promises its stakeholders that dashboards are fresh and
correct by a set time (the SLA). These checks fail the job loudly instead of
letting a stale or broken table reach a dashboard.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


def run_checks(db_path: Path, max_age_hours: float = 24 * 7,
               con: duckdb.DuckDBPyConnection | None = None) -> list[Check]:
    """Run the data-quality checks.

    Pass ``con`` to reuse an already-open connection (as the pipeline does, where a
    read-write connection to the same file is open). When ``con`` is None a
    read-only connection is opened and closed here; the checks are read-only
    either way. Opening a *second*, differently-configured connection to a file
    that already has one open is what DuckDB rejects, so the pipeline injects its
    connection instead of opening a conflicting read-only one.
    """
    owns = con is None
    if owns:
        con = duckdb.connect(str(db_path), read_only=True)
    try:
        q = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
        checks = []

        n = q("SELECT COUNT(*) FROM staging.stg_customers")
        checks.append(Check("staging row count", 60_000 <= n <= 70_000, f"{n:,} rows (expect about 64,000)"))

        dupes = q("SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM staging.stg_customers")
        checks.append(Check("customer_id unique", dupes == 0, f"{dupes} duplicates"))

        nulls = q("SELECT COUNT(*) FROM staging.stg_customers WHERE arm IS NULL OR spend_2wk IS NULL")
        checks.append(Check("no nulls in key columns", nulls == 0, f"{nulls} null rows"))

        bad = q("SELECT COUNT(*) FROM staging.stg_customers WHERE spend_2wk < 0 OR (spend_2wk > 0 AND converted = 0)")
        checks.append(Check("spend only for buyers", bad == 0, f"{bad} rows with spend but no conversion"))

        cube_total = q("SELECT customers FROM marts.campaign_cube WHERE grouping_id = 15")
        checks.append(Check("cube grand total matches staging", cube_total == n, f"cube {cube_total:,} vs staging {n:,}"))

        age = q("SELECT date_diff('minute', MAX(built_at), now()) / 60.0 FROM marts.readout_results")
        checks.append(Check("readout freshness", age is not None and age <= max_age_hours,
                            f"built {age:.1f} h ago (limit {max_age_hours:.0f} h)"))

        srm_ok = q("""SELECT MAX(ABS(share - 1/3.0)) < 0.01 FROM (
                          SELECT customers / SUM(customers) OVER () AS share FROM marts.arm_summary)""")
        checks.append(Check("arm split near 1/3 each", bool(srm_ok), "max deviation under 1 point"))
        return checks
    finally:
        if owns:
            con.close()


def report(checks: list[Check]) -> str:
    lines = ["| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {c.name} | {'pass' if c.passed else 'FAIL'} | {c.detail} |" for c in checks]
    return "\n".join(lines)
