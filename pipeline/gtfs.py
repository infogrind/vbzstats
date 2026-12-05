"""GTFS static: a VBZ-only subset per version, and the scheduled stop events of one operating day.

The national feed is ~290 MB zipped / 4.6 GB unzipped. We cut it down once per version to the VBZ
agencies (a few MB of Parquet) and keep that subset as a release asset, so a daily run usually only
needs the subset.

Scheduled stop events (`plan-YYYY-MM-DD.parquet`), one row per GTFS stop_time on that service day:
    operating_day, trip_id (= SJYID, joins to Ist trip_id), gtfs_trip_id, route_id, operator_id,
    line, route_desc (T / B / BN / FUN), direction_id, headsign, stop_seq, stop_visit, stop_uic,
    sloid, stop_name, stop_lat, stop_lon, plan_arr, plan_dep (TIMESTAMPTZ), pickup_type,
    drop_off_type, gtfs_version
"""

from __future__ import annotations

import datetime as dt
import logging
import shutil
import tempfile
import zipfile
from pathlib import Path

import duckdb

from pipeline.config import GTFS_AGENCY_IDS, TZ_NAME
from pipeline.http import download
from pipeline.sources import GtfsVersion

log = logging.getLogger(__name__)

TABLES = ("routes", "trips", "stop_times", "stops", "calendar", "calendar_dates")


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return con


def _stop_keys(con: duckdb.DuckDBPyConnection) -> str:
    """SQL for the normalised `sloid` and `stop_uic` columns of raw_stops.

    The stops format changed within timetable year 2026 (data-notes §5):
      older: stop_id = '8591382:0:10001' (UIC:0:platform), SLOID in original_stop_id, no didok column
      newer: stop_id = SLOID ('ch:1:sloid:91382::3'), plus a didok column with the 7-digit UIC
    The UIC can always be derived from the SLOID as 8500000 + its number ('ch:1:sloid:3059' -> 8503059).
    """
    cols = {row[0] for row in con.sql("DESCRIBE raw_stops").fetchall()}
    sloid = "CASE WHEN stop_id LIKE 'ch:1:sloid:%' THEN stop_id ELSE nullif(original_stop_id, '') END"
    uic = [
        "try_cast(didok AS INTEGER)" if "didok" in cols else None,
        "CASE WHEN regexp_matches(stop_id, '^85[0-9]{5}(:|$)') THEN left(stop_id, 7)::INTEGER END",
        f"8500000 + try_cast(split_part({sloid}, ':', 4) AS INTEGER)",
    ]
    return f"{sloid} AS sloid, coalesce({', '.join(u for u in uic if u)}) AS stop_uic"


def build_subset_from_dir(gtfs_dir: Path, out_dir: Path) -> None:
    """Filter an extracted national GTFS feed to the VBZ agencies; write one Parquet per table."""
    con = _connect()
    r = lambda name: f"read_csv('{gtfs_dir / (name + '.txt')}', header=true, all_varchar=true, quote='\"')"  # noqa: E731
    agencies = ", ".join(f"'{a}'" for a in GTFS_AGENCY_IDS)
    con.execute(f"CREATE TABLE routes AS SELECT * FROM {r('routes')} WHERE agency_id IN ({agencies})")
    con.execute(f"CREATE TABLE trips AS SELECT t.* FROM {r('trips')} t SEMI JOIN routes USING (route_id)")
    con.execute(f"CREATE TABLE stop_times AS SELECT s.* FROM {r('stop_times')} s SEMI JOIN trips USING (trip_id)")
    con.execute(
        f"CREATE TABLE raw_stops AS SELECT s.* FROM {r('stops')} s WHERE stop_id IN (SELECT stop_id FROM stop_times)"
    )
    con.execute(
        f"CREATE TABLE stops AS SELECT stop_id, stop_name, stop_lat, stop_lon, {_stop_keys(con)} FROM raw_stops"
    )
    con.execute(f"CREATE TABLE calendar AS SELECT c.* FROM {r('calendar')} c SEMI JOIN trips USING (service_id)")
    con.execute(
        f"CREATE TABLE calendar_dates AS SELECT c.* FROM {r('calendar_dates')} c SEMI JOIN trips USING (service_id)"
    )
    if con.sql("SELECT count(*) FROM trips").fetchall()[0][0] == 0:
        raise ValueError(f"{gtfs_dir}: no trips for agencies {GTFS_AGENCY_IDS}")
    out_dir.mkdir(parents=True, exist_ok=True)
    for t in TABLES:
        con.execute(f"COPY {t} TO '{out_dir / (t + '.parquet')}' (FORMAT parquet, COMPRESSION zstd)")


def build_subset(version: GtfsVersion, out_dir: Path, work_dir: Path | None = None) -> None:
    """Download one national GTFS version and cut it down to VBZ."""
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        tmp = Path(tmp)
        log.info("GTFS %s: downloading %s", version.name, version.url)
        zpath = download(version.url, tmp / "gtfs.zip")
        with zipfile.ZipFile(zpath) as z:
            for t in TABLES:
                z.extract(f"{t}.txt", tmp / "x")
        zpath.unlink()
        log.info("GTFS %s: filtering to VBZ", version.name)
        build_subset_from_dir(tmp / "x", out_dir)


