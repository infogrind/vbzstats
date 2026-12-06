---
title: How we measure
toc: true
---

```js
const meta = await FileAttachment("data/meta.json").json();
const lines = await FileAttachment("data/lines.json").json();
const M = meta.metrics;
const P = M.presets;
const byMode = (m) => lines.filter((l) => l.mode === m).map((l) => l.line).join(", ");
const noData = lines.filter((l) => !l.has_data).map((l) => l.line).join(" and ");
```

# How we measure

This site shows how punctual and reliable VBZ's trams and buses were, using only open data. This page explains
what every number means, where the data comes from, what we leave out and why. If something here is unclear or
looks wrong, please [open an issue](https://github.com/infogrind/vbzstats/issues).

## Where the data comes from

- **What actually happened:** *Ist-Daten v2* from [opentransportdata.swiss](https://opentransportdata.swiss), the
  Swiss open-data platform for public transport. Every day it publishes one file with every stop of every trip in
  Switzerland the day before: the planned time, the actual time, and whether the trip was cancelled. VBZ's real-time
  system (the same one that feeds the departure boards) records the actual times.
- **What was planned:** the official timetable (*GTFS*) from the same platform. We need it to know which trips should
  have run, because a trip without any real-time data is simply missing from the first file.
- We process every day the morning after. The data currently covers ${meta.first_day} to ${meta.last_day}.

## Which lines

We cover VBZ's **city network**:

- **Trams:** ${byMode("tram")}.
- **Buses:** ${byMode("bus")}. A few of them (61, 66, 89, 99) leave the city for some stops; we count the whole line, since a line is what passengers experience.
- **Night buses:** ${byMode("night")}. These are the night lines with at least half of their stops in Zurich.
- **Funicular Rigiblick (23).**

We leave out VBZ's regional buses (three-digit numbers), which run mostly outside the city, and the night lines
that do (N16, N30, N34, N36, N79, N91). This list is fixed by hand and checked at every timetable change in December.

Lines ${noData} have no real-time data at all. They are listed, but we cannot measure them.

## On time

A departure is **on time** by **VBZ's own standard** if it leaves **less than ${P.official.late_s / 60} minutes late**
and **no more than ${P.official.early_s / 60} minute early**. That is the definition VBZ uses itself, so this is the
headline figure everywhere on the site.

The **strict** standard (switch "Standard" to "Strict") counts a departure as on time only if it leaves **less than
${P.strict.late_s / 60} minute late** and **not early at all**. That is closer to what a passenger with a tight
connection experiences.

- **Delay** is the actual time minus the planned time. Planned times are published to the minute (12:04), actual
  times to the second (12:04:50). We measure against the published minute, as VBZ does. So "on time" can include
  up to a minute that the timetable does not show.
- We use the **departure** at every stop except the **last stop of a trip, where we use the arrival**: nobody boards
  there. **Arriving early at the last stop counts as on time**, because it cannot make anyone miss the vehicle.
- **Early departures** are counted separately as well: a vehicle that leaves more than ${P.official.early_s / 60} minute
  early is worse for passengers than one that is late, because they miss it.
- We count only **measured** times (see [What we could measure](#coverage)). Forecasts and estimates are never used.
- **Extra trips** that are not in the timetable (added by the dispatchers, or stops served on a diversion) count when
  they were measured: they are real departures that passengers could take.

## How late

We do not show an average delay, because a few very late trips would hide how most trips went. Instead we show
the share of departures in each band: **early** (more than ${P.official.early_s / 60} minute early),
**on time**, **late** (${P.official.late_s / 60} to ${P.official.very_late_s / 60} minutes) and **very late**
(${P.official.very_late_s / 60} minutes or more). Under the strict standard the bands move with its thresholds.

## Cancelled trips

We compare every trip in the timetable with the real-time data:

- **Cancelled:** VBZ marked the whole trip as cancelled. This is the cancellation rate shown everywhere.
- **Partly run or partly recorded:** the trip ran, but not at its first or its last stop. That may be a short turn
  (the vehicle turned back early) or a loss of real-time data on the way. The data does not let us tell the two
  apart, so we report this as a separate figure and do not count it as cancelled.
- **No data:** the trip is in the timetable but not in the real-time data at all. It may have been cancelled
  without being marked, or not recorded. We count it under coverage, not as cancelled.
- Trips with one stop missing in the middle count as run: some lines have a stop that the real-time system never reports.

## Extra waiting time

On frequent lines, people do not look at the timetable: they go to the stop and wait for the next vehicle. For them,
irregular gaps matter more than punctuality. If trams are due every 6 minutes but two come together and then
none for 12 minutes, every one of them can be "on time" and passengers still wait longer.

The **extra wait** is how many seconds longer a passenger who turns up at a random moment waited on average than
the timetable promises. For each stop, line and direction, we take the gaps between departures (h):

- *Promised wait* = Σh² / (2 Σh) over the scheduled gaps.
- *Actual wait* = the same over the actual gaps.
- *Extra wait* = actual minus promised.

Rules:

- We only compute it where a line runs **at least ${M.high_frequency_min_departures} times an hour** from a stop in one
  direction (every 10 minutes or more often). On less frequent lines, people plan around the timetable, and punctuality
  is the better measure.
- **Cancelled trips** count: they leave a bigger gap, which is exactly what passengers experience.
- **Departures we know nothing about** (no real-time data, or only a forecast) are left out of both the promised and
  the actual gaps. Otherwise a gap in the data would look like a cancelled tram.
- Gaps longer than ${M.max_headway_s / 60} minutes (the night break) are ignored.

## Where delay builds up

On each line page, the map colours every section between two stops by the **delay a vehicle gained there on
average**: the delay when leaving the next stop minus the delay when leaving this one. Red sections add delay;
blue sections make some of it up. This includes the time spent at the next stop.

The delay a vehicle already has when it leaves its first stop is not counted for any section. A section is shown
only if at least 20 trips were measured on it in the selected period.

## Scheduled running time

Each line page also shows the **scheduled** time from the first to the last stop. If that slowly grows, VBZ is adding
slack to the timetable: punctuality then improves without the trams or buses getting any faster. We show it so that
this is visible.

To compare like with like, we follow one route per direction: the one from first to last stop that most trips ran
in the past year. Shorter trips (to or from the depot, or when a line is split during construction) are left out,
because they would make the average drop although the timetable did not get faster. Weeks in which fewer than
8 in 10 trips ran the whole route are marked with a hollow dot; weeks in which none did are a gap in the line.

## Your departure from a stop

Each stop has a page per line and direction that answers: *"How often was my tram at around this time on time?"*

- One **departure** is one scheduled time in the timetable, for example 07:56 on weekdays. We look it up on every
  day of the selected period that has the same type of day: Monday to Friday, Saturdays or Sundays. Public holidays
  are counted by their weekday.
- A departure counts as **on time** under the same rule as everywhere else (VBZ's own, or the strict one).
- A **cancelled** departure counts as a day the vehicle did not come on time: for you at the stop, it did not come.
- Days on which the departure ran but **has no measured time** are left out, because we cannot tell whether it
  was on time. The page says how many these were.
- Only departures that were scheduled on **at least 3 days** of the period are shown, so a one-off extra trip
  or a short timetable change does not appear as a regular departure.
- The last stop of a trip has no departure, so it has no page for that line and direction.
- Stops and lines appear only if the line served the stop on at least 30 days of the past year.

## Time of day

- **Rush hours:** Monday to Friday, 06:00–09:00 and 16:00–19:00. Public holidays that fall on a weekday count as weekdays.
- **Night:** after midnight and before 05:00.
- **Off-peak:** all other times, including weekends.
- A trip counts towards the hour of its planned departure from each stop.
- An operating day runs past midnight: a night bus at 00:30 belongs to the evening before. All times are Zurich time.

## The clock-change nights

When the clocks change in March and October, the timetable data and the real night service disagree by an hour
after 02:00: the timetable counts elapsed time, while the night buses run by the clock. Measured against that
timetable, the last night buses would look cancelled.

We therefore leave out **everything after 02:00 on those two nights**, and the trips that run into that time.
That affects only the night network, for a few hours twice a year.

<h2 id="coverage">What we could measure</h2>

Not every planned stop can be measured. Every page therefore says how much of the scheduled service it is based on:

- **Measured:** the vehicle stopped there and VBZ's real-time system recorded the time.
- **No real-time data:** the stop is missing from the real-time file.
- **Cancelled:** the stop was marked cancelled.
- **Forecast only:** the stop is in the file, but only with a forecast or an estimate, not a measured time.

**Night buses are measured only until about 02:30.** After that, VBZ's real-time data for the night network holds
only forecasts, and after 04:00 most trips are missing from it altogether. The punctuality of night lines
therefore describes the first half of the night only, and their coverage is around 40%.

Apart from that, typically about 97% of all scheduled stops are measured. For some bus lines it is well below 90%: their figures are
less certain, and the "Measured" column of the ranking shows it.

## What we do not know yet

- **Known disruptions** (construction work, diversions, events) are not marked on the charts yet. They are not
  hidden either: they show up in the figures of the days they happened.
- **VBZ's internal timetable** may have planned times in seconds rather than whole minutes. If VBZ measures against
  those, its official figures can differ from ours.
- **Passenger numbers** are not part of the open data. Every departure counts the same, whether the tram was full or empty.

## Source code and data

Everything is open: the code that downloads and processes the data, the definitions of every figure, and the
processed data itself are on [GitHub](https://github.com/infogrind/vbzstats). The definitions live in
[`pipeline/metrics.py`](https://github.com/infogrind/vbzstats/blob/main/pipeline/metrics.py); this page follows them.
