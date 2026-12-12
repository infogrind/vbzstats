"""Constants shared by the pipeline. See docs/data-notes.md for where each one comes from."""

from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Zurich")
TZ_NAME = "Europe/Zurich"

# --- what counts as VBZ (data-notes §3) ---------------------------------------
# Until timetable year 2026 the trams ran under 85:3849 and the buses under 85:849. From timetable year 2027
# (2026-12-13) GTFS lists every VBZ line under 849. The code says nothing about the mode, so the pipeline reads
# both codes as one operator (VBZ_OPERATOR) and takes the mode from the line lists below.
OPERATOR_IDS = ("85:849", "85:3849")  # Ist-Daten BETREIBER_ID
GTFS_AGENCY_IDS = ("849", "3849")  # the same operators in GTFS
VBZ_OPERATOR = "85:849"  # the single operator id events and aggregates carry

# --- scope shown on the site: VBZ city network (data-notes §9) -----------------
# Hand-maintained. Re-check at every timetable change (second Sunday of December).
# The pipeline stores all VBZ lines; this list is applied when building aggregates.
# Lines that stopped running stay listed, so the 12-month views keep their history.
CITY_TRAM_LINES = tuple(str(n) for n in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 50, 51))
CITY_BUS_LINES = tuple(
    str(n)
    for n in (31, 32, 33, 37, 38, 39, 40, 42, 43, 44, 45, 46, 61, 62, 64, 66, 67, 69, 70, 72, 73, 75, 76, 77, 78)
    + (80, 83, 89, 91, 99)
)
CITY_NIGHT_LINES = tuple(
    f"N{n}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 17, 18, 33, 46, 71, 74, 75, 80)
)
CITY_OTHER_LINES = ("23",)  # Rigiblick funicular: VBZ, in the city, but never has real-time data

# line -> mode, in display order. A tram-replacement bus runs with the tram's line number, so it counts as the tram.
CITY_LINES = {
    **{line: "tram" for line in CITY_TRAM_LINES},
    **{line: "bus" for line in CITY_BUS_LINES},
    **{line: "night" for line in CITY_NIGHT_LINES},
    **{line: "other" for line in CITY_OTHER_LINES},
}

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
