"""Load the Hillstrom email experiment into a local DuckDB warehouse.

Hillstrom (MineThatData, 2008): 64,000 customers who bought in the last
12 months, randomly split into three equal groups: a men's merchandise email,
a women's merchandise email, or no email. Outcomes were tracked for two weeks:
site visit, conversion, and spend.
"""
from __future__ import annotations

import os
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("LIFTLAB_DATA", ROOT / "data"))
DB_PATH = DATA / "liftlab.duckdb"

ARM_CODES = {"No E-Mail": "control", "Mens E-Mail": "mens_email", "Womens E-Mail": "womens_email"}


def fetch_hillstrom() -> pd.DataFrame:
    from sklift.datasets import fetch_hillstrom as _fetch

    DATA.mkdir(parents=True, exist_ok=True)
    d = _fetch(target_col="all", data_home=str(DATA / "sklift"))
    df = d.data.copy()
    df = pd.concat([df, d.target], axis=1)
    df["arm"] = d.treatment.map(ARM_CODES)
    df.insert(0, "customer_id", range(1, len(df) + 1))
    return df


def build_warehouse(df: pd.DataFrame | None = None, db_path: Path = DB_PATH) -> Path:
    if df is None:
        df = fetch_hillstrom()
    raw = DATA / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    df.to_parquet(raw / "hillstrom.parquet", index=False)

    con = duckdb.connect(str(db_path))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    con.execute("CREATE OR REPLACE TABLE raw.hillstrom AS SELECT * FROM read_parquet(?)",
                [str(raw / "hillstrom.parquet")])
    # Only the Hillstrom models here; 03_criteo.sql runs from uplift.load_criteo.
    for name in ("01_staging.sql", "02_marts.sql"):
        con.execute((ROOT / "sql" / name).read_text())
    con.close()
    return db_path
