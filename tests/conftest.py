from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import pytest

FIXTURES = Path(__file__).parent / "fixtures"
UTC = dt.UTC


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


def read_parquet(path: Path) -> list[dict]:
    """All rows as dicts, timestamps as UTC datetimes."""
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    rel = con.sql(f"SELECT * FROM read_parquet('{path}')")
    return [dict(zip(rel.columns, row, strict=True)) for row in rel.fetchall()]


def utc(*args: int) -> dt.datetime:
    return dt.datetime(*args, tzinfo=UTC)
