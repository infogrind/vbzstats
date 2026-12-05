from __future__ import annotations

import datetime as dt

import pytest
from conftest import read_parquet, utc

from pipeline import gtfs
from pipeline.ist import transform

DEC1 = dt.date(2026, 12, 1)  # a Tuesday


@pytest.fixture(params=["gtfs_new", "gtfs_old"])
def subset(request, fixtures, tmp_path):
    """The VBZ subset of a fixture feed, in the newer and the older stops format."""
    out = tmp_path / "subset"
    gtfs.build_subset_from_dir(fixtures / request.param, out)
    return out


def schedule(subset, day, tmp_path):
    out = tmp_path / f"plan-{day}.parquet"
    n = gtfs.write_schedule(subset, day, out, "fp2026-test")
    rows = read_parquet(out)
    assert n == len(rows)
    return rows


def test_subset_keeps_only_vbz_agencies(subset):
    routes = read_parquet(subset / "routes.parquet")
    assert {r["agency_id"] for r in routes} == {"849", "3849"}
    trips = read_parquet(subset / "trips.parquet")
    assert "g-sbb" not in {t["trip_id"] for t in trips}


def test_stop_keys_are_normalised_across_formats(subset):
    stops = {s["sloid"]: s["stop_uic"] for s in read_parquet(subset / "stops.parquet")}
    assert stops["ch:1:sloid:91067::1"] == 8591067
    assert stops["ch:1:sloid:91001::2"] == 8591001
    # newer format with an empty didok: derived from the SLOID
    assert stops["ch:1:sloid:3059::0"] == 8503059
    assert "8503000:0:3" not in stops  # SBB stop, not used by VBZ


def test_active_services_follow_calendar_and_exceptions(subset, tmp_path):
    trips = {r["trip_id"].split(":")[-1] for r in schedule(subset, DEC1, tmp_path)}
    # WD runs on weekdays; HOL is added by calendar_dates; WDX is removed by calendar_dates; SA is Saturday only
    assert trips == {"tram4", "loop33", "holiday"}


def test_schedule_columns_and_local_times(subset, tmp_path):
    rows = schedule(subset, DEC1, tmp_path)
    tram = [r for r in rows if r["trip_id"].endswith("tram4")]
    assert [r["stop_seq"] for r in tram] == [1, 2, 3]
    assert tram[0]["plan_dep"] == utc(2026, 12, 1, 5, 33)  # 06:33 CET
    assert tram[0]["operator_id"] == "85:3849" and tram[0]["line"] == "4" and tram[0]["route_desc"] == "T"
    assert tram[0]["gtfs_version"] == "fp2026-test"
    assert tram[0]["stop_lat"] == pytest.approx(47.37)


def test_times_past_24h_and_loops(subset, tmp_path):
    loop = sorted(
        (r for r in schedule(subset, DEC1, tmp_path) if r["trip_id"].endswith("loop33")), key=lambda r: r["stop_seq"]
    )
    assert loop[1]["plan_arr"] == utc(2026, 12, 1, 22, 58)
    assert loop[1]["plan_dep"] == utc(2026, 12, 1, 23, 1)  # "24:01:00" = 00:01 CET next calendar day
    assert [(r["stop_uic"], r["stop_visit"]) for r in loop] == [(8591001, 1), (8591002, 1), (8591001, 2)]


def test_dst_night_uses_noon_minus_12h(subset, tmp_path):
    """Service day 28 March 2026: "25:59" is 01:59 CET, "26:05" is 03:05 CEST (clocks skip 02:00-03:00)."""
    n1 = sorted(schedule(subset, dt.date(2026, 3, 28), tmp_path), key=lambda r: r["stop_seq"])
    assert [r["plan_dep"] for r in n1] == [utc(2026, 3, 29, 0, 59), utc(2026, 3, 29, 1, 5)]
    assert n1[1]["drop_off_type"] == 1


def test_schedule_and_ist_agree_on_the_dst_night(subset, fixtures, tmp_path):
    ist_out = tmp_path / "ist.parquet"
    transform(fixtures / "ist_2026-03-28.csv", ist_out, dt.date(2026, 3, 28))
    ist = read_parquet(ist_out)
    plan = sorted(schedule(subset, dt.date(2026, 3, 28), tmp_path), key=lambda r: r["stop_seq"])
    assert ist[0]["plan_dep"] == plan[0]["plan_dep"]
    assert ist[1]["plan_arr"] == plan[1]["plan_arr"]


def test_match_score(subset, fixtures, tmp_path):
    ist_out = tmp_path / "ist.parquet"
    transform(fixtures / "ist_2026-12-01.csv", ist_out, DEC1)
    # Ist has scheduled trips tram4, loop33, cancel31 (the itcs-dispo trip does not count); GTFS knows two
    assert gtfs.match_score(subset, DEC1, ist_out) == (2, 3)


def test_pack_and_unpack_roundtrip(subset, tmp_path):
    archive = gtfs.pack(subset, tmp_path / "s.zip")
    restored = tmp_path / "restored"
    gtfs.unpack(archive, restored)
    for t in gtfs.TABLES:
        assert read_parquet(restored / f"{t}.parquet") == read_parquet(subset / f"{t}.parquet")
