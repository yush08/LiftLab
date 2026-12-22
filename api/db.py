"""Read-only access to the LiftLab DuckDB warehouse.

The API never writes to the warehouse; the pipeline (scripts/run_pipeline.py)
owns all writes. Every endpoint reads through here so missing tables degrade to
clean empty states instead of 500s.
"""
from __future__ import annotations

import os
import math
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("LIFTLAB_DATA", ROOT / "data"))
DB_PATH = DATA / "liftlab.duckdb"


def warehouse_exists() -> bool:
    return DB_PATH.exists()


def connect() -> duckdb.DuckDBPyConnection:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"warehouse not found at {DB_PATH}; run `python scripts/run_pipeline.py` first")
    return duckdb.connect(str(DB_PATH), read_only=True)


def marts_present() -> set[str]:
    if not DB_PATH.exists():
        return set()
    con = connect()
    try:
        return {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'marts'").fetchall()}
    finally:
        con.close()


def mart_rows(name: str, order_by: str | None = None) -> list[dict]:
    """Return a mart as a list of row dicts, or [] if the warehouse/table is absent."""
    if name not in marts_present():
        return []
    con = connect()
    try:
        sql = f"SELECT * FROM marts.{name}"
        if order_by:
            sql += f" ORDER BY {order_by}"
        df = con.execute(sql).df()
        # built_at is a timestamp; make it JSON-serializable
        for col in df.columns:
            if str(df[col].dtype).startswith("datetime"):
                df[col] = df[col].astype(str)
        # NULLs round-trip through pandas as NaN; standard JSON rejects NaN/Inf, so
        # send missing numeric values as null instead.
        return [{k: (None if isinstance(v, float) and not math.isfinite(v) else v)
                 for k, v in rec.items()} for rec in df.to_dict("records")]
    finally:
        con.close()


def scalar(sql: str):
    con = connect()
    try:
        row = con.execute(sql).fetchone()
        return row[0] if row else None
    finally:
        con.close()
