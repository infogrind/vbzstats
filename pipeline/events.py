"""One operating day's stop events: the GTFS schedule joined to Ist-Daten, in the city-network scope.

Table `events` (one row per stop event, see pipeline/metrics.py for the definitions):
    kind         'planned' (a scheduled GTFS stop, whether or not it ran) or 'extra' (an Ist-Daten event
                 with no scheduled counterpart: additional trips, diversion stops, trips GTFS does not know)
    plan_trip    GTFS trip (original_trip_id); NULL for extra events
    ist_trip     Ist-Daten trip; NULL if the scheduled trip is not in Ist-Daten
    link         how the two trips were linked: 'id', 'signature' or NULL
    direction_id GTFS direction; for extra trips inferred from their stop sequence (NULL if unclear)
    seq, is_first, is_last   position in the trip (GTFS order for planned, Ist-Daten order for extra)
    present, cancelled, ran, measured, delay_s, punct_s, bucket, hour, band, excluded ...

Table `trips`: one row per scheduled trip, with its outcome (metrics.TRIP_OUTCOME_SQL).
Table `extra_trips`: Ist-Daten trips not linked to any scheduled trip, that ran at one stop at least.

Trip linking (data-notes §5): first by trip id; the rest by their stop events - an Ist trip and a GTFS
trip of the same line are linked if they share most of their (stop, planned time) pairs and each is the
other's best match. That recovers trips whose ids were regenerated (trams 3, 17, 50, 51 in spring 2026).
Stops are matched within a linked trip by (stop UIC, n-th visit of that stop), so loops work and a
change of platform does not matter.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb

from pipeline import config, metrics
from pipeline.config import TZ_NAME
from pipeline.days import fall_back_date, is_clock_change_night

IST_COLUMNS = (
    "trip_id, operator_id, line, is_cancelled, stop_uic, stop_seq, stop_visit, row_in_file, "
    "plan_arr, act_arr, arr_status, plan_dep, act_dep, dep_status, dst_ambiguous"
)
PLAN_COLUMNS = "trip_id, operator_id, line, direction_id, stop_seq, stop_visit, stop_uic, plan_arr, plan_dep"


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return con


def _scope_values() -> str:
    return ", ".join(f"('{line}')" for line in config.CITY_LINES)


def _in_scope(path: Path, columns: str) -> str:
    """Rows of the city network, with both VBZ operator codes read as one (config.VBZ_OPERATOR): the trams moved
    from 85:3849 to 85:849 with timetable year 2027, and Ist-Daten and GTFS need not switch on the same day."""
    ops = ", ".join(f"'{o}'" for o in config.OPERATOR_IDS)
    cols = columns.replace("operator_id", f"'{config.VBZ_OPERATOR}' AS operator_id")
    return (
        f"SELECT {cols} FROM read_parquet('{path}') WHERE operator_id IN ({ops}) AND line IN (SELECT line FROM scope)"
    )


def _local(ts: str) -> str:
    return f"timezone('{TZ_NAME}', {ts})"


def build(con: duckdb.DuckDBPyConnection, ist: Path, plan: Path, day: dt.date) -> dict:
    """Create tables events, trips and extra_trips in `con`. Returns counts for the log."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE scope(line VARCHAR); INSERT INTO scope VALUES {_scope_values()}")
    con.execute(f"CREATE OR REPLACE TEMP TABLE ist AS {_in_scope(ist, IST_COLUMNS)}")
    con.execute(f"CREATE OR REPLACE TEMP TABLE plan AS {_in_scope(plan, PLAN_COLUMNS)}")
    _link_trips(con)
    _directions(con)
    _events(con, day)
    _trips(con)
    return dict(
        zip(
            ("plan_trips", "linked_by_id", "linked_by_signature", "extra_trips", "excluded_events", "implausible"),
            con.sql(
                """SELECT (SELECT count(*) FROM trips),
                          (SELECT count(*) FROM link WHERE how = 'id'),
                          (SELECT count(*) FROM link WHERE how = 'signature'),
                          (SELECT count(*) FROM extra_trips),
                          (SELECT count(*) FROM events WHERE excluded),
                          (SELECT count(*) FROM events WHERE implausible AND NOT excluded)"""
            ).fetchall()[0],
            strict=True,
        )
    )


