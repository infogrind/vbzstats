# VBZ Reliability: Project Brief

A public website that shows how reliable Zurich's public transport (VBZ only) is.
It is a tool for transparency and accountability, written for laypeople. The site looks back over past days and is updated once a day.

## Principles
- Readers are laypeople. Every number gets a one-line plain-language explanation ("1 in 8 trams was more than 2 minutes late").
- Be honest about the data. Always report coverage: how much of the scheduled service we could actually measure.
- Hold VBZ to its own yardstick first (official punctuality definition), and offer stricter views as an option.
- Scope: the VBZ **city network** only (all tram lines, buses 31–99, and the night lines with at least half of their stops in Zürich). See `docs/data-notes.md` §9 for this and the other Phase 0 decisions.
- Every view has a shareable URL.
- Bilingual later (DE first, EN second); keep all UI strings in one place from the start.

## Data sources
1. **Ist-Daten v2** (opentransportdata.swiss, dataset `ist-daten-v2`): one CSV per operating day for all of Switzerland, about 400–600 MB, semicolon-separated.
   Per stop event it holds: planned and actual arrival/departure, operator abbreviation (`BETREIBER_ABK`), line, trip ID, stop, cancellation flag (`FAELLT_AUS_TF`), additional-trip flag (`ZUSATZFAHRT_TF`), and the forecast status of each time (`AN_PROGNOSE_STATUS` / `AB_PROGNOSE_STATUS`: measured vs forecast vs estimated).
   Journeys without any real-time data are **missing** from the file.
   Archive of past days: https://archive.opentransportdata.swiss/actual_data_archive.htm
   The v1 dataset was discontinued on 2026-06-30. Use v2 only.
2. **GTFS static** (opentransportdata.swiss): the planned timetable (to find trips that are missing from Ist-Daten) and stop coordinates for maps.

**Phase 0 must verify** column names, timestamp formats and time zone, the exact values of the status fields, and which operator codes make up "VBZ". Some VBZ bus lines may be run by contractors under other operator codes. Do not assume; inspect the data and write the findings to `docs/data-notes.md`.

## Architecture
- **Pipeline:** Python + DuckDB. Streaming filter of the daily CSV to VBZ rows, then output to Parquet.
- **Schedule:** a GitHub Actions cron job runs daily (around 08:00 Zurich time; check when the previous day's file is actually published). It must be idempotent and re-runnable for any date (`python -m pipeline run --date YYYY-MM-DD`), and have a backfill command for a date range.
- **Storage:**
  - Filtered per-day VBZ Parquet files go out as GitHub Release assets (one release per month), not into git.
  - Aggregates (compact Parquet/JSON, per line × stop × hour band × day) are committed or built in CI and feed the site.
  - Never commit raw CSVs.
- **Site:** Observable Framework (static: data loaders, Observable Plot, optional DuckDB-WASM), deployed to GitHub Pages by the same workflow.
- **Tests:** pytest for every metric, run on small handcrafted fixtures with known answers.

## Metric definitions (put these in `pipeline/metrics.py`, mirrored on the methodology page)
- **Punctuality (official VBZ):** a stop event is on time if the arrival is less than 2 minutes late and the departure is no more than 1 minute early. Thresholds are configurable; a "strict" preset is shown as a toggle.
- **Early departures:** a separate rate (departure more than 60 s early).
- **Delay distribution:** report the share of events in each delay band (on time / 2–5 min / 5+ min), not the mean.
- **Cancellations:** the share of scheduled trips that were fully cancelled, and of those partially cancelled (some stops cancelled).
- **Excess wait time (EWT):** only for high-frequency service (scheduled headway of 10 min or less). For each stop and time band:
  SWT = Σh²/(2Σh) using scheduled headways, AWT = the same using actual headways, EWT = AWT − SWT.
  Cancelled trips naturally widen the actual headways. Explain it as "extra minutes you waited on average".
- **Delay added per section:** delay at stop n+1 minus delay at stop n, summed per section of the line. This shows where delay is created.
- **Coverage:** scheduled stop events (from GTFS) vs. events present in Ist-Daten vs. events with measured (not forecast) times. Shown on every page.
- **Schedule padding watch:** scheduled end-to-end running time per line over time.

Use the departure time for punctuality at all stops except the last; use arrival at the last stop. Exclude the first stop from "delay added".

## Site structure
- **Home:** a one-sentence verdict for the city in the selected period; a ranking of all lines (punctuality, cancellations, EWT) with sparklines; a coverage note.
- **Line page:** a map of the line with sections coloured by delay added; an hour × weekday heatmap; trend over time; direction toggle.
- **Stop page:** "Your tram X from this stop at around HH:MM: on time N% of days", per line and direction.
- **Methodology:** definitions, thresholds, data gaps, known events (construction diversions, marked rather than hidden). It must explain, in plain language, every decision in `docs/data-notes.md` §9–10 (scope, clock-change nights, partial cancellations, strict preset, last-stop rule, extra trips, excess-wait rules, time bands, delay added).
- **Controls (all reflected in the URL):** line/stop search, period (last 7 days / 30 days / 12 months / custom), time band (all / peak / off-peak / night), threshold (official / strict).
- Charts must work on mobile first.

## Phases
0. Data exploration: download one day, inspect it, write `docs/data-notes.md`. Confirm the VBZ operator codes and the status values.
1. Pipeline: filter, store, run the daily Action, backfill the last 12 months.
2. Metrics module + tests + aggregate tables.
3. Site: home + line page; then stop page; then methodology.
4. Polish: DE/EN, accessibility, performance budget (first load under 1 MB of data).

## Conventions
- Python 3.12, `uv` for dependencies, `ruff` for lint/format.
- Every change a site visitor can notice (a fix, a new feature, a changed rule, recalculated figures) gets an entry on the site's changelog page (`site/src/changelog.md`, DE and EN) in the same commit.
- Small, reviewable commits. Do not add dependencies without a reason in the commit message.
- Time zone: Europe/Zurich for everything shown to users. An operating day can run past midnight; handle this explicitly.
