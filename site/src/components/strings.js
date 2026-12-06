// Every piece of UI text, in one place (German comes in Phase 4; keep new strings here).
import {pct, shareOf, seconds, dateRange} from "./format.js";
import {clock} from "./metrics.js";

export const t = {
  siteTitle: "How reliable is VBZ?",
  siteIntro:
    "Trams and buses of Zurich's city network, measured stop by stop from the operator's own real-time data. Updated every morning.",

  // controls
  period: "Period",
  periods: {"7d": "Last 7 days", "30d": "Last 30 days", "12m": "Last 12 months", custom: "Custom"},
  from: "From",
  to: "To",
  band: "Time of day",
  bands: {all: "All day", peak: "Rush hours", offpeak: "Off-peak", night: "Night"},
  bandHelp: "Rush hours: Monday to Friday, 06:00–09:00 and 16:00–19:00. Night: after midnight and before 05:00.",
  threshold: "Standard",
  thresholds: {official: "VBZ's own", strict: "Strict"},
  thresholdHelp: (p) =>
    `VBZ's own: less than 2 min late, at most 1 min early. Strict: less than ${p.strict.late_s / 60} min late, not early at all.`,
  mode: "Show",
  modes: {all: "All lines", tram: "Trams", bus: "Buses", night: "Night buses"},
  sortBy: "Sort by",
  sorts: {onTime: "Punctuality", cancelled: "Cancellations", ewt: "Extra wait", line: "Line number"},
  direction: "Direction",
  bothDirections: "Both directions",
  towards: (name) => `To ${name}`,

  // figures
  onTime: "On time",
  late: "Late",
  veryLate: "5+ min late",
  early: "Early",
  cancelled: "Cancelled",
  extraWait: "Extra wait",
  measured: "Measured",
  onTimeExplain: (f, p) =>
    `${pct(f.onTime)} of departures left less than ${p.late_s / 60} min late${p.early_s ? ` and not more than ${p.early_s / 60} min early` : " and not early"}.`,
  veryLateExplain: (f) => `${capitalize(shareOf(f.veryLate, "departures"))} were 5 minutes late or more.`,
  cancelledExplain: (f) =>
    `${capitalize(shareOf(f.cancelled, "scheduled trips"))} were cancelled. Another ${pct(f.partial, 1)} ran only part of the way or were only partly recorded.`,
  ewtExplain: (f) =>
    f.ewt == null
      ? "No line here runs every 10 minutes or more often, so we do not compute it."
      : `On frequent lines, passengers waited ${seconds(f.ewt)} longer on average than the timetable promises.`,
  noData: "No real-time data",
  noMeasurements: "No measured departures for this selection.",

  verdict: (f, p, label) =>
    `${label}, ${pct(f.onTime)} of VBZ departures were on time by ${p.name === "official" ? "VBZ's own standard" : "the strict standard"}. ` +
    `${capitalize(shareOf(f.late + f.veryLate, "departures"))} were at least ${p.late_s / 60} ${p.late_s === 60 ? "minute" : "minutes"} late, ` +
    `and ${pct(f.cancelled, 1)} of trips were cancelled.`,
  periodLabel: (period, from, to) =>
    ({"7d": "In the last 7 days", "30d": "In the last 30 days", "12m": "In the last 12 months"})[period] ??
    `From ${dateRange(from, to)}`,

  coverage: (f) =>
    `We could measure ${pct(f.measuredOfSched)} of the scheduled stops. ` +
    `${pct(f.notPresent, 1)} had no real-time data, ${pct(f.cancelledEvents, 1)} were cancelled, ` +
    `and ${pct(f.notMeasured, 1)} had only a forecast instead of a measured time.`,
  coverageTitle: "What we could measure",

  distribution: "How late were the departures?",
  distributionNote: "Share of measured departures (at the last stop: arrivals).",
  ranking: "All lines",
  rankingNote:
    "Punctuality and extra wait use measured departures only. Trend: share on time per day (per week for longer periods).",
  trend: "Trend",
  cityTrend: "On time, day by day",
  dailyNote: "Dots: single days. Line: 7-day average.",

  // line page
  lineTitle: (l) => ({tram: "Tram", bus: "Bus", night: "Night bus", other: "Line"})[l.mode] + " " + l.line,
  allLines: "← All lines",
  mapTitle: "Where delay builds up",
  mapNote:
    "Each section between two stops is coloured by the delay a vehicle gained (red) or made up (blue) there on average. Grey: no change. Sections with too few measurements are left out.",
  topSections: "Sections that add the most delay",
  sectionLine: (a, b, s) => `${a} → ${b}: ${s} per trip`,
  heatmapTitle: "On time by hour and weekday",
  heatmapNote: "Share of departures on time. Empty cells: fewer than 30 measured departures.",
  cancellationsTitle: "Cancelled trips, week by week",
  runtimeTitle: "Scheduled running time",
  runtimeNote: (routes) =>
    `Average scheduled time for the whole route (${routes.map(([a, b]) => `${a} → ${b}`).join("; ")}), week by week. ` +
    "If this creeps up, the timetable is being padded: punctuality may improve while the trip gets slower. " +
    "Hollow dots: weeks in which fewer than 8 in 10 trips ran the whole route (construction, diversions, split service); gaps: none did.",
  noRuntime: "No trip ran the whole route in this period.",
  weekOf: (day) => `Week of ${day}`,
  partialRoute: (share) => `Only ${Math.round(share * 100)}% of trips ran the whole route this week`,
  noDataLine:
    "VBZ publishes no real-time data for this line, so we cannot measure it. Its scheduled trips are counted in the coverage figures.",
  nightNote:
    "Night buses are measured only until about 02:30: after that, VBZ's real-time data holds only forecasts. The figures on this page describe the first half of the night.",
  minutes: "min",

  // stops
  findStop: "Find your stop",
  stopPlaceholder: "Stop name, e.g. Paradeplatz",
  noStopFound: "No stop of the city network matches.",
  stopsOfLine: "Stops",
  linesAtStop: "Lines at this stop",
  stopIntro: "Pick a line to see how punctual each of its departures from this stop was.",
  dayTypes: {weekday: "Monday to Friday", saturday: "Saturdays", sunday: "Sundays"},
  dayTypeShort: {weekday: "weekdays", saturday: "Saturdays", sunday: "Sundays"},
  days: "Days",
  around: "Around",
  vehicle: (l) => ({tram: "tram", bus: "bus", night: "night bus", other: "line"})[l.mode] + " " + l.line,
  stopVerdict: (l, stop, dirName, s, dayType) =>
    `Your ${t.vehicle(l)} from ${stop} to ${dirName} at ${clock(s.minute)} on ${t.dayTypeShort[dayType]} ` +
    `was on time on ${s.onTime} of ${s.known} days (${pct(s.share)}).`,
  stopVerdictDetail: (s) =>
    [
      s.veryLate ? `${s.veryLate} ${s.veryLate === 1 ? "day" : "days"} 5 minutes late or more` : null,
      s.cancelled ? `cancelled on ${s.cancelled} ${s.cancelled === 1 ? "day" : "days"}` : null,
      s.unknown ? `no measurement on ${s.unknown} ${s.unknown === 1 ? "day" : "days"}` : null
    ]
      .filter(Boolean)
      .join(", "),
  noDeparture: "This line has no regular departure from this stop at that time on those days.",
  runsBetween: (first, last) => `On those days it leaves this stop between ${clock(first)} and ${clock(last)}.`,
  departuresAround: (at) => `Departures around ${at}`,
  allDepartures: "Every departure of the day",
  allDeparturesNote: "Each dot is one scheduled departure: the share of days on which it left on time. Hover for details.",
  depHeaders: ["Departs", "On time", "Days", "5+ min late", "Cancelled", "No data"],
  stopRule:
    "Here, a cancelled departure counts as a day the vehicle did not come on time. Days without a measurement are left out. Only departures that were scheduled on at least 3 days of the period are shown.",
  stopCoverage: (c) =>
    `Of ${c.days.toLocaleString("en")} scheduled departures in this selection, we measured ${pct(c.measured / c.days)}, ${pct(c.cancelled / c.days, 1)} were cancelled and ${pct(c.unknown / c.days, 1)} have no measurement.`,
  lineAtStop: (l, stop) => `${t.lineTitle(l)} at ${stop}`,
  weekdays: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  hour: "Hour",
  share: "Share",
  dataAsOf: (meta) => `Data up to ${meta.last_day}.`
};

function capitalize(s) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}
