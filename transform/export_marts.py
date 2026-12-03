"""Export every mart_* table from the DuckDB build to data/marts/<name>.parquet.

Run after `dbt build` (from the repo root or transform/). The dashboard reads only these files.
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "transform" / "binance.duckdb"
OUT = ROOT / "data" / "marts"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("SET TimeZone = 'UTC'")
    marts = [
        r[0]
        for r in con.execute(
            "select table_name from information_schema.tables "
            "where table_name like 'mart_%' and table_type = 'BASE TABLE' order by 1"
        ).fetchall()
    ]
    if not marts:
        print("no mart tables found; run dbt build first", file=sys.stderr)
        return 1
    expected = {p.stem for p in OUT.glob("mart_*.parquet")}
    for name in marts:
        path = OUT / f"{name}.parquet"
        con.execute(f"COPY (select * from {name}) TO '{path.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
        rows = con.execute(f"select count(*) from {name}").fetchall()[0][0]
        print(f"{name:32s} {rows:>7} rows  {path.stat().st_size / 1024:8.1f} KB")
    for stale in expected - set(marts):
        (OUT / f"{stale}.parquet").unlink()
        print(f"removed stale export {stale}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