def _link_trips(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE link AS
        SELECT DISTINCT trip_id AS ist_trip, trip_id AS plan_trip, 'id' AS how
        FROM ist SEMI JOIN (SELECT DISTINCT trip_id FROM plan) USING (trip_id);

        INSERT INTO link
        WITH ui AS (SELECT * FROM ist ANTI JOIN link ON ist.trip_id = link.ist_trip),
             up AS (SELECT * FROM plan ANTI JOIN link ON plan.trip_id = link.plan_trip),
             pairs AS (
                SELECT ui.trip_id AS ist_trip, up.trip_id AS plan_trip, count(*) AS n
                FROM ui JOIN up
                  ON ui.operator_id = up.operator_id AND ui.line = up.line AND ui.stop_uic = up.stop_uic
                 AND coalesce(ui.plan_dep, ui.plan_arr) = coalesce(up.plan_dep, up.plan_arr)
                GROUP BY ALL),
             sizes AS (SELECT trip_id AS ist_trip, count(*) AS n_ist FROM ui GROUP BY ALL),
             ranked AS (
                SELECT *,
                       row_number() OVER (PARTITION BY ist_trip ORDER BY n DESC, plan_trip) AS r_ist,
                       row_number() OVER (PARTITION BY plan_trip ORDER BY n DESC, ist_trip) AS r_plan
                FROM pairs JOIN sizes USING (ist_trip))
        SELECT ist_trip, plan_trip, 'signature'
        FROM ranked
        WHERE r_ist = 1 AND r_plan = 1 AND 2 * n >= n_ist AND n >= least(2, n_ist)
        """
    )


def _directions(con: duckdb.DuckDBPyConnection) -> None:
    """Table trip_dir(ist_trip, direction_id): from the linked GTFS trip, else by majority of stop pairs."""
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE trip_dir AS
        WITH plan_dir AS (SELECT DISTINCT trip_id, direction_id FROM plan),
             plan_pairs AS (
                SELECT DISTINCT operator_id, line, direction_id, stop_uic AS a,
                       lead(stop_uic) OVER (PARTITION BY trip_id ORDER BY stop_seq) AS b
                FROM plan),
             ist_pairs AS (
                SELECT trip_id, operator_id, line, stop_uic AS a,
                       lead(stop_uic) OVER (PARTITION BY trip_id ORDER BY stop_seq) AS b
                FROM ist ANTI JOIN link ON ist.trip_id = link.ist_trip),
             votes AS (
                SELECT trip_id, direction_id, count(*) AS n
                FROM ist_pairs i JOIN plan_pairs p USING (operator_id, line, a, b)
                GROUP BY ALL),
             best AS (
                SELECT trip_id, direction_id, n, count(*) OVER (PARTITION BY trip_id, n) AS ties,
                       max(n) OVER (PARTITION BY trip_id) AS top
                FROM votes)
        SELECT link.ist_trip, plan_dir.direction_id
        FROM link JOIN plan_dir ON plan_dir.trip_id = link.plan_trip
        UNION ALL
        SELECT trip_id, direction_id FROM best WHERE n = top AND ties = 1
        """
    )


