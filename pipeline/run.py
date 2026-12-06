"""Process one operating day end to end. Idempotent: re-running overwrites the outputs."""

from __future__ import annotations

import datetime as dt
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from pipeline import aggregate, config, gtfs, ist, sources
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

    def aggregates(self, day: dt.date) -> list[Path]:
        return [self.root / "agg" / f"{day:%Y-%m}" / aggregate.output_name(t, day) for t in aggregate.TABLES]

    def csv(self, day: dt.date) -> Path:
        return self.root / "tmp" / f"{day}_istdaten.csv"

    def gtfs_subset(self, version: sources.GtfsVersion) -> Path:
        return self.root / "gtfs" / version.name

    def gtfs_archive(self, version: sources.GtfsVersion) -> Path:
        return self.root / "gtfs" / f"gtfs-vbz-{version.name}.zip"


def data_release(day: dt.date) -> str:
    return config.DATA_RELEASE.format(month=f"{day:%Y-%m}")


def agg_release(day: dt.date) -> str:
    return config.AGG_RELEASE.format(month=f"{day:%Y-%m}")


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


def _ensure_local(path: Path, tag: str, releases: Releases | None) -> Path:
    if not path.exists():
        if releases is None or path.name not in releases.assets(tag):
            raise FileNotFoundError(f"{path} not found locally or in release {tag}")
        releases.download(tag, path.name, path.parent)
    return path


def _have(paths: list[Path], tag: str, releases: Releases | None) -> bool:
    have = releases.assets(tag) if releases else {p.name for p in paths if p.exists()}
    return all(p.name in have for p in paths)


def run_day(
    day: dt.date,
    *,
    root: Path,
    releases: Releases | None,
    skip_existing: bool = False,
    plan_only: bool = False,
    aggregate_only: bool = False,
    tables: tuple[str, ...] | None = None,
) -> dict:
    """Ist-Daten -> ist-DAY.parquet, GTFS -> plan-DAY.parquet, both -> aggregate tables; optionally upload.

    plan_only: keep the existing ist-DAY.parquet, rebuild the schedule and the aggregates. Used to refresh a
        recent day once later GTFS versions exist.
    aggregate_only: keep ist and plan, rebuild only the aggregates (e.g. after a change to the metrics).
    skip_existing: skip the stages whose outputs already exist (in the releases if uploading).
    tables: upload only these aggregate tables (all are written locally). With aggregate_only, to publish a
        new table for past days without uploading the unchanged ones again (fewer GitHub API calls).
    """
    paths = Paths(root)
    tag, atag = data_release(day), agg_release(day)
    data_out, agg_out = [paths.ist(day), paths.plan(day)], paths.aggregates(day)
    if skip_existing and _have(agg_out, atag, releases):
        if _have(data_out, tag, releases):
            log.info("%s: already done, skipping", day)
            return {"day": str(day), "skipped": True}
    elif skip_existing and _have(data_out, tag, releases):
        aggregate_only = True

    t0 = time.monotonic()
    summary: dict = {"day": str(day)}
    if aggregate_only:
        for path in data_out:
            _ensure_local(path, tag, releases)
    else:
        _ist_and_plan(day, paths, releases, plan_only, summary)

    files, stats = aggregate.write_day(paths.ist(day), paths.plan(day), day, agg_out[0].parent)
    summary |= stats
    if releases:
        releases.ensure(
            atag,
            f"VBZ aggregates {day:%Y-%m}",
            f"Daily aggregate tables of the VBZ city network: {', '.join(aggregate.TABLES)}. "
            "Additive counts and sums; definitions in pipeline/metrics.py, schema in pipeline/aggregate.py.",
        )
        releases.upload(atag, [f for f, t in zip(files, aggregate.TABLES, strict=True) if not tables or t in tables])

    summary["seconds"] = round(time.monotonic() - t0, 1)
    log.info("%s", summary)
    return summary


def _ist_and_plan(day: dt.date, paths: Paths, releases: Releases | None, plan_only: bool, summary: dict) -> None:
    outputs = [paths.ist(day), paths.plan(day)]
    if plan_only:
        _ensure_local(paths.ist(day), data_release(day), releases)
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
        tag = data_release(day)
        releases.ensure(
            tag,
            f"VBZ data {day:%Y-%m}",
            "Per-day VBZ extracts. ist-*.parquet: actual times from Ist-Daten v2; "
            "plan-*.parquet: scheduled stop events from GTFS static. "
            "Source: opentransportdata.swiss. Schema: see pipeline/ist.py and pipeline/gtfs.py.",
        )
        releases.upload(tag, outputs)