def pack(subset_dir: Path, dest: Path) -> Path:
    """Zip a subset directory (Parquet is already compressed, so store only)."""
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED) as z:
        for t in TABLES:
            z.write(subset_dir / f"{t}.parquet", f"{t}.parquet")
    return dest


def unpack(archive: Path, subset_dir: Path) -> None:
    tmp = subset_dir.with_name(subset_dir.name + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(tmp)
    tmp.replace(subset_dir)


def _gtfs_seconds(col: str) -> str:
    """'25:07:00' -> 90420 (GTFS times may exceed 24:00)."""
    return (
        f"(split_part({col}, ':', 1)::INTEGER * 3600 + split_part({col}, ':', 2)::INTEGER * 60"
        f" + split_part({col}, ':', 3)::INTEGER)"
    )


def _create_active(con: duckdb.DuckDBPyConnection, subset_dir: Path, day: dt.date) -> None:
    """Table `active(service_id)`: the services running on the day (calendar + calendar_dates)."""
    p = lambda t: f"read_parquet('{subset_dir / (t + '.parquet')}')"  # noqa: E731
    ymd = day.strftime("%Y%m%d")
    weekday = day.strftime("%A").lower()
    con.execute(
        f"""
        CREATE OR REPLACE TABLE active AS
            SELECT service_id FROM {p("calendar")}
             WHERE {weekday} = '1' AND start_date <= '{ymd}' AND end_date >= '{ymd}'
            UNION
            SELECT service_id FROM {p("calendar_dates")} WHERE date = '{ymd}' AND exception_type = '1'
            EXCEPT
            SELECT service_id FROM {p("calendar_dates")} WHERE date = '{ymd}' AND exception_type = '2'
        """
    )


def match_score(subset_dir: Path, day: dt.date, ist_parquet: Path) -> tuple[int, int]:
    """(matched, total): how many scheduled ('plan') Ist trips of the day this GTFS version knows by id.

    Trip ids (SJYIDs) are sometimes regenerated, and a short-notice change can reach GTFS only in a
    version published after the day (data-notes §5), so the pipeline picks the best-matching version.
    """
    con = _connect()
    _create_active(con, subset_dir, day)
    return con.sql(
        f"""
        WITH i AS (SELECT DISTINCT trip_id FROM read_parquet('{ist_parquet}') WHERE trip_kind = 'plan'),
             g AS (SELECT original_trip_id AS trip_id FROM read_parquet('{subset_dir / "trips.parquet"}')
                   WHERE service_id IN (SELECT service_id FROM active))
        SELECT count(*) FILTER (WHERE trip_id IN (SELECT trip_id FROM g)), count(*) FROM i
        """
    ).fetchall()[0]


def write_schedule(subset_dir: Path, day: dt.date, out: Path, version_name: str) -> int:
    """Write the scheduled VBZ stop events of one service day. Returns the number of events."""
    con = _connect()
    p = lambda t: f"read_parquet('{subset_dir / (t + '.parquet')}')"  # noqa: E731
    # GTFS times count from "noon minus 12 h" of the service day (equal to midnight except on DST days).
    base = f"(timezone('{TZ_NAME}', TIMESTAMP '{day} 12:00:00') - INTERVAL 12 HOUR)"
    _create_active(con, subset_dir, day)
    con.execute(
        f"""
        CREATE TABLE plan AS
        SELECT
            DATE '{day}'                                         AS operating_day,
            t.original_trip_id                                   AS trip_id,
            t.trip_id                                            AS gtfs_trip_id,
            t.route_id,
            '85:' || r.agency_id                                 AS operator_id,
            r.route_short_name                                   AS line,
            r.route_desc,
            nullif(t.direction_id, '')::INTEGER                  AS direction_id,
            t.trip_headsign                                      AS headsign,
            st.stop_sequence::INTEGER                            AS stop_seq,
            row_number() OVER (PARTITION BY t.trip_id, s.stop_uic ORDER BY st.stop_sequence::INTEGER)::INTEGER
                                                                 AS stop_visit,
            s.stop_uic,
            s.sloid,
            s.stop_name,
            s.stop_lat::DOUBLE                                   AS stop_lat,
            s.stop_lon::DOUBLE                                   AS stop_lon,
            {base} + to_seconds({_gtfs_seconds("st.arrival_time")})   AS plan_arr,
            {base} + to_seconds({_gtfs_seconds("st.departure_time")}) AS plan_dep,
            st.pickup_type::INTEGER                              AS pickup_type,
            st.drop_off_type::INTEGER                            AS drop_off_type,
            '{version_name}'                                     AS gtfs_version
        FROM {p("trips")} t
        JOIN active USING (service_id)
        JOIN {p("routes")} r USING (route_id)
        JOIN {p("stop_times")} st ON st.trip_id = t.trip_id
        JOIN {p("stops")} s ON s.stop_id = st.stop_id
        """
    )
    n = con.sql("SELECT count(*) FROM plan").fetchall()[0][0]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".parquet.part")
    con.execute(f"COPY (SELECT * FROM plan ORDER BY trip_id, stop_seq) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd)")
    tmp.replace(out)
    return n
