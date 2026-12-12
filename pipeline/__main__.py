"""Command line: python -m pipeline {run,daily,backfill,site-data} ...

    python -m pipeline run [--date YYYY-MM-DD] [--upload] [--skip-existing] [--plan-only | --aggregate-only]
    python -m pipeline daily [--days N] [--upload]
    python -m pipeline backfill --start YYYY-MM-DD [--end YYYY-MM-DD] [--upload] [--skip-existing] [--prune]

Exit codes: 0 ok; 1 some day failed; 75 the day is not published yet (try again later).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
from pathlib import Path

from pipeline import aggregate, config
from pipeline.days import date_range, yesterday
from pipeline.run import Paths, run_day
from pipeline.sources import NotPublishedYet
from pipeline.store import Releases

EX_TEMPFAIL = 75
log = logging.getLogger("pipeline")


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--upload", action="store_true", help="publish outputs as GitHub Release assets (needs gh)")
    p.add_argument("--skip-existing", action="store_true", help="skip days whose outputs already exist")
    p.add_argument("--data-dir", type=Path, default=config.DATA_DIR, help="local working directory (default: data)")
    p.add_argument("--repo", help="owner/name for releases (default: $GITHUB_REPOSITORY or the current repo)")
    p.add_argument(
        "--plan-only",
        action="store_true",
        help="keep ist-DAY.parquet, rebuild the schedule and aggregates (e.g. once later GTFS versions exist)",
    )
    p.add_argument(
        "--aggregate-only",
        action="store_true",
        help="keep ist- and plan-DAY.parquet, rebuild only the aggregates (e.g. after a metrics change)",
    )
    p.add_argument(
        "--tables",
        type=lambda v: tuple(t for t in v.split(",") if t),
        help="upload only these aggregate tables, comma-separated (e.g. a table added later: runtimes)",
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="process one operating day")
    r.add_argument("--date", type=dt.date.fromisoformat, help="operating day (default: yesterday, Zurich time)")
    _common(r)
    c = sub.add_parser("daily", help="process every day of the last N days that is not done yet, oldest first")
    c.add_argument("--days", type=int, default=7, help="how many days back to look (default: 7)")
    _common(c)
    b = sub.add_parser("backfill", help="process a range of operating days, oldest first")
    b.add_argument("--start", type=dt.date.fromisoformat, required=True)
    b.add_argument("--end", type=dt.date.fromisoformat, help="last day, inclusive (default: yesterday)")
    b.add_argument("--prune", action="store_true", help="delete local day outputs after upload (saves disk)")
    _common(b)
    s = sub.add_parser("site-data", help="build the site's data files from the published aggregates")
    s.add_argument("--end", type=dt.date.fromisoformat, help="last day (default: yesterday, Zurich time)")
    s.add_argument("--days", type=int, default=365, help="number of days (default: 365)")
    s.add_argument("--out", type=Path, default=Path("site/src/data"))
    s.add_argument("--data-dir", type=Path, default=config.DATA_DIR, help="download cache (default: data)")
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if a.cmd == "site-data":
        from pipeline import site_data

        print(json.dumps(site_data.run(a.out, a.data_dir, a.end or yesterday(), a.days)))
        return 0

    if a.tables and (unknown := set(a.tables) - set(aggregate.TABLES)):
        ap.error(f"unknown tables: {', '.join(sorted(unknown))} (known: {', '.join(aggregate.TABLES)})")
    releases = Releases(a.repo) if a.upload else None
    if a.cmd == "daily":
        a.skip_existing = True  # days already done are only checked

    def run(day: dt.date) -> dict:
        return run_day(
            day,
            root=a.data_dir,
            releases=releases,
            skip_existing=a.skip_existing,
            plan_only=a.plan_only,
            aggregate_only=a.aggregate_only,
            tables=a.tables,
        )

    if a.cmd == "run":
        day = a.date or yesterday()
        try:
            print(json.dumps(run(day)))
        except NotPublishedYet as e:
            log.warning("not published yet: %s", e)
            return EX_TEMPFAIL
        return 0

    if a.cmd == "daily":
        return _daily(run, a.days)

    days = date_range(a.start, a.end or yesterday())
    failed: dict[str, str] = {}
    for day in days:
        try:
            print(json.dumps(run(day)))
        except Exception as e:  # noqa: BLE001 - keep going, report all failures at the end
            log.exception("%s failed", day)
            failed[str(day)] = f"{type(e).__name__}: {e}"
        if a.prune and releases:
            paths = Paths(a.data_dir)
            for path in [paths.ist(day), paths.plan(day), *paths.aggregates(day)]:
                path.unlink(missing_ok=True)
    log.info("backfill: %d days, %d failed", len(days), len(failed))
    for d, err in failed.items():
        log.error("  %s: %s", d, err)
    return 1 if failed else 0


def _daily(run, n_days: int) -> int:
    """Catch up every day of the last n_days that is not done yet. GitHub can start a scheduled run many hours
    late, so a run that only looked at "yesterday" could miss a day. Yesterday not being published yet is
    normal (EX_TEMPFAIL); an older day failing, for whatever reason, is an error."""
    days = date_range(yesterday() - dt.timedelta(days=n_days - 1), yesterday())
    failed: dict[str, str] = {}
    pending = False
    for day in days:
        try:
            print(json.dumps(run(day)))
        except NotPublishedYet as e:
            if day == days[-1]:
                log.warning("not published yet: %s", e)
                pending = True
            else:
                log.error("%s still not published: %s", day, e)
                failed[str(day)] = f"not published: {e}"
        except Exception as e:  # noqa: BLE001 - keep going, report all failures at the end
            log.exception("%s failed", day)
            failed[str(day)] = f"{type(e).__name__}: {e}"
    for d, err in failed.items():
        log.error("  %s: %s", d, err)
    return 1 if failed else EX_TEMPFAIL if pending else 0


if __name__ == "__main__":
    sys.exit(main())
