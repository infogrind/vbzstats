# Data notes (Phase 0)

Findings from inspecting Ist-Daten v2 and GTFS static. All numbers come from
real files, inspected on 2026-12-05. Reproduce them with `explore/phase0.py`.

Days inspected:

| Operating day | Weekday | Why | Source |
|---|---|---|---|
| 2026-12-01 | Tue | normal weekday (main reference) | portal |
| 2026-11-29 | Sun | weekend | portal |
| 2026-10-24 | Sat | DST ends that night (25 Oct, 03:00 → 02:00) | portal |
| 2026-10-25 | Sun | day after DST end | portal |
| 2026-03-28 | Sat | DST starts that night (29 Mar, 02:00 → 03:00) | archive ZIP |

GTFS: `gtfs_fp2026_20261128.zip` (timetable year 2026, valid 2025-12-14 to 2026-12-12).

---

## 1. Where the files are

### Ist-Daten v2: two places

| | **CKAN portal** | **Archive** |
|---|---|---|
| Page | `https://data.opentransportdata.swiss/en/dataset/ist-daten-v2` | `https://archive.opentransportdata.swiss/actual_data_archive.htm` |
| Unit | one CSV per day: `YYYY-MM-DD_istdaten.csv` | one ZIP per **month**: `istdaten/YYYY/ist-daten-v2-YYYY-MM.zip` |
| Retention | about the last **50 days** (on 2026-12-05: 2026-10-16 to 2026-12-04) | v2 from **2025-07**; v1 ZIPs (`ist-daten-YYYY-MM.zip`) run to 2026-06 |
| Size | 430 MB (Sun) to 685 MB (weekday), uncompressed | about 1.4 GB per month; each day is about 50 MB deflated |
| Download | the link 302-redirects to a pre-signed Cloudflare R2 URL (`*.eu.r2.cloudflarestorage.com`, expires after 60 s) | plain HTTPS, `Accept-Ranges: bytes` |

- **Daily cron:** use the portal. The download link has a stable resource UUID, but it is only known from the dataset page.
  Scrape the page's HTML: the CKAN API (`/api/3/action/package_show`) answers **403** to anonymous requests.
- **Backfill:** use the archive. A ZIP member is named `YYYY-MM-DD_IstDaten.csv` (note the capital letters).
  Since the server supports HTTP Range requests, we can read the ZIP's central directory and extract **one day** (about 50 MB transferred) instead of 1.4 GB.
  `explore/phase0.py fetch` does exactly this (about 10 s per day).
  The current month's archive ZIP is only complete after the month ends (the November ZIP was last modified 2026-12-01 09:04 UTC).
- The portal's firewall returns **403** to the default `Python-urllib/x.y` User-Agent. Send our own (e.g. `vbzstats/0.1`).

### When is yesterday's file ready?

The `Last-Modified` time of each daily portal file, checked for 14 days, is consistently about **03:12 UTC** the following morning (one outlier: 03:46).
In winter that is 04:12 Zurich time. If it is pinned to UTC, it becomes 05:12 in summer; we have not checked this.
**A cron at 08:00 Zurich (06:00/07:00 UTC) has two to four hours of margin.** The job should still check that the file exists and retry later if it doesn't.

### GTFS static

- Page: `https://data.opentransportdata.swiss/en/dataset/timetable-2026-gtfs2020`, file `gtfs_fp2026_YYYYMMDD.zip`.
  A new version comes out about **twice a week** (Wed/Sat). The portal keeps every version of the current timetable year (118 on 2026-12-05, back to 2025-09-25).
  The archive (`archive.opentransportdata.swiss/timetable_gtfs_archive.htm`) keeps older years (`timetable_gtfs/timetable-YYYY-gtfs2020/GTFS_FPYYYY_YYYYMMDD.zip`).
  A draft for the next year (`GTFS_FP2027_2026-06-01.zip`) is also there.
