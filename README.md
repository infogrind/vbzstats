# vbzstats

How reliable is VBZ, Zurich's public transport? This project builds a public website that answers that question for laypeople.
It is built from the open Ist-Daten (actual times) published on opentransportdata.swiss.

- Project brief: [`CLAUDE.md`](CLAUDE.md)
- Data findings and decisions: [`docs/data-notes.md`](docs/data-notes.md)

## Status

- Phase 0 (data exploration): done.
- Phase 1 (pipeline): done; 12 months backfilled.
- Phase 2 (metrics and aggregate tables): done.
- Phase 3 (site): done (home, line pages, stop pages, methodology).
- Phase 4 (polish): done (data budget, German and English, accessibility).

## Pipeline

```sh
uv sync
uv run python -m pipeline run --date 2026-12-01            # one operating day, local only
uv run python -m pipeline daily --upload                    # every missing day of the last 7, published (the daily job)
uv run python -m pipeline backfill --start 2025-12-05 --upload --skip-existing --prune
```

For each operating day `D` it writes:

| File | Content |
|---|---|
| `ist-D.parquet` | Every VBZ stop event from Ist-Daten v2 (~220k rows, ~3 MB): typed, zone-aware times, stop order, DST flag. Schema in `pipeline/ist.py`. |
| `plan-D.parquet` | Every scheduled VBZ stop event from GTFS static for that day (~240k rows, ~2 MB), from the GTFS version that best matches the day. Schema in `pipeline/gtfs.py`. |
| `line_hour-D.parquet` | City network, per line × direction × hour: coverage, delay histogram, excess-wait sums, trip outcomes, scheduled running time (~1.8k rows). |
| `stop_band-D.parquet` | The same event figures per line × direction × stop × time band (~7k rows). |
| `sections-D.parquet` | Delay added between consecutive stops, per line × direction × band (~7k rows). |
| `departures-D.parquet` | One row per scheduled departure: line, direction, stop, scheduled minute, outcome and delay bucket (~195k rows, ~230 kB). For the stop page. |

The first three aggregate tables hold only additive counts and sums: sum the rows you need, then apply the formulas in
`pipeline/metrics.py` (which also defines every metric). They are built from the day's events
(`pipeline/events.py`: the schedule joined to Ist-Daten) in under a second, and only for the city-network scope in
`pipeline/config.py`.

Locally these go under `data/` (gitignored; override with `VBZSTATS_DATA`).
With `--upload` they become assets of the GitHub Releases `data-YYYY-MM` (ist, plan) and `agg-YYYY-MM` (aggregates).
The VBZ subset of each GTFS version is cached as `gtfs-vbz-fpYYYY-YYYYMMDD.zip` in the release `gtfs-vbz-YYYY-MM`.
Runs are idempotent: re-running a day overwrites its files. `--skip-existing` skips only the stages whose outputs
exist, so a day with ist and plan but no aggregates gets just its aggregates. `--aggregate-only` rebuilds the
aggregates from the published ist and plan files, for when a metric definition changes.

Exit codes: `0` ok, `1` a day failed (backfill), `75` the day is not published yet.

## Site

An [Observable Framework](https://observablehq.com/framework/) site in `site/`, deployed to GitHub Pages.

```sh
uv run python -m pipeline site-data     # aggregates of the last 365 days -> site/src/data/ (not committed)
cd site && npm ci && npm run dev        # preview at http://127.0.0.1:3000
npm test                                # the browser formulas agree with pipeline/metrics.py
npm run build                           # static site in site/dist
```

- `src/index.md`: home (verdict, figures, coverage, city trend, ranking of all lines).
- `src/lines/[line].md`: one page per line (map of delay added, hour × weekday, trends, scheduled running time).
- `src/stops/[stop]/index.md` and `src/stops/[stop]/[line].md`: the lines of a stop; each departure of one line there.
- `src/methodology.md`: every definition and decision in plain language.
- German first, English second: `?lang=en` (remembered in the browser; without it the browser's languages decide,
  German by default). Script text is in `src/components/strings.js` (same keys in both, checked by a test); static
  text (header, footer, methodology) is in both languages in place, marked `data-lang`.
- `src/components/`: `strings.js` (all UI text), `metrics.js` (the formulas of `pipeline/metrics.py`; constants come
  from `data/meta.json`, which the pipeline writes), `state.js` (all controls live in the URL), `charts.js`.

The site's data files are built from the published aggregates (`pipeline/site_data.py`). They hold additive counts;
the page sums the rows of the selected period, time band and direction, then computes the figures.
They are compact JSON stored by column (GitHub Pages compresses JSON on the way, so it costs about what Parquet
would, and the browser needs no Parquet reader); the file list is in the module docstring.

**Data budget** (first load, compressed, measured on the local build): home 91 kB (12 months: 312 kB; a custom
period loads the full year by day, about 850 kB), a line page 430–530 kB, a stop page 1 kB, a line at a stop about
50 kB. Code and fonts add about 350 kB.

### GitHub Actions

| Workflow | When | What |
|---|---|---|
| `ci.yml` | push, PR | ruff + pytest + the site's formula tests |
| `daily.yml` | 06:17, 09:17 and 15:17 UTC, or by hand | Processes every day of the last 7 that is not done yet (normally yesterday; GitHub sometimes starts scheduled runs many hours late), then rebuilds the schedule and aggregates of the day 15 days back. Runs that find nothing to do finish in seconds. "Not published yet" for yesterday is a notice, not a failure. |
| `site.yml` | after each Daily run, on pushes to `main` that touch the site, or by hand | Builds the site data and the site, deploys to GitHub Pages. |
| `backfill.yml` | by hand (`start`, `end`, `mode`) | One job per month, 4 in parallel. `mode`: `missing` (default) builds only what is not published, `aggregates` rebuilds all aggregates, `everything` reprocesses from the source. |

Scheduled and manually triggered workflows only run from the default branch.

## Development

```sh
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

`explore/phase0.py` reproduces the Phase 0 findings (see its docstring).
