"""Optional Parquet export and DuckDB research boundary."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from ragnatela.observatory_storage import ObservatoryStore


class OptionalStorageDependencyUnavailable(RuntimeError):
    pass


def export_parquet_partition(store: ObservatoryStore, *, instrument: str,
                             start: datetime, end: datetime, root: Path) -> Path:
    try:
        import pyarrow as pa  # type: ignore[import-not-found]
        import pyarrow.parquet as pq  # type: ignore[import-not-found]
    except ImportError as exc:
        raise OptionalStorageDependencyUnavailable("install the 'storage' extra for Parquet export") from exc
    rows = store.observations(instrument=instrument, start=start, end=end, available_as_of=end)
    partition = Path(root).resolve() / f"instrument={instrument}" / f"year={start.year:04d}" / f"month={start.month:02d}"
    partition.mkdir(parents=True, exist_ok=True)
    destination = partition / f"{start:%Y%m%dT%H%M%SZ}_{end:%Y%m%dT%H%M%SZ}.parquet"
    temporary = destination.with_suffix(".parquet.tmp")
    table = pa.Table.from_pylist(rows)
    pq.write_table(table, temporary, compression="zstd")
    temporary.replace(destination)
    return destination


def duckdb_select(parquet_glob: str, sql: str) -> list[dict[str, Any]]:
    if not sql.lstrip().casefold().startswith("select") or ";" in sql.rstrip().rstrip(";"):
        raise ValueError("only one read-only SELECT statement is permitted")
    try:
        import duckdb  # type: ignore[import-not-found]
    except ImportError as exc:
        raise OptionalStorageDependencyUnavailable("install the 'storage' extra for DuckDB") from exc
    with duckdb.connect(":memory:") as connection:
        connection.from_parquet(parquet_glob).create_view("observations")
        cursor = connection.execute(sql)
        columns = [item[0] for item in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


__all__ = ["OptionalStorageDependencyUnavailable", "duckdb_select", "export_parquet_partition"]