- 291 MB zipped, 4.6 GB unzipped (`stop_times.txt` alone is 3.75 GB). DuckDB filters it down to VBZ in a few seconds.
- **The timetable year ends 2026-12-12.** From 2026-12-13 we need the `fp2027` dataset. The pipeline must pick the GTFS version that was valid on the operating day.

---

## 2. Ist-Daten v2 format

Semicolon-separated, UTF-8, with a header row and no quoting seen. There are 22 columns, read as VARCHAR:

```
BETRIEBSTAG;FAHRT_BEZEICHNER;BETREIBER_ID;BETREIBER_ABK;BETREIBER_NAME;PRODUKT_ID;LINIEN_ID;LINIEN_TEXT;
UMLAUF_ID;VERKEHRSMITTEL_TEXT;ZUSATZFAHRT_TF;FAELLT_AUS_TF;BPUIC;HALTESTELLEN_NAME;ANKUNFTSZEIT;AN_PROGNOSE;
AN_PROGNOSE_STATUS;ABFAHRTSZEIT;AB_PROGNOSE;AB_PROGNOSE_STATUS;DURCHFAHRT_TF;SLOID
```

The header is the same in portal files and in archive ZIP members.

| Column | Format / values (VBZ rows) | Notes |
|---|---|---|
| `BETRIEBSTAG` | `DD.MM.YYYY` | Operating day; one value per file. |
| `FAHRT_BEZEICHNER` | `ch:1:sjyid:100648:plan:<uuid>` or `ch:1:sjyid:100648:itcs-dispo:<uuid>` | Trip ID (SJYID). `plan` = scheduled trip; `itcs-dispo` = trip added by dispatch (always `ZUSATZFAHRT_TF=true`). Other operators use other formats (e.g. DB: `80:07____:3280:000`). |
| `BETREIBER_ID` | `85:849`, `85:3849` | See section 3. |
| `BETREIBER_ABK` | `VBZ`, `VBZ    Fpl` | The second has **four embedded spaces**. Filter on `BETREIBER_ID`, never on the abbreviation. |
| `PRODUKT_ID` | `Tram`, `Bus` | |
| `LINIEN_ID` | e.g. `85:3849:004` | |
| `LINIEN_TEXT` | `2`…`17`, `50`, `51`, `31`…`919`, `N1`…`N91`, `E` | Public line number. `E` appears under both IDs with a handful of trips; probably extra/replacement service (not verified). |
| `UMLAUF_ID` | 570 distinct values per weekday | Vehicle block; not needed. |
| `VERKEHRSMITTEL_TEXT` | `T`, `B` | |
| `ZUSATZFAHRT_TF` | `true` / `false` | |
| `FAELLT_AUS_TF` | `true` / `false` | **Per stop event**, not per trip. |
| `BPUIC` | **9 digits** for VBZ, e.g. `859106302` | = 7-digit DiDok/UIC stop number `8591063` + 2-digit platform `02`. Other operators use plain 7 digits. Join on `left(BPUIC, 7)`. |
| `HALTESTELLEN_NAME` | `Zürich, Central` | |
| `ANKUNFTSZEIT`, `ABFAHRTSZEIT` | `DD.MM.YYYY HH:MM` | Planned times, **minute precision**. |
| `AN_PROGNOSE`, `AB_PROGNOSE` | `DD.MM.YYYY HH:MM:SS` | Actual or forecast times, **second precision**. |
| `AN_PROGNOSE_STATUS`, `AB_PROGNOSE_STATUS` | `REAL`, `PROGNOSE`, `GESCHAETZT`, `UNBEKANNT`, empty | See section 4. |
| `DURCHFAHRT_TF` | always `false` for VBZ | |
| `SLOID` | `ch:1:sloid:91067::1` | Swiss Location ID including the platform; the same format as GTFS `stop_id`. |

### Times and time zone

