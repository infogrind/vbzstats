"""Ist-Daten v2 CSV (all of Switzerland) -> typed VBZ Parquet for one operating day.

Output columns (one row per stop event):
    operating_day   DATE        BETRIEBSTAG
    trip_id         VARCHAR     FAHRT_BEZEICHNER (SJYID), joins to GTFS trips.original_trip_id
    trip_kind       VARCHAR     'plan' (scheduled) or 'itcs-dispo' (added by dispatch)
    operator_id     VARCHAR     85:849 or 85:3849 (trams until timetable year 2026); see config.OPERATOR_IDS
    line            VARCHAR     public line number (LINIEN_TEXT)
    line_id         VARCHAR
    product         VARCHAR     Tram / Bus
    mode            VARCHAR     T / B
    block_id        VARCHAR     UMLAUF_ID
    is_additional   BOOLEAN     ZUSATZFAHRT_TF
    is_cancelled    BOOLEAN     FAELLT_AUS_TF (per stop event)
    stop_uic        INTEGER     7-digit DiDok number (first 7 digits of BPUIC)
    platform        VARCHAR     last 2 digits of a 9-digit BPUIC, else NULL
    sloid           VARCHAR
    stop_name       VARCHAR
    stop_seq        INTEGER     1-based position within the trip, from file order (no sequence column exists)
    stop_visit      INTEGER     1 for the first visit of this stop on the trip, 2 for the second (loops)
    row_in_file     BIGINT      1-based row number in the national CSV
    plan_arr, act_arr, plan_dep, act_dep   TIMESTAMPTZ   local wall-clock times made zone-aware
    arr_status, dep_status                 VARCHAR       REAL / PROGNOSE / GESCHAETZT / UNBEKANNT / NULL
    dst_ambiguous   BOOLEAN     some time falls in the repeated 02:00-02:59 hour of the fall-back night
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb

from pipeline.config import OPERATOR_IDS, TZ_NAME
from pipeline.days import fall_back_date

EXPECTED_COLUMNS = [
    "BETRIEBSTAG",
    "FAHRT_BEZEICHNER",
    "BETREIBER_ID",
    "BETREIBER_ABK",
    "BETREIBER_NAME",
    "PRODUKT_ID",
    "LINIEN_ID",
    "LINIEN_TEXT",
    "UMLAUF_ID",
    "VERKEHRSMITTEL_TEXT",
    "ZUSATZFAHRT_TF",
    "FAELLT_AUS_TF",
    "BPUIC",
    "HALTESTELLEN_NAME",
    "ANKUNFTSZEIT",
    "AN_PROGNOSE",
    "AN_PROGNOSE_STATUS",
    "ABFAHRTSZEIT",
    "AB_PROGNOSE",
    "AB_PROGNOSE_STATUS",
    "DURCHFAHRT_TF",
    "SLOID",
]


class FormatError(Exception):
    """The CSV does not look like the format documented in docs/data-notes.md."""


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")  # timestamps are stored as instants; display zone is irrelevant here
    con.execute("SET preserve_insertion_order = true")  # row_number() OVER () must follow file order
    return con


def _local(col: str, fmt: str) -> str:
    """Naive Zurich wall-clock string -> TIMESTAMPTZ."""
    return f"timezone('{TZ_NAME}', strptime(nullif({col}, ''), '{fmt}'))"


def _naive(col: str, fmt: str) -> str:
    return f"strptime(nullif({col}, ''), '{fmt}')"


def transform(csv: Path, out: Path, day: dt.date) -> dict:
    """Filter one national CSV to VBZ and write typed Parquet. Returns a few counts for logging."""
    con = connect()
    src = f"read_csv('{csv}', delim=';', header=true, all_varchar=true, quote='\"')"

    columns = [r[0] for r in con.sql(f"DESCRIBE SELECT * FROM {src}").fetchall()]
    if columns != EXPECTED_COLUMNS:
        raise FormatError(f"{csv}: unexpected columns {columns}")

    plan, act = "%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S"
    fb = fall_back_date(day.year)
    naive_times = [
        _naive("ANKUNFTSZEIT", plan),
        _naive("AN_PROGNOSE", act),
        _naive("ABFAHRTSZEIT", plan),
        _naive("AB_PROGNOSE", act),
    ]
    ambiguous = " OR ".join(f"coalesce({t}::DATE = DATE '{fb}' AND hour({t}) = 2, false)" for t in naive_times)
    ops = ", ".join(f"'{o}'" for o in OPERATOR_IDS)

    con.execute(f"CREATE TEMP TABLE numbered AS SELECT row_number() OVER () AS row_in_file, * FROM {src}")
    con.execute(
        f"""
        CREATE TEMP TABLE vbz AS
        SELECT
            strptime(BETRIEBSTAG, '%d.%m.%Y')::DATE                       AS operating_day,
            FAHRT_BEZEICHNER                                              AS trip_id,
            split_part(FAHRT_BEZEICHNER, ':', 5)                          AS trip_kind,
            BETREIBER_ID                                                  AS operator_id,
            LINIEN_TEXT                                                   AS line,
            LINIEN_ID                                                     AS line_id,
            PRODUKT_ID                                                    AS product,
            VERKEHRSMITTEL_TEXT                                           AS mode,
            nullif(UMLAUF_ID, '')                                         AS block_id,
            ZUSATZFAHRT_TF = 'true'                                       AS is_additional,
            FAELLT_AUS_TF = 'true'                                        AS is_cancelled,
            left(BPUIC, 7)::INTEGER                                       AS stop_uic,
            CASE WHEN length(BPUIC) = 9 THEN right(BPUIC, 2) END          AS platform,
            nullif(SLOID, '')                                             AS sloid,
            HALTESTELLEN_NAME                                             AS stop_name,
            row_number() OVER (PARTITION BY FAHRT_BEZEICHNER ORDER BY row_in_file)::INTEGER AS stop_seq,
            row_number() OVER (PARTITION BY FAHRT_BEZEICHNER, left(BPUIC, 7) ORDER BY row_in_file)::INTEGER
                                                                          AS stop_visit,
            row_in_file,
            {_local("ANKUNFTSZEIT", plan)}                                AS plan_arr,
            {_local("AN_PROGNOSE", act)}                                  AS act_arr,
            nullif(AN_PROGNOSE_STATUS, '')                                AS arr_status,
            {_local("ABFAHRTSZEIT", plan)}                                AS plan_dep,
            {_local("AB_PROGNOSE", act)}                                  AS act_dep,
            nullif(AB_PROGNOSE_STATUS, '')                                AS dep_status,
            {ambiguous}                                                   AS dst_ambiguous
        FROM numbered
        WHERE BETREIBER_ID IN ({ops})
        """
    )

    stats = dict(
        zip(
            ["rows", "trips", "days", "other_day"],
            con.sql(
                f"""SELECT count(*), count(DISTINCT trip_id), count(DISTINCT operating_day),
                           count(*) FILTER (WHERE operating_day <> DATE '{day}') FROM vbz"""
            ).fetchall()[0],
            strict=True,
        )
    )
    if stats["rows"] == 0:
        raise FormatError(f"{csv}: no rows for operators {OPERATOR_IDS}; did the operator codes change?")
    if stats["other_day"]:
        raise FormatError(f"{csv}: {stats['other_day']} rows belong to another operating day than {day}")

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".parquet.part")
    con.execute(f"COPY (SELECT * FROM vbz ORDER BY row_in_file) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd)")
    tmp.replace(out)
    return stats
