"""Build a slim, marts-only DuckDB for the API to serve in production.

The full warehouse (~1 GB) is 99.99% raw + staging Criteo rows (28M) that the API
*never* reads — every endpoint reads the `marts` schema (~2k rows total). This
copies only `marts` into a tiny database (well under 1 MB), which is what makes
the backend deployable on free-tier hosting.

    python scripts/build_api_db.py                 # -> deploy/liftlab.duckdb
    python scripts/build_api_db.py <src> <dst>

Contains public-dataset aggregates only: no raw rows, no PII, no secrets.
Deploy it by setting LIFTLAB_DATA to the directory that holds this file (so the
API opens <LIFTLAB_DATA>/liftlab.duckdb).
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "liftlab.duckdb"
DEFAULT_DST = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "deploy" / "liftlab.duckdb"


def build(src: Path = DEFAULT_SRC, dst: Path = DEFAULT_DST) -> Path:
    if not src.exists():
        raise SystemExit(f"source warehouse not found at {src}; run scripts/run_pipeline.py first")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()

    src_con = duckdb.connect(str(src), read_only=True)
    try:
        marts = [r[0] for r in src_con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'marts' "
            "ORDER BY table_name").fetchall()]
    finally:
        src_con.close()

    out = duckdb.connect(str(dst))
    try:
        out.execute("ATTACH ? AS src (READ_ONLY)", [str(src)])
        out.execute("CREATE SCHEMA IF NOT EXISTS marts")
        for t in marts:
            out.execute(f'CREATE TABLE marts."{t}" AS SELECT * FROM src.marts."{t}"')
        out.execute("DETACH src")
    finally:
        out.close()
    return dst


if __name__ == "__main__":
    out = build()
    size_kb = out.stat().st_size / 1024
    con = duckdb.connect(str(out), read_only=True)
    n = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='marts'").fetchone()[0]
    con.close()
    print(f"wrote {out}  ({size_kb:.0f} KB, {n} marts)")
