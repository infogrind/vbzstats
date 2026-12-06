# Correctness Review Findings (`vbzstats`)

**Date:** 2026-12-06  
**Scope:** Full code and data correctness audit of `pipeline/`, `site/`, `.github/workflows/`, `docs/data-notes.md`, and `tests/`, validated empirically against live source files from `opentransportdata.swiss` and published GitHub Release assets.

**Real data inspected during this review:**
- Raw national Ist-Daten v2 CSVs: `2026-03-28` (Sat, DST spring-forward), `2026-10-24` (Sat, DST fall-back), `2026-12-03` (Thu), `2026-12-05` (Sat)
- Raw national GTFS static feeds: `gtfs_fp2026_20261202.zip` and `gtfs_fp2027_20261202.zip`
- Published GitHub Release assets (`infogrind/vbzstats`): `ist`, `plan`, and all 5 aggregate tables for `2026-03-28`, `2026-03-29`, `2026-10-24`, `2026-10-25`, `2026-12-03`, plus all 30 days of November 2026 (`line_hour`, `sections`, `runtimes`) and `plan` for `2026-11-26` (Thu), `2026-11-28` (Sat), `2026-11-29` (Sun), plus full release inventory (`agg-2025-12` .. `agg-2026-12`).
- Existing test suites: `uv run pytest` (84 passed), `uv run ruff check` & `format --check` (clean), `site` `node --test` (11 passed).

---

## Summary Table

