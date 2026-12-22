"""Export marts to CSV files that Tableau Public can open directly."""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

import duckdb

TABLES = ["arm_summary", "campaign_cube", "segment_lift", "readout_results",
          "readout_segments", "readout_guardrail", "uplift_qini", "uplift_deciles",
          "peeking_simulation", "uplift_models", "criteo_arm_summary"]


def export(db_path: Path, out_dir: Path,
           con: duckdb.DuckDBPyConnection | None = None) -> list[Path]:
    """Copy every available mart to a CSV. Pass ``con`` to reuse an open
    connection (the pipeline does, to avoid opening a second read-only connection
    while its read-write one is open — DuckDB rejects that); otherwise a read-only
    connection is opened and closed here."""
    out_dir.mkdir(parents=True, exist_ok=True)
    owns = con is None
    if owns:
        con = duckdb.connect(str(db_path), read_only=True)
    try:
        have = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'marts'").fetchall()}
        written = []
        for t in TABLES:
            if t in have:
                path = out_dir / f"{t}.csv"
                con.execute(f"COPY marts.{t} TO '{path}' (HEADER, DELIMITER ',')")
                written.append(path)
        return written
    finally:
        if owns:
            con.close()


def write_checks(checks, out_dir: Path) -> Path:
    """Write the SLA / data-quality checks as a CSV for the Health dashboard.

    `checks` is the list of liftlab.sla.Check returned by sla.run_checks, so the
    rows are the real computed results of this run, not fabricated values.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "data_quality_checks.csv"
    built_at = datetime.now(timezone.utc).isoformat()
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["check", "status", "passed", "detail", "built_at"])
        for c in checks:
            w.writerow([c.name, "pass" if c.passed else "FAIL", c.passed, c.detail, built_at])
    return path
