"""Build the site's data files from the published daily aggregates (pipeline/aggregate.py).

    python -m pipeline site-data [--days 365] [--end YYYY-MM-DD] [--out site/src/data]

Downloads the aggregate tables of the period (public release URLs, cached under the data dir) and a few
schedule files for stop names and coordinates, then writes:

    meta.json            period covered, missing days, metric constants (from pipeline/metrics.py)
    lines.json           the lines in scope: mode, direction names, usual stop sequences, whether they had data
    stops.json           stop UIC -> name, lat, lon, the lines that serve it (with departures on 30+ days)
    line_day.parquet     per day x line x band (directions summed): everything the home page needs
    lines/<L>.parquet    per day x direction x hour for one line (heatmap, trends)
    sections/<L>.parquet per day x direction x band x section for one line (map of delay added)
    departures/<stop>/<L>.parquet  every scheduled departure of one line at one stop (stop page)

All value columns stay additive counts and sums; the site sums first and divides last, exactly as
metrics.py describes.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError

import duckdb

from pipeline import aggregate, config, metrics
from pipeline.days import date_range
from pipeline.http import download
from pipeline.run import Paths, agg_release, data_release
from pipeline.store import ASSET_URL

log = logging.getLogger(__name__)

REPO = "infogrind/vbzstats"
REFRESH_DAYS = 16  # recent days can be republished (schedule refresh 15 days back): always download again
# line_day.parquet carries only what the home page uses (it is the largest file of the first load)
HOME_COLUMNS = (
    *metrics.BUCKETS, "m_dep", "ev_sched", "ev_present", "ev_ran", "ev_cancelled", "ev_measured", "ev_extra_measured",
    "trips_sched", "trips_cancelled", "trips_partial", "trips_no_data", "hs_sum", "hs_sum2", "ha_sum", "ha_sum2",
)  # fmt: skip


def _fetch(url: str, dest: Path, refresh: bool) -> Path | None:
    if dest.exists() and not refresh:
        return dest
    try:
        return download(url, dest)
    except HTTPError as e:
        if e.code == 404:
            return None
        raise


def fetch_aggregates(days: list[dt.date], root: Path, repo: str = REPO) -> tuple[dict[str, list[Path]], list]:
    """Aggregate files of the days, by table. Returns (files by table, days with no aggregates)."""
    paths = Paths(root)
    jobs = []
    for day in days:
        refresh = day >= days[-1] - dt.timedelta(days=REFRESH_DAYS)
        for table, path in zip(aggregate.TABLES, paths.aggregates(day), strict=True):
            url = ASSET_URL.format(repo=repo, tag=agg_release(day), name=path.name)
            jobs.append((day, table, url, path, refresh))
    with ThreadPoolExecutor(16) as pool:
        got = list(pool.map(lambda j: _fetch(j[2], j[3], j[4]), jobs))
    files: dict[str, list[Path]] = {t: [] for t in aggregate.TABLES}
    missing = set()
    for (day, table, *_), path in zip(jobs, got, strict=True):
        if path is None:
            missing.add(day)
        else:
            files[table].append(path)
    return files, sorted(missing)


def fetch_plans(days: list[dt.date], root: Path, repo: str = REPO) -> list[Path]:
    """Schedule files of the 1st of every month and of the last 7 days: enough to name every stop and direction.

    A full week, because night lines run only on Friday and Saturday nights."""
    wanted = sorted({d for d in days if d.day == 1} | set(days[-7:]))
    paths = Paths(root)
    out = []
    for day in wanted:
        url = ASSET_URL.format(repo=repo, tag=data_release(day), name=paths.plan(day).name)
        path = _fetch(url, paths.plan(day), refresh=False)
        if path:
            out.append(path)
    return out


def _mode(op: str, line: str) -> str:
    if line.startswith("N"):
        return "night"
    if line in config.CITY_OTHER_LINES:
        return "other"
    return "tram" if op == "85:3849" else "bus"


def _line_sort_key(line: str) -> tuple:
    digits = "".join(c for c in line if c.isdigit())
    return (line.startswith("N"), int(digits) if digits else 0, line)


def build(days: list[dt.date], files: dict[str, list[Path]], plans: list[Path], missing: list, out: Path) -> dict:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    lst = lambda ps: "[" + ", ".join(f"'{p}'" for p in ps) + "]"  # noqa: E731
    con.execute(f"CREATE VIEW line_hour AS SELECT * FROM read_parquet({lst(files['line_hour'])})")
    con.execute(f"CREATE VIEW sections AS SELECT * FROM read_parquet({lst(files['sections'])})")
    con.execute(f"CREATE VIEW plan AS SELECT * FROM read_parquet({lst(plans)}, union_by_name = true)")

    if out.exists():
        shutil.rmtree(out)
    (out / "lines").mkdir(parents=True)
    (out / "sections").mkdir()
    stop_lines = _departures(con, files.get("departures", []), out)

    value_cols = [c for c in con.table("line_hour").columns if c not in aggregate.KEYS and c in HOME_COLUMNS]
    sums = ", ".join(f"sum({c})::{'BIGINT' if c.endswith(('_sum', '_sum2', '_sum_s')) else 'INTEGER'} AS {c}"
                     for c in value_cols)  # fmt: skip
    copy = "(FORMAT parquet, COMPRESSION zstd)"
    con.execute(
        f"""COPY (SELECT operating_day, line, {metrics.band_sql("hour")} AS band, {sums}
                  FROM line_hour GROUP BY ALL ORDER BY line, band, operating_day)
                TO '{out / "line_day.parquet"}' {copy}"""
    )

    # direction names: the most common last stop of the scheduled trips (from the latest schedule that has the line)
    directions = {
        (line, d): name
        for line, d, name in con.sql(
            """WITH last AS (
                   SELECT line, direction_id, operating_day, arg_max(stop_name, stop_seq) AS terminus
                   FROM plan GROUP BY line, direction_id, operating_day, trip_id),
               newest AS (SELECT line, max(operating_day) AS day FROM last GROUP BY line),
               counted AS (
                   SELECT last.line, direction_id, terminus, count(*) AS n
                   FROM last JOIN newest ON last.line = newest.line AND last.operating_day = newest.day
                   GROUP BY ALL)
               SELECT line, direction_id, arg_max(terminus, n) FROM counted GROUP BY ALL"""
        ).fetchall()
    }
    # each direction's usual stop sequence: the most common pattern of the newest schedule that has the line
    sequences = {
        (line, d): [int(u) for u in pattern.split(",")]
        for line, d, pattern in con.sql(
            """WITH trips AS (
                   SELECT line, direction_id, operating_day, string_agg(stop_uic::VARCHAR, ',' ORDER BY stop_seq) AS p
                   FROM plan GROUP BY line, direction_id, operating_day, trip_id),
               newest AS (SELECT line, max(operating_day) AS day FROM trips GROUP BY line)
               SELECT trips.line, direction_id, mode(p)
               FROM trips JOIN newest ON trips.line = newest.line AND trips.operating_day = newest.day
               GROUP BY ALL"""
        ).fetchall()
    }
    with_data = {r[0] for r in con.sql("SELECT DISTINCT line FROM line_hour WHERE ev_measured > 0").fetchall()}
    lines = []
    for op, line in sorted(config.CITY_SCOPE, key=lambda k: _line_sort_key(k[1])):
        lines.append(
            {
                "line": line,
                "mode": _mode(op, line),
                "has_data": line in with_data,
                "directions": {str(d): directions[(line, d)] for d in (0, 1) if (line, d) in directions},
                "stops": {str(d): seq for (ln, d), seq in sorted(sequences.items()) if ln == line},
            }
        )
        con.execute(
            f"""COPY (SELECT * EXCLUDE (operator_id, line) FROM line_hour WHERE line = '{line}' ORDER BY ALL)
                TO '{out / "lines" / f"{line}.parquet"}' {copy}"""
        )
        con.execute(
            f"""COPY (SELECT * EXCLUDE (operator_id, line) FROM sections WHERE line = '{line}' ORDER BY ALL)
                TO '{out / "sections" / f"{line}.parquet"}' {copy}"""
        )

    stops = {
        str(uic): {"name": name, "lat": round(lat, 5), "lon": round(lon, 5), "lines": stop_lines.get(uic, [])}
        for uic, name, lat, lon in con.sql(
            """SELECT stop_uic, arg_max(stop_name, operating_day), avg(stop_lat), avg(stop_lon)
               FROM plan WHERE stop_lat IS NOT NULL GROUP BY stop_uic"""
        ).fetchall()
    }
    meta = {
        "first_day": str(days[0]),
        "last_day": str(days[-1]),
        "missing_days": [str(d) for d in missing],
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "metrics": {
            "edges": metrics.EDGES,
            "buckets": metrics.BUCKETS,
            "presets": {
                t.name: {"early_s": t.early_s, "late_s": t.late_s, "very_late_s": t.very_late_s}
                for t in metrics.PRESETS.values()
            },
            "bands": metrics.BANDS,
            "high_frequency_min_departures": metrics.HIGH_FREQUENCY_MIN_DEPARTURES,
            "max_headway_s": metrics.MAX_HEADWAY_S,
        },
    }
    for name, obj in (("meta", meta), ("lines", lines), ("stops", stops)):
        (out / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=1))
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    return {"days": len(days), "missing": len(missing), "lines": len(lines), "stops": len(stops), "bytes": size}


STOP_LINE_MIN_DAYS = 30  # a line "serves" a stop if it departed there on this many days of the period


def _departures(con: duckdb.DuckDBPyConnection, files: list[Path], out: Path) -> dict[int, list[dict]]:
    """Write departures/<stop>/<line>.parquet. Returns stop -> [{line, directions}] for the stops page."""
    if not files:
        return {}
    con.execute(
        f"""CREATE TABLE dep AS SELECT * FROM read_parquet([{", ".join(f"'{p}'" for p in files)}])
            WHERE line IN (SELECT line FROM (VALUES {", ".join(f"('{ln}')" for _, ln in config.CITY_SCOPE)}) v(line))"""
    )
    con.execute(
        f"""CREATE TABLE served AS
            SELECT stop_uic, line,
                   list(DISTINCT direction_id ORDER BY direction_id) FILTER (WHERE direction_id IS NOT NULL) AS dirs
            FROM dep GROUP BY stop_uic, line HAVING count(DISTINCT operating_day) >= {STOP_LINE_MIN_DAYS}"""
    )
    con.execute("CREATE TABLE dep_served AS SELECT * FROM dep SEMI JOIN served USING (stop_uic, line)")
    served = con.sql("SELECT stop_uic, line, dirs FROM served").fetchall()
    tmp = out / "_departures"
    con.execute(
        f"""COPY (SELECT stop_uic, line, operating_day, direction_id::TINYINT AS direction_id, minute, outcome, bucket
                  FROM dep_served ORDER BY stop_uic, line, direction_id, minute, operating_day)
            TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, PARTITION_BY (stop_uic, line))"""
    )
    for f in tmp.glob("stop_uic=*/line=*/*.parquet"):
        stop, line = f.parent.parent.name.split("=", 1)[1], f.parent.name.split("=", 1)[1]
        dest = out / "departures" / stop / f"{line}.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        f.replace(dest)
    shutil.rmtree(tmp)
    by_stop: dict[int, list[dict]] = {}
    for stop, line, dirs in sorted(served, key=lambda r: (r[0], _line_sort_key(r[1]))):
        by_stop.setdefault(stop, []).append({"line": line, "directions": [str(d) for d in dirs]})
    return by_stop


def run(out: Path, root: Path, end: dt.date, n_days: int, repo: str = REPO) -> dict:
    days = date_range(end - dt.timedelta(days=n_days - 1), end)
    files, missing = fetch_aggregates(days, root, repo)
    # trim days at the end that are not published yet (e.g. today's run has not happened)
    while days and days[-1] in missing:
        missing.remove(days.pop())
    if not days:
        raise RuntimeError("no aggregates found")
    plans = fetch_plans(days, root, repo)
    summary = build(days, files, plans, missing, out)
    log.info("site data: %s", summary)
    return summary