| ID | Severity | Area | Short description |
|---|---|---|---|
| [C1](#c1-imminent-fp2027-breaking-change-2026-12-13-all-vbz-trams-move-from-853849-to-85849) | **Critical** | Pipeline / Config | FP2027 (starts 2026-12-13) moves all VBZ trams from `85:3849` to `85:849`, drops `3849`, adds Bus `43` & `N80`, removes Trams `12/16/50/51`, Bus `73`, `N8` — current `CITY_SCOPE` will silently drop 100% of trams. |
| [C2](#c2-excess-wait-time-ewt-turns-disruptions-into-large-negative-ewt) | **Critical** | Metrics / Pipeline | EWT calculation turns severe disruptions into strongly negative EWT (e.g. `-25.7 s` on Line 5, `-46.5 s` on Line 2, `-899.7 s` in one cell) due to `h <= 3600` cliff, cancelled-trip gaps in `s`, and `extra` trips in `a`. |
| [C3](#c3-corrupted-ist-daten-planned-and-actual-times-poison-early-departures-and-sections-means) | **Critical** | Pipeline / Events | `events.py` prefers Ist-Daten's `plan_dep` over GTFS's `plan_dep`; VBZ ITCS exports corrupted planned times (+35 to +70 min) and occasional backwards/glitched `REAL` actual times, causing ~44% of "early" events and `-2384 s/trip` section means. |
| [H1](#h1-duplicate-physical-departures-double-counted-duplicate-trip_ids-and-plan--itcs-dispo-overlaps) | **High** | Pipeline / Events | Raw CSVs repeat identical `trip_id` rows (creating fake `extra` events) and publish overlapping `plan` + `itcs-dispo` trips with identical `(line, stop, act_dep)` to the second (263 duplicate departures on 2026-12-03). |
| [H2](#h2-site_datapy-derives-line-directions-and-stop-sequences-from-only-maxoperating_day) | **High** | Site Data | `directions` and `sequences` use only the single newest `plan` day: breaks Bus 64 (dir `1` weekdays only, dir `0` weekends only) and flips Bus 66 / Tram 8 termini and stop lists every Monday/Tuesday. |
| [H3](#h3-unmonitored-lines-23-91-report-00-cancelled-sort-1-best-and-dilute-city-cancellations) | **High** | Metrics / Site | Lines with 100% `no_data` (Line 23, Line 91 on offline days) show `0.0% cancelled`, sort #1 best by Cancellations on the home table, and Line 23 (~386 trips/day) dilutes city-wide cancellation rate. |
| [H4](#h4-stop-page-breaks-for-7d--sat-sun-mishandles-04000459-night-buses-and-duplicate-minutes) | **High** | Site / Site Data | `s.days >= 3` empties every stop page for `7d` + Sat/Sun; `h < 4` breaks `04:00–04:59` night departures; Sunday visits to night stops default to empty Sunday; `STOP_LINE_MIN_DAYS = 30` delays new night lines by 15 weeks; non-deterministic `k` ordering. |
| [M1](#m1-site_datapy-partial-missing-day-inconsistency-and-trailing-day-trim-bug) | **Medium** | Site Data | If one required table (`sections`) is 404 for a day while `line_hour` exists, `line_hour` is NOT filtered out of `files` even though the day is marked missing (and trimmed if it's `days[-1]`). |
| [M2](#m2-runtime-chart-ignores-dir-filter-arg_max-tie-hazard-and-multi-branch-lines) | **Medium** | Site / Site Data | Line page's Scheduled Running Time chart ignores the direction filter (`inDir`); `arg_max(first_uic, n)` and `arg_max(last_uic, n)` can decouple on ties; multi-branch lines (`N1, N2, 39, 45, 66, 9`) show hollow "partial" dots permanently. |
| [M3](#m3-empty-selection-renders-null--null--0-as-no-departures-late-plus-0-s-formatting-edge-cases) | **Medium** | Site UI | `f.late + f.veryLate` yields `0` when both are `null` (empty selection / `from > to`), printing "No departures were at least 2 minutes late"; `seconds(-0.3)` prints `"−0 s"`. |
| [M4](#m4-trend-7-day-average-is-unweighted-35-weeks-on-night-lines-cancellation-bars-shifted-1-day) | **Medium** | Site Charts | `Plot.windowY({k: 7})` is unweighted and spans 3.5 weeks on Fri/Sat-only night lines; `Plot.rectY(..., {interval: "week"})` uses D3 Sunday weeks on Monday `weekStart` dates. |
| [M5](#m5-clock-change-night-exclusion-mismatch-between-code-and-methodology) | **Medium** | Pipeline / Docs | Docs and methodology say trips running into `>= 02:00` are left out completely, but `events.py` keeps their pre-02:00 events in punctuality/sections/departures while excluding them from `trips` (480 events on 2026-03-28, 474 on 2026-10-24). |
| [M6](#m6-methodology-and-data-notes-discrepancies-earlydepartures-line-91-trams-leaving-city-dwell-time) | **Medium** | Docs / Site | `earlyDepartures` is computed and promised on the methodology page but never rendered on the site; Line 91 intermittently has 98% data (and `"Lines 23 have..."` is plural for one line); trams 2/10/12 omitted from out-of-city note; final-section dwell omission. |
| [L1](#l1-gtfs-_stop_keys-assumes-original_stop_id-column-always-exists) | **Low** | Pipeline / GTFS | Unconditional reference to `original_stop_id` will crash if future GTFS feeds drop that legacy column. |
| [L2](#l2-http-retry-and-range-response-hardening) | **Low** | Pipeline / HTTP | `retry()` misses HTTP `429` and `http.client.IncompleteRead`; `HttpRangeFile.readinto` does not check for HTTP `206`. |
| [L3](#l3-minor-site-ui-bugs-stale-back-link-and-nan-sort-comparator) | **Low** | Site UI | Line page "← All lines" back-link doesn't update when controls change; `ewt` sort comparator yields `NaN` when both lines have `null` EWT. |
| [L4](#l4-ci-and-storage-inefficiencies-and-flag-interaction) | **Low** | CI / Pipeline | `stop_band` is computed and uploaded daily (~42 MB/yr) but unused; `daily.yml` re-runs 15-day refresh unconditionally at 09:17 UTC; `--skip-existing --plan-only` silently switches to `aggregate_only`. |

---

## Detailed Findings

### Critical

#### C1. Imminent FP2027 breaking change (2026-12-13): all VBZ trams move from `85:3849` to `85:849`

**Where:**
- `pipeline/config.py:13-33` (`OPERATOR_IDS`, `GTFS_AGENCY_IDS`, `CITY_TRAM_LINES`, `CITY_BUS_LINES`, `CITY_NIGHT_LINES`, `CITY_SCOPE`)
- `pipeline/events.py:57-66,99,122,131,164`
- `pipeline/aggregate.py:94-108,113-134,155`
- `pipeline/site_data.py:116-121,235`

**What happens:**  
Inspecting the live FP2027 GTFS feed (`gtfs_fp2027_20261202.zip`, effective **2026-12-13** — one week from 2026-12-06) reveals that **agency `3849` (`85:3849`, `VBZ Fpl`) is completely removed in FP2027** and **every VBZ tram line moves under agency `849` (`85:849`, `VBZ`)**:

- **Moved to `85:849` (`route_desc = 'T'`) — currently `in CITY_SCOPE == False`:**  
  Trams `2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 17`
- **New city lines in FP2027 under `85:849` — currently `in CITY_SCOPE == False`:**
  - Bus **`43`** (`route_desc = 'B'`, 4/4 stops = 100% in Zürich)
  - Night bus **`N80`** (`route_desc = 'BN'`, 26/28 stops = 92.9% in Zürich)
  - (Also regional buses `430`, `702` added; `701` 52.6% / `703` 55.6% remain 3-digit regional buses.)
- **Removed from VBZ (`849`/`3849`) in FP2027:**
  - Trams `12` (Glattalbahn — check if moved to VBG `773`), `16`, `50`, `51` (temporary construction tram lines)
  - Bus `73`, Night bus `N8`

Because `CITY_SCOPE` hardcodes `("85:3849", line)` for all trams:
1. From `2026-12-13` onward, `events.py` (`SEMI JOIN scope USING (operator_id, line)`) will **silently drop 100% of Zurich tram rows from `plan`** (and from `ist` too if Ist-Daten switches trams to `85:849`).
2. Even if Ist-Daten keeps `85:3849` while GTFS uses `85:849`, `_link_trips` joins on `ui.operator_id = up.operator_id`, `_directions` joins on `operator_id`, and `_headways` partitions by `operator_id` — so `ist` and `plan` would fail to link if their operator IDs diverge on transition!
3. `site_data.py:121` classifies mode via `return "tram" if op == "85:3849" else "bus"`, and `site_data.py:235` iterates `for op, line in config.CITY_SCOPE:` — so naively adding both `("85:3849", line)` and `("85:849", line)` to `CITY_SCOPE` would emit **duplicate entries per tram line in `lines.json`** and misclassify `85:849` trams as buses.

**Recommended fix:**
1. Decouple scope and mode from `operator_id`: since line numbers are already unique across VBZ's city network (verified: only `'E'` ever appears under both `849` and `3849`), define `CITY_TRAM_LINES`, `CITY_BUS_LINES`, `CITY_NIGHT_LINES`, `CITY_OTHER_LINES` by line number (allowing either `'85:849'` or `'85:3849'` for VBZ rows), and determine `_mode(line)` from those line sets rather than `op == "85:3849"`.
2. Add `43` to `CITY_BUS_LINES` and `N80` to `CITY_NIGHT_LINES` (keep retired lines `12, 16, 50, 51, 73, N8` in the sets so historical 12-month views continue to include them; consider hiding lines with zero scheduled trips in the selected period or noting retired lines).
3. In `events.py` (`_link_trips`, `_directions`) and `aggregate.py` (`_headways`, `line_hour`, `stop_band`, `sections`), check whether `operator_id` should be normalized or omitted from join/partition keys within VBZ so a tram still links and aggregates cleanly even if Ist-Daten and GTFS switch from `85:3849` to `85:849` on different dates.
4. On `2026-12-13`, verify in the first FP2027 Ist-Daten CSV whether Tram `12` moved to another operator (e.g. VBG `85:773`) and confirm whether Ist-Daten also moved trams to `85:849`.

---

#### C2. Excess Wait Time (EWT) turns disruptions into large negative EWT

**Where:**
- `pipeline/aggregate.py:86-110` (`_headways`)
- `pipeline/metrics.py:141-149`

**Empirical evidence:**
- Across November 2026 (30 published days), **9 line-days had negative EWT**, including:
  - `2026-11-22` Line `2`: `SWT = 392.1 s`, `AWT = 345.6 s`, **`EWT = -46.5 s`**
  - `2026-11-20` Line `32`: `SWT = 329.9 s`, `AWT = 304.6 s`, **`EWT = -25.3 s`**
  - `2026-11-09` Line `70`: `SWT = 356.6 s`, `AWT = 337.8 s`, **`EWT = -18.8 s`**
- On `2026-12-03`, **Line 5** suffered a major morning disruption (07:00–09:00, 14% partial cancellations, 7.5% full cancellations), yet its whole-day EWT was **`-25.7 s`** (`SWT = 312.6 s`, `AWT = 286.9 s`) — ranking it **#1 best in the entire city**! In a single cell (`dir=1, uic=8591105, hr=9`), `SWT = 665.3 s`, `AWT = 379.5 s`, **`EWT = -285.8 s`**.
- On `2026-03-28`, **Line 8** had whole-day EWT = **`-18.1 s`**, and in cell `(dir=0, uic=8591177, hr=16)` had `SWT = 1125.4 s`, `AWT = 225.7 s`, **`EWT = -899.7 s` (-15 minutes!)**.

**Root causes (4 compounding flaws in `_headways`):**
1. **Asymmetric `h <= 3600` cutoff across unmeasured gaps (primary cause of `-899.7 s`):**  
   When departures are unmeasured for ~60 minutes (e.g., `2026-03-28` Line 8 `uic=8591177` from `14:17` to `15:02`), dropping unmeasured rows from both `s` and `a` turns the outage into a giant synthetic headway between `14:10` and `15:10`:
   - In `s`: `15:10:00 - 14:10:00 = 3600 s` → **kept** (`<= 3600`), blowing `SWT` up to `1125.4 s`!
   - In `a`: `15:10:50 - 14:05:42 = 3908 s` → **dropped** (`> 3600`), leaving `AWT = 225.7 s`!
   - Even when both stay `<= 3600`, a 50-minute unmeasured gap contributes `3000² = 9,000,000` (44× a normal 7.5-min headway) to `sum(h²)`, letting a single boundary event dominate the cell.
2. **Cancelled trips inside an unmeasured outage inflate `SWT` while disappearing from `AWT` (primary cause of `-285.8 s` on Line 5):**  
   In `s` (`WHERE kind = 'planned' AND (measured OR cancelled)`), on `2026-12-03` Line 5 (`8591105` hr 8–9), unmeasured trips (`07:01..07:16`, `07:31..07:53`, `08:08`) were dropped, while cancelled trips at `07:23` and `08:00` were **kept in `s`**. That created a `2220 s` (37-min) and a `900 s` headway in `s` (for a 7.5-min timetable!), while in `a` (`WHERE measured`) the gap across `07:00..08:15` exceeded `3600 s` and was dropped.
3. **`kind = 'extra'` rows included in `a` (`WHERE measured`) but excluded from `s` (`WHERE kind = 'planned' ...`):**  
   - On `2026-12-03`, `a` contained `1,528` extra rows, reducing city-wide EWT by `5.35 s` (`+26.48 s` vs `+31.83 s` planned-only).
   - Worse, when a scheduled trip fails to link to GTFS (becomes `extra`) or overlaps a `plan` trip (see [H1](#h1-duplicate-physical-departures-double-counted-duplicate-trip_ids-and-plan--itcs-dispo-overlaps)), `s` drops the unlinked planned trip (widening `hs` to 2×) while `a` keeps it (normal `ha`), creating artificial negative EWT.
4. **Hour-boundary spillover and pooled Simpson's paradox:**
   - Cancelling the last departure of a high-frequency hour (e.g. `08:50`) leaves `s` with 6 normal headways in hour 8, while the doubled actual headway (`08:40 -> 09:00`) is attributed to hour 9 — if hour 9 has `< 6` departures (end of rush hour), that cancellation penalty is dropped completely!
   - Pooling `sum(ha²) / (2 sum(ha)) - sum(hs²) / (2 sum(hs))` across cells where `ha_sum != hs_sum` shifts weight between lines with different base headways (on `2026-12-03`, `404 / 19,096` cells had `|ha_sum - hs_sum| > 600 s`, causing a `1.29 s` pooling discrepancy city-wide).

**Recommended fix:**
- **Never bridge across unmeasured (unknown-fate) departures:** Instead of filtering out unknown-fate rows *before* `lag()`, compute `lag()` over the **full scheduled sequence** (or break continuous runs / segments whenever an unknown-fate departure appears, so no headway in `s` or `a` ever spans across an unknown departure!).
- **Compute `s` from the actual timetable headways (not skipping unmeasured trips), restricted to continuous known-fate windows** where the start and end departures are both measured (so `sum(ha) ≈ sum(hs)` within every window, and a cancelled trip at the end of a window is either paired with the next measured departure or excluded consistently from both `s` and `a`).
- **Keep `MAX_HEADWAY_S` consistent across both series** (e.g., reject any window/pair if *either* `hs` or `ha` exceeds the cap, or cap scheduled headways at e.g. `<= 1200 s` for high-frequency cells where scheduled headway is `<= 600 s`!).
- **Decide explicitly on `kind = 'extra'` in `a`**: genuine dispatcher replacement trams (`itcs-dispo` that did not duplicate a `plan` trip, after fixing [H1](#h1-duplicate-physical-departures-double-counted-duplicate-trip_ids-and-plan--itcs-dispo-overlaps)) may legitimately shorten actual wait, whereas unlinked `plan` trips and duplicate `itcs-dispo` trips must never widen `s` relative to `a`.
- Add regression tests in `tests/test_metrics.py` covering: (a) a 60-minute unmeasured gap, (b) isolated cancelled trips inside an unmeasured outage, and (c) cancellation of the final departure of a high-frequency hour.

---

#### C3. Corrupted Ist-Daten planned and actual times poison early departures and `sections` means

**Where:**
- `pipeline/events.py:168,194,205-206`
- `pipeline/aggregate.py:153-171` (`SECTIONS_SQL`)

**Empirical evidence:**
1. **Corrupted `i.plan_dep` / `i.plan_arr` in Ist-Daten during diversions/turnbacks:**  
   `events.py:168` does `coalesce(i.plan_arr, p.plan_arr)` and `coalesce(i.plan_dep, p.plan_dep)`, preferring Ist-Daten's planned time over GTFS's. In real VBZ data, Ist-Daten frequently contains wildly corrupted planned times (shifted +30 to +70 minutes forward, or frozen at a single future minute for all remaining stops) while GTFS has the true monotonic timetable:
   - `2026-12-03` Line `2` `seq=5` (`8530813`): `gtfs = 07:07:00`, `ist_plan = 08:17:00`, `act = 07:09:45` → pipeline computes **`-4035 s`** (-67 min early!) vs true **`+165 s`** (+2.8 min late).
   - `2026-12-03` Line `8` `seq=6` (`8576193`): `gtfs = 06:40:00`, `ist_plan = 07:41:00`, `act = 06:42:05` → pipeline computes **`-3535 s`** vs true **`+125 s`**.
   - `2026-10-24` Line `8` `seq=8` (`8591317`): `gtfs = 14:51:00`, `ist_plan = 15:41:00`, `act = 14:52:44` → pipeline computes **`-2896 s`** vs true **`+104 s`**.
   - `2026-10-24` Line `8` `seq=11..15`: `ist_plan` stuck at `16:04:00` across every stop while `gtfs` runs `15:19..15:25` and `act` runs `15:25..15:31` → fake **`-2300 s` to `-1932 s`** instead of **`+400 s` to `+463 s`**.
   - `2026-03-28` Line `8` `seq=19`: `gtfs = 14:38:00`, `ist_plan = 15:12:00`, `act = 14:37:54` → fake **`-2046 s`** instead of **`-6 s` (on time!)**.
   - Across `2026-12-03`, `143` planned measured events had `|i.plan - gtfs| > 5 min` (`62` on `2026-10-24`, `50` on `2026-03-28`).
2. **Corrupted `REAL` actual times in Ist-Daten:**  
   Even when using GTFS planned times, Ist-Daten occasionally marks bogus timestamps as `REAL`:
   - `2026-12-03` Line `5` `dir=1`: `seq=3` (`08:30` → `act 08:33:34`), `seq=4` (`08:32` → `act 07:58:40`, **35 minutes backwards!**), `seq=5` (`08:33` → `act 08:36:00`).
   - `2026-12-03` Line `9` `seq=25`: `plan = 13:29:00`, `act = 19:05:02` (**`+20,162 s` = +5.6 hours late**, followed by `GESCHAETZT` rows at `19:05:20, 19:05:22, ...`).
   - `2026-12-03` `itcs-dispo` trips on Line `2` and `15`: `UNBEKANNT` rows spaced 2 seconds apart (`06:39:57, 06:39:59, ...`) followed by `REAL` rows with `delay = -5023 s` and `-3768 s`.
3. **Severe downstream corruption:**
   - **Early departures:** On `2026-12-03`, **417 of 956 (43.6%)** "early" (`< -60 s`) events in the entire city had `delay_s < -300 s` (`220 / 518 = 42.5%` on `2026-10-24`). Almost half of reported early departures are ITCS glitches on actually on-time or late vehicles.
   - **Delay added per section (`sections`):** Because `sections` uses an unguarded arithmetic mean (`added_sum_s / n`), single glitched trips wreck the map: on `2026-12-03`, `Line 8 dir 1 (8591239->8576193)` had mean **`-2383.8 s/trip`** (`n=6`), `Line 8 dir 0 (8591381->8591064)` had **`-1529.6 s/trip`** (`n=10`), `Line 5 dir 0 (8591415->8591059)` had **`-575.2 s/trip`** (`n=17`). Even over a full 30-day window (Nov 2026), night-line sections show `-124.7 s`, `-99.8 s`, `-93.4 s`.

**Recommended fix:**
1. For `kind = 'planned'` events, prefer **`p.plan_dep` / `p.plan_arr` (GTFS)** — or only accept `i.plan_*` when it is monotonic within the trip and within a small tolerance (e.g. `<= 2–3 min`) of GTFS; log/audit large divergences.
2. Add plausibility / monotonicity validation on `act_ref` and `delay_s` (documented on the methodology page):
   - Flag/exclude events where `act_ref` moves backwards relative to the trip's preceding/following `REAL` stops (e.g. `act(seq) < act(seq-1) - 60s`), or where `delay_s` is physically implausible (e.g. `< -600 s` or `> 3600 s`, or on `extra` trips whose planned time is `> 30 min` off `act_ref`).
   - For `sections`, guard `to_delay_s - delay_s` against impossible single-stop jumps (e.g. `|jump| > 900 s` or `act(n+1) < act(n)`), so one AVL glitch cannot destroy a month's section mean.
   - Also check `events.py:194`: `CASE WHEN is_last THEN plan_arr ELSE coalesce(plan_dep, plan_arr) END` can theoretically pair `plan_arr` with `act_dep` if an intermediate stop lacks `plan_dep`; use `plan_dep` (no fallback to `plan_arr`) for non-last stops.

---

### High

#### H1. Duplicate physical departures double-counted (duplicate `trip_id`s and `plan` + `itcs-dispo` overlaps)

**Where:**
- `pipeline/ist.py:123-125`
- `pipeline/events.py:174-190`

**Empirical evidence:**
1. **Duplicate `trip_id` blocks inside the raw Ist-Daten CSV:**  
   Contrary to `docs/data-notes.md` §2 ("13,455 out of 13,455 trips were contiguous"), real CSVs contain non-contiguous, duplicated `FAHRT_BEZEICHNER` blocks:
   - `2026-12-05`: 10 non-contiguous VBZ trips (e.g., line 306 trip `628-73e17d98c030` appears twice in full at rows `1649949..1649954` and `1650009..1650014` with identical planned times).
   - City-network identical duplicate `(trip_id, stop_uic, plan_time)` rows: **135 rows across 9 trips** on `2026-10-24`, **32 rows across 2 trips** on `2026-03-28`, **4 rows across 4 trips** on `2026-12-03`.
   - Because `ist.py` does not deduplicate these, `stop_visit` becomes `2` on the repeated rows, which fail to join GTFS `stop_visit = 1` and get emitted as **`kind = 'extra'`** events!
2. **Overlapping `plan` + `itcs-dispo` trips for the exact same physical vehicle:**  
   During disruptions, VBZ's ITCS emits BOTH a `plan` trip and an `itcs-dispo` trip with the **exact same `line`, `stop_uic`, `plan_dep`, and second-precision `act_dep`** (e.g., `2026-12-03` Line `2`, `8591138`, `plan=06:07`, `act=06:08:08` under both `plan:...4011b9f1b3e4` and `itcs-dispo:...55eb95e10bf9`).
   - Count of `plan + extra` duplicate measured departures (same `line, stop_uic, act_ref` to the exact second): **263** on `2026-12-03`, **238** on `2026-10-24`, **57** on `2026-03-28`.
   - Both are counted in punctuality histograms and in `hw` (`a` series).

**Recommended fix:**
1. In `ist.py`, deduplicate identical `(trip_id, stop_uic, plan_arr, plan_dep)` rows before computing `stop_seq` and `stop_visit` (preferring the row with `REAL` status / non-null actual time, then earliest `row_in_file`).
2. In `events.py`, before inserting `kind = 'extra'` rows from `itcs-dispo` trips, suppress any `itcs-dispo` stop event (or trip) that duplicates an already-matched `planned` stop event on `(operator_id, line, stop_uic, act_ref)` (or matching `block_id` / `UMLAUF_ID` + `stop_uic` + `act_ref`!).

---

#### H2. `site_data.py` derives line `directions` and stop `sequences` from only `max(operating_day)`

**Where:**
- `pipeline/site_data.py:198-225`
- Downstream consumers: `site/src/lines/[line].md:43,164,192`, `site/src/stops/[stop]/index.md:32`, `site/src/stops/[stop]/[line].md:40,74`

**Empirical evidence (from `plan-2026-11-26` Thu, `plan-2026-11-28` Sat, `plan-2026-11-29` Sun):**
- **Bus 64 (loop line):** Runs ONLY `direction_id = 1` on weekdays (Thu) and ONLY `direction_id = 0` on weekends (Sat & Sun)!
  - Because `newest` in `site_data.py:205,220` filters to the single day `max(operating_day)`:
    - Whenever `last_day` is a Saturday or Sunday, `line.directions` has only `{"0": ...}` → **direction `1` (all weekday trips) vanishes** from the direction selector, stop list, and runtime chart (`lines/[line].md:164` filters `line.directions[d]`), and stop pages render `"To ?"`!
    - Whenever `last_day` is Mon–Fri, `line.directions` has only `{"1": ...}` → **direction `0` (all weekend trips) vanishes**!
- **Bus 66:** Mon–Sat runs 16 stops to `Zürich Enge, Bahnhof/Bederstr.`; Sunday runs a shortened 10-stop route to `Zürich, Morgental`. Every Monday morning (`last_day` = Sunday), Bus 66's terminus and stop list drop 6 regular stops until Tuesday!
- **Tram 8:** Mon–Sat runs 23 stops to `Zürich, Kirche Fluntern`; Sunday extends to 27 stops (`Zürich, Zoo`). Every Monday morning, Tram 8's terminus and stop list flip to Zoo, then flip back Tuesday.
- Also note: `plan` in `site_data.py:151` is not filtered to `CITY_SCOPE` (safe today since line numbers don't collide, but should filter by scope for safety).

**Recommended fix:**
- Compute `directions` and `sequences` over the **full last 7 days** (or per `(line, direction_id)` over the most recent 7 days that `plan` covers, rather than `max(operating_day)` per `line`!). Over 7 days, weekdays (5 days) naturally dominate the modal route for Bus 66 / Tram 8, AND both directions of Bus 64 (`0` on Sat/Sun, `1` on Mon–Fri) and all Fri/Sat night lines are always present.

---

#### H3. Unmonitored lines (23, 91) report `0.0% cancelled`, sort #1 best, and dilute city cancellations

**Where:**
- `pipeline/metrics.py:37`
- `site/src/components/metrics.js:85`
- `site/src/index.md:140`
- `site/src/lines/[line].md:81`

**What happens:**
- `cancelled = trips_cancelled / trips_sched` keeps `trips_no_data` in the denominator.
- For **Line 23** (Funicular Rigiblick, ~386 trips/day, 100% `no_data`) and **Line 91** on days without real-time data:
  1. `trips_cancelled = 0`, `trips_sched > 0` → `f.cancelled = 0.0`! On the Line 23 page (`lines/[line].md:81`), the Cancelled tile displays **`0.0%`** with `"No scheduled trips were cancelled."` despite zero telemetry.
  2. On the home ranking table (`index.md:140`), sorting by **Cancellations ("Best first")** uses `(a.f.cancelled ?? 1) - (b.f.cancelled ?? 1)`. Because `0.0` is not nullish, **unmonitored lines (23, 91) sort to the very top of the table ahead of all measured lines!**
  3. City-wide, Line 23's ~386 trips/day (~3.6% of city trips) sit in `trips_sched` with guaranteed `0` cancellations, diluting the city cancellation rate downward (e.g., on `2026-12-03`: `2.542%` over all scheduled vs `2.636%` over trips with known fate).

**Recommended fix:**
1. In `metrics.js` (`figures`) and `metrics.py`, return `cancelled: null` (and `partial: null`) when `trips_sched - trips_no_data === 0` (i.e., zero trips with telemetry), or when `measured === 0` on a no-data line.
2. Decide and document explicitly whether the cancellation denominator should be `trips_sched` (excluding completely unmonitored lines like 23, or keeping `trips_sched - trips_no_data` = trips with real-time presence) — either way, never display `0.0% cancelled` for a line with 0% real-time coverage, and in `index.md` always sort lines with `!l.f.measured` (or `l.f.cancelled == null`) to the bottom!

---

#### H4. Stop page breaks for `7d` + Sat/Sun, mishandles `04:00–04:59` night buses, and duplicate minutes

**Where:**
- `site/src/stops/[stop]/[line].md:36,65-72`
- `site/src/components/metrics.js:145-160`
- `pipeline/site_data.py:336,357-371`

**Four distinct issues:**
1. **`slots.filter((s) => s.days >= 3)` empties every stop page for `period = "7d"` on Saturdays/Sundays:**  
   A 7-day period has only **1 Saturday and 1 Sunday**, so `s.days` is at most `1 < 3`. Because `days` defaults to `todayType`, any user opening a stop page on a weekend and choosing "Last 7 days" sees **"This line has no regular departure from this stop at that time on those days"** for every stop in Zurich! Even in a 30-day window (4 Saturdays/Sundays), 2 missing/diverted weekends drop a departure below 3.  
   *Fix:* Scale the minimum-day threshold to the number of matching calendar days in `[from, to]` (e.g., `Math.min(3, matchingCalendarDays)` or `>= Math.ceil(0.5 * matchingCalendarDays)` with a floor of `1`).
2. **Night buses at `04:00–04:59` unreachable via time picker (`atMinute`):**  
   Line 69 does `const atMinute = h * 60 + m + (h < 4 ? 24 * 60 : 0);`. Night buses run until ~04:50 (`minute = 1680..1730`), while daytime service starts at 04:29 (`minute = 269`). Entering `04:15` on a night bus page sets `atMinute = 255`, which is 24 hours away from `1695` → "no departure".  
   *Fix:* On `line.mode === "night"` (or when `slots[0].minute >= 1200`), use `h < 6 ? 24 * 60 : 0` (or match circularly mod 1440 when choosing `nearest` / `around`).
3. **Default `days = todayType` on Sunday for night lines:**  
   Night buses run on Friday and Saturday operating days (never Sunday operating days). Opening a night bus stop page on a Sunday (including Sunday 01:30 AM!) defaults `days` to `"sunday"` and shows zero departures.  
   *Fix:* For `line.mode === "night"`, restrict `DAY_TYPES` (or default `days`) to `"weekday"` (Friday) / `"saturday"`, and at `00:00–05:00` compute `todayType` from the *operating day* (subtract 1 day before 05:00).
4. **`STOP_LINE_MIN_DAYS = 30` and non-deterministic duplicate-minute slots:**
   - `STOP_LINE_MIN_DAYS = 30` requires a newly introduced night line (like `N80` in FP2027, running 2 nights/week) to run for **15 weeks (~4 months)** before any stop page appears! Use a mode-aware threshold (e.g., 10 days for night lines, or a share of operating days the line ran).
   - `site_data.py:368` has `row_number() OVER (PARTITION BY stop_uic, line, direction_id, minute, operating_day)` with **no `ORDER BY`** (non-deterministic when 2 departures share a minute: 9 cases on `2026-12-03`), and `metrics.js:146` merges both into one `minute` slot, incrementing `s.days++` twice for one day (making labels say `"X of 44 days"` in a 30-day window).

---

### Medium

#### M1. `site_data.py` partial missing-day inconsistency and trailing-day trim bug

**Where:** `pipeline/site_data.py:87-98,395-398`

**What happens:**  
In `fetch_aggregates`, if a day `D` has `line_hour-D.parquet` present but `sections-D.parquet` missing (404), `missing.add(D)` is called, and lines 95–97 filter `D` out of **optional** tables (`if not required:`), **but NOT out of the other required table (`files['line_hour']`)**!  
Then in `run()` (lines 396–397), if `D` is `days[-1]`, `days.pop()` removes `D` from `days` (shifting `meta.last_day` to `D-1`) while `files['line_hour']` **still contains `D`**, producing day offset `d` beyond `meta.last_day` and mismatched data between `line_hour` and `sections`.

**Recommended fix:**  
Filter out `missing` days from **all** tables in `files` (not just `if not required:`), and filter exact date matches (e.g. `f"-{d}.parquet"`) rather than substring `str(d) in p.name`.

---

#### M2. Runtime chart ignores `dir` filter, `arg_max` tie hazard, and multi-branch lines

**Where:**
- `site/src/lines/[line].md:160-169`
- `pipeline/site_data.py:144-150`

**What happens:**
1. `lines/[line].md:160-161` filters `routeRows` and `allTrips` by `inPeriod(r) && inBand(band)(r)` — **missing `inDir(r)`**. Switching the Direction toggle to one direction still renders both directions in the Scheduled Running Time chart.
2. `site_data.py:146` uses two independent `arg_max(first_uic, n)` and `arg_max(last_uic, n)` calls. If two routes `(A, B)` and `(C, D)` tie for `n`, DuckDB is not guaranteed to pull both endpoints from the same row. Use `QUALIFY row_number() OVER (PARTITION BY line, direction_id ORDER BY n DESC, first_uic, last_uic) = 1`.
3. Several normal city lines split across multiple regular branches (in Nov 2026: `N2` dir 0 top route = `30.0%`, `N1` = `40.0%`, Bus `39` = `51.5%`, Bus `66` = `53.0%`, Bus `45` = `55.5%`, Tram `9` = `59.5%`). Because `FULL_ROUTE_SHARE = 0.8`, these lines show hollow dots ("construction, diversions, split service") every single week even with zero disruptions. Consider noting multi-branch lines in the caption or checking against the line's baseline share.

---

#### M3. Empty selection renders `null + null === 0` as "No departures late", plus `−0 s` formatting edge cases

**Where:**
- `site/src/components/strings.js:81,230,74,223`
- `site/src/index.md:59-68,84`
- `site/src/components/format.js:21-31`

**What happens:**
1. In `strings.js:81` (and German line 230), `shareOfEn(f.late + f.veryLate, "departures")`: when `f.measured === 0` (e.g., user selects `from > to` in the custom date picker, which is not prevented, or selects a band with no data), `f.late` and `f.veryLate` are `null`, and in JS **`null + null === 0`**! `shareOfEn(0, ...)` then outputs **"No departures were at least 2 minutes late."** instead of `–` (or `t.noMeasurements`).
2. In `format.js:21-31`, `seconds(-0.3)` computes `sign = "−"` and `Math.round(0.3) = 0`, returning **`"−0 s"`**; `signedSeconds(0.3)` returns **`"+0 s"`**.
3. If `f.ewt < 0`, `ewtExplain` reads `"passengers waited −5 s longer on average"`, which is awkward for laypeople (fix [C2](#c2-excess-wait-time-ewt-turns-disruptions-into-large-negative-ewt) first, and handle `<= 0` gracefully in copy).

**Recommended fix:**
- Guard `index.md` verdict with `city.measured ? t.verdict(...) : t.noMeasurements` (matching `lines/[line].md:76`), normalize `[from, to]` when `from > to`, and guard `f.late == null || f.veryLate == null ? null : f.late + f.veryLate`.
- In `format.js`, round before computing sign: `const r = Math.round(s); if (r === 0) return "0 s";`.

---

#### M4. Trend 7-day average is unweighted (3.5 weeks on night lines); cancellation bars shifted 1 day

**Where:**
- `site/src/components/charts.js:104,127`
- `site/src/lines/[line].md:155-157`

**What happens:**
1. `trendChart` (`charts.js:104`) draws the 7-day average using `Plot.windowY({k: 7, anchor: "end"}, {x: "date", y: "value"})`:
   - It computes an **unweighted average of daily rates** rather than summing events over 7 days and dividing (violating the project's own "sum first, divide last" rule; Sundays have ~30% fewer events than weekdays).
   - `k: 7` counts **7 data points**, not 7 calendar days! For **night lines** (which only run 2 nights/week: Fri & Sat), 7 points span **3.5 weeks**, even though the caption says `"Line: 7-day average."`
2. `cancellationBars` (`charts.js:127`) uses `Plot.rectY(points, {x: "date", y: "value", interval: "week"})`. In D3/Observable Plot, `interval: "week"` is `d3.utcWeek` (**Sunday–Sunday**), whereas `weekStart(day)` produces **Mondays** (`2026-11-30`). Each bar therefore renders from Sunday to Sunday (1 day earlier than the Monday week it represents), misaligned with `Plot.pointerX` on Monday.

**Recommended fix:**
1. Compute the rolling 7-calendar-day weighted punctuality in JS from summed event counts (`r.day >= addDays(day, -6) && r.day <= day`), or skip the 7-day rolling line for Fri/Sat-only night lines.
2. In `cancellationBars`, use explicit `x1: "date", x2: (d) => d3.utcDay.offset(d.date, 7)` (or `interval: d3.utcMonday`) so bars span Monday–Monday matching `weekStart`.

---

#### M5. Clock-change night exclusion mismatch between code and methodology

**Where:**
- `pipeline/events.py:212,241`
- `pipeline/aggregate.py:115,168,180`
- `site/src/methodology.md:178,361`, `docs/data-notes.md:311`

**What happens:**  
Both `methodology.md` ("we leave out everything after 02:00 on those two nights, and the trips that run into that time") and `docs/data-notes.md` §10 ("left out entirely, along with any trip that touches it") state that trips touching `hour >= 26` are excluded completely. In code, `events.py:241` excludes those trips from `trips`, **but `events.py:212` leaves their pre-02:00 stops with `excluded = false`**, so those stops remain in `line_hour` event counts, `sections`, `departures`, and `hw` (empirically: **33 split trips / 480 events** on `2026-03-28`; **34 split trips / 474 events** on `2026-10-24`). Note `tests/test_metrics.py:244-254` explicitly asserts this split behavior.

**Recommended fix:**  
Align code and prose: either propagate `bool_or(excluded) OVER (PARTITION BY plan_trip)` (and by `ist_trip` for extras) to exclude the whole trip from events too, or update `methodology.md` and `docs/data-notes.md` to accurately explain that pre-02:00 stops of those trips still count toward stop-level punctuality while the trips are excluded from trip-level outcomes/runtimes.

---

#### M6. Methodology and data-notes discrepancies (`earlyDepartures`, Line 91, trams leaving city, dwell time)

**Where:**
- `site/src/methodology.md:42,50,68,125,239,246,263,314`
- `docs/data-notes.md:155-162`
- `site/src/index.md`, `site/src/lines/[line].md`

**Discrepancies found:**
1. **`earlyDepartures` (`early / m_dep`) is never shown on the site:** Computed in `pipeline/metrics.py:136` and `site/src/components/metrics.js:84`, required by `CLAUDE.md:36`, and promised in `methodology.md:68,263` ("counted separately as well"), but never rendered on any page. Only `f.early` (`early / measured`, which includes last-stop arrivals in the denominator) appears in the distribution bar.
2. **Line 91 intermittently has real-time data + broken plural grammar:** `docs/data-notes.md:155-160` states Line 91 has no real-time data at all. Empirically, Line 91 had **97.5–98.9% measured coverage** on `2026-03-28`, `2026-03-29`, and `2026-12-03`, and **~50% coverage** across Nov 2026 (1620 trips, 829 `no_data`). Because `has_data` is `true` for Line 91 and `false` only for Line 23, `methodology.md:50,246` prints grammatically wrong plural text: `"Lines 23 have no real-time data at all."` / `"Die Linien 23 liefern gar keine Echtzeitdaten."` (Fix singular/plural handling in `methodology.md`.)
3. **Out-of-city trams omitted:** `methodology.md:42,239` mentions buses 61, 66, 89, 99 leaving the city, omitting trams 2, 10, 12 (noted in `docs/data-notes.md:279`; Tram 10 goes to Zurich Airport/Kloten, Tram 12 is Glattalbahn).
4. **Last-stop dwell time on sections:** `methodology.md:125,314` states every section uses departure delay at both ends (including dwell time), omitting that the final section uses arrival delay at the terminus (excluding dwell time, per `docs/data-notes.md:353`).

---

### Low

#### L1. `gtfs._stop_keys` assumes `original_stop_id` column always exists

**Where:** `pipeline/gtfs.py:48-49`  
`_stop_keys` checks `"didok" in cols` before referencing `didok`, but unconditionally references `original_stop_id` in `ELSE nullif(original_stop_id, '') END`. If a future GTFS feed removes `original_stop_id` (since `stop_id` is now the SLOID), DuckDB will fail at bind time with `Referenced column "original_stop_id" not found`. Guard it with `"original_stop_id" in cols`.

#### L2. HTTP retry and Range response hardening

**Where:** `pipeline/http.py:23-35,89-101`
1. `retry()` retries 5xx and `URLError`/`TimeoutError`/`ConnectionError`, but does **not** retry HTTP `429` (rate limit) or `http.client.IncompleteRead` / `http.client.RemoteDisconnected` (`IncompleteRead` inherits from `http.client.HTTPException`, not `ConnectionError` or `URLError`).
2. `HttpRangeFile.readinto()` does not check `r.status == 206` (if a server ever responds `200 OK` with a full body larger than `len(b)`, `b[:len(data)] = data` raises `ValueError`).

#### L3. Minor site UI bugs (stale back-link and `NaN` sort comparator)

**Where:**
- `site/src/lines/[line].md:30`: The `"← All lines"` link reads `location.search` in a standalone cell that does not depend on `state`, so changing period/band/threshold on the line page leaves the back-link pointing to the initial URL parameters. Use `query({...state, dir: null}, DEFAULTS)` instead.
- `site/src/index.md:141`: `(a.f.ewt ?? Infinity) - (b.f.ewt ?? Infinity)` returns `NaN` when both lines have `ewt == null` (harmless in V8, violates JS comparator contract; guard `a.f.ewt == null && b.f.ewt == null ? 0 : ...`).

#### L4. CI and storage inefficiencies and CLI flag interaction

**Where:**
- `pipeline/aggregate.py:37,199` vs `pipeline/site_data.py:72`: `stop_band-YYYY-MM-DD.parquet` is computed and uploaded to GitHub Releases every day (~115 KB/day, ~42 MB/year, 365 assets) but is never read by `site_data.py` or anything else. Either consume it or stop generating/uploading it.
- `.github/workflows/daily.yml:57-62`: The 15-day schedule refresh runs unconditionally at both 06:17 UTC and 09:17 UTC (even when the 06:17 run succeeded and the 09:17 run skips yesterday), re-uploading `plan` + 5 aggregate files twice and triggering `site.yml` twice daily.
- `pipeline/run.py:131-136`: Combining `--skip-existing` with `--plan-only` silently sets `aggregate_only = True` if `ist` and `plan` already exist, overriding `plan_only`.

---

## Verified Assumptions (Confirmed Sound)

For completeness, the following assumptions from `docs/data-notes.md` and the pipeline were tested against real data and **held up well**:
- **Raw CSV schema & timestamps:** All 22 columns match `EXPECTED_COLUMNS`; `ANKUNFTSZEIT`/`ABFAHRTSZEIT` are consistently 16 chars (`DD.MM.YYYY HH:MM`), `AN_PROGNOSE`/`AB_PROGNOSE` are 19 chars (`DD.MM.YYYY HH:MM:SS`); `DURCHFAHRT_TF` is 100% `'false'` across all 4 inspected raw CSVs (~900k VBZ rows).
- **Operators (within FP2026):** In FP2026, VBZ is strictly `85:849` and `85:3849`; no subcontractors run VBZ lines under other codes; tram-replacement buses (`route_desc = 'B'`) run under `85:3849` with the tram line number. *(Changes in FP2027 — see [C1](#c1-imminent-fp2027-breaking-change-2026-12-13-all-vbz-trams-move-from-853849-to-85849)!)*
- **`FAELLT_AUS_TF` per trip:** 0 mixed-cancellation trips across all 4 raw CSVs (48,745 trips total: always 0% or 100% of a trip's rows flagged).
- **GTFS integrity (FP2026 & FP2027):** `original_trip_id` is 100% populated and unique per active service day; `direction_id` is 100% populated (`'0'` or `'1'`); zero `NULL` `stop_uic` or coordinates; zero `< 2`-stop trips; zero last-stop `arrival_time != departure_time`.
- **Signature linking (`events._link_trips`):** Accurately links `plan` trips with regenerated IDs and even recovers `itcs-dispo` trips that ran full scheduled trips (e.g. 8 on `2026-10-24`, 3 on `2026-12-03` with 100% stop match and normal delays).
- **DST spring-forward (`2026-03-28`)**: Zero nonexistent `02:xx` timestamps in raw Ist-Daten; GTFS noon-minus-12h aligns with Ist-Daten before 02:00.
- **Published release completeness (`2025-12` .. `2026-12`):** Every single published day across all 13 monthly releases has all 5 aggregate tables and both `ist` and `plan` files with zero partial days.
- **Home `12m` window composition (`weeks.json` + `recent.json`):** Verified no double-counting or gaps between `weeks.json` (`week_from..week_to`) and `recent.json` (`< week_from || > week_to`).
- **Last-stop early arrival & early-departure denominator:** Clamping `punct_s = greatest(delay_raw, 0)` at `is_last` ensures `early` buckets only count departures, matching `m_dep` in `delay_shares`.
