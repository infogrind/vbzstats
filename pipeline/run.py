"""Process one operating day end to end. Idempotent: re-running overwrites the outputs."""

from __future__ import annotations

import datetime as dt
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from pipeline import config, gtfs, ist, sources
from pipeline.store import Releases

log = logging.getLogger(__name__)

# Stop trying further GTFS versions once this share of the day's scheduled Ist trips is matched.
GOOD_ENOUGH = 0.99


@dataclass
class Paths:
    root: Path

    def ist(self, day: dt.date) -> Path:
        return self.root / "ist" / f"{day:%Y-%m}" / f"ist-{day}.parquet"

    def plan(self, day: dt.date) -> Path:
        return self.root / "plan" / f"{day:%Y-%m}" / f"plan-{day}.parquet"

    def csv(self, day: dt.date) -> Path:
        return self.root / "tmp" / f"{day}_istdaten.csv"

    def gtfs_subset(self, version: sources.GtfsVersion) -> Path:
        return self.root / "gtfs" / version.name

    def gtfs_archive(self, version: sources.GtfsVersion) -> Path:
        return self.root / "gtfs" / f"gtfs-vbz-{version.name}.zip"


def data_release(day: dt.date) -> str:
    return config.DATA_RELEASE.format(month=f"{day:%Y-%m}")


def gtfs_release(version: sources.GtfsVersion) -> str:
    return config.GTFS_RELEASE.format(month=f"{version.published:%Y-%m}")


def ensure_gtfs_subset(version: sources.GtfsVersion, paths: Paths, releases: Releases | None) -> Path:
    """Local cache -> release asset -> build from the national feed (and publish it)."""
    subset = paths.gtfs_subset(version)
    if subset.is_dir():
        return subset
    archive = paths.gtfs_archive(version)
    if releases and archive.name in releases.assets(gtfs_release(version)):
        log.info("GTFS %s: from release", version.name)
        releases.download(gtfs_release(version), archive.name, archive.parent)
        gtfs.unpack(archive, subset)
        return subset
    gtfs.build_subset(version, subset, work_dir=paths.root)
    if releases:
        gtfs.pack(subset, archive)
        releases.ensure(
            gtfs_release(version),
            f"GTFS static, VBZ subset ({version.published:%Y-%m})",
            "VBZ-only cut (agencies 849, 3849) of each national GTFS version used by the pipeline. "
            "Source: opentransportdata.swiss. One zip of Parquet files per version.",
        )
        releases.upload(gtfs_release(version), [archive])
    return subset


def choose_gtfs(
    day: dt.date, ist_parquet: Path, paths: Paths, releases: Releases | None
) -> tuple[sources.GtfsVersion, Path, int, int]:
    """The candidate version that knows the most of the day's scheduled Ist trips by id."""
    best = None
    for version in sources.gtfs_candidates(day):
        subset = ensure_gtfs_subset(version, paths, releases)
        matched, total = gtfs.match_score(subset, day, ist_parquet)
        log.info("GTFS %s for %s: %d/%d trips matched", version.name, day, matched, total)
        if best is None or matched > best[2]:
            best = (version, subset, matched, total)
        if total and matched / total >= GOOD_ENOUGH:
            break
    assert best is not None
    return best


def _ensure_local_ist(day: dt.date, paths: Paths, releases: Releases | None) -> Path:
    path = paths.ist(day)
    if not path.exists():
        if releases is None or path.name not in releases.assets(data_release(day)):
            raise FileNotFoundError(f"{path} not found locally or in release {data_release(day)}")
        releases.download(data_release(day), path.name, path.parent)
    return path


def run_day(
    day: dt.date,
    *,
    root: Path,
    releases: Releases | None,
    skip_existing: bool = False,
    plan_only: bool = False,
) -> dict:
    """Ist-Daten -> ist-DAY.parquet, GTFS -> plan-DAY.parquet, then optionally upload both.

    plan_only: keep the existing ist-DAY.parquet and only (re)build the schedule. Used to refresh a
    recent day once later GTFS versions exist.
    """
    paths = Paths(root)
    tag = data_release(day)
    outputs = [paths.ist(day), paths.plan(day)]
    if skip_existing:
        have = releases.assets(tag) if releases else {p.name for p in outputs if p.exists()}
        if all(p.name in have for p in outputs):
            log.info("%s: already done, skipping", day)
            return {"day": str(day), "skipped": True}

    t0 = time.monotonic()
    summary: dict = {"day": str(day)}
    if plan_only:
        _ensure_local_ist(day, paths, releases)
        outputs = [paths.plan(day)]
    else:
        csv = paths.csv(day)
        try:
            _, summary["source"] = sources.fetch_ist(day, csv)
            stats = ist.transform(csv, paths.ist(day), day)
        finally:
            csv.unlink(missing_ok=True)
        summary |= {"ist_rows": stats["rows"], "ist_trips": stats["trips"]}

    version, subset, matched, total = choose_gtfs(day, paths.ist(day), paths, releases)
    planned = gtfs.write_schedule(subset, day, paths.plan(day), version.name)
    summary |= {
        "plan_events": planned,
        "gtfs_version": version.name,
        "trips_matched": f"{matched}/{total}",
    }

    if releases:
        releases.ensure(
            tag,
            f"VBZ data {day:%Y-%m}",
            "Per-day VBZ extracts. ist-*.parquet: actual times from Ist-Daten v2; "
            "plan-*.parquet: scheduled stop events from GTFS static. "
            "Source: opentransportdata.swiss. Schema: see pipeline/ist.py and pipeline/gtfs.py.",
        )
        releases.upload(tag, outputs)

    summary["seconds"] = round(time.monotonic() - t0, 1)
    log.info("%s", summary)
    return summary