def _events(con: duckdb.DuckDBPyConnection, day: dt.date) -> None:
    fb = fall_back_date(day.year)

    def ambiguous(ts: str) -> str:
        local = _local(ts)
        return f"coalesce({local} >= TIMESTAMP '{fb} 02:00' AND {local} < TIMESTAMP '{fb} 03:00', false)"

    # On clock-change nights GTFS counts elapsed time, but the night network runs by the wall clock: after
    # 02:00 the two disagree by an hour (data-notes §9.2), so that part of the night is left out.
    change_night = "true" if is_clock_change_night(day) else "false"
    plausible = (f"(delay_raw <= {metrics.IMPLAUSIBLE_LATE_S} "
                 f"AND (is_last OR delay_raw >= -{metrics.IMPLAUSIBLE_EARLY_S}))")  # fmt: skip
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE ev AS
        WITH p AS (
            SELECT plan.*, link.ist_trip, link.how,
                   stop_seq = min(stop_seq) OVER w AS is_first,
                   stop_seq = max(stop_seq) OVER w AS is_last
            FROM plan LEFT JOIN link ON link.plan_trip = plan.trip_id
            WINDOW w AS (PARTITION BY plan.trip_id))
        SELECT p.operator_id, p.line, p.direction_id, 'planned' AS kind,
               p.trip_id AS plan_trip, p.ist_trip, p.how AS link,
               p.stop_uic, p.stop_seq AS seq, p.is_first, p.is_last,
               p.plan_arr AS gtfs_arr, p.plan_dep AS gtfs_dep,
               p.plan_arr, p.plan_dep,  -- the published timetable (metrics: Delay)
               i.act_arr, i.act_dep, i.arr_status, i.dep_status,
               i.row_in_file IS NOT NULL AS present,
               coalesce(i.is_cancelled, false) AS cancelled,
               coalesce(i.dst_ambiguous, false) AS dst_ambiguous,
               i.row_in_file
        FROM p LEFT JOIN ist i
          ON i.trip_id = p.ist_trip AND i.stop_uic = p.stop_uic AND i.stop_visit = p.stop_visit;

        INSERT INTO ev
        WITH i AS (
            SELECT ist.*,
                   stop_seq = min(stop_seq) OVER w AS is_first,
                   stop_seq = max(stop_seq) OVER w AS is_last
            FROM ist WINDOW w AS (PARTITION BY trip_id))
        SELECT i.operator_id, i.line, d.direction_id, 'extra',
               NULL, i.trip_id, NULL,
               i.stop_uic, i.stop_seq, i.is_first, i.is_last,
               NULL, NULL, i.plan_arr, i.plan_dep,
               i.act_arr, i.act_dep, i.arr_status, i.dep_status,
               true, i.is_cancelled, i.dst_ambiguous, i.row_in_file
        FROM i LEFT JOIN trip_dir d ON d.ist_trip = i.trip_id
        WHERE i.row_in_file NOT IN (SELECT row_in_file FROM ev WHERE row_in_file IS NOT NULL);

        CREATE OR REPLACE TEMP TABLE ev_ref AS
        SELECT *,
               CASE WHEN is_last THEN plan_arr ELSE coalesce(plan_dep, plan_arr) END AS plan_ref,
               CASE WHEN is_last THEN coalesce(gtfs_arr, plan_arr)
                    ELSE coalesce(gtfs_dep, plan_dep, gtfs_arr, plan_arr) END AS sched_ref,
               CASE WHEN is_last THEN act_arr ELSE act_dep END AS act_ref,
               CASE WHEN is_last THEN arr_status ELSE dep_status END AS ref_status,
               present AND NOT cancelled AS ran
        FROM ev;

        CREATE OR REPLACE TABLE events AS
        WITH e AS (
            SELECT *,
                   ran AND ref_status = 'REAL' AND act_ref IS NOT NULL AND plan_ref IS NOT NULL AS timed,
                   date_diff('second', plan_ref, act_ref) AS delay_raw,
                   hour({_local("sched_ref")}) + 24 * date_diff('day', DATE '{day}', {_local("sched_ref")}::DATE)
                       AS hour,
                   dst_ambiguous OR {ambiguous("act_ref")} AS dst_excluded
            FROM ev_ref)
        SELECT * EXCLUDE (delay_raw, dst_excluded, timed),
               timed AND NOT {plausible} AS implausible,
               timed AND {plausible} AS measured,
               dst_excluded OR ({change_night} AND hour >= 26) AS excluded,
               CASE WHEN measured THEN delay_raw END AS delay_s,
               CASE WHEN measured THEN CASE WHEN is_last THEN greatest(delay_raw, 0) ELSE delay_raw END END
                   AS punct_s,
               CASE WHEN measured THEN {metrics.bucket_sql("CASE WHEN is_last THEN greatest(delay_raw, 0) ELSE delay_raw END")} END
                   AS bucket,
               {metrics.band_sql("hour")} AS band
        FROM e
        """  # noqa: E501
    )


def _trips(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE OR REPLACE TABLE trips AS
        WITH t AS (
            SELECT operator_id, line, direction_id, plan_trip, any_value(link) AS link,
                   arg_min(hour, seq) AS hour, arg_min(band, seq) AS band,
                   count(*) AS n_stops,
                   arg_min(stop_uic, seq) AS first_uic, arg_max(stop_uic, seq) AS last_uic,
                   count(*) FILTER (WHERE present) AS n_present,
                   count(*) FILTER (WHERE ran) AS n_ran,
                   coalesce(bool_or(ran) FILTER (WHERE is_first), false) AS first_ran,
                   coalesce(bool_or(ran) FILTER (WHERE is_last), false) AS last_ran,
                   date_diff('second', max(gtfs_dep) FILTER (WHERE is_first), max(gtfs_arr) FILTER (WHERE is_last))
                       AS runtime_s
            FROM events WHERE kind = 'planned'
            GROUP BY operator_id, line, direction_id, plan_trip
            HAVING NOT bool_or(excluded))
        SELECT *, {metrics.TRIP_OUTCOME_SQL} AS outcome FROM t;

        CREATE OR REPLACE TABLE extra_trips AS
        SELECT operator_id, line, any_value(direction_id) AS direction_id, ist_trip,
               arg_min(hour, seq) AS hour, arg_min(band, seq) AS band
        FROM events
        WHERE kind = 'extra' AND ist_trip NOT IN (SELECT ist_trip FROM link)
        GROUP BY operator_id, line, ist_trip
        HAVING bool_or(ran) AND NOT bool_or(excluded);
        """
    )
