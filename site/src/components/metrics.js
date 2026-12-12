// The metric formulas of pipeline/metrics.py, for the browser. Constants come from data/meta.json, which the
// pipeline writes from metrics.py, so thresholds and histogram edges have one source.
// Rule: sum the stored counts first, divide last.

// Site data files store tables by column ({column: [values]}) and days as offsets from meta.first_day (field d).
export function fromColumns(cols, firstDay) {
  const names = Object.keys(cols);
  const n = names.length ? cols[names[0]].length : 0;
  const rows = new Array(n);
  for (let i = 0; i < n; i++) {
    const o = {};
    for (const c of names) o[c] = cols[c][i];
    if (o.d != null) o.day = dayAt(firstDay, o.d);
    rows[i] = o;
  }
  return rows;
}

const dayCache = new Map();
export function dayAt(firstDay, offset) {
  const key = firstDay + offset;
  let day = dayCache.get(key);
  if (!day) dayCache.set(key, (day = addDays(firstDay, offset)));
  return day;
}

export function addDays(day, n) {
  const d = new Date(day + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

// A departures file ({slots: [[direction, minute, start, codes]]}, one code per day from offset start on) as
// rows {direction_id, minute, day, outcome, bucket}. Codes: "." not scheduled, "x" cancelled, "?" no measured
// time, a digit: the delay bucket of the measured departure.
export function departureRows(file, firstDay) {
  const rows = [];
  for (const [direction_id, minute, start, codes] of file.slots) {
    for (let i = 0; i < codes.length; i++) {
      const c = codes[i];
      if (c === ".") continue;
      const day = dayAt(firstDay, start + i);
      if (c === "x") rows.push({direction_id, minute, day, outcome: "cancelled", bucket: null});
      else if (c === "?") rows.push({direction_id, minute, day, outcome: "unknown", bucket: null});
      else rows.push({direction_id, minute, day, outcome: "measured", bucket: c.charCodeAt(0) - 48});
    }
  }
  return rows;
}

const SUMMED = [
  "m_dep", "ev_sched", "ev_present", "ev_ran", "ev_cancelled", "ev_measured", "ev_extra_measured",
  "trips_sched", "trips_cancelled", "trips_partial", "trips_no_data",
  "hs_sum", "hs_sum2", "ha_sum", "ha_sum2", "runtime_n", "runtime_sum_s"
];

export function sum(rows, buckets) {
  const s = {};
  for (const c of [...buckets, ...SUMMED]) s[c] = 0;
  for (const r of rows) for (const c in s) s[c] += r[c] ?? 0;
  return s;
}

function bucketRange(M, lo, hi) {
  const bounds = [-Infinity, ...M.edges, Infinity];
  return M.buckets.filter((_, i) => bounds[i] >= lo && bounds[i + 1] <= hi);
}

const div = (a, b) => (b ? a / b : null);

// All figures of a set of summed rows, under one threshold preset (meta.metrics.presets[name]).
export function figures(s, M, preset) {
  const add = (names) => names.reduce((a, b) => a + s[b], 0);
  const measured = add(M.buckets);
  const early = add(bucketRange(M, -Infinity, -preset.early_s));
  const swt = div(s.hs_sum2, 2 * s.hs_sum);
  const awt = div(s.ha_sum2, 2 * s.ha_sum);
  const known = s.trips_sched - s.trips_no_data > 0;
  return {
    measured,
    onTime: div(add(bucketRange(M, -preset.early_s, preset.late_s)), measured),
    early: div(early, measured),
    late: div(add(bucketRange(M, preset.late_s, preset.very_late_s)), measured),
    veryLate: div(add(bucketRange(M, preset.very_late_s, Infinity)), measured),
    earlyDepartures: div(early, s.m_dep),
    // no trip with any real-time data (line 23, or a line on days its data is missing): we cannot tell, so no figure
    cancelled: known ? div(s.trips_cancelled, s.trips_sched) : null,
    partial: known ? div(s.trips_partial, s.trips_sched) : null,
    tripsNoData: div(s.trips_no_data, s.trips_sched),
    ewt: swt == null || awt == null ? null : awt - swt,
    // coverage of the scheduled stop events: these four add up to 1
    measuredOfSched: div(s.ev_measured, s.ev_sched),
    notPresent: div(s.ev_sched - s.ev_present, s.ev_sched),
    cancelledEvents: div(s.ev_cancelled, s.ev_sched),
    notMeasured: div(s.ev_ran - s.ev_measured, s.ev_sched),
    runtime: div(s.runtime_sum_s, s.runtime_n)
  };
}

// Time bands of the site: rush hours are weekday-only. The home files already carry site bands (night, peak,
// offpeak); hourly rows carry the pipeline's bands (night, peak_am, peak_pm, offpeak, for every day).
export function siteBand(r) {
  if (r.band === "peak_am" || r.band === "peak_pm") return isWeekday(r.day) ? "peak" : "offpeak";
  return r.band;
}

export function inBand(band) {
  if (band === "all") return () => true;
  return (r) => siteBand(r) === band;
}

export function isWeekday(day) {
  const d = new Date(day + "T00:00:00Z").getUTCDay();
  return d >= 1 && d <= 5;
}

// Monday-based weekday index 0..6
export function weekdayIndex(day) {
  return (new Date(day + "T00:00:00Z").getUTCDay() + 6) % 7;
}

export function weekStart(day) {
  const d = new Date(day + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() - weekdayIndex(day));
  return d.toISOString().slice(0, 10);
}

// Group rows by a key and return [key, figures] pairs in key order.
export function seriesBy(rows, key, M, preset) {
  const groups = new Map();
  for (const r of rows) {
    const k = key(r);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(r);
  }
  return [...groups].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)).map(([k, rs]) => [k, figures(sum(rs, M.buckets), M, preset)]);
}

