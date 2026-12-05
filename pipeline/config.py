"""Constants shared by the pipeline. See docs/data-notes.md for where each one comes from."""

from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Zurich")
TZ_NAME = "Europe/Zurich"

# --- what counts as VBZ (data-notes §3) ---------------------------------------
OPERATOR_IDS = ("85:849", "85:3849")  # Ist-Daten BETREIBER_ID: buses (incl. night), trams
GTFS_AGENCY_IDS = ("849", "3849")  # the same operators in GTFS

# --- scope shown on the site: VBZ city network (data-notes §9) -----------------
# Hand-maintained. Re-check at every timetable change (second Sunday of December).
# The pipeline stores all VBZ lines; this list is applied when building aggregates.
CITY_TRAM_LINES = tuple(str(n) for n in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 50, 51))
CITY_BUS_LINES = tuple(
    str(n)
    for n in (31, 32, 33, 37, 38, 39, 40, 42, 44, 45, 46, 61, 62, 64, 66, 67, 69, 70, 72, 73, 75, 76, 77, 78, 80, 83)
    + (89, 91, 99)
)
CITY_NIGHT_LINES = tuple(f"N{n}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 17, 18, 33, 46, 71, 74, 75))
CITY_OTHER_LINES = ("23",)  # Rigiblick funicular: VBZ, in the city, but never has real-time data

# (operator id, line) pairs in scope. Tram-replacement buses run under the tram operator with the
# tram's line number, so they are covered too.
CITY_SCOPE = frozenset(
    [("85:3849", line) for line in CITY_TRAM_LINES]
    + [("85:849", line) for line in CITY_BUS_LINES + CITY_NIGHT_LINES + CITY_OTHER_LINES]
)

# --- sources (data-notes §1) ----------------------------------------------------
USER_AGENT = "vbzstats/0.1 (+https://github.com/infogrind/vbzstats)"
IST_PORTAL_PAGE = "https://data.opentransportdata.swiss/en/dataset/ist-daten-v2"
IST_ARCHIVE_ZIP = "https://archive.opentransportdata.swiss/istdaten/{y}/ist-daten-v2-{y}-{m:02d}.zip"
IST_ARCHIVE_MEMBER = "{d}_IstDaten.csv"
GTFS_PORTAL_PAGE = "https://data.opentransportdata.swiss/en/dataset/timetable-{year}-gtfs2020"
GTFS_ARCHIVE_LIST = "https://archive.opentransportdata.swiss/timetable_gtfs.php"
GTFS_ARCHIVE_BASE = "https://archive.opentransportdata.swiss/"

# --- local storage ----------------------------------------------------------------
DATA_DIR = Path(os.environ.get("VBZSTATS_DATA", "data"))

# --- GitHub Release storage --------------------------------------------------------
DATA_RELEASE = "data-{month}"  # month = YYYY-MM
AGG_RELEASE = "agg-{month}"  # daily aggregate tables (pipeline/aggregate.py)
GTFS_RELEASE = "gtfs-vbz-{month}"  # month the GTFS version was published; keeps releases small
