"""Where to fetch Ist-Daten and GTFS for a given operating day (data-notes §1)."""

from __future__ import annotations

import datetime as dt
import io
import logging
import re
import shutil
import zipfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pipeline import config
from pipeline.days import timetable_year
from pipeline.http import CHUNK, HttpRangeFile, download, get_text

log = logging.getLogger(__name__)


class NotPublishedYet(Exception):
    """The requested day is not available from any source (yet)."""


# ------------------------------------------------------------------- Ist-Daten


def portal_ist_links(html: str) -> dict[dt.date, str]:
    """Daily CSV download links on the CKAN dataset page (the CKAN API answers 403 to anonymous use)."""
    out = {}
    for m in re.finditer(r'href="(https://[^"]+/download/(\d{4}-\d{2}-\d{2})_istdaten\.csv)"', html):
        out[dt.date.fromisoformat(m.group(2))] = m.group(1)
    return out


@cache
def _portal_ist_links() -> dict[dt.date, str]:
    return portal_ist_links(get_text(config.IST_PORTAL_PAGE))


def find_member(names: list[str], wanted: str) -> str | None:
    """Archive member names are not consistently cased (2026-10-12_istdaten.csv next to 2026-10-13_IstDaten.csv)."""
    return next((n for n in names if n.lower() == wanted.lower()), None)


def fetch_ist(day: dt.date, dest: Path) -> tuple[Path, str]:
    """Download the national Ist-Daten CSV for one operating day. Returns (path, source url).

    Recent days (about the last 50) come from the portal, older ones from the monthly archive ZIP,
    of which only the one member is read via HTTP Range requests (~50 MB instead of ~1.4 GB).
    """
    links = _portal_ist_links()
    if day in links:
        log.info("Ist-Daten %s: portal", day)
        return download(links[day], dest), links[day]

    url = config.IST_ARCHIVE_ZIP.format(y=day.year, m=day.month)
    member = config.IST_ARCHIVE_MEMBER.format(d=day.isoformat())
    log.info("Ist-Daten %s: archive %s", day, url)
    try:
        raw = io.BufferedReader(HttpRangeFile(url), buffer_size=CHUNK)
    except Exception as e:  # noqa: BLE001 - a missing monthly ZIP shows up as an HTTP error
        raise NotPublishedYet(f"{day}: not on the portal and archive {url} not readable ({e})") from e
    with zipfile.ZipFile(raw) as z:
        member = find_member(z.namelist(), member)
        if member is None:
            raise NotPublishedYet(f"{day}: not on the portal and not in {url}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        with z.open(member) as src, open(tmp, "wb") as f:
            shutil.copyfileobj(src, f, CHUNK)
        tmp.replace(dest)
    return dest, f"{url}#{member}"


# ------------------------------------------------------------------------ GTFS


@dataclass(frozen=True, order=True)
class GtfsVersion:
    published: dt.date  # first field: versions sort by publication date
    year: int  # timetable year (Fahrplanjahr)
    url: str

    @property
    def name(self) -> str:
        return f"fp{self.year}-{self.published:%Y%m%d}"


def portal_gtfs_versions(html: str, year: int) -> list[GtfsVersion]:
    out = set()
    for m in re.finditer(rf'href="(https://[^"]+/download/gtfs_fp{year}_(\d{{8}})\.zip)"', html):
        out.add(GtfsVersion(dt.datetime.strptime(m.group(2), "%Y%m%d").date(), year, m.group(1)))
    return sorted(out)


def archive_gtfs_versions(html: str, year: int) -> list[GtfsVersion]:
    """The archive uses two date formats: GTFS_FP2025_2024-09-02.zip and GTFS_FP2025_20251203.zip."""
    out = set()
    pattern = rf'href="(timetable_gtfs/timetable-{year}-gtfs2020/GTFS_FP{year}_(\d{{4}}-?\d{{2}}-?\d{{2}})\.zip)"'
    for m in re.finditer(pattern, html):
        published = (
            dt.date.fromisoformat(m.group(2))
            if "-" in m.group(2)
            else dt.datetime.strptime(m.group(2), "%Y%m%d").date()
        )
        out.add(GtfsVersion(published, year, config.GTFS_ARCHIVE_BASE + m.group(1)))
    return sorted(out)


@cache
def gtfs_versions(year: int) -> list[GtfsVersion]:
    """All known GTFS versions of a timetable year; the portal wins when both have the same date."""
    by_date: dict[dt.date, GtfsVersion] = {}
    for v in archive_gtfs_versions(get_text(config.GTFS_ARCHIVE_LIST), year):
        by_date[v.published] = v
    try:
        for v in portal_gtfs_versions(get_text(config.GTFS_PORTAL_PAGE.format(year=year)), year):
            by_date[v.published] = v
    except Exception as e:  # noqa: BLE001 - older years are no longer on the portal (404)
        log.info("GTFS fp%s: not on the portal (%s)", year, e)
    return sorted(by_date.values())


def candidate_versions(
    day: dt.date, versions: list[GtfsVersion], *, before: int = 7, after: int = 14
) -> list[GtfsVersion]:
    """Versions worth trying for a day, best guess first.

    The guess is the newest version published on or before the day (the timetable as planned at the
    time). Its neighbours up to `before` days earlier and `after` days later are also tried, because
    trip ids sometimes only match a later version (data-notes §5). Falls back to the oldest version if
    every version was published after the day.
    """
    if not versions:
        raise NotPublishedYet(f"{day}: no GTFS version found for timetable year {timetable_year(day)}")
    earlier = [v for v in versions if v.published <= day]
    guess = earlier[-1] if earlier else versions[0]
    window = [
        v
        for v in versions
        if day - dt.timedelta(days=before) <= v.published <= day + dt.timedelta(days=after) and v != guess
    ]
    return [guess, *sorted(window, key=lambda v: abs((v.published - day).days))]


def gtfs_candidates(day: dt.date) -> list[GtfsVersion]:
    return candidate_versions(day, gtfs_versions(timetable_year(day)))