// Departures (one row per scheduled departure and day) grouped by scheduled minute, for the stop page.
// A cancelled departure counts as a day the vehicle did not come on time; days without a measurement are left out.
export function departureSlots(rows, M, preset) {
  const bounds = [-Infinity, ...M.edges, Infinity];
  const inRange = (lo, hi) => new Set(M.buckets.map((_, i) => i).filter((i) => bounds[i] >= lo && bounds[i + 1] <= hi));
  const onTime = inRange(-preset.early_s, preset.late_s);
  const veryLate = inRange(preset.very_late_s, Infinity);
  const slots = new Map();
  for (const r of rows) {
    let s = slots.get(r.minute);
    if (!s) slots.set(r.minute, (s = {minute: r.minute, days: 0, measured: 0, onTime: 0, veryLate: 0, cancelled: 0, unknown: 0}));
    s.days++;
    if (r.outcome === "measured") {
      s.measured++;
      if (onTime.has(r.bucket)) s.onTime++;
      if (veryLate.has(r.bucket)) s.veryLate++;
    } else if (r.outcome === "cancelled") s.cancelled++;
    else s.unknown++;
  }
  for (const s of slots.values()) {
    s.known = s.measured + s.cancelled;
    s.share = s.known ? s.onTime / s.known : null;
  }
  return [...slots.values()].sort((a, b) => a.minute - b.minute);
}

export const DAY_TYPES = ["weekday", "saturday", "sunday"];

export function dayType(day) {
  const d = new Date(day + "T00:00:00Z").getUTCDay();
  return d === 0 ? "sunday" : d === 6 ? "saturday" : "weekday";
}

export function clock(minute) {
  return `${String(Math.floor(minute / 60) % 24).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`;
}

// The operating day and the minute (counted from its midnight, so 00:30 is 1470) that a clock time belongs to.
// Day lines start their day at 04:00; night lines run until about 05:00, so for them anything before 06:00
// belongs to the night before.
export function serviceTime(day, hhmm, night = false) {
  const [h, m] = hhmm.split(":").map(Number);
  return h < (night ? 6 : 4) ? {day: addDays(day, -1), minute: (h + 24) * 60 + m} : {day, minute: h * 60 + m};
}

// A "regular" departure is scheduled on at least 3 days of the selection, or on every matching day when the
// period has fewer (7 days hold one Saturday and one Sunday).
export function regularMinDays(from, to, type) {
  let n = 0;
  for (let d = from; d <= to && n < 3; d = addDays(d, 1)) if (dayType(d) === type) n++;
  return Math.max(1, n);
}
