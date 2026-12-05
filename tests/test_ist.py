from __future__ import annotations

import datetime as dt
import shutil

import pytest
from conftest import read_parquet, utc

from pipeline.ist import FormatError, transform

DEC1 = dt.date(2026, 12, 1)


@pytest.fixture
def dec1(fixtures, tmp_path):
    out = tmp_path / "ist.parquet"
    stats = transform(fixtures / "ist_2026-12-01.csv", out, DEC1)
    return stats, read_parquet(out)


def by_trip(rows, suffix):
    return [r for r in rows if r["trip_id"].endswith(suffix)]


def test_keeps_only_vbz_operators(dec1):
    stats, rows = dec1
    assert {r["operator_id"] for r in rows} == {"85:849", "85:3849"}
    assert stats == {"rows": 10, "trips": 4, "days": 1, "other_day": 0}


def test_row_order_and_stop_sequence(dec1):
    _, rows = dec1
    assert [r["row_in_file"] for r in rows] == sorted(r["row_in_file"] for r in rows)
    tram = by_trip(rows, "tram4")
    assert [r["stop_seq"] for r in tram] == [1, 2, 3]
    assert [r["stop_name"] for r in tram] == [
        "Zürich, Bahnhofstrasse/HB",
        "Zürich, Central",
        "Zürich, Rudolf-Brun-Brücke",
    ]


def test_bpuic_split_into_stop_and_platform(dec1):
    _, rows = dec1
    tram = by_trip(rows, "tram4")
    assert [(r["stop_uic"], r["platform"]) for r in tram] == [(8591067, "01"), (8588078, "02"), (8591327, None)]


def test_times_are_zurich_local_made_zone_aware(dec1):
    _, rows = dec1
    first = by_trip(rows, "tram4")[0]
    assert first["plan_arr"] is None and first["act_arr"] is None and first["arr_status"] is None
    assert first["plan_dep"] == utc(2026, 12, 1, 5, 33)  # 06:33 CET
    assert first["act_dep"] == utc(2026, 12, 1, 5, 33, 32)
    assert first["dep_status"] == "REAL"


def test_times_after_midnight_stay_on_the_operating_day(dec1):
    _, rows = dec1
    loop = by_trip(rows, "loop33")
    assert all(r["operating_day"] == DEC1 for r in loop)
    assert loop[1]["plan_dep"] == utc(2026, 12, 1, 23, 1)  # 02.12. 00:01 CET
    assert loop[2]["plan_arr"] == utc(2026, 12, 1, 23, 10)


def test_second_visit_of_a_stop_is_numbered(dec1):
    _, rows = dec1
    loop = by_trip(rows, "loop33")
    assert [(r["stop_uic"], r["stop_visit"]) for r in loop] == [(8591001, 1), (8591002, 1), (8591001, 2)]


def test_flags_and_trip_kinds(dec1):
    _, rows = dec1
    assert all(r["is_cancelled"] for r in by_trip(rows, "cancel31"))
    assert not any(r["is_cancelled"] for r in by_trip(rows, "tram4"))
    extra = by_trip(rows, "extra")
    assert all(r["is_additional"] and r["trip_kind"] == "itcs-dispo" for r in extra)
    assert {r["trip_kind"] for r in rows if not r["is_additional"]} == {"plan"}
    assert extra[1]["arr_status"] == "UNBEKANNT" and extra[1]["act_arr"] is None
    assert extra[0]["block_id"] is None


def test_spring_forward_delay_is_correct(fixtures, tmp_path):
    """29 March 2026: 01:59 CET planned, 03:01 CEST actual = 2 minutes late, not 62."""
    out = tmp_path / "ist.parquet"
    transform(fixtures / "ist_2026-03-28.csv", out, dt.date(2026, 3, 28))
    first = read_parquet(out)[0]
    assert (first["act_dep"] - first["plan_dep"]).total_seconds() == 120
    assert not first["dst_ambiguous"]


def test_fall_back_hour_is_flagged(fixtures, tmp_path):
    """25 October 2026: 02:00-02:59 happens twice; those events are flagged, the others are not."""
    out = tmp_path / "ist.parquet"
    transform(fixtures / "ist_2026-10-24.csv", out, dt.date(2026, 10, 24))
    assert [r["dst_ambiguous"] for r in read_parquet(out)] == [False, True, False]


def test_rejects_wrong_operating_day(fixtures, tmp_path):
    with pytest.raises(FormatError, match="another operating day"):
        transform(fixtures / "ist_2026-12-01.csv", tmp_path / "x.parquet", dt.date(2026, 12, 2))


def test_rejects_changed_header(fixtures, tmp_path):
    bad = tmp_path / "bad.csv"
    text = (fixtures / "ist_2026-12-01.csv").read_text().replace("BETREIBER_ID", "OPERATOR_ID", 1)
    bad.write_text(text)
    with pytest.raises(FormatError, match="unexpected columns"):
        transform(bad, tmp_path / "x.parquet", DEC1)


def test_rejects_file_without_vbz_rows(fixtures, tmp_path):
    lines = (fixtures / "ist_2026-12-01.csv").read_text().splitlines()
    bad = tmp_path / "bad.csv"
    bad.write_text("\n".join([lines[0], lines[1]]) + "\n")
    with pytest.raises(FormatError, match="no rows for operators"):
        transform(bad, tmp_path / "x.parquet", DEC1)


def test_is_idempotent(fixtures, tmp_path):
    out = tmp_path / "ist.parquet"
    csv = tmp_path / "in.csv"
    shutil.copy(fixtures / "ist_2026-12-01.csv", csv)
    transform(csv, out, DEC1)
    first = read_parquet(out)
    transform(csv, out, DEC1)
    assert read_parquet(out) == first
