"""Build the site's data files from the published daily aggregates (pipeline/aggregate.py).

    python -m pipeline site-data [--days 365] [--end YYYY-MM-DD] [--out site/src/data]

Downloads the aggregate tables of the period (public release URLs, cached under the data dir) and a few
schedule files for stop names and coordinates, then writes:

    meta.json              period covered, missing days, metric constants (from pipeline/metrics.py)
    lines.json             the lines in scope: mode, direction names, whether they had data
    stop-index.json        [uic, name, [lines]] of every stop with a stop page (home page search)
    home/recent.json       per day x line x site band: the last 30 days, and the days at the start of the
                           12-month window that do not fill a whole week
    home/weeks.json        the same per whole week (Monday to Sunday) inside the 12-month window
    home/days.json         the same per day for the whole period (loaded only for a custom period)
    lines/<L>.json         one line: per day x direction x hour, per section, its stops and stop sequences
    stops/<uic>.json       one stop: name and the lines (and directions) with a departures file
    departures/<uic>/<L>.json  every scheduled departure of one line at one stop, one code per day

Files are compact JSON (GitHub Pages compresses it on the way, so it costs about what Parquet would, and
the browser needs no Parquet reader). Tables are stored by column; days are offsets from meta.first_day.
Site bands: rush hours count on weekdays only, so "peak" here is weekday peak and weekend peak hours are
"offpeak" (metrics.py stores peak bands for every day).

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
# the home files carry only what the home page uses (they are the largest files of the first load)
HOME_COLUMNS = (
    *metrics.BUCKETS, "m_dep", "ev_sched", "ev_present", "ev_ran", "ev_cancelled", "ev_measured", "ev_extra_measured",
    "trips_sched", "trips_cancelled", "trips_partial", "trips_no_data", "hs_sum", "hs_sum2", "ha_sum", "ha_sum2",
)  # fmt: skip
# the line files: the same, plus the scheduled running time
LINE_COLUMNS = (*HOME_COLUMNS, "runtime_n", "runtime_sum_s")


def _fetch(url: str, dest: Path, refresh: bool) -> Path | None:
    if dest.exists() and not refresh:
        return dest
    try:
        return download(url, dest)
    except HTTPError as e:
        if e.code == 404:
            return None
        raise


# The aggregate tables the site reads. A day counts as missing if a required one is missing; the others fill in
# where they exist (a table added later is published for old days only once they are processed again).
SITE_TABLES = {"line_hour": True, "sections": True, "departures": False, "runtimes": False}


def fetch_aggregates(days: list[dt.date], root: Path, repo: str = REPO) -> tuple[dict[str, list[Path]], list]:
    """Aggregate files of the days, by table. Returns (files by table, days with no aggregates)."""
    paths = Paths(root)
    jobs = []
    for day in days:
        refresh = day >= days[-1] - dt.timedelta(days=REFRESH_DAYS)
        for table, path in zip(aggregate.TABLES, paths.aggregates(day), strict=True):
            if table in SITE_TABLES:
                url = ASSET_URL.format(repo=repo, tag=agg_release(day), name=path.name)
                jobs.append((day, table, url, path, refresh))
    with ThreadPoolExecutor(16) as pool:
        got = list(pool.map(lambda j: _fetch(j[2], j[3], j[4]), jobs))
    files: dict[str, list[Path]] = {t: [] for t in SITE_TABLES}
    missing = set()
    for (day, table, *_), path in zip(jobs, got, strict=True):
        if path is not None:
            files[table].append(path)
        elif SITE_TABLES[table]:
            missing.add(day)
    # an optional table counts only for days that are not missing
    for table, required in SITE_TABLES.items():
        if not required:
            files[table] = [p for p in files[table] if not any(str(d) in p.name for d in missing)]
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


def _line_sort_key(line: str) -> tuple:
    digits = "".join(c for c in line if c.isdigit())
    return (line.startswith("N"), int(digits) if digits else 0, line)


def build(days: list[dt.date], files: dict[str, list[Path]], plans: list[Path], missing: list, out: Path) -> dict:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    lst = lambda ps: "[" + ", ".join(f"'{p}'" for p in ps) + "]"  # noqa: E731
    con.execute(f"CREATE VIEW line_hour AS SELECT * FROM read_parquet({lst(files['line_hour'])})")
    con.execute(f"CREATE VIEW sections AS SELECT * FROM read_parquet({lst(files['sections'])})")
    runtime_files = files.get("runtimes") or []
    con.execute(
        f"CREATE VIEW runtimes AS SELECT * FROM read_parquet({lst(runtime_files)})"
        if runtime_files
        else "CREATE VIEW runtimes AS SELECT NULL::DATE AS operating_day, NULL::VARCHAR AS line, NULL::INTEGER AS "
        "direction_id, NULL::VARCHAR AS band, NULL::BIGINT AS first_uic, NULL::BIGINT AS last_uic, "
        "NULL::INTEGER AS runtime_n, NULL::BIGINT AS runtime_sum_s WHERE false"
    )
    # each line's regular route per direction: the first -> last stop with the most scheduled trips in the period
    con.execute(
        """CREATE TABLE route AS
           SELECT line, direction_id, arg_max(first_uic, n) AS first_uic, arg_max(last_uic, n) AS last_uic
           FROM (SELECT line, direction_id, first_uic, last_uic, sum(runtime_n) AS n FROM runtimes
                 WHERE direction_id IS NOT NULL GROUP BY ALL)
           GROUP BY ALL"""
    )
    con.execute(f"CREATE VIEW plan AS SELECT * FROM read_parquet({lst(plans)}, union_by_name = true)")

    if out.exists():
        shutil.rmtree(out)
    for d in ("home", "lines", "stops", "departures"):
        (out / d).mkdir(parents=True)
    first = days[0]
    stop_lines = _departures(con, files.get("departures", []), out, first)

    value_cols = [c for c in con.table("line_hour").columns if c not in aggregate.KEYS and c in HOME_COLUMNS]
    sums = ", ".join(f"sum({c})::{'BIGINT' if c.endswith(('_sum', '_sum2', '_sum_s')) else 'INTEGER'} AS {c}"
                     for c in value_cols)  # fmt: skip
    con.execute(
        f"""CREATE TABLE home_day AS
            SELECT operating_day, line, {SITE_BAND} AS band, {sums}
            FROM (SELECT *, {metrics.band_sql("hour")} AS band FROM line_hour)
            GROUP BY ALL"""
    )
    # 12-month window as the site computes it (state.js periodRange), and the whole weeks inside it
    win_from = max(days[-1] - dt.timedelta(days=364), first)
    week_from = win_from + dt.timedelta(days=-win_from.weekday() % 7)
    week_to = days[-1] - dt.timedelta(days=(days[-1].weekday() + 1) % 7)  # last Sunday on or before the end
    recent_from = days[-1] - dt.timedelta(days=29)
    d = f"(operating_day - DATE '{first}')::INTEGER AS d"
    order = "ORDER BY line, band, operating_day"
    _write(out / "home" / "days.json", _columns(con, f"SELECT {d}, * EXCLUDE (operating_day) FROM home_day {order}"))
    _write(
        out / "home" / "recent.json",
        _columns(
            con,
            f"""SELECT {d}, * EXCLUDE (operating_day) FROM home_day
                WHERE operating_day >= DATE '{recent_from}'
                   OR (operating_day >= DATE '{win_from}' AND operating_day < DATE '{week_from}') {order}""",
        ),
    )
    _write(
        out / "home" / "weeks.json",
        _columns(
            con,
            f"""SELECT {d.replace("operating_day", "date_trunc('week', operating_day)::DATE")}, line, band,
                       {", ".join(f"sum({c})::BIGINT AS {c}" for c in value_cols)}
                FROM home_day WHERE operating_day BETWEEN DATE '{week_from}' AND DATE '{week_to}'
                GROUP BY ALL ORDER BY line, band, d""",
        ),
    )
    home_meta = {"recent_from": str(recent_from), "weeks": [str(week_from), str(week_to)]}

    # Direction names and stop sequences come from the newest week of schedules that has the line: a single day is
    # not enough (bus 64 runs one direction on weekdays and the other at weekends; tram 8 runs to Zoo on Sundays).
    con.execute(
        """CREATE TEMP TABLE plan_trip AS
           WITH t AS (
               SELECT line, direction_id, operating_day, trip_id, arg_max(stop_name, stop_seq) AS terminus,
                      string_agg(stop_uic::VARCHAR, ',' ORDER BY stop_seq) AS p
               FROM plan WHERE direction_id IS NOT NULL GROUP BY ALL)
           SELECT * FROM t
           QUALIFY operating_day > max(operating_day) OVER (PARTITION BY line) - INTERVAL 7 DAY"""
    )
    # direction names: the most common last stop of the scheduled trips that week
    directions = {
        (line, d): name
        for line, d, name in con.sql(
            """SELECT line, direction_id, terminus FROM plan_trip GROUP BY line, direction_id, terminus
               QUALIFY row_number() OVER (PARTITION BY line, direction_id ORDER BY count(*) DESC, terminus) = 1"""
        ).fetchall()
    }
    # each direction's usual stop sequence: the most common pattern that week
    sequences = {
        (line, d): [int(u) for u in pattern.split(",")]
        for line, d, pattern in con.sql(
            """SELECT line, direction_id, p FROM plan_trip GROUP BY line, direction_id, p
               QUALIFY row_number() OVER (PARTITION BY line, direction_id ORDER BY count(*) DESC, p) = 1"""
        ).fetchall()
    }
    places = {
        uic: {"name": name, "lat": round(lat, 5), "lon": round(lon, 5)}
        for uic, name, lat, lon in con.sql(
            """SELECT stop_uic, arg_max(stop_name, operating_day), avg(stop_lat), avg(stop_lon)
               FROM plan WHERE stop_lat IS NOT NULL GROUP BY stop_uic"""
        ).fetchall()
    }
    with_data = {r[0] for r in con.sql("SELECT DISTINCT line FROM line_hour WHERE ev_measured > 0").fetchall()}
    scheduled = {r[0] for r in con.sql("SELECT DISTINCT line FROM line_hour WHERE ev_sched > 0").fetchall()}
    lines = []
    for line in sorted(config.CITY_LINES, key=_line_sort_key):
        entry = {
            "line": line,
            "mode": config.CITY_LINES[line],
            "has_data": line in with_data,
            "scheduled": line in scheduled,  # false for a line that has not started yet (e.g. a new line)
            "directions": {str(d): directions[(line, d)] for d in (0, 1) if (line, d) in directions},
        }
        lines.append(entry)
        seqs = {str(d): seq for (ln, d), seq in sorted(sequences.items()) if ln == line}
        hours = _columns(con, f"SELECT {d}, direction_id, hour, {', '.join(LINE_COLUMNS)} FROM line_hour "
                              f"WHERE line = '{line}' ORDER BY ALL")  # fmt: skip
        sections = _columns(con, f"SELECT {d}, direction_id, from_uic, to_uic, band, n, added_sum_s FROM sections "
                                 f"WHERE line = '{line}' ORDER BY ALL")  # fmt: skip
        routes = {
            str(dr): [a, b]
            for dr, a, b in con.sql(
                f"SELECT direction_id, first_uic, last_uic FROM route WHERE line = '{line}'"
            ).fetchall()
        }
        runtimes = _columns(
            con,
            f"""SELECT {d}, direction_id, band, sum(runtime_n)::INTEGER AS runtime_n,
                       sum(runtime_sum_s)::BIGINT AS runtime_sum_s
                FROM runtimes SEMI JOIN route USING (line, direction_id, first_uic, last_uic)
                WHERE line = '{line}' GROUP BY ALL ORDER BY ALL""",
        )
        used = (
            {u for r in routes.values() for u in r}
            | {u for seq in seqs.values() for u in seq}
            | set(sections.get("from_uic", []))
            | set(sections.get("to_uic", []))
        )
        _write(
            out / "lines" / f"{line}.json",
            {
                "hours": hours,
                "sections": sections,
                "sequences": seqs,
                # the scheduled running time on the regular route only (route: [first, last stop] per direction)
                "routes": routes,
                "runtimes": runtimes,
                # the stops of this line, per direction, that have a stop page for it
                "served": {
                    d: sorted(
                        str(u)
                        for u, entries in stop_lines.items()
                        for e in entries
                        if e["line"] == line and d in e["directions"]
                    )
                    for d in ("0", "1")
                },  # fmt: skip
                "stops": {str(u): places[u] for u in sorted(used) if u in places},
            },
        )

    stop_index = []
    for uic, served in sorted(stop_lines.items(), key=lambda kv: places.get(kv[0], {}).get("name", "")):
        name = places.get(uic, {}).get("name", str(uic))
        stop_index.append([str(uic), name, [s["line"] for s in served]])
        _write(out / "stops" / f"{uic}.json", {"name": name, "lines": served})
    meta = {
        "first_day": str(days[0]),
        "last_day": str(days[-1]),
        "missing_days": [str(d) for d in missing],
        "home": home_meta,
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
            "implausible": {"early_s": metrics.IMPLAUSIBLE_EARLY_S, "late_s": metrics.IMPLAUSIBLE_LATE_S},
        },
    }
    for name, obj in (("meta", meta), ("lines", lines), ("stop-index", stop_index)):
        _write(out / f"{name}.json", obj)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    return {"days": len(days), "missing": len(missing), "lines": len(lines), "stops": len(stop_index), "bytes": size}


SITE_BAND = (
    "CASE WHEN band IN ('peak_am', 'peak_pm') THEN "
    "CASE WHEN isodow(operating_day) <= 5 THEN 'peak' ELSE 'offpeak' END ELSE band END"
)


def _columns(con: duckdb.DuckDBPyConnection, sql: str) -> dict[str, list]:
    """A query result stored by column: {column: [values]}."""
    rel = con.sql(sql)
    rows = rel.fetchall()
    return {c: [r[i] for r in rows] for i, c in enumerate(rel.columns)}


def _write(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


STOP_LINE_MIN_DAYS = 30  # a line "serves" a stop if it departed there on this many days of the period


# One character per day in a departures file: not scheduled, cancelled, no measured time, or the delay bucket.
NOT_SCHEDULED, CANCELLED, UNKNOWN = ".", "x", "?"


def _departures(con: duckdb.DuckDBPyConnection, files: list[Path], out: Path, first: dt.date) -> dict[int, list]:
    """Write departures/<stop>/<line>.json. Returns stop -> [{line, directions}] for the stop pages.

    File: {"slots": [[direction, minute, start, codes], ...]}: one slot per scheduled minute and direction; codes
    has one character per day from day offset `start` on (see NOT_SCHEDULED etc.; a digit is the delay bucket).
    Two departures at the same minute on one day (rare) make two slots.
    """
    if not files:
        return {}
    con.execute(
        f"""CREATE TABLE dep AS SELECT * FROM read_parquet([{", ".join(f"'{p}'" for p in files)}])
            WHERE line IN (SELECT line FROM (VALUES {", ".join(f"('{ln}')" for ln in config.CITY_LINES)}) v(line))
              AND direction_id IS NOT NULL"""
    )
    con.execute(
        f"""CREATE TABLE served AS
            SELECT stop_uic, line, list(DISTINCT direction_id ORDER BY direction_id) AS dirs
            FROM dep GROUP BY stop_uic, line HAVING count(DISTINCT operating_day) >= {STOP_LINE_MIN_DAYS}"""
    )
    rows = con.sql(
        f"""SELECT stop_uic, line, direction_id, minute, k,
                   list((operating_day - DATE '{first}')::INTEGER ORDER BY operating_day) AS days,
                   list(CASE outcome WHEN 'measured' THEN coalesce(bucket::VARCHAR, '{UNKNOWN}')
                                     WHEN 'cancelled' THEN '{CANCELLED}' ELSE '{UNKNOWN}' END
                        ORDER BY operating_day) AS codes
            FROM (SELECT *, row_number() OVER (PARTITION BY stop_uic, line, direction_id, minute, operating_day) AS k
                  FROM dep SEMI JOIN served USING (stop_uic, line))
            GROUP BY ALL ORDER BY stop_uic, line, direction_id, minute, k"""
    ).fetchall()
    n_days = max((d for r in rows for d in r[5]), default=-1) + 1
    files_out: dict[tuple, list] = {}
    for stop, line, direction, minute, _k, day_list, codes in rows:
        chars = [NOT_SCHEDULED] * n_days
        for day, code in zip(day_list, codes, strict=True):
            chars[day] = code
        text = "".join(chars)
        start = len(text) - len(text.lstrip(NOT_SCHEDULED))
        files_out.setdefault((stop, line), []).append([direction, minute, start, text.strip(NOT_SCHEDULED)])
    for (stop, line), slots in files_out.items():
        dest = out / "departures" / str(stop) / f"{line}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        _write(dest, {"slots": slots})
    by_stop: dict[int, list[dict]] = {}
    served = con.sql("SELECT stop_uic, line, dirs FROM served").fetchall()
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
