// The browser formulas must give the same answers as pipeline/metrics.py (same cases as tests/test_metrics.py).
import assert from "node:assert/strict";
import {test} from "node:test";
import {figures, inBand, weekStart} from "../src/components/metrics.js";
import {shareOf} from "../src/components/format.js";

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

test("weeks start on Monday; shares read naturally", () => {
  assert.equal(weekStart("2026-12-06"), "2026-11-30");
  assert.equal(shareOf(0.125, "trips"), "1 in 8 trips");
  assert.equal(shareOf(0.62, "trips"), "62% of trips");
  assert.equal(shareOf(0, "trips"), "no trips");
});
