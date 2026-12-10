from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path

import pytest
from conftest import read_parquet

from pipeline import aggregate, gtfs, run, site_data, sources

DEC1 = dt.date(2026, 12, 1)
AGG_TABLES = aggregate.TABLES


class FakeReleases:
    """In-memory stand-in for pipeline.store.Releases."""

    def __init__(self, root: Path):
        self.root = root
        self.uploads: list[tuple[str, str]] = []

    def assets(self, tag: str) -> set[str]:
        d = self.root / tag
        return {p.name for p in d.iterdir()} if d.is_dir() else set()

    def ensure(self, tag: str, title: str, notes: str) -> None:
        (self.root / tag).mkdir(parents=True, exist_ok=True)

    def upload(self, tag: str, files: list[Path]) -> None:
        for f in files:
            shutil.copy(f, self.root / tag / f.name)
            self.uploads.append((tag, f.name))

    def download(self, tag: str, name: str, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        return Path(shutil.copy(self.root / tag / name, dest_dir / name))


@pytest.fixture
def env(fixtures, tmp_path, monkeypatch):
    """Sources patched to the fixtures. Two GTFS versions: 'bad' knows no trip ids, 'good' is the fixture feed."""
    good = sources.GtfsVersion(dt.date(2026, 12, 3), 2026, "good")
    bad = sources.GtfsVersion(dt.date(2026, 11, 28), 2026, "bad")

    def fetch_ist(day, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(fixtures / f"ist_{day}.csv", dest)
        return dest, "fixture"

    def build_subset(version, out_dir, work_dir=None):
        src = fixtures / "gtfs_new"
        if version.url == "bad":  # same feed, but every trip id changed
            src = tmp_path / "gtfs_bad"
            shutil.copytree(fixtures / "gtfs_new", src, dirs_exist_ok=True)
            trips = src / "trips.txt"
            trips.write_text(trips.read_text().replace(":plan:", ":plan:x"))
        gtfs.build_subset_from_dir(src, out_dir)

    monkeypatch.setattr(sources, "fetch_ist", fetch_ist)
    monkeypatch.setattr(sources, "gtfs_candidates", lambda day: [bad, good])
    monkeypatch.setattr(gtfs, "build_subset", build_subset)
    return tmp_path / "data", FakeReleases(tmp_path / "releases")


def test_run_day_writes_uploads_and_picks_best_gtfs(env):
    root, releases = env
    summary = run.run_day(DEC1, root=root, releases=releases)
    assert summary["gtfs_version"] == "fp2026-20261203"
    assert summary["trips_matched"] == "2/3"
    assert summary["ist_rows"] == 10
    assert releases.assets("data-2026-12") == {"ist-2026-12-01.parquet", "plan-2026-12-01.parquet"}
    assert releases.assets("agg-2026-12") == {f"{t}-2026-12-01.parquet" for t in AGG_TABLES}
    assert summary["linked_by_id"] == 2
    # both GTFS subsets were published so that later runs do not rebuild them
    assert releases.assets("gtfs-vbz-2026-11") == {"gtfs-vbz-fp2026-20261128.zip"}
    assert releases.assets("gtfs-vbz-2026-12") == {"gtfs-vbz-fp2026-20261203.zip"}
    assert {r["gtfs_version"] for r in read_parquet(root / "plan/2026-12/plan-2026-12-01.parquet")} == {
        "fp2026-20261203"
    }
    assert not any((root / "tmp").iterdir())  # the national CSV is deleted


def test_skip_existing_uses_release_assets(env):
    root, releases = env
    run.run_day(DEC1, root=root, releases=releases)
    n = len(releases.uploads)
    assert run.run_day(DEC1, root=root, releases=releases, skip_existing=True) == {"day": "2026-12-01", "skipped": True}
    assert len(releases.uploads) == n


def test_plan_only_refresh_fetches_ist_from_release(env):
    root, releases = env
    run.run_day(DEC1, root=root, releases=releases)
    shutil.rmtree(root)  # a fresh runner: nothing local
    n = len(releases.uploads)
    summary = run.run_day(DEC1, root=root, releases=releases, plan_only=True)
    assert "ist_rows" not in summary
    assert releases.uploads[n:] == [("data-2026-12", "plan-2026-12-01.parquet")] + [
        ("agg-2026-12", f"{t}-2026-12-01.parquet") for t in AGG_TABLES
    ]
    # the GTFS subsets came from the release, not from a rebuild
    assert (root / "gtfs" / "gtfs-vbz-fp2026-20261203.zip").exists()


def test_rerun_is_idempotent(env):
    root, releases = env
    run.run_day(DEC1, root=root, releases=None)
    first = read_parquet(root / "ist/2026-12/ist-2026-12-01.parquet")
    run.run_day(DEC1, root=root, releases=None)
    assert read_parquet(root / "ist/2026-12/ist-2026-12-01.parquet") == first


def test_skip_existing_builds_only_missing_aggregates(env):
    root, releases = env
    run.run_day(DEC1, root=root, releases=releases)
    shutil.rmtree(releases.root / "agg-2026-12")
    shutil.rmtree(root)
    n = len(releases.uploads)
    summary = run.run_day(DEC1, root=root, releases=releases, skip_existing=True)
    assert "plan_events" not in summary  # ist and plan were taken from the release, not rebuilt
    assert {tag for tag, _ in releases.uploads[n:]} == {"agg-2026-12"}
    assert len(read_parquet(root / "agg/2026-12/line_hour-2026-12-01.parquet")) > 0


def test_aggregate_only_can_upload_one_new_table(env):
    root, releases = env
    run.run_day(DEC1, root=root, releases=releases)
    shutil.rmtree(root)
    n = len(releases.uploads)
    run.run_day(DEC1, root=root, releases=releases, aggregate_only=True, tables=("runtimes",))
    assert releases.uploads[n:] == [("agg-2026-12", "runtimes-2026-12-01.parquet")]


def test_site_data_from_a_processed_day(env, tmp_path, monkeypatch):
    root, releases = env
    monkeypatch.setattr(site_data, "STOP_LINE_MIN_DAYS", 1)  # one day of data
    run.run_day(DEC1, root=root, releases=None)
    paths = run.Paths(root)
    files = {t: [p] for t, p in zip(AGG_TABLES, paths.aggregates(DEC1), strict=True)}
    out = tmp_path / "site"
    summary = site_data.build([DEC1], files, [paths.plan(DEC1)], [], out)
    assert summary["days"] == 1
    meta = json.loads((out / "meta.json").read_text())
    assert meta["last_day"] == "2026-12-01"
    assert meta["metrics"]["presets"]["official"] == {"early_s": 60, "late_s": 120, "very_late_s": 300}
    lines = {line["line"]: line for line in json.loads((out / "lines.json").read_text())}
    assert lines["4"]["has_data"] and lines["4"]["mode"] == "tram"
    assert not lines["N1"]["has_data"] and lines["N1"]["mode"] == "night"
    assert lines["4"]["scheduled"] and not lines["N1"]["scheduled"]  # N1 has no trips in the fixture: not started
    assert meta["home"] == {"recent_from": "2026-11-02", "weeks": ["2026-12-07", "2026-11-29"]}  # no whole week
    line4 = json.loads((out / "lines" / "4.json").read_text())
    assert set(line4) == {"hours", "sections", "sequences", "served", "stops", "routes", "runtimes"}
    # running time on the regular route only: here every trip runs it, so it matches line_hour's total
    assert line4["routes"] and sum(line4["runtimes"]["runtime_n"]) == sum(line4["hours"]["runtime_n"])
    assert line4["sequences"]  # the usual stop sequence per direction
    assert all(str(u) in line4["stops"] for seq in line4["sequences"].values() for u in seq)
    # home files: site bands, by column, days as offsets from meta.first_day
    home = json.loads((out / "home" / "days.json").read_text())
    assert set(home["band"]) <= {"night", "peak", "offpeak"} and set(home["d"]) == {0}
    assert sum(home["ev_sched"]) == sum(r["ev_sched"] for r in read_parquet(paths.aggregates(DEC1)[0]))
    assert json.loads((out / "home" / "recent.json").read_text()) == home
    assert json.loads((out / "home" / "weeks.json").read_text())["d"] == []
    # Tuesday 1 Dec: rush-hour departures count as peak
    assert "peak" in home["band"]
    # stop pages: one departures file per stop and line, and the lines serving each stop
    index = json.loads((out / "stop-index.json").read_text())
    served = {(uic, line) for uic, _name, ls in index for line in ls}
    assert served and all((out / "departures" / uic / f"{line}.json").exists() for uic, line in served)
    for uic, name, ls in index:
        stop = json.loads((out / "stops" / f"{uic}.json").read_text())
        assert stop["name"] == name and [e["line"] for e in stop["lines"]] == ls
    assert {u for u in line4["served"]["0"] + line4["served"]["1"]} <= {u for u, ln in served if ln == "4"}
    first = sorted(served)[0]
    slots = json.loads((out / "departures" / first[0] / f"{first[1]}.json").read_text())["slots"]
    assert slots and all(len(s) == 4 and s[2] == 0 and len(s[3]) == 1 and s[3] in "x?012345" for s in slots)


def test_daily_catches_up_missed_days(monkeypatch):
    """A late scheduled run must not lose a day: every day of the window not done yet is processed."""
    from pipeline import __main__ as cli
    from pipeline.sources import NotPublishedYet

    today = dt.date(2026, 12, 10)
    done, calls = {dt.date(2026, 12, 7)}, []

    def fake_run_day(day, skip_existing=False, **kw):
        assert skip_existing
        calls.append(day)
        if day == today - dt.timedelta(days=1):
            raise NotPublishedYet("not yet")
        return {"day": str(day), "skipped": day in done}

    monkeypatch.setattr(cli, "run_day", fake_run_day)
    monkeypatch.setattr(cli, "yesterday", lambda: today - dt.timedelta(days=1))
    assert cli.main(["daily", "--days", "4"]) == cli.EX_TEMPFAIL  # only yesterday is missing: try again later
    assert calls == [dt.date(2026, 12, d) for d in (6, 7, 8, 9)]

    def older_missing(day, **kw):
        if day == dt.date(2026, 12, 7):
            raise NotPublishedYet("gone")
        return {"day": str(day)}

    monkeypatch.setattr(cli, "run_day", older_missing)
    assert cli.main(["daily", "--days", "4"]) == 1  # an older day that cannot be fetched is an error
