// The metric formulas of pipeline/metrics.py, for the browser. Constants come from data/meta.json, which the
// pipeline writes from metrics.py, so thresholds and histogram edges have one source.
// Rule: sum the stored counts first, divide last.

export function rowsOf(table) {
  const cols = table.schema.fields.map((f) => f.name);
  return Array.from(table, (r) => {
    const o = {};
    for (const c of cols) {
      const v = r[c];
      o[c] = typeof v === "bigint" ? Number(v) : v;
    }
    if (o.operating_day != null) o.day = isoDay(o.operating_day);
    return o;
  });
}

export function isoDay(v) {
  return (v instanceof Date ? v : new Date(Number(v))).toISOString().slice(0, 10);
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
  return {
    measured,
    onTime: div(add(bucketRange(M, -preset.early_s, preset.late_s)), measured),
    early: div(early, measured),
    late: div(add(bucketRange(M, preset.late_s, preset.very_late_s)), measured),
    veryLate: div(add(bucketRange(M, preset.very_late_s, Infinity)), measured),
    earlyDepartures: div(early, s.m_dep),
    cancelled: div(s.trips_cancelled, s.trips_sched),
    partial: div(s.trips_partial, s.trips_sched),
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

// Time bands of the site: rush hours are weekday-only (the pipeline stores peak bands for every day).
export function inBand(band) {
  if (band === "all") return () => true;
  if (band === "night") return (r) => r.band === "night";
  const peak = (r) => (r.band === "peak_am" || r.band === "peak_pm") && isWeekday(r.day);
  if (band === "peak") return peak;
  return (r) => r.band !== "night" && !peak(r);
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
