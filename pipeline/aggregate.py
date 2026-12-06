"""Daily aggregate tables, built from the day's events (pipeline/events.py). Definitions: pipeline/metrics.py.

All columns except the keys are additive counts and sums: to get a figure for a period, a group of lines
or a time band, sum the rows first and then apply the formulas in metrics.py (shares, wait times).

line_hour   operating_day, operator_id, line, direction_id, hour
            Everything for the home page, sparklines, trends and the hour x weekday heatmap:
            event coverage, delay histogram, first-stop delay, EWT sums, trip outcomes, scheduled running time.
stop_band   operating_day, operator_id, line, direction_id, stop_uic, band
            The same event figures per stop (no trip figures).
sections    operating_day, operator_id, line, direction_id, from_uic, to_uic, band
            Delay added between consecutive scheduled stops.

departures  operating_day, line, direction_id, stop_uic, minute: one row per scheduled departure (not additive):
            its outcome ('measured', 'cancelled', 'unknown') and, if measured, its delay bucket. For the stop page
            ("your tram at around 08:00 was on time on N of M days"). minute = scheduled wall-clock minute counted
            from the start of the operating day (00:30 after midnight = 1470).

runtimes    operating_day, line, direction_id, band, first_uic, last_uic
            Scheduled running time of the planned trips, per route (first and last stop), so that the site can
            follow the same route over time: short trips (split service, diversions, trips to the depot) would
            otherwise pull the average down. line_hour's runtime_n / runtime_sum_s sum over all routes.

direction_id is NULL for extra trips whose direction could not be inferred.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb

from pipeline import events, metrics
from pipeline.config import TZ_NAME

TABLES = ("line_hour", "stop_band", "sections", "departures", "runtimes")
# Key columns of any aggregate table; every other column is an additive count or sum.
KEYS = frozenset(
    {
        "operating_day",
        "operator_id",
        "line",
        "direction_id",
        "hour",
        "stop_uic",
        "band",
        "from_uic",
        "to_uic",
        "minute",
        "first_uic",
        "last_uic",
    }
)

_D = metrics.BUCKETS
EVENT_COUNTS = f"""
    count(*) FILTER (WHERE kind = 'planned')                       AS ev_sched,
    count(*) FILTER (WHERE kind = 'planned' AND present)           AS ev_present,
    count(*) FILTER (WHERE kind = 'planned' AND ran)               AS ev_ran,
    count(*) FILTER (WHERE kind = 'planned' AND cancelled)         AS ev_cancelled,
    count(*) FILTER (WHERE kind = 'planned' AND measured)          AS ev_measured,
    count(*) FILTER (WHERE kind = 'extra' AND ran)                 AS ev_extra_ran,
    count(*) FILTER (WHERE kind = 'extra' AND measured)            AS ev_extra_measured,
    count(*) FILTER (WHERE measured AND NOT is_last)               AS m_dep,
    {", ".join(f"count(*) FILTER (WHERE bucket = {i}) AS {name}" for i, name in enumerate(_D))},
    count(*) FILTER (WHERE kind = 'planned' AND measured AND is_first)           AS first_n,
    sum(delay_s) FILTER (WHERE kind = 'planned' AND measured AND is_first)       AS first_delay_sum_s
"""
HEADWAY_SUMS = """
    count(*) FILTER (WHERE series = 's') AS hs_n,
    sum(h) FILTER (WHERE series = 's')   AS hs_sum,
    sum(h * h) FILTER (WHERE series = 's') AS hs_sum2,
    count(*) FILTER (WHERE series = 'a') AS ha_n,
    sum(h) FILTER (WHERE series = 'a')   AS ha_sum,
    sum(h * h) FILTER (WHERE series = 'a') AS ha_sum2
"""
TRIP_COUNTS = f"""
    count(*) AS trips_sched,
    {", ".join(f"count(*) FILTER (WHERE outcome = '{o}') AS trips_{o}" for o in metrics.TRIP_OUTCOMES)},
    count(runtime_s) AS runtime_n,
    sum(runtime_s) AS runtime_sum_s
"""


def _headways(con: duckdb.DuckDBPyConnection) -> None:
    """Table hw(series 's'|'a', keys..., stop_uic, hour, band, h): headways in high-frequency cells."""
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE hw AS
        WITH base AS (
            SELECT * FROM events WHERE NOT is_last AND NOT excluded AND direction_id IS NOT NULL),
        cells AS (
            SELECT operator_id, line, direction_id, stop_uic, hour FROM base WHERE kind = 'planned'
            GROUP BY ALL HAVING count(*) >= {metrics.HIGH_FREQUENCY_MIN_DEPARTURES}),
        s AS (
            SELECT operator_id, line, direction_id, stop_uic, hour, band,
                   date_diff('second', lag(sched_ref) OVER w, sched_ref) AS h
            FROM base WHERE kind = 'planned' AND (measured OR cancelled)
            WINDOW w AS (PARTITION BY operator_id, line, direction_id, stop_uic ORDER BY sched_ref)),
        a AS (
            SELECT operator_id, line, direction_id, stop_uic, hour, band,
                   date_diff('second', lag(act_ref) OVER w, act_ref) AS h
            FROM base WHERE measured
            WINDOW w AS (PARTITION BY operator_id, line, direction_id, stop_uic ORDER BY act_ref)),
        both_series AS (SELECT 's' AS series, * FROM s UNION ALL SELECT 'a', * FROM a)
        SELECT * FROM both_series SEMI JOIN cells USING (operator_id, line, direction_id, stop_uic, hour)
        WHERE h IS NOT NULL AND h <= {metrics.MAX_HEADWAY_S}
        """
    )