- Times are **naive local wall-clock time (Europe/Zurich)** with no offset. The values themselves give this away: a DB train in Augsburg at 06:32 local; the tram schedule starting at 04:29.
- An operating day runs past midnight: planned times for 2026-12-01 go from `01.12.2026 04:29` to `02.12.2026 01:29`, with 5,966 VBZ events dated the next calendar day.
  On weekend nights the night network runs until about 04:00–05:00. **Group by `BETRIEBSTAG`, never by calendar date.** The timestamps carry the full date, so nothing has to be rolled over by hand.
- **DST start** (2026-03-29, 02:00 → 03:00): there are no 02:xx timestamps at all.
  Subtracting naive times across the gap gives artefacts of about ±3600 s (planned 01:5x, actual 03:0x).
  ➜ **Fix:** turn both timestamps into time-zone-aware values (`Europe/Zurich`) before subtracting.
- **DST end** (2026-10-25, 03:00 CEST → 02:00 CET): 02:00–02:59 happens twice and the text **cannot tell the two apart**.
  In the data, delays in that window run from −1,300 s to +3,350 s (the median falls from +170 s to −340 s across the hour).
  This happens because planned and actual times from different 02:xx hours get paired up. 3,202 VBZ events have a planned or actual time in that hour (night network, one night a year).
  ➜ **Decision needed (proposal):** flag events whose planned *or* actual time falls in 02:00–02:59 on a fall-back night as `dst_ambiguous` and leave them out of the metrics.
  Mention it on the methodology page. (We could resolve them using the order of stops within each trip, but that isn't worth it for one night.)
- GTFS `agency_timezone` says `Europe/Berlin` for every agency, which has the same rules as Zurich. GTFS times run past 24:00 (up to `29:29:00`), relative to noon minus 12 h of the service day as usual.

### Row order = stop order

Ist-Daten has **no stop-sequence column**. In every file checked, each trip's rows are **contiguous and in time order** in the file.
On 2026-12-01, 13,455 out of 13,455 trips were contiguous, with one backwards step in time.
So file order is the only stop order Ist-Daten itself offers. The pipeline should:
1. record the row number while reading (DuckDB keeps insertion order with `preserve_insertion_order=true`, the default), and
2. preferably take `stop_sequence` from GTFS, which works for `plan` trips (see section 5). For `itcs-dispo` trips, fall back to file order.

42 (trip, stop) pairs appear twice on 2026-12-01: these are loop routes that serve the same stop twice. So (trip, stop) is **not** a unique key.

---

## 3. Which operator codes make up "VBZ"

Operators serving stops named `Zürich…` on 2026-12-01:

| `BETREIBER_ID` | `BETREIBER_ABK` | Name | Mode | What it is |
|---|---|---|---|---|
| **85:3849** | `VBZ    Fpl` | Verkehrsbetriebe Zürich INFO+ | T | **All VBZ trams**: lines 2–15, 17, 50, 51, E |
| **85:849** | `VBZ` | Verkehrsbetriebe Zürich | B | **All VBZ buses**, city and regional (see below), plus night buses N1–N91 on Fri/Sat nights |
| 85:773 | VBG | Verkehrsbetriebe Glattal | B | Glattal buses (7xx, 4xx) that call at city stops. Not VBZ. |
| 85:801 | PAG | PostAuto | B | 2xx/3xx regional buses. Not VBZ. |
| 85:807 | SZU Auto | Automobildienst SZU | B, EV | Line 151, plus an SZU *replacement* service shown as line `76`. Not VBZ. |
| 85:41 | AVA-ltb | Aargau Verkehr | T | Limmattalbahn tram 20. Not VBZ. |
| 85:46 | FB | Forchbahn | T | Line 18. Not VBZ, even though it shares the city tracks. |
| 85:11, 85:78, … | SBB, SZU, … | | trains | Not VBZ. |

The same two IDs and abbreviations appear on all five days checked, including a day in March.

**So "VBZ" = `BETREIBER_ID IN ('85:849', '85:3849')`.** In GTFS these are `agency_id` `849` and `3849`.

**Timetable year 2027 (from 2026-12-13).** The GTFS feed `gtfs_fp2027_20261202` has no agency `3849` any more:
every VBZ line, trams included (`route_desc` `T`), is listed under `849`. Tram 12 moves to VBG (`773`).
Whether Ist-Daten also moves the trams to `85:849`, and on which day, can only be seen once the first 2027 day is
published. The pipeline therefore no longer ties anything to the code: it keeps rows of both codes, reads them as
one operator (`config.VBZ_OPERATOR`, so trips link even if the two sources switch on different days), and takes a
line's mode (tram / bus / night) from the hand-kept line lists in `config.CITY_LINES`.

### Contractors

Bus lines that VBZ runs on behalf of ZVV (including ones driven by contracted companies) appear under **`85:849` with the name "VBZ"**.
Neither Ist-Daten nor GTFS gives a separate code for a subcontractor, so we cannot (and don't need to) separate them.
The other operators in the table run their own lines under their own codes. None of them stands in for VBZ under another code.

### Regional lines inside `85:849`

Besides the city buses (31–99), `85:849` also contains lines that run mostly or entirely **outside the city**:
161–185 (Kilchberg/Rüschlikon), 301–325 (Limmattal: Dietikon, Schlieren, Geroldswil),
701–753 (Pfannenstiel/Maur/Gockhausen) and 910–919 (Zollikon/Küsnacht).
Some never call at a stop named `Zürich, …` (e.g. 162, 163, 301–306, 910, 918, 919).

➜ **Decision needed:** should the site cover all of VBZ (both IDs, all lines) or only the **city network**?
Proposal: the pipeline keeps everything (it is cheap). The site shows all lines but groups them into "City trams", "City buses", "Regional buses", "Night buses".
The grouping would be a small hand-maintained config.

### Lines with no real-time data at all

On 2026-12-01 these VBZ (`849`) routes are in GTFS but **completely missing** from Ist-Daten:

| GTFS line | `route_desc` | Scheduled trips | Stop events | Note |
|---|---|---|---|---|
| 23 | `FUN` | 386 | 1,930 | Funicular (Rigiblick) |
| 91 | `B` | 56 | 728 | Bus |

They must appear on the site as "no data" (counted in coverage), not as silently absent.

---

## 4. Status values

| Value | Meaning (documentation + what the data shows) | `AB_PROGNOSE_STATUS`, VBZ rows, 2026-12-01 |
|---|---|---|
| `REAL` | A measured time (from AVL/ITCS) | 90.0% (98.6% of departures that ran) |
| `PROGNOSE` | The last **forecast**, never confirmed by a measurement | 3.9% (mostly at cancelled stops) |
| `GESCHAETZT` | Estimated / interpolated | 0.4%; very wide spread (p99 = +99 min). **Unreliable.** |
| `UNBEKANNT` | Unknown; the actual time is usually empty | 0.1% |
| *(empty)* | No departure, because this is the trip's last stop | 5.5% (one per trip; likewise for arrivals at the first stop) |

How status, cancellation and missing times combine (departures, 2026-12-01):

- `REAL` + not cancelled: 217,966 events with an actual time. Delay quantiles (s): p1 −36, p10 +2, **p50 +64**, p90 +205, p99 +493.
- `PROGNOSE` + cancelled: 7,690 events, of which 5,551 have no actual time. A cancelled stop often still carries the forecast it had before it was cancelled.
- `UNBEKANNT`: the actual time is empty in 306 of 312 events.
- The planned time is missing only where there is structurally no arrival or departure (first or last stop).

**Rule for metrics:** count an event as *measured* only when the status of the relevant time is `REAL`.
Report `PROGNOSE`, `GESCHAETZT` and `UNBEKANNT` in coverage as "present but not measured", and keep them out of punctuality.

### Delay bias from minute-precision planned times

Planned times are whole minutes (in GTFS too: every `:00`). Actual times have seconds. A median measured delay of **+64 s** suggests the internal timetable has seconds that get dropped (or rounded) on publication.
That means our "delay" carries an error of up to about one minute.
VBZ's own definition (< 2 min late, ≤ 1 min early) is very probably measured against the same published minute, so we use **`actual − planned_minute`** as-is.
We should state this on the methodology page.
➜ Open question: does VBZ measure against a schedule with seconds? If so, we can't reproduce its figures exactly.

---

## 5. Joining Ist-Daten to GTFS (for coverage and stop order)

- **Trip key:** `ist.FAHRT_BEZEICHNER = gtfs.trips.original_trip_id`. Matches **13,281 / 13,289** `plan` trips (99.94%).
  The 8 misses are on lines 80, 753, 919 and E (probably changed after the 28-Nov GTFS version).
  `itcs-dispo` trips (166) never match, which is expected because they are added on the day.
- **Which trips run that day:** use the usual GTFS `calendar` + `calendar_dates` logic for the operating day.
  It gives 13,729 VBZ trips (5,039 tram, 8,304 bus, 386 funicular) for 2026-12-01.
- **Stop key:** match on `left(BPUIC, 7) = stops.didok` (stop level), **not** on `SLOID` (platform level).
  Between about 1,300 (Tue 2026-12-01) and 5,900 (Sun 2026-11-29) events per day ran from a different platform than planned.
  Because loop routes visit a stop twice, match by (trip, stop, occurrence number within the trip), not by (trip, stop) alone.
- **The GTFS stops format changed during timetable year 2026** (found in Phase 1). Versions up to at least 2026-05 use
  `stop_id = 8591382:0:10001` (UIC:0:platform), keep the SLOID in `original_stop_id`, and have no `didok` column.
  Later versions use the SLOID as `stop_id` and add `didok`. The pipeline derives the 7-digit UIC from whichever is
  present; from a SLOID it is 8500000 + its number (`ch:1:sloid:3059` → 8503059).
- **Trip ids do not always match the GTFS version that was current on the day** (found in Phase 1). On 2026-03-28,
  every trip of trams 3, 17, 50 and 51 had ids that no version published from 18 March to 1 April knew.
  The version of 8 April knew them all (trip match 89.8% → 99.8%). This looks like a short-notice timetable change that reached GTFS late.
  ➜ The pipeline therefore tries the versions published from 7 days before to 14 days after the day, and keeps the one that knows the most of the day's
  scheduled Ist trips. The match rate is logged. The daily job rebuilds the schedule of the day 15 days back, once
  later versions exist.
- Planned times from GTFS and from Ist-Daten agree for matched events, except for a few hundred per day that differ by one
  or a few minutes (late timetable edits). They also agree on the DST nights, which confirms that GTFS times count from "noon minus 12 h".
- `stop_times.pickup_type = 1` (no boarding) on 40 VBZ events: at terminus arrivals. Not relevant.
- GTFS `frequencies.txt` has no VBZ rows. Every trip is listed explicitly, so scheduled headways for EWT can be computed straight from `stop_times`.

### Coverage funnel, 2026-12-01 (VBZ, stop events)

| Step | Events | Share |
|---|---|---|
| Scheduled in GTFS | 243,887 | 100% |
| Present in Ist-Daten | 238,789 (+1,290 on another platform) | 98.4% |
| … flagged cancelled (`FAELLT_AUS_TF`) | 7,503 | 3.1% |
| Measured (`REAL`) and ran | 228,361 | 96.6% of events that ran |

Coverage differs a lot by line. Worst lines measured (excluding 23/91): 37 (84%), 32 (85%), 39, 66, 15 and 13 (about 90%). Most lines are above 95%.
**Coverage per line has to be shown next to each line's numbers.**

---

## 6. Cancellations

- `FAELLT_AUS_TF` is per stop event, but **in practice VBZ only flags whole trips**.
  On every day checked, a trip has either 0% or 100% of its events flagged, never a mix.
  2026-12-01: 398 planned trips fully cancelled (3.0%), plus 85 `itcs-dispo` trips that were created and then cancelled.
- **Partial cancellations are not flagged.** They show up as stops that are **missing** from Ist-Daten.
  On 2026-12-01, 909 trips had some, but not all, GTFS stops present. Example: a line 4 trip (Rehalp → Bahnhofstrasse/HB) with only its first 3 of 16 stops present.
  - That pattern (a trip ending early) could be a short turn (a real partial cancellation) **or** a loss of real-time data. **We cannot tell the two apart.**
  - Some lines (99, 37, 44, 64, 77) miss **exactly one stop on most trips**. That looks systematic (a stop the AVL system never reports), not like cancellations.
  - ➜ **Proposal:** define "partially cancelled" as *at least one GTFS stop missing, and the missing stops are the end (or start) of the trip, not a single stop in the middle*.
    Label it "partly not run or not recorded" and keep it out of the headline cancellation rate until we have checked it against VBZ disruption reports.
- Fully cancelled trips that **don't appear at all** (no rows) are counted through GTFS. On 2026-12-01: 483 GTFS trips had no rows, 442 of them on lines 23 and 91.

---

## 7. Volumes (for sizing)

| Day | All CH rows | VBZ rows | VBZ trips | Fully cancelled trips | Departures `REAL` (of those that ran) |
|---|---|---|---|---|---|
| 2026-03-28 Sat | 2.11 M | 213,576 | 11,404 | 118 | 97.1% |
| 2026-10-24 Sat | 2.14 M | 217,747 | 11,834 | 396 | 96.5% |
| 2026-10-25 Sun | 1.59 M | 169,076 | 9,241 | 94 | 99.1% |
| 2026-11-29 Sun | 1.68 M | 167,433 | 8,993 | 167 | 98.5% |
| 2026-12-01 Tue | 2.58 M | 243,214 | 13,455 | 483 | 98.6% |

VBZ makes up about **10%** of the national file. DuckDB reads and filters a 665 MB file in about 1 s on this machine.
That makes about 75–80 M VBZ rows a year, so a few hundred MB as typed Parquet. That fits comfortably in monthly GitHub Release assets.

---

## 8. Implications for Phase 1

1. Filter: `BETREIBER_ID IN ('85:849','85:3849')`. Keep all lines. Store the file row number as `row_in_file`.
2. Parse `ANKUNFTSZEIT`/`ABFAHRTSZEIT` with `%d.%m.%Y %H:%M` and `*_PROGNOSE` with `%d.%m.%Y %H:%M:%S`. Localise to `Europe/Zurich`, then convert to UTC. Flag DST-ambiguous events.
3. Store the 7-digit stop UIC (`left(BPUIC,7)`) and the platform (`right(BPUIC,2)`) separately, along with `SLOID`.
4. Source selection: portal when the date is within the last ~45 days, otherwise an archive ZIP range read. Send a custom User-Agent and allow for the R2 redirect.
5. Also store the GTFS VBZ subset per timetable version (`routes`, `trips`, `stop_times`, `stops`, `calendar*` filtered to agencies 849/3849: about 2.3 M stop_times rows).
   Record which GTFS version was used for each operating day.
6. The GitHub Actions runner needs outbound access to `data.opentransportdata.swiss`, `archive.opentransportdata.swiss` and the R2 host. That is fine on GitHub-hosted runners.

## 9. Decisions (project owner, 2026-12-05)

1. **Scope: city network only.**
   - Included: **all VBZ tram lines** (2–15, 17, 50, 51; `85:3849` until 2026-12-12), **VBZ buses numbered 31–99** (`85:849`), and **VBZ night lines with at least half of their stops in Zürich**.
     Trams 2, 10 and 12 and buses 61, 66, 89 and 99 leave the city for a few stops. We count the **whole line**, including those stops, because a line is what riders experience.
   - Excluded: three-digit regional buses (161–919). These run mostly or entirely outside the city (0–56% of their stops in Zürich).
     The pipeline still keeps their rows, since filtering by operator is cheap, so the scope can be widened later without reprocessing.
   - `E` (special service) is kept in the raw data but not ranked as a line.
   - Two-digit buses that leave the city for a few stops are fine (confirmed by the project owner).
   - **Night lines** (`85:849`, Friday and Saturday nights). Share of a line's distinct stops in Zürich, identical on 2026-03-28 and 2026-10-24:
     - Included (21), shown as a separate "night" group: N1, N2, N3, N5, N7, N8, N12, N33, N46, N75 (100%); N9 (97%); N15 (80%); N4 (79%); N6, N17 (78%);
       N13 (71%); N18 (67–72%); N71 (68%); N10 (67%); N14 (65%); N74 (55%).
     - Excluded (6): N91 (37%), N79 (33%), N16 (29%), N30, N34, N36 (0%).
   - The scope is an explicit, hand-maintained list of lines in config, not a rule derived from the data.
     It has to be checked at each timetable change.
   - **Timetable year 2027** (checked against `gtfs_fp2027_20261202`, 2026-12-06): new **bus 43** (two-digit
     city bus, in) and **night bus N80** (26 of 28 stops in Zürich per the review in `docs/review-findings.md`;
     to be confirmed from the first 2027 plan file). **Bus 73** and **night bus N8** end; **tram 12** is run by
     VBG from then on. Lines that end stay in the list, so their data up to the change stays visible.
2. **DST fall-back hour:** leave out events whose planned or actual time falls in the repeated 02:00–02:59 hour, and say so on the methodology page.
   This affects only the night network for one hour a year.
   Extended in Phase 2 to the part of both clock-change nights after 02:00 (see §10).
3. **Partial cancellations:** report as a separate figure, *"partly not run or not recorded"*, kept out of the headline cancellation rate (definition in section 6).
4. **Delay** = actual time − published planned minute. The headline punctuality is **VBZ's official definition** (arrival less than 2 min late, departure no more than 1 min early).
   A stricter definition may be added later as an option.

---

## 10. Phase 2 findings and metric choices (2026-12-05)

### Findings

- **Trip linking by signature works.** After linking by trip id, the pipeline links the remaining trips by their
  shared (stop, planned time) pairs: same operator and line, at least half of the Ist trip's events shared, each trip
  the other's best match.
  - 2026-02-21: 7,925 trips linked by id and 1,130 by signature. Every trip of trams 3, 17, 50 and 51 is now linked.
  - On ordinary days, 0–100 more trips are linked this way (2026-10-24: 99).
- **Clock-change nights.** GTFS counts elapsed time from "noon minus 12 h", but the night network runs by the wall clock.
  After 02:00 on those nights, GTFS schedules trips that never appear in Ist-Daten (on 2026-03-28, every night line
  from 04:00 to 05:50 CEST).
  - Those trips would show up as "no data". So the part of both clock-change nights after 02:00 (hour ≥ 26 of the
    operating day) is left out entirely, along with any trip that touches it: about 220 trips and 4,800 events a night.
  - This extends decision §9.2 (the repeated hour only). It still affects only the night network, two nights a year.
- **Night buses are measured only until about 02:30.** On an ordinary Saturday night (2025-12-06), stop events of the
  night lines were measured 95% of the time from 00:00 to 02:00 and 65% from 02:00 to 03:00. From 03:00 to 04:00 they
  are in the file but carry only forecasts (0% measured), and after 04:00 89% are missing. Night-line punctuality
  therefore describes the first half of the night, and night-line coverage is about 40%. The site says so on every
  night line page and on the methodology page.
- **Archive file names are not consistently cased.** For example, `2026-10-12_istdaten.csv` sits next to `…_IstDaten.csv`.
  The archive lookup ignores case.
- **Example day, 2026-12-01 (Tue), city network:**
  - Measured events: 193,012.
  - On time (official): 74.0%. Strict: 39.0%.
  - Late by 2–5 min: 21.8%. 5 min or more: 4.1%.
  - Early departures: 0.1%.
  - Trips cancelled: 3.6%. Partly not run or not recorded: 0.6%.
  - Average excess wait at high-frequency stops: 32 s.
  - Present in Ist-Daten: 98.2% of scheduled events. Measured: 98.8% of those that ran.
  - The median measured delay is +64 s (§4), which is why "less than 1 minute late" is so much rarer.

### Choices made in `pipeline/metrics.py` (confirmed by the project owner, 2026-12-05)

The project owner asked that every one of these choices, and the clock-change rule above, be **explained clearly on the
site's methodology page** in plain language.

1. **Strict preset:** less than 1 min late and not early at all (0 ≤ delay < 60 s). Official: −60 ≤ delay < 120 s.
   Thresholds sit on fixed histogram edges (−60, 0, 60, 120, 300 s), so both presets come from the same stored counts.
2. **Last stop:** punctuality uses the arrival, and an early arrival there counts as on time (delay 0). It cannot
   make anyone miss the vehicle.
3. **Extra trips** (not in GTFS: dispatcher additions, diversion stops) count towards punctuality when measured.
   They are not in the coverage denominator, which is the scheduled service.
4. **Excess wait time:**
   - It counts only in cells (stop × line × direction × hour) with at least 6 scheduled departures.
   - Departures whose fate is unknown (no data, or not measured) are dropped from both the scheduled and the actual
     series. That way gaps in the real-time data are not read as cancellations; flagged cancellations still widen the
     actual headways.
   - Headways over 60 min are ignored.
   - **Revised 2026-12-10 (review finding C2):** dropping unknown departures from each series separately let the two
     series cover different stretches of time, and measured extra trips filled gaps only in the actual series. 325 of
     11,535 line-days had a negative EWT, and the city-wide figure was negative on three days (2026-06-14: −3.5 s).
     Now unknown departures, departures outside a high-frequency cell and scheduled gaps over 60 min cut the day into
     segments; cancelled departures at a segment's ends are dropped; both series cover exactly the same segments;
     extras count only inside a segment's actual time span. Result: 2026-06-14 city EWT −3.5 → +13.2 s, no line
     negative (was 9 of 25); 2026-12-03 25.8 → 28.7 s, no line negative (was 1 of 34). Single line-hour cells can
     still be slightly negative, because each headway counts towards the hour of its later departure.
5. **Time bands** (stored per day; weekday filtering is left to the site):
   - night: before 05:00, or after midnight;
   - peak_am: 06–09;
   - peak_pm: 16–19;
   - off-peak: everything else.
6. **Delay added per section** uses the departure delay at both ends (the arrival delay at the last stop). It
   therefore includes the dwell time at the next stop. The delay a trip already has when it leaves its first stop is
   reported separately as "first-stop delay".
7. **Planned time comes from the published timetable (GTFS)**, not from Ist-Daten's own planned columns
   (review finding C3, 2026-12-10). The Ist planned time is sometimes the dispatch plan of the day: on 2026-12-03,
   146 measured events differed from GTFS by more than 5 min, and GTFS was closer to the actual time in 108 of them.
   Passengers read the published timetable, so delays are measured against it.
8. **Times that are not credible are not counted as measured** (also C3). A measured departure more than 5 min
   early (`IMPLAUSIBLE_EARLY_S`, not at the last stop) or any time more than 2 h late (`IMPLAUSIBLE_LATE_S`) is
   flagged `implausible` and treated like a forecast: it ran, but we do not use its time. These are almost always a
   vehicle that ran a different trip than the one it was logged against (on 2026-12-03, tram 5 trips running a
   steady 20–30 min "early"). On 2026-12-03: 332 such events of 191,900 (0.17%). Effect on the city figures:
   early departures 0.52% → 0.27%, on time 71.35% → 71.44%, and section means of −100 s and more per trip on tram 8
   disappear.
