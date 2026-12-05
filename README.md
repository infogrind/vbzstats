# vbzstats

How reliable is VBZ, Zurich's public transport? This project builds a public website that answers that question for laypeople.
It is built from the open Ist-Daten (actual times) published on opentransportdata.swiss.

The project brief is in [`CLAUDE.md`](CLAUDE.md). Data findings are in [`docs/data-notes.md`](docs/data-notes.md).

## Status

Phase 0 (data exploration) is done. Phase 1 (pipeline) is next.

## Development

```sh
uv sync
uv run ruff check . && uv run ruff format --check .

# reproduce the Phase 0 exploration
uv run python explore/phase0.py fetch --date 2026-12-01 --out data/raw
uv run python explore/phase0.py fetch-gtfs --out data/gtfs
uv run python explore/phase0.py report --csv data/raw/2026-12-01_istdaten.csv --gtfs data/gtfs/x --date 2026-12-01
```
