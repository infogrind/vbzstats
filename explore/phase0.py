"""Phase 0 data exploration: reproduce the findings in docs/data-notes.md.

Usage:
    uv run python explore/phase0.py fetch --date 2026-12-01 --out data/raw
    uv run python explore/phase0.py fetch-gtfs --out data/gtfs
    uv run python explore/phase0.py report --csv data/raw/2026-12-01_istdaten.csv \
        [--gtfs data/gtfs/x --date 2026-12-01]

This is throwaway exploration code, not the pipeline. Phase 1 will turn the
fetch logic into `pipeline/` proper.
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

import duckdb

PORTAL_DATASET = "https://data.opentransportdata.swiss/en/dataset/ist-daten-v2"
GTFS_DATASET = "https://data.opentransportdata.swiss/en/dataset/timetable-2026-gtfs2020"
ARCHIVE = "https://archive.opentransportdata.swiss/istdaten/{y}/ist-daten-v2-{y}-{m:02d}.zip"
VBZ_OPERATORS = ("85:849", "85:3849")
# The portal's firewall answers 403 to urllib's default "Python-urllib/x.y" user agent.
HEADERS = {"User-Agent": "vbzstats/0.1"}


# --------------------------------------------------------------------------- fetch


def _open(url: str, timeout: int = 60, method: str | None = None, **headers: str):
    return urllib.request.urlopen(
        urllib.request.Request(url, method=method, headers=HEADERS | headers), timeout=timeout
    )


def _get(url: str) -> bytes:
    with _open(url) as r:
        return r.read()


def portal_links(dataset_url: str, pattern: str) -> dict[str, str]:
    """Scrape download links from a CKAN dataset page (the CKAN API answers 403)."""
    html = _get(dataset_url).decode("utf-8", "replace")
    return {m.group(2): m.group(1) for m in re.finditer(rf'href="(https://[^"]+/download/({pattern}))"', html)}


class _HttpRangeFile(io.RawIOBase):
    """Read-only, seekable view of a remote file using HTTP Range requests."""

    def __init__(self, url: str):
        self.url, self.pos = url, 0
        with _open(url, method="HEAD") as r:
            self.size = int(r.headers["Content-Length"])

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, off: int, whence: int = 0) -> int:
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos

    def readinto(self, b) -> int:
        if self.pos >= self.size or len(b) == 0:
            return 0
        end = min(self.pos + len(b), self.size) - 1
        with _open(self.url, timeout=300, Range=f"bytes={self.pos}-{end}") as r:
            data = r.read()
        b[: len(data)] = data
        self.pos += len(data)
        return len(data)


def fetch_day(day: dt.date, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"{day.isoformat()}_istdaten.csv"
    name = f"{day.isoformat()}_istdaten.csv"
    links = portal_links(PORTAL_DATASET, r"\d{4}-\d{2}-\d{2}_istdaten\.csv")
    if name in links:  # recent ~50 days: one plain CSV per day on the CKAN portal
        print(f"portal: {links[name]}", file=sys.stderr)
        with _open(links[name], timeout=1800) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f, 8 << 20)
        return dest
    # older days: monthly ZIP on the archive; pull just the one member via Range requests
    url = ARCHIVE.format(y=day.year, m=day.month)
    print(f"archive: {url}", file=sys.stderr)
    raw = io.BufferedReader(_HttpRangeFile(url), buffer_size=8 << 20)
    with zipfile.ZipFile(raw) as z, z.open(f"{day.isoformat()}_IstDaten.csv") as src, open(dest, "wb") as f:
        shutil.copyfileobj(src, f, 8 << 20)
    return dest


def fetch_gtfs(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    links = portal_links(GTFS_DATASET, r"gtfs_fp\d{4}_\d{8}\.zip")
    name = max(links)  # newest by date in the file name
    dest = out / name
    with _open(links[name], timeout=1800) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f, 8 << 20)
    with zipfile.ZipFile(dest) as z:
        z.extractall(out / "x")
    return out / "x"


# -------------------------------------------------------------------------- report


def _show(con: duckdb.DuckDBPyConnection, title: str, sql: str) -> None:
    print(f"\n## {title}")
    con.sql(sql).show(max_rows=500, max_width=200)


def report(csv: Path, gtfs: Path | None, day: dt.date | None) -> None:
    con = duckdb.connect()
    ops = ", ".join(f"'{o}'" for o in VBZ_OPERATORS)
    con.execute(f"""CREATE VIEW raw AS SELECT * FROM read_csv('{csv}', delim=';', header=true, all_varchar=true)""")
    # rn preserves file order, which is the only stop-sequence information Ist-Daten has
    con.execute(f"CREATE TABLE v AS SELECT row_number() OVER () rn, * FROM raw WHERE BETREIBER_ID IN ({ops})")
    ts = "strptime({}, '%d.%m.%Y %H:%M')"
    act = "strptime({}, '%d.%m.%Y %H:%M:%S')"

    _show(con, "Columns", "DESCRIBE raw")
    _show(
        con,
        "Operators serving stops named 'Zürich…'",
        """SELECT BETREIBER_ID, '[' || BETREIBER_ABK || ']' abk, BETREIBER_NAME, count(*) n,
                  count(DISTINCT LINIEN_TEXT) lines, string_agg(DISTINCT VERKEHRSMITTEL_TEXT, ',') modes
           FROM raw WHERE HALTESTELLEN_NAME LIKE 'Zürich%' GROUP BY ALL ORDER BY n DESC""",
    )
    _show(
        con,
        "VBZ operators: lines and products",
        """SELECT BETREIBER_ID, PRODUKT_ID, VERKEHRSMITTEL_TEXT, count(*) events,
                  count(DISTINCT FAHRT_BEZEICHNER) trips,
                  string_agg(DISTINCT LINIEN_TEXT, ',' ORDER BY LINIEN_TEXT) lines
           FROM v GROUP BY ALL ORDER BY 1""",
    )
    _show(
        con,
        "Status combinations (arrival x departure)",
        "SELECT AN_PROGNOSE_STATUS, AB_PROGNOSE_STATUS, count(*) n FROM v GROUP BY ALL ORDER BY n DESC",
    )
    _show(
        con,
        "Departure status vs. cancellation vs. null times",
        """SELECT AB_PROGNOSE_STATUS, FAELLT_AUS_TF, ABFAHRTSZEIT IS NULL plan_null,
                  AB_PROGNOSE IS NULL actual_null, count(*) n FROM v GROUP BY ALL ORDER BY ALL""",
    )
    _show(
        con,
        "Flags",
        "SELECT ZUSATZFAHRT_TF, FAELLT_AUS_TF, DURCHFAHRT_TF, count(*) n FROM v GROUP BY ALL ORDER BY n DESC",
    )
    _show(
        con,
        "Trip id kinds",
        """SELECT split_part(FAHRT_BEZEICHNER, ':', 5) kind, ZUSATZFAHRT_TF,
                  count(DISTINCT FAHRT_BEZEICHNER) trips FROM v GROUP BY ALL""",
    )
    _show(
        con,
        "Trip-level cancellation pattern",
        """WITH t AS (SELECT FAHRT_BEZEICHNER, count(*) n, sum((FAELLT_AUS_TF = 'true')::int) c FROM v GROUP BY 1)
           SELECT CASE WHEN c = 0 THEN 'none' WHEN c = n THEN 'full' ELSE 'partial' END pattern, count(*) trips
           FROM t GROUP BY 1""",
    )
    _show(
        con,
        "Row order: trips contiguous and time-ordered?",
        f"""WITH s AS (SELECT FAHRT_BEZEICHNER f, rn, {ts.format("coalesce(ABFAHRTSZEIT, ANKUNFTSZEIT)")} t FROM v),
                w AS (SELECT *, lag(t) OVER (PARTITION BY f ORDER BY rn) pt FROM s),
                c AS (SELECT f, max(rn) - min(rn) + 1 span, count(*) n FROM s GROUP BY 1)
           SELECT (SELECT count(*) FROM c) trips, (SELECT count(*) FROM c WHERE span = n) contiguous,
                  (SELECT count(*) FROM w WHERE t < pt) backwards_steps""",
    )
    _show(
        con,
        "Timestamp formats (string lengths)",
        """SELECT length(ANKUNFTSZEIT) plan_arr, length(AN_PROGNOSE) act_arr, length(ABFAHRTSZEIT) plan_dep,
                  length(AB_PROGNOSE) act_dep, count(*) n FROM v GROUP BY ALL ORDER BY n DESC""",
    )
    _show(
        con,
        "Operating day span (planned times)",
        f"""SELECT min({ts.format("coalesce(ABFAHRTSZEIT, ANKUNFTSZEIT)")}) first_planned,
                   max({ts.format("coalesce(ABFAHRTSZEIT, ANKUNFTSZEIT)")}) last_planned,
                   count(DISTINCT BETRIEBSTAG) betriebstage FROM v""",
    )
    delay = f"date_diff('second', {ts.format('ABFAHRTSZEIT')}, {act.format('AB_PROGNOSE')})"
    _show(
        con,
        "Departure delay quantiles (s) by status, non-cancelled (naive local times)",
        f"""SELECT AB_PROGNOSE_STATUS status, count(*) n,
                   quantile_cont({delay}, [0.01, 0.1, 0.5, 0.9, 0.99]) q01_10_50_90_99
            FROM v WHERE AB_PROGNOSE IS NOT NULL AND FAELLT_AUS_TF = 'false' GROUP BY 1 ORDER BY n DESC""",
    )
    _show(
        con,
        "BPUIC format",
        """SELECT length(BPUIC) len, count(*) n,
                  count(*) FILTER (WHERE substr(BPUIC, 3, 5) = split_part(SLOID, ':', 4)) uic_matches_sloid
           FROM v GROUP BY 1""",
    )

    if gtfs is None or day is None:
        return

    ymd = day.strftime("%Y%m%d")
    dow = day.strftime("%A").lower()
    g = lambda f: f"read_csv('{gtfs}/{f}', header=true, all_varchar=true)"  # noqa: E731
    con.execute(f"CREATE TABLE routes AS SELECT * FROM {g('routes.txt')} WHERE agency_id IN ('849', '3849')")
    con.execute(
        f"""CREATE TABLE active AS
              SELECT service_id FROM {g("calendar.txt")}
               WHERE {dow} = '1' AND start_date <= '{ymd}' AND end_date >= '{ymd}'
            UNION SELECT service_id FROM {g("calendar_dates.txt")} WHERE date = '{ymd}' AND exception_type = '1'
            EXCEPT SELECT service_id FROM {g("calendar_dates.txt")} WHERE date = '{ymd}' AND exception_type = '2'"""
    )
    con.execute(
        f"""CREATE TABLE gt AS SELECT t.*, r.agency_id, r.route_short_name, r.route_desc
            FROM {g("trips.txt")} t JOIN routes r USING (route_id) WHERE service_id IN (SELECT * FROM active)"""
    )
    con.execute(
        f"""CREATE TABLE ev AS
            SELECT gt.original_trip_id, gt.agency_id, gt.route_short_name line, st.stop_sequence::int seq,
                   st.stop_id, s.didok
            FROM {g("stop_times.txt")} st JOIN gt USING (trip_id) JOIN {g("stops.txt")} s ON s.stop_id = st.stop_id"""
    )
    con.execute(
        """CREATE TABLE evj AS
           SELECT e.*, i.rn IS NOT NULL present, i.SLOID = e.stop_id same_platform,
                  i.FAELLT_AUS_TF = 'true' cancelled, coalesce(i.AB_PROGNOSE_STATUS, i.AN_PROGNOSE_STATUS) status
           FROM ev e LEFT JOIN v i ON i.FAHRT_BEZEICHNER = e.original_trip_id AND left(i.BPUIC, 7) = e.didok"""
    )
    _show(
        con,
        "GTFS: active VBZ trips on the day",
        "SELECT agency_id, route_desc, count(*) trips, count(DISTINCT route_short_name) lines FROM gt GROUP BY ALL",
    )
    _show(
        con,
        "Trip join: Ist FAHRT_BEZEICHNER = GTFS trips.original_trip_id",
        """SELECT split_part(i.f, ':', 5) kind, count(*) ist_trips, count(gt.trip_id) matched
           FROM (SELECT DISTINCT FAHRT_BEZEICHNER f FROM v) i LEFT JOIN gt ON gt.original_trip_id = i.f
           GROUP BY 1""",
    )
    _show(
        con,
        "Coverage funnel (stop events)",
        """SELECT count(*) scheduled, count(*) FILTER (WHERE present) present,
                  count(*) FILTER (WHERE present AND NOT same_platform) other_platform,
                  count(*) FILTER (WHERE cancelled) cancelled,
                  count(*) FILTER (WHERE present AND NOT cancelled AND status = 'REAL') measured
           FROM evj""",
    )
    _show(
        con,
        "Coverage by line (worst first)",
        """SELECT agency_id, line, count(*) scheduled, round(100 * avg(present::int), 1) pct_present,
                  round(100 * avg((status = 'REAL')::int), 1) pct_measured
           FROM evj GROUP BY ALL ORDER BY pct_measured NULLS FIRST, pct_present LIMIT 25""",
    )
    _show(
        con,
        "Trips with only some stops present (truncated trips)",
        """WITH a AS (SELECT original_trip_id, any_value(line) line, count(*) n, count(*) FILTER (WHERE present) p
                     FROM evj GROUP BY 1)
           SELECT CASE WHEN p = n THEN 'all' WHEN p = 0 THEN 'none' ELSE 'some' END stops_present,
                  count(*) trips FROM a GROUP BY 1""",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--date", type=dt.date.fromisoformat, required=True)
    f.add_argument("--out", type=Path, default=Path("data/raw"))
    fg = sub.add_parser("fetch-gtfs")
    fg.add_argument("--out", type=Path, default=Path("data/gtfs"))
    r = sub.add_parser("report")
    r.add_argument("--csv", type=Path, required=True)
    r.add_argument("--gtfs", type=Path, help="directory with extracted GTFS .txt files")
    r.add_argument("--date", type=dt.date.fromisoformat, help="operating day (needed with --gtfs)")
    a = ap.parse_args()
    if a.cmd == "fetch":
        print(fetch_day(a.date, a.out))
    elif a.cmd == "fetch-gtfs":
        print(fetch_gtfs(a.out))
    else:
        report(a.csv, a.gtfs, a.date)


if __name__ == "__main__":
    main()