def _rollup(keys: str, with_trips: bool) -> str:
    parts = [
        f"SELECT {keys}, {EVENT_COUNTS} FROM events WHERE NOT excluded GROUP BY {keys}",
        f"SELECT {keys}, {HEADWAY_SUMS} FROM hw GROUP BY {keys}",
    ]
    if with_trips:
        parts += [
            f"SELECT {keys}, {TRIP_COUNTS} FROM trips GROUP BY {keys}",
            f"SELECT {keys}, count(*) AS trips_extra FROM extra_trips GROUP BY {keys}",
        ]
    return " UNION ALL BY NAME ".join(f"({p})" for p in parts)


def _table_sql(keys: str, with_trips: bool, day: dt.date) -> str:
    cols = [*EVENT_COLUMNS, *HEADWAY_COLUMNS] + (TRIP_COLUMNS if with_trips else [])
    sums = ", ".join(f"coalesce(sum({c}), 0)::{t} AS {c}" for c, t in cols)
    return f"""
        SELECT DATE '{day}' AS operating_day, {keys}, {sums}
        FROM ({_rollup(keys, with_trips)})
        GROUP BY {keys}
        ORDER BY {keys}
    """


EVENT_COLUMNS = [
    (c, "INTEGER")
    for c in (
        "ev_sched", "ev_present", "ev_ran", "ev_cancelled", "ev_measured", "ev_extra_ran", "ev_extra_measured",
        "m_dep", *_D, "first_n",
    )
] + [("first_delay_sum_s", "BIGINT")]  # fmt: skip
HEADWAY_COLUMNS = [
    ("hs_n", "INTEGER"), ("hs_sum", "BIGINT"), ("hs_sum2", "BIGINT"),
    ("ha_n", "INTEGER"), ("ha_sum", "BIGINT"), ("ha_sum2", "BIGINT"),
]  # fmt: skip
TRIP_COLUMNS = [(f"trips_{o}", "INTEGER") for o in ("sched", *metrics.TRIP_OUTCOMES, "extra")] + [
    ("runtime_n", "INTEGER"),
    ("runtime_sum_s", "BIGINT"),
]

SECTIONS_SQL = """
    WITH s AS (
        SELECT operator_id, line, direction_id, band, excluded, measured, delay_s,
               stop_uic AS from_uic,
               lead(stop_uic) OVER w AS to_uic,
               lead(measured) OVER w AS to_measured,
               lead(delay_s) OVER w AS to_delay_s,
               lead(excluded) OVER w AS to_excluded
        FROM events WHERE kind = 'planned'
        WINDOW w AS (PARTITION BY plan_trip ORDER BY seq))
    SELECT DATE '{day}' AS operating_day, operator_id, line, direction_id, from_uic, to_uic, band,
           count(*)::INTEGER AS n_sched,
           count(*) FILTER (WHERE measured AND to_measured)::INTEGER AS n,
           coalesce(sum(to_delay_s - delay_s) FILTER (WHERE measured AND to_measured), 0)::BIGINT AS added_sum_s
    FROM s
    WHERE to_uic IS NOT NULL AND NOT excluded AND NOT to_excluded
    GROUP BY ALL
    ORDER BY ALL
"""


DEPARTURES_SQL = f"""
    SELECT DATE '{{day}}' AS operating_day, line, direction_id, stop_uic,
           (hour * 60 + minute(timezone('{TZ_NAME}', sched_ref)))::SMALLINT AS minute,
           CASE WHEN measured THEN 'measured' WHEN cancelled THEN 'cancelled' ELSE 'unknown' END AS outcome,
           bucket::TINYINT AS bucket
    FROM events
    WHERE kind = 'planned' AND NOT is_last AND NOT excluded
    ORDER BY stop_uic, line, direction_id, minute
"""


RUNTIMES_SQL = """
    SELECT DATE '{day}' AS operating_day, line, direction_id, band, first_uic, last_uic,
           count(*)::INTEGER AS runtime_n, sum(runtime_s)::BIGINT AS runtime_sum_s
    FROM trips WHERE runtime_s IS NOT NULL
    GROUP BY ALL
    ORDER BY ALL
"""


def build(con: duckdb.DuckDBPyConnection, day: dt.date) -> dict[str, str]:
    """SQL of each aggregate table, for a connection on which events.build() has run."""
    _headways(con)
    return {
        "line_hour": _table_sql("operator_id, line, direction_id, hour", True, day),
        "stop_band": _table_sql("operator_id, line, direction_id, stop_uic, band", False, day),
        "sections": SECTIONS_SQL.format(day=day),
        "departures": DEPARTURES_SQL.format(day=day),
        "runtimes": RUNTIMES_SQL.format(day=day),
    }


def output_name(table: str, day: dt.date) -> str:
    return f"{table}-{day}.parquet"


def write_day(ist: Path, plan: Path, day: dt.date, out_dir: Path) -> tuple[list[Path], dict]:
    """Build the day's events and write one Parquet file per aggregate table. Returns (files, stats)."""
    con = events.connect()
    stats = events.build(con, ist, plan, day)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for table, sql in build(con, day).items():
        out = out_dir / output_name(table, day)
        tmp = out.with_suffix(".parquet.part")
        con.execute(f"COPY ({sql}) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd)")
        tmp.replace(out)
        files.append(out)
        stats[f"{table}_rows"] = con.sql(f"SELECT count(*) FROM read_parquet('{out}')").fetchall()[0][0]
    return files, stats
