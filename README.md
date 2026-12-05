# vbzstats

How reliable is VBZ, Zurich's public transport? This project builds a public website that answers that question for laypeople.
It is built from the open Ist-Daten (actual times) published on opentransportdata.swiss.

- Project brief: [`CLAUDE.md`](CLAUDE.md)
- Data findings and decisions: [`docs/data-notes.md`](docs/data-notes.md)

## Status

- Phase 0 (data exploration): done.
- Phase 1 (pipeline): done; the 12-month backfill runs from GitHub Actions.
- Phase 2 (metrics): next.

## Pipeline

```sh
uv sync
uv run python -m pipeline run --date 2026-12-01            # one operating day, local only
uv run python -m pipeline run --upload --skip-existing      # yesterday, published (what the daily job does)
uv run python -m pipeline backfill --start 2025-12-05 --upload --skip-existing --prune
```

For each operating day `D` it writes:

| File | Content |
|---|---|
| `ist-D.parquet` | Every VBZ stop event from Ist-Daten v2 (~220k rows, ~3 MB): typed, zone-aware times, stop order, DST flag. Schema in `pipeline/ist.py`. |
| `plan-D.parquet` | Every scheduled VBZ stop event from GTFS static for that day (~240k rows, ~2 MB), from the GTFS version that best matches the day. Schema in `pipeline/gtfs.py`. |

Locally these go under `data/` (gitignored; override with `VBZSTATS_DATA`).
With `--upload` they become assets of the GitHub Release `data-YYYY-MM`.
The VBZ subset of each GTFS version is cached as `gtfs-vbz-fpYYYY-YYYYMMDD.zip` in the release `gtfs-vbz-YYYY-MM`.
Runs are idempotent: re-running a day overwrites its files.

Exit codes: `0` ok, `1` a day failed (backfill), `75` the day is not published yet.

### GitHub Actions

| Workflow | When | What |
|---|---|---|
| `ci.yml` | push, PR | ruff + pytest |
| `daily.yml` | 06:17 and 09:17 UTC, or by hand | Processes yesterday, then rebuilds the schedule of the day 15 days back. The second run is a retry and skips if the first succeeded. |
| `backfill.yml` | by hand (`start`, `end`) | One job per month, 4 in parallel, already-published days skipped. |

Scheduled and manually triggered workflows only run from the default branch.

## Development

```sh
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

`explore/phase0.py` reproduces the Phase 0 findings (see its docstring).
