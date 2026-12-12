"""Metric tests on handcrafted days with answers worked out by hand (see each scenario's comments)."""

from __future__ import annotations

import datetime as dt

import duckdb
import pytest
from daybuilder import BUS, MISSING, Day

from pipeline import aggregate, events, metrics
from pipeline.days import is_clock_change_night, spring_forward_date

DEC1 = dt.date(2026, 12, 1)
S1, S2, S3 = 8591001, 8591002, 8591003


def _sql(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    rel = con.sql(sql)
    return [dict(zip(rel.columns, r, strict=True)) for r in rel.fetchall()]


def _build(tmp_path, d: Day) -> tuple[duckdb.DuckDBPyConnection, dict]:
    ist, plan = d.write(tmp_path)
    con = events.connect()
    stats = events.build(con, ist, plan, d.day)
    tables = aggregate.build(con, d.day)
    for name, sql in tables.items():
        con.execute(f"CREATE TABLE agg_{name} AS {sql}")
    return con, stats


def _total(con, table: str, where: str = "true") -> dict:
    cols = [c for c in con.table(f"agg_{table}").columns if c not in aggregate.KEYS]
    return _sql(con, f"SELECT {', '.join(f'sum({c})::BIGINT AS {c}' for c in cols)} FROM agg_{table} WHERE {where}")[0]


# ---------------------------------------------------------------- pure formulas


def test_delay_shares_official_and_strict():
    counts = dict(zip(metrics.BUCKETS, (1, 1, 6, 2, 1, 1), strict=True)) | {"m_dep": 8}
    off = metrics.delay_shares(counts)
    assert off == {
        "on_time": 9 / 12,  # -60 <= d < 120
        "early": 1 / 12,
        "late": 1 / 12,
        "very_late": 1 / 12,
        "early_departures": 1 / 8,
        "measured": 12,
    }
    strict = metrics.delay_shares(counts, metrics.STRICT)
    assert strict["on_time"] == 6 / 12  # 0 <= d < 60
    assert strict["early"] == 2 / 12
    assert strict["late"] == 3 / 12  # 60 <= d < 300
    assert metrics.delay_shares(dict.fromkeys(metrics.BUCKETS, 0))["on_time"] is None


def test_thresholds_must_sit_on_histogram_edges():
    with pytest.raises(ValueError):
        metrics.Thresholds("odd", early_s=30, late_s=120)
    with pytest.raises(ValueError):
        metrics.Thresholds("reversed", early_s=60, late_s=-60 + 0)


@pytest.mark.parametrize(
    ("delay", "bucket"),
    [(-61, 0), (-60, 1), (-1, 1), (0, 2), (59, 2), (60, 3), (119, 3), (120, 4), (299, 4), (300, 5)],
)
def test_bucket_boundaries(delay, bucket):
    assert duckdb.sql(f"SELECT {metrics.bucket_sql(str(delay))}").fetchall()[0][0] == bucket


BANDS = [(4, "night"), (5, "offpeak"), (6, "peak_am"), (9, "offpeak"), (16, "peak_pm"), (19, "offpeak"), (24, "night")]


@pytest.mark.parametrize(("hour", "band"), BANDS)
def test_bands(hour, band):
    assert duckdb.sql(f"SELECT {metrics.band_sql(str(hour))}").fetchall()[0][0] == band


def test_excess_wait_formula():
    # scheduled every 5 min; one of five trips cancelled -> actual headways 300, 600, 300
    assert metrics.wait_time(4 * 300, 4 * 300**2) == 150
    assert metrics.excess_wait(4 * 300, 4 * 300**2, 1200, 2 * 300**2 + 600**2) == 225 - 150
    assert metrics.excess_wait(0, 0, 0, 0) is None


def test_clock_change_nights():
    assert spring_forward_date(2026) == dt.date(2026, 3, 29)
    assert is_clock_change_night(dt.date(2026, 3, 28))
    assert is_clock_change_night(dt.date(2026, 10, 24))
    assert not is_clock_change_night(dt.date(2026, 10, 25))


# ---------------------------------------------------------------- one line, every kind of trip


@pytest.fixture
def mixed(tmp_path):
    """Line 4, direction 0, stops S1 -> S2 -> S3 (2 min apart). Delays are at S1 dep, S2 dep, S3 arr.

    A 08:00 ran:        +30 (on time), +150 (late), +400 (very late)
    B 08:10 ran, but its Ist id differs from GTFS (linked by signature):
                        -90 (early), 0 (on time), -120 arrival at the terminus (counts as 0: on time)
    C 08:20 cancelled at every stop
    D 08:30 not in Ist-Daten at all
    E 08:40 partial:    +10, +70, S3 missing
    P 08:50 ran:        -30, S2 only a forecast (not measured), +60
    X 09:00 extra trip (not in GTFS), S1 -> S2: +20, +5 (arrival at its last stop)
    """
    d = Day(DEC1)
    d.trip("A", d.at("08:00"), [S1, S2, S3], delays=[30, 150, 400])
    d.trip("B", d.at("08:10"), [S1, S2, S3], delays=[-90, 0, -120], ist_id="B-ist")
    d.trip("C", d.at("08:20"), [S1, S2, S3], cancelled=True, status=["PROGNOSE"] * 3)
    d.trip("D", d.at("08:30"), [S1, S2, S3], in_ist=False)
    d.trip("E", d.at("08:40"), [S1, S2, S3], delays=[10, 70, MISSING])
    d.trip("P", d.at("08:50"), [S1, S2, S3], delays=[-30, 0, 60], status=["REAL", "PROGNOSE", "REAL"])
    d.trip("X", d.at("09:00"), [S1, S2], delays=[20, 5], in_plan=False)
    return _build(tmp_path, d)


def test_trip_linking_and_outcomes(mixed):
    con, stats = mixed
    assert stats["linked_by_id"] == 4  # A, C, E, P
    assert stats["linked_by_signature"] == 1  # B
    assert stats["extra_trips"] == 1  # X
    outcomes = {r["plan_trip"]: r["outcome"] for r in _sql(con, "SELECT plan_trip, outcome FROM trips")}
    assert outcomes == {"A": "ran", "B": "ran", "C": "cancelled", "D": "no_data", "E": "partial", "P": "ran"}
    # the extra trip got its direction from its stop sequence
    assert _sql(con, "SELECT DISTINCT direction_id FROM events WHERE kind = 'extra'") == [{"direction_id": 0}]


def test_event_figures(mixed):
    con, _ = mixed
    t = _total(con, "line_hour")
    assert {k: t[k] for k in ("ev_sched", "ev_present", "ev_ran", "ev_cancelled", "ev_measured")} == {
        "ev_sched": 18,
        "ev_present": 14,  # D missing (3), E's S3 missing
        "ev_ran": 11,  # minus C's 3 cancelled
        "ev_cancelled": 3,
        "ev_measured": 10,  # minus P's forecast at S2
    }
    assert (t["ev_extra_ran"], t["ev_extra_measured"]) == (2, 2)
    assert [t[b] for b in metrics.BUCKETS] == [1, 1, 6, 2, 1, 1]
    assert t["m_dep"] == 8  # measured departures: A2 B2 E2 P1 X1
    shares = metrics.delay_shares(t)
    assert shares["on_time"] == 9 / 12
    assert shares["early_departures"] == 1 / 8
    assert (t["first_n"], t["first_delay_sum_s"]) == (4, 30 - 90 + 10 - 30)
    # stop_band holds the same event counts, split by stop
    s = _total(con, "stop_band")
    assert all(s[k] == t[k] for k in s)
    assert _total(con, "stop_band", f"stop_uic = {S3}")["ev_sched"] == 6


def test_trip_figures(mixed):
    con, _ = mixed
    t = _total(con, "line_hour")
    assert {k: t[k] for k in t if k.startswith("trips_")} == {
        "trips_sched": 6,
        "trips_ran": 3,
        "trips_partial": 1,
        "trips_cancelled": 1,
        "trips_no_data": 1,
        "trips_extra": 1,
    }
    assert (t["runtime_n"], t["runtime_sum_s"]) == (6, 6 * 240)


def test_runtimes_per_route(tmp_path):
    """Two full trips S1 -> S3 (4 min) and one short trip S1 -> S2 (2 min): one row per route."""
    d = Day(DEC1)
    d.trip("F1", d.at("08:00"), [S1, S2, S3], delays=[0, 0, 0])
    d.trip("F2", d.at("08:10"), [S1, S2, S3], cancelled=True, status=["PROGNOSE"] * 3)  # still scheduled
    d.trip("S", d.at("08:20"), [S1, S2], delays=[0, 0])
    con, _ = _build(tmp_path, d)
    rows = _sql(con, "SELECT first_uic, last_uic, runtime_n, runtime_sum_s FROM agg_runtimes ORDER BY last_uic")
    assert rows == [
        {"first_uic": S1, "last_uic": S2, "runtime_n": 1, "runtime_sum_s": 120},
        {"first_uic": S1, "last_uic": S3, "runtime_n": 2, "runtime_sum_s": 480},
    ]
    # line_hour sums over all routes
    t = _total(con, "line_hour")
    assert (t["runtime_n"], t["runtime_sum_s"]) == (3, 600)


def test_delay_added_per_section(mixed):
    con, _ = mixed
    rows = _sql(con, "SELECT from_uic, to_uic, n_sched, n, added_sum_s FROM agg_sections ORDER BY from_uic")
    assert rows == [
        # A +120, B +90, E +60; P is not measured at S2
        {"from_uic": S1, "to_uic": S2, "n_sched": 6, "n": 3, "added_sum_s": 120 + 90 + 60},
        # A +250, B -120 (raw arrival delay, not set to 0 here)
        {"from_uic": S2, "to_uic": S3, "n_sched": 6, "n": 2, "added_sum_s": 250 - 120},
    ]


def test_hour_and_band(mixed):
    con, _ = mixed
    rows = _sql(con, "SELECT hour, sum(ev_sched)::INT AS n FROM agg_line_hour GROUP BY hour ORDER BY hour")
    assert rows == [{"hour": 8, "n": 18}, {"hour": 9, "n": 0}]  # X ran at 09:00 but was not scheduled
    assert {r["band"] for r in _sql(con, "SELECT DISTINCT band FROM agg_stop_band")} == {"peak_am", "offpeak"}


# ---------------------------------------------------------------- excess wait time


def test_excess_wait_time(tmp_path):
    """Bus 33, S1 -> S2, every 5 min from 07:00 to 07:30 (7 trips), all exactly on time, except:
    07:10 cancelled; 07:35 present but only forecast (fate unknown); an early trip at 05:00.

    Scheduled series at S1: 07:00 ... 07:30, the cancelled trip included -> 6 headways of 300 s.
    Actual series: 07:00 07:05 07:15 07:20 07:25 07:30 -> 300 600 300 300 300.
    The 05:00 -> 07:00 headway (2 h) is over the limit; hour 5 is not high-frequency anyway.
    S2 is the last stop: nobody boards there, no headways.
    """
    d = Day(DEC1)
    kw = {"line": "33", "operator": BUS, "step_min": 3}
    d.trip("early", d.at("05:00"), [S1, S2], **kw)
    for m in range(0, 35, 5):
        d.trip(f"t{m}", d.at(f"07:{m:02d}"), [S1, S2], cancelled=(m == 10), **kw)
    d.trip("t35", d.at("07:35"), [S1, S2], status=["PROGNOSE", "PROGNOSE"], **kw)
    con, _ = _build(tmp_path, d)
    t = _total(con, "line_hour", "hour = 7")
    assert (t["hs_n"], t["hs_sum"], t["hs_sum2"]) == (6, 1800, 6 * 300**2)
    assert (t["ha_n"], t["ha_sum"], t["ha_sum2"]) == (5, 1800, 4 * 300**2 + 600**2)
    assert metrics.excess_wait(t["hs_sum"], t["hs_sum2"], t["ha_sum"], t["ha_sum2"]) == 200 - 150
    assert _total(con, "line_hour", "hour = 5")["hs_n"] == 0
    assert _total(con, "stop_band", f"stop_uic = {S2}")["hs_n"] == 0


def test_excess_wait_time_skips_gaps_in_the_data(tmp_path):
    """Bus 33 every 5 min, 07:00 to 07:55. No data at all from 07:20 to 07:35; 07:15 and 07:40, either side of
    the gap, flagged cancelled. Everything else on time.

    The gap splits the hour into two segments. A cancellation at the edge of a segment is dropped: we cannot
    tell how long passengers waited across it (the next vehicle on the other side of the gap is unknown).
    Segment 07:00-07:10 and segment 07:45-07:55: 2 + 2 headways of 300 s in both series, EWT 0.
    (Before, 07:10 -> 07:45 counted as one 35-min actual headway against 300 + 1500 s scheduled.)
    """
    d = Day(DEC1)
    kw = {"line": "33", "operator": BUS, "step_min": 3}
    for m in range(0, 60, 5):
        d.trip(f"t{m}", d.at(f"07:{m:02d}"), [S1, S2], cancelled=m in (15, 40), in_ist=not 20 <= m <= 35, **kw)
    con, _ = _build(tmp_path, d)
    t = _total(con, "line_hour", "hour = 7")
    assert (t["hs_n"], t["hs_sum"], t["hs_sum2"]) == (4, 1200, 4 * 300**2)
    assert (t["ha_n"], t["ha_sum"], t["ha_sum2"]) == (4, 1200, 4 * 300**2)


def test_excess_wait_time_counts_extra_trips_inside_the_segment(tmp_path):
    """Bus 33 every 5 min, 07:00 to 07:30, on time; 07:15 cancelled and replaced by an extra trip at 07:16.
    Two more extra trips, at 06:40 and 07:45, fall outside the stretch the timetable covers and are left out.

    Scheduled: 6 x 300 s. Actual: 07:00 05 10 16 20 25 30 -> 300 300 360 240 300 300 (same 1800 s in total).
    """
    d = Day(DEC1)
    kw = {"line": "33", "operator": BUS, "step_min": 3}
    for m in range(0, 35, 5):
        d.trip(f"t{m}", d.at(f"07:{m:02d}"), [S1, S2], cancelled=m == 15, **kw)
    for hhmm in ("06:40", "07:16", "07:45"):
        d.trip(f"x{hhmm}", d.at(hhmm), [S1, S2], in_plan=False, **kw)
    con, stats = _build(tmp_path, d)
    assert stats["extra_trips"] == 3
    t = _total(con, "line_hour")
    assert (t["hs_n"], t["hs_sum"], t["hs_sum2"]) == (6, 1800, 6 * 300**2)
    assert (t["ha_n"], t["ha_sum"], t["ha_sum2"]) == (6, 1800, 4 * 300**2 + 360**2 + 240**2)
    assert metrics.excess_wait(t["hs_sum"], t["hs_sum2"], t["ha_sum"], t["ha_sum2"]) == pytest.approx(
        (4 * 300**2 + 360**2 + 240**2) / 3600 - 150
    )


# ---------------------------------------------------------------- night, midnight and clock changes


def test_after_midnight_is_hour_24_and_night(tmp_path):
    d = Day(DEC1)
    d.trip("late", d.at("00:30", day_offset=1), [S1, S2, S3], line="N1", operator=BUS)
    con, _ = _build(tmp_path, d)
    assert _sql(con, "SELECT DISTINCT hour, band FROM events") == [{"hour": 24, "band": "night"}]


def test_clock_change_night_after_two_is_left_out(tmp_path):
    """Night of 24/25 Oct 2026. A trip at 01:30 counts; one at 03:30 is left out. A trip from 01:55 to 02:05
    is left out of the trip figures; its 01:55 event still counts."""
    d = Day(dt.date(2026, 10, 24))
    kw = {"line": "N1", "operator": BUS, "step_min": 10}
    d.trip("ok", d.at("01:30", 1), [S1, S2], **kw)
    d.trip("into", d.at("01:55", 1), [S1, S2], **kw)
    d.trip("three", d.at("03:30", 1), [S1, S2], **kw)
    con, stats = _build(tmp_path, d)
    assert [r["plan_trip"] for r in _sql(con, "SELECT plan_trip FROM trips")] == ["ok"]
    assert stats["excluded_events"] == 3
    assert _total(con, "line_hour")["ev_sched"] == 3


def test_out_of_scope_lines_are_ignored(tmp_path):
    d = Day(DEC1)
    d.trip("regional", d.at("08:00"), [S1, S2], line="745", operator=BUS)
    d.trip("city", d.at("08:00"), [S1, S2], line="33", operator=BUS)
    con, _ = _build(tmp_path, d)
    assert {r["line"] for r in _sql(con, "SELECT DISTINCT line FROM agg_line_hour")} == {"33"}


def test_departures_table(mixed):
    """One row per scheduled departure (last stops have none): A..E, P at S1 and S2 = 12 rows."""
    con, _ = mixed
    rows = _sql(con, f"SELECT minute, outcome, bucket FROM agg_departures WHERE stop_uic = {S1} ORDER BY minute")
    assert rows == [
        {"minute": 8 * 60 + 0, "outcome": "measured", "bucket": 2},  # A +30
        {"minute": 8 * 60 + 10, "outcome": "measured", "bucket": 0},  # B -90
        {"minute": 8 * 60 + 20, "outcome": "cancelled", "bucket": None},
        {"minute": 8 * 60 + 30, "outcome": "unknown", "bucket": None},  # D: no data
        {"minute": 8 * 60 + 40, "outcome": "measured", "bucket": 2},  # E +10
        {"minute": 8 * 60 + 50, "outcome": "measured", "bucket": 1},  # P -30
    ]
    assert _sql(con, f"SELECT count(*) AS n FROM agg_departures WHERE stop_uic = {S3}") == [{"n": 0}]
    assert _sql(con, "SELECT outcome FROM agg_departures WHERE stop_uic = 8591002 AND minute = 8 * 60 + 52") == [
        {"outcome": "unknown"}  # P at S2: only a forecast
    ]


def test_departures_after_midnight_count_past_1440(tmp_path):
    d = Day(DEC1)
    d.trip("late", d.at("00:30", day_offset=1), [S1, S2], line="N1", operator=BUS)
    con, _ = _build(tmp_path, d)
    assert _sql(con, "SELECT minute FROM agg_departures") == [{"minute": 24 * 60 + 30}]


def test_operator_codes_of_timetable_2027(tmp_path):
    """From 2026-12-13 GTFS lists the trams under 85:849 instead of 85:3849; Ist-Daten may switch later.
    Both codes are one operator, the scope is by line, and tram 12 under VBG (85:773) is not VBZ."""
    d = Day(dt.date(2026, 12, 14))
    d.trip("tram", d.at("08:00"), [S1, S2, S3], delays=[30, 30, 30])
    d.plan = [(r[0], BUS, *r[2:]) for r in d.plan]  # GTFS: the tram under 85:849; Ist-Daten keeps 85:3849
    d.trip("bus43", d.at("08:00"), [S1, S2], line="43", operator=BUS)
    d.trip("vbg12", d.at("08:00"), [S1, S2], line="12", operator="85:773")
    con, stats = _build(tmp_path, d)
    trips = _sql(con, "SELECT plan_trip, outcome FROM trips ORDER BY plan_trip")
    assert trips == [{"plan_trip": "bus43", "outcome": "ran"}, {"plan_trip": "tram", "outcome": "ran"}]
    assert stats["extra_trips"] == 0
    assert {r["operator_id"] for r in _sql(con, "SELECT DISTINCT operator_id FROM agg_line_hour")} == {BUS}
    assert _total(con, "line_hour", "line = '4'")["ev_measured"] == 3


def test_planned_time_is_the_published_timetable(tmp_path):
    """Ist-Daten's planned time can be frozen at a later minute during disruptions (data-notes §10); the delay
    is measured against GTFS. A trip 30 s late everywhere stays 30 s late."""
    d = Day(dt.date(2026, 12, 3))
    d.trip("t", d.at("07:00"), [S1, S2, S3], delays=[30, 30, 30])
    frozen = d.at("08:11")
    d.ist = [(*r[:8], frozen if r[8] else None, *r[9:11], frozen if r[11] else None, *r[12:]) for r in d.ist]
    con, stats = _build(tmp_path, d)
    assert {r["delay_s"] for r in _sql(con, "SELECT delay_s FROM events")} == {30}
    assert stats["implausible"] == 0


def test_implausible_times_are_not_measured(tmp_path):
    """A departure 20 min early or 3 h late is a vehicle in another trip's slot or a glitch: left out of
    punctuality, counted in coverage as present but not measured. Arriving early at the terminus is normal."""
    d = Day(dt.date(2026, 12, 3))
    d.trip("early", d.at("07:00"), [S1, S2, S3], delays=[-1200, 0, -600])  # S1 dep 20 min early; S3 arr 10 early
    d.trip("late", d.at("08:00"), [S1, S2, S3], delays=[0, 3 * 3600, 0])
    con, stats = _build(tmp_path, d)
    measured = {(r["plan_trip"], r["seq"]) for r in _sql(con, "SELECT plan_trip, seq FROM events WHERE measured")}
    assert measured == {("early", 2), ("early", 3), ("late", 1), ("late", 3)}
    assert stats["implausible"] == 2
    t = _total(con, "line_hour")
    assert (t["ev_ran"], t["ev_measured"]) == (6, 4)
    assert t["d_lt_m60"] == 0  # the terminus arrival counts as 0, the 20-min-early departure not at all
