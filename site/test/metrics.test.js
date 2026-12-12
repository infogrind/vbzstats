// The browser formulas must give the same answers as pipeline/metrics.py (same cases as tests/test_metrics.py).
import assert from "node:assert/strict";
import {test} from "node:test";
import {figures, inBand, weekStart, departureSlots, dayType, clock, fromColumns, departureRows, siteBand} from "../src/components/metrics.js";

const M = {
  edges: [-60, 0, 60, 120, 300],
  buckets: ["d_lt_m60", "d_m60_0", "d_0_60", "d_60_120", "d_120_300", "d_ge_300"],
  presets: {official: {early_s: 60, late_s: 120, very_late_s: 300}, strict: {early_s: 0, late_s: 60, very_late_s: 300}}
};
const counts = {
  d_lt_m60: 1, d_m60_0: 1, d_0_60: 6, d_60_120: 2, d_120_300: 1, d_ge_300: 1, m_dep: 8,
  ev_sched: 18, ev_present: 14, ev_ran: 11, ev_cancelled: 3, ev_measured: 10,
  trips_sched: 6, trips_cancelled: 1, trips_partial: 1, trips_no_data: 1,
  hs_sum: 1800, hs_sum2: 6 * 300 ** 2, ha_sum: 1800, ha_sum2: 4 * 300 ** 2 + 600 ** 2, runtime_n: 6, runtime_sum_s: 1440
}; // prettier-ignore

test("official and strict shares match metrics.py", () => {
  const f = figures(counts, M, M.presets.official);
  assert.equal(f.onTime, 9 / 12);
  assert.equal(f.early, 1 / 12);
  assert.equal(f.late, 1 / 12);
  assert.equal(f.veryLate, 1 / 12);
  assert.equal(f.earlyDepartures, 1 / 8);
  const s = figures(counts, M, M.presets.strict);
  assert.equal(s.onTime, 6 / 12);
  assert.equal(s.early, 2 / 12);
  assert.equal(s.late, 3 / 12);
});

test("trips, excess wait and coverage", () => {
  const f = figures(counts, M, M.presets.official);
  assert.equal(f.cancelled, 1 / 6);
  assert.equal(f.ewt, 200 - 150);
  // the four coverage shares add up to the scheduled stops
  assert.equal(f.measuredOfSched + f.notPresent + f.cancelledEvents + f.notMeasured, 1);
  assert.equal(f.runtime, 240);
});

test("rush hours are weekday-only", () => {
  const peak = inBand("peak"), off = inBand("offpeak");
  assert.ok(peak({band: "peak_am", day: "2026-12-04"})); // Friday
  assert.ok(!peak({band: "peak_am", day: "2026-12-05"})); // Saturday
  assert.ok(off({band: "peak_pm", day: "2026-12-06"})); // Sunday rush hour counts as off-peak
  assert.ok(!off({band: "night", day: "2026-12-06"}));
});

test("weeks start on Monday", () => {
  assert.equal(weekStart("2026-12-06"), "2026-11-30");
});

test("departure slots: cancelled counts as not on time, unmeasured days are left out", () => {
  // bucket 2 = 0..60 s late, 3 = 60..120 s, 5 = 300 s or more
  const rows = [
    {minute: 480, outcome: "measured", bucket: 2},
    {minute: 480, outcome: "measured", bucket: 3},
    {minute: 480, outcome: "measured", bucket: 5},
    {minute: 480, outcome: "cancelled", bucket: null},
    {minute: 480, outcome: "unknown", bucket: null},
    {minute: 1470, outcome: "measured", bucket: 0}
  ];
  const [a, b] = departureSlots(rows, M, M.presets.official);
  assert.deepEqual(
    {minute: a.minute, days: a.days, known: a.known, onTime: a.onTime, veryLate: a.veryLate, cancelled: a.cancelled, unknown: a.unknown},
    {minute: 480, days: 5, known: 4, onTime: 2, veryLate: 1, cancelled: 1, unknown: 1}
  );
  assert.equal(a.share, 2 / 4);
  assert.equal(departureSlots(rows, M, M.presets.strict)[0].onTime, 1);
  assert.equal(b.minute, 1470);
  assert.equal(b.share, 0); // more than 60 s early
  assert.equal(departureSlots([{minute: 5, outcome: "unknown", bucket: null}], M, M.presets.official)[0].share, null);
});

test("day types and clock times after midnight", () => {
  assert.equal(dayType("2026-12-04"), "weekday");
  assert.equal(dayType("2026-12-05"), "saturday");
  assert.equal(dayType("2026-12-06"), "sunday");
  assert.equal(clock(476), "07:56");
  assert.equal(clock(1470), "00:30");
});

test("site data files: columns to rows, day offsets, departure codes", () => {
  const rows = fromColumns({d: [0, 31], line: ["4", "7"]}, "2026-11-30");
  assert.deepEqual(rows, [{d: 0, line: "4", day: "2026-11-30"}, {d: 31, line: "7", day: "2026-12-31"}]);
  assert.deepEqual(fromColumns({}, "2026-11-30"), []);
  const deps = departureRows({slots: [[1, 480, 2, "3.x?"]]}, "2026-11-30");
  assert.deepEqual(deps, [
    {direction_id: 1, minute: 480, day: "2026-12-02", outcome: "measured", bucket: 3},
    {direction_id: 1, minute: 480, day: "2026-12-04", outcome: "cancelled", bucket: null},
    {direction_id: 1, minute: 480, day: "2026-12-05", outcome: "unknown", bucket: null}
  ]);
});

test("site bands: hourly rows map peak hours to peak on weekdays only; home rows already carry site bands", () => {
  assert.equal(siteBand({band: "peak_am", day: "2026-12-04"}), "peak"); // Friday
  assert.equal(siteBand({band: "peak_pm", day: "2026-12-05"}), "offpeak"); // Saturday
  assert.equal(siteBand({band: "peak", day: "2026-12-05"}), "peak");
  assert.equal(siteBand({band: "night", day: "2026-12-04"}), "night");
});

test("no trip with real-time data: no cancellation figure, not 0 %", () => {
  const none = {...counts, trips_cancelled: 0, trips_partial: 0, trips_no_data: counts.trips_sched};
  const f = figures(none, M, M.presets.official);
  assert.equal(f.cancelled, null);
  assert.equal(f.partial, null);
  assert.equal(figures(counts, M, M.presets.official).cancelled, 1 / 6); // known trips: same formula as before
});

test("stop page: operating day after midnight, night lines until 06:00, regular departures in short periods", async () => {
  const {serviceTime, regularMinDays} = await import("../src/components/metrics.js");
  assert.deepEqual(serviceTime("2026-12-06", "01:30"), {day: "2026-12-05", minute: 1530}); // Sunday 01:30 is Saturday's night
  assert.deepEqual(serviceTime("2026-12-06", "04:15"), {day: "2026-12-06", minute: 255}); // day lines start at 04:00
  assert.deepEqual(serviceTime("2026-12-06", "04:15", true), {day: "2026-12-05", minute: 1695});
  assert.deepEqual(serviceTime("2026-12-06", "07:00", true), {day: "2026-12-06", minute: 420});
  assert.equal(regularMinDays("2026-11-30", "2026-12-06", "saturday"), 1); // 7 days: one Saturday
  assert.equal(regularMinDays("2026-11-30", "2026-12-06", "weekday"), 3);
  assert.equal(regularMinDays("2026-11-07", "2026-12-06", "sunday"), 3);
});
