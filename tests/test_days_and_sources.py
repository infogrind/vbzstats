from __future__ import annotations

import datetime as dt

import pytest

from pipeline.config import TZ
from pipeline.days import date_range, fall_back_date, timetable_year, yesterday
from pipeline.sources import (
    GtfsVersion,
    NotPublishedYet,
    archive_gtfs_versions,
    candidate_versions,
    find_member,
    portal_gtfs_versions,
    portal_ist_links,
)

D = dt.date


@pytest.mark.parametrize(
    ("day", "year"),
    [
        (D(2025, 12, 13), 2025),
        (D(2025, 12, 14), 2026),  # FP2026 starts on the Sunday after the 2nd Saturday of December
        (D(2026, 6, 1), 2026),
        (D(2026, 12, 12), 2026),
        (D(2026, 12, 13), 2027),
    ],
)
def test_timetable_year(day, year):
    assert timetable_year(day) == year


def test_fall_back_date():
    assert fall_back_date(2026) == D(2026, 10, 25)
    assert fall_back_date(2025) == D(2025, 10, 26)


def test_yesterday_uses_zurich_time():
    # 23:30 UTC on 1 Dec is already 2 Dec in Zurich
    assert yesterday(dt.datetime(2026, 12, 1, 23, 30, tzinfo=dt.UTC)) == D(2026, 12, 1)
    assert yesterday(dt.datetime(2026, 12, 2, 8, 0, tzinfo=TZ)) == D(2026, 12, 1)


def test_date_range():
    assert date_range(D(2026, 2, 27), D(2026, 3, 1)) == [D(2026, 2, 27), D(2026, 2, 28), D(2026, 3, 1)]
    with pytest.raises(ValueError):
        date_range(D(2026, 3, 1), D(2026, 2, 1))


def test_portal_ist_links():
    html = (
        '<a href="https://data.opentransportdata.swiss/dataset/x/resource/abc/download/2026-12-04_istdaten.csv">'
        '<a href="/en/dataset/ist-daten-v2/resource/abc">'
    )
    assert portal_ist_links(html) == {
        D(2026, 12, 4): "https://data.opentransportdata.swiss/dataset/x/resource/abc/download/2026-12-04_istdaten.csv"
    }


def test_gtfs_version_listings():
    portal = '<a href="https://data.example/r/1/download/gtfs_fp2026_20261128.zip"> <a href="https://data.example/r/2/download/gtfs_fp2027_20261202.zip">'
    assert [v.name for v in portal_gtfs_versions(portal, 2026)] == ["fp2026-20261128"]
    archive = (
        '<a href="timetable_gtfs/timetable-2025-gtfs2020/GTFS_FP2025_2024-09-02.zip">'
        '<a href="timetable_gtfs/timetable-2025-gtfs2020/GTFS_FP2025_20251203.zip">'
        '<a href="timetable_gtfs/timetable-draft-gtfs/GTFS_FP2025_2024-05-29.zip">'
    )
    versions = archive_gtfs_versions(archive, 2025)
    assert [v.published for v in versions] == [D(2024, 9, 2), D(2025, 12, 3)]
    assert versions[1].url.endswith("timetable-2025-gtfs2020/GTFS_FP2025_20251203.zip")


def _v(*days: int) -> list[GtfsVersion]:
    return [GtfsVersion(D(2026, 3, d), 2026, f"u{d}") for d in days]


def test_candidate_versions_start_with_newest_not_after_the_day_then_nearest():
    versions = _v(1, 18, 21, 25, 28) + [GtfsVersion(D(2026, 4, 1), 2026, "a1"), GtfsVersion(D(2026, 4, 8), 2026, "a8")]
    got = [f"{v.published:%m-%d}" for v in candidate_versions(D(2026, 3, 27), versions)]
    # guess: 25 March; then by distance: 28 Mar (1 day), 21 Mar (6), 1 Apr (5) ... within -7/+14 days
    assert got == ["03-25", "03-28", "04-01", "03-21", "04-08"]


def test_candidate_versions_fall_back_to_oldest():
    assert candidate_versions(D(2026, 2, 1), _v(18, 21))[0].published == D(2026, 3, 18)
    with pytest.raises(NotPublishedYet):
        candidate_versions(D(2026, 2, 1), [])


def test_find_member_ignores_case():
    names = ["2026-10-11_IstDaten.csv", "2026-10-12_istdaten.csv"]
    assert find_member(names, "2026-10-12_IstDaten.csv") == "2026-10-12_istdaten.csv"
    assert find_member(names, "2026-10-11_IstDaten.csv") == "2026-10-11_IstDaten.csv"
    assert find_member(names, "2026-10-13_IstDaten.csv") is None
