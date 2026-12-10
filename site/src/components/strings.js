// Every piece of UI text, in German and English: the same keys in both (test/strings.test.js checks it).
// German follows Swiss usage: "ss" for "ß", "das Tram", 1’234.5 (see format.js).
// Static text outside the scripts (header, footer, methodology) is bilingual in place, with data-lang.
import {pct, num, seconds, date} from "./format.js";
import {clock} from "./metrics.js";
import {lang} from "./lang.js";

const plural = (n, one, many) => (n === 1 ? one : many);
const onDays = (n) => (n === 1 ? "an einem Tag" : `an ${n} Tagen`);
const capitalize = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// "1 in 8 departures" for small shares, "62% of departures" for large ones, "no departures" for none.
function shareOfEn(x, noun) {
  if (x == null || !isFinite(x)) return `– of ${noun}`;
  if (x <= 0) return `no ${noun}`;
  const n = Math.round(1 / x);
  return x >= 0.3 || n <= 1 ? `${pct(x)} of ${noun}` : `1 in ${n} ${noun}`;
}

// The same in German, for "bei …" and "Ausgefallen: …": "1 von 8 Abfahrten", "62 % der Abfahrten", "keiner der Abfahrten".
function shareOfDe(x, noun) {
  if (x == null || !isFinite(x)) return `– der ${noun}`;
  if (x <= 0) return `keiner der ${noun}`;
  const n = Math.round(1 / x);
  return x >= 0.3 || n <= 1 ? `${pct(x)} der ${noun}` : `1 von ${n} ${noun}`;
}

const en = {
  siteName: "VBZ reliability",
  pageTitle: (x) => (x ? `${x} – VBZ reliability` : "VBZ reliability"),
  siteTitle: "How reliable is VBZ?",
  siteIntro:
    "Trams and buses of Zurich's city network, measured stop by stop from the operator's own real-time data. Updated every morning.",
  methodologyTitle: "How we measure",
  changelogTitle: "What's new",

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
    `VBZ's own: less than ${p.official.late_s / 60} min late, at most ${p.official.early_s / 60} min early. ` +
    `Strict: less than ${p.strict.late_s / 60} min late, not early at all.`,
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
  lateRange: (p) => `${p.late_s / 60}–${p.very_late_s / 60} min late`,
  early: "Early",
  cancelled: "Cancelled",
  extraWait: "Extra wait",
  measured: "Measured",
  onTimeExplain: (f, p) =>
    `${pct(f.onTime)} of departures left less than ${p.late_s / 60} min late${p.early_s ? ` and not more than ${p.early_s / 60} min early` : " and not early"}.`,
  veryLateExplain: (f) => `${capitalize(shareOfEn(f.veryLate, "departures"))} were 5 minutes late or more.`,
  cancelledExplain: (f) =>
    f.cancelled == null
      ? "We have no real-time data for these trips, so we cannot tell which were cancelled."
      : `${capitalize(shareOfEn(f.cancelled, "scheduled trips"))} were cancelled. Another ${pct(f.partial, 1)} ran only part of the way or were only partly recorded.`,
  ewtExplain: (f) =>
    f.ewt == null
      ? "No line here runs every 10 minutes or more often, so we do not compute it."
      : `On frequent lines, passengers waited ${seconds(f.ewt)} longer on average than the timetable promises.`,
  noData: "No real-time data",
  notStarted: "No trips in our data yet",
  noMeasurements: "No measured departures for this selection.",
  noMeasuredInPeriod: "No measured departures in this period",

  verdict: (f, p, label) =>
    `${label}, ${pct(f.onTime)} of VBZ departures were on time by ${p.name === "official" ? "VBZ's own standard" : "the strict standard"}. ` +
    `${capitalize(shareOfEn(f.late + f.veryLate, "departures"))} were at least ${p.late_s / 60} ${plural(p.late_s / 60, "minute", "minutes")} late, ` +
    `and ${pct(f.cancelled, 1)} of trips were cancelled.`,
  lineVerdict: (f, label) => `${label}, ${pct(f.onTime)} of this line's departures were on time.`,
  periodLabel: (period, from, to) =>
    ({"7d": "In the last 7 days", "30d": "In the last 30 days", "12m": "In the last 12 months"})[period] ??
    `From ${date(from)} to ${date(to)}`,

  coverage: (f) =>
    `We could measure ${pct(f.measuredOfSched)} of the scheduled stops. ` +
    `${pct(f.notPresent, 1)} had no real-time data, ${pct(f.cancelledEvents, 1)} were cancelled, ` +
    `and ${pct(f.notMeasured, 1)} had only a forecast instead of a measured time.`,
  coverageTitle: "What we could measure",
  moreAboutData: "More about the data",
  coverageAnchor: "coverage-en",

  distribution: "How late were the departures?",
  distributionNote: "Share of measured departures (at the last stop: arrivals).",
  ranking: "All lines",
  rankingNote:
    "Punctuality and extra wait use measured departures only. Trend: share on time per day (per week for longer periods). Best first.",
  measuredNote: "Measured: the share of the line's scheduled stops for which we have a measured time.",
  lineHeader: "Line",
  trend: "Trend",
  cityTrend: "On time, day by day",
  dailyNote: "Dots: single days. Line: 7-day average.",
  weeklyNote: "One point per week.",

  // line page
  lineTitle: (l) => ({tram: "Tram", bus: "Bus", night: "Night bus", other: "Line"})[l.mode] + " " + l.line,
  allLines: "← All lines",
  mapTitle: "Where delay builds up",
  mapNote:
    "Each section between two stops is coloured by the delay a vehicle gained (red) or made up (blue) there on average. Grey: no change. Sections with too few measurements are left out, and so are detours that only a few trips took in the period.",
  delayAddedLegend: "Delay added per trip (seconds)",
  topSections: "Sections that add the most delay",
  sectionLine: (a, b, s) => `${a} → ${b}: ${s} per trip`,
  sectionTip: (d, added) => `${d.from} → ${d.to}\n${added} per trip\n${num(d.n)} trips measured`,
  heatmapTitle: "On time by hour and weekday",
  heatmapNote:
    "Share of departures on time. Empty cells: fewer than 30 measured departures. This chart ignores the time-of-day filter.",
  cancellationsTitle: "Cancelled trips, week by week",
  runtimeTitle: "Scheduled running time",
  runtimeNote: (routes) =>
    `Average scheduled time for the whole route (${routes.map(([a, b]) => `${a} → ${b}`).join("; ")}), week by week. ` +
    "If this creeps up, the timetable is being padded: punctuality may improve while the trip gets slower. " +
    "Hollow dots: weeks in which fewer than 8 in 10 trips ran the whole route (construction, diversions, split service); gaps: none did.",
  noRuntime: "No trip ran the whole route in this period.",
  weekOf: (day) => `Week of ${date(day)}`,
  partialRoute: (share) => `Only ${pct(share)} of trips ran the whole route this week`,
  notStartedLine: "This line has no scheduled trips in our data yet, for example because it is new.",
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
  dayTypeShort: {weekday: "on weekdays", saturday: "on Saturdays", sunday: "on Sundays"},
  days: "Days",
  around: "Around",
  stopVerdict: (l, stop, dirName, s, dayType) =>
    `Your ${({tram: "tram", bus: "bus", night: "night bus", other: "line"})[l.mode]} ${l.line} from ${stop} to ${dirName} ` +
    `at ${clock(s.minute)} ${en.dayTypeShort[dayType]} was on time on ${s.onTime} of ${s.known} ${plural(s.known, "day", "days")} (${pct(s.share)}).`,
  stopVerdictDetail: (s) =>
    [
      s.veryLate ? `${s.veryLate} ${plural(s.veryLate, "day", "days")} 5 minutes late or more` : null,
      s.cancelled ? `cancelled on ${s.cancelled} ${plural(s.cancelled, "day", "days")}` : null,
      s.unknown ? `no measurement on ${s.unknown} ${plural(s.unknown, "day", "days")}` : null
    ]
      .filter(Boolean)
      .join(", "),
  noDeparture: "This line has no regular departure from this stop at that time on those days.",
  notMeasuredDeparture: (time) =>
    `The ${time} departure runs on those days, but we have no measurement of it in this period.`,
  runsBetween: (first, last) => `On those days it leaves this stop between ${clock(first)} and ${clock(last)}.`,
  departuresAround: (at) => `Departures around ${at}`,
  allDepartures: "Every departure of the day",
  allDeparturesNote: "Each dot is one scheduled departure: the share of days on which it left on time. Tap or hover for details.",
  departureTip: (time, s) => `${time}\nOn time: ${s.onTime} of ${s.known} ${plural(s.known, "day", "days")} (${pct(s.share)})`,
  daysOnTime: (s) => `${s.onTime} of ${s.known} (${pct(s.share)})`,
  depHeaders: ["Departs", "On time", "Days", "5+ min late", "Cancelled", "No data"],
  stopRule:
    "Here, a cancelled departure counts as a day the vehicle did not come on time. Days without a measurement are left out. Only departures that were scheduled on at least 3 days of the period are shown.",
  stopCoverage: (c) =>
    `Of ${num(c.days)} scheduled departures in this selection, we measured ${pct(c.measured / c.days)}, ${pct(c.cancelled / c.days, 1)} were cancelled and ${pct(c.unknown / c.days, 1)} have no measurement.`,
  lineAtStop: (l, stop) => `${en.lineTitle(l)} at ${stop}`,
  weekdays: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  hour: "Hour",
  share: "Share",
  dataAsOf: (meta) => `Data up to ${date(meta.last_day)}.`
};

const de = {
  siteName: "VBZ-Zuverlässigkeit",
  pageTitle: (x) => (x ? `${x} – VBZ-Zuverlässigkeit` : "VBZ-Zuverlässigkeit"),
  siteTitle: "Wie zuverlässig sind die VBZ?",
  siteIntro:
    "Trams und Busse des Zürcher Stadtnetzes, Haltestelle für Haltestelle gemessen mit den Echtzeitdaten der VBZ selbst. Jeden Morgen aktualisiert.",
  methodologyTitle: "So messen wir",
  changelogTitle: "Was ist neu",

  // controls
  period: "Zeitraum",
  periods: {"7d": "Letzte 7 Tage", "30d": "Letzte 30 Tage", "12m": "Letzte 12 Monate", custom: "Eigener"},
  from: "Von",
  to: "Bis",
  band: "Tageszeit",
  bands: {all: "Ganzer Tag", peak: "Stosszeiten", offpeak: "Übrige Zeit", night: "Nacht"},
  bandHelp: "Stosszeiten: Montag bis Freitag, 06:00–09:00 und 16:00–19:00. Nacht: nach Mitternacht und vor 05:00.",
  threshold: "Massstab",
  thresholds: {official: "VBZ-Definition", strict: "Streng"},
  thresholdHelp: (p) =>
    `VBZ-Definition: weniger als ${p.official.late_s / 60} Min. zu spät, höchstens ${p.official.early_s / 60} Min. zu früh. ` +
    `Streng: weniger als ${p.strict.late_s / 60} Min. zu spät, gar nicht zu früh.`,
  mode: "Anzeigen",
  modes: {all: "Alle Linien", tram: "Trams", bus: "Busse", night: "Nachtbusse"},
  sortBy: "Sortieren nach",
  sorts: {onTime: "Pünktlichkeit", cancelled: "Ausfälle", ewt: "Zusätzliche Wartezeit", line: "Liniennummer"},
  direction: "Richtung",
  bothDirections: "Beide Richtungen",
  towards: (name) => `Richtung ${name}`,

  // figures
  onTime: "Pünktlich",
  late: "Verspätet",
  veryLate: "5+ Min. zu spät",
  lateRange: (p) => `${p.late_s / 60}–${p.very_late_s / 60} Min. zu spät`,
  early: "Zu früh",
  cancelled: "Ausgefallen",
  extraWait: "Zusätzliche Wartezeit",
  measured: "Gemessen",
  onTimeExplain: (f, p) =>
    `${pct(f.onTime)} der Abfahrten erfolgten weniger als ${p.late_s / 60} Min. zu spät${p.early_s ? ` und höchstens ${p.early_s / 60} Min. zu früh` : " und nicht zu früh"}.`,
  veryLateExplain: (f) => `Bei ${shareOfDe(f.veryLate, "Abfahrten")} betrug die Verspätung 5 Minuten oder mehr.`,
  cancelledExplain: (f) =>
    f.cancelled == null
      ? "Für diese Fahrten haben wir keine Echtzeitdaten. Ob welche ausfielen, wissen wir nicht."
      : `Ausgefallen: ${shareOfDe(f.cancelled, "geplanten Fahrten")}. Weitere ${pct(f.partial, 1)} fuhren nur einen Teil der Strecke oder wurden nur teilweise erfasst.`,
  ewtExplain: (f) =>
    f.ewt == null
      ? "Keine Linie fährt hier alle 10 Minuten oder öfter, deshalb berechnen wir diesen Wert nicht."
      : `Auf Linien mit dichtem Takt warteten Fahrgäste im Schnitt ${seconds(f.ewt)} länger, als der Fahrplan verspricht.`,
  noData: "Keine Echtzeitdaten",
  notStarted: "Noch keine Fahrten in unseren Daten",
  noMeasurements: "Keine gemessenen Abfahrten für diese Auswahl.",
  noMeasuredInPeriod: "Keine gemessenen Abfahrten in diesem Zeitraum",

  verdict: (f, p, label) =>
    `${label} waren ${pct(f.onTime)} der VBZ-Abfahrten pünktlich, gemessen ${p.name === "official" ? "an der Definition der VBZ" : "am strengen Massstab"}. ` +
    `Bei ${shareOfDe(f.late + f.veryLate, "Abfahrten")} betrug die Verspätung mindestens ${p.late_s / 60} ${plural(p.late_s / 60, "Minute", "Minuten")}, ` +
    `und ${pct(f.cancelled, 1)} der Fahrten fielen aus.`,
  lineVerdict: (f, label) => `${label} waren ${pct(f.onTime)} der Abfahrten dieser Linie pünktlich.`,
  periodLabel: (period, from, to) =>
    ({"7d": "In den letzten 7 Tagen", "30d": "In den letzten 30 Tagen", "12m": "In den letzten 12 Monaten"})[period] ??
    `Vom ${date(from)} bis ${date(to)}`,

  coverage: (f) =>
    `Wir konnten ${pct(f.measuredOfSched)} der geplanten Halte messen. ` +
    `${pct(f.notPresent, 1)} hatten keine Echtzeitdaten, ${pct(f.cancelledEvents, 1)} fielen aus, ` +
    `und bei ${pct(f.notMeasured, 1)} gab es nur eine Prognose statt einer gemessenen Zeit.`,
  coverageTitle: "Was wir messen konnten",
  moreAboutData: "Mehr zu den Daten",
  coverageAnchor: "coverage",

  distribution: "Wie spät waren die Abfahrten?",
  distributionNote: "Anteil der gemessenen Abfahrten (an der Endhaltestelle: Ankünfte).",
  ranking: "Alle Linien",
  rankingNote:
    "Pünktlichkeit und zusätzliche Wartezeit beruhen nur auf gemessenen Abfahrten. Trend: Anteil pünktlich pro Tag (bei längeren Zeiträumen pro Woche). Die besten zuerst.",
  measuredNote: "Gemessen: der Anteil der geplanten Halte der Linie, für die wir eine gemessene Zeit haben.",
  lineHeader: "Linie",
  trend: "Trend",
  cityTrend: "Pünktlich, Tag für Tag",
  dailyNote: "Punkte: einzelne Tage. Linie: Durchschnitt über 7 Tage.",
  weeklyNote: "Ein Punkt pro Woche.",

  // line page
  lineTitle: (l) => ({tram: "Tram", bus: "Bus", night: "Nachtbus", other: "Linie"})[l.mode] + " " + l.line,
  allLines: "← Alle Linien",
  mapTitle: "Wo Verspätung entsteht",
  mapNote:
    "Jeder Abschnitt zwischen zwei Haltestellen ist nach der Verspätung eingefärbt, die ein Fahrzeug dort im Schnitt aufgebaut (rot) oder aufgeholt (blau) hat. Grau: keine Veränderung. Abschnitte mit zu wenigen Messungen fehlen, ebenso Umleitungen, die im Zeitraum nur wenige Fahrten nahmen.",
  delayAddedLegend: "Verspätungszuwachs pro Fahrt (Sekunden)",
  topSections: "Abschnitte mit dem grössten Verspätungszuwachs",
  sectionLine: (a, b, s) => `${a} → ${b}: ${s} pro Fahrt`,
  sectionTip: (d, added) => `${d.from} → ${d.to}\n${added} pro Fahrt\n${num(d.n)} Fahrten gemessen`,
  heatmapTitle: "Pünktlichkeit nach Stunde und Wochentag",
  heatmapNote:
    "Anteil pünktlicher Abfahrten. Leere Felder: weniger als 30 gemessene Abfahrten. Diese Grafik zeigt immer den ganzen Tag.",
  cancellationsTitle: "Ausgefallene Fahrten, Woche für Woche",
  runtimeTitle: "Geplante Fahrzeit",
  runtimeNote: (routes) =>
    `Durchschnittliche geplante Fahrzeit für die ganze Strecke (${routes.map(([a, b]) => `${a} → ${b}`).join("; ")}), Woche für Woche. ` +
    "Steigt sie langsam an, bekommt der Fahrplan mehr Reserve: Die Pünktlichkeit kann besser werden, obwohl die Fahrt länger dauert. " +
    "Leere Kreise: Wochen, in denen weniger als 8 von 10 Fahrten die ganze Strecke fuhren (Bauarbeiten, Umleitungen, geteilter Betrieb); Lücken: keine.",
  noRuntime: "In diesem Zeitraum fuhr keine Fahrt die ganze Strecke.",
  weekOf: (day) => `Woche ab ${date(day)}`,
  partialRoute: (share) => `Nur ${pct(share)} der Fahrten fuhren diese Woche die ganze Strecke`,
  notStartedLine: "Für diese Linie gibt es in unseren Daten noch keine geplanten Fahrten, zum Beispiel weil sie neu ist.",
  noDataLine:
    "Die VBZ veröffentlichen für diese Linie keine Echtzeitdaten, deshalb können wir sie nicht messen. Ihre geplanten Fahrten zählen in der Abdeckung mit.",
  nightNote:
    "Nachtbusse werden nur bis etwa 02:30 gemessen: Danach enthalten die Echtzeitdaten der VBZ nur noch Prognosen. Die Zahlen auf dieser Seite beschreiben die erste Hälfte der Nacht.",
  minutes: "Min.",

  // stops
  findStop: "Haltestelle suchen",
  stopPlaceholder: "Name der Haltestelle, z. B. Paradeplatz",
  noStopFound: "Keine Haltestelle des Stadtnetzes passt.",
  stopsOfLine: "Haltestellen",
  linesAtStop: "Linien an dieser Haltestelle",
  stopIntro: "Wählen Sie eine Linie, um zu sehen, wie pünktlich jede ihrer Abfahrten an dieser Haltestelle war.",
  dayTypes: {weekday: "Montag bis Freitag", saturday: "Samstage", sunday: "Sonntage"},
  dayTypeShort: {weekday: "montags bis freitags", saturday: "samstags", sunday: "sonntags"},
  days: "Tage",
  around: "Ungefähr um",
  stopVerdict: (l, stop, dirName, s, dayType) =>
    `${({tram: "Ihr Tram", bus: "Ihr Bus", night: "Ihr Nachtbus", other: "Ihre Linie"})[l.mode]} ${l.line} ab ${stop} Richtung ${dirName} ` +
    `um ${clock(s.minute)} ${de.dayTypeShort[dayType]} war an ${s.onTime} von ${s.known} ${s.known === 1 ? "Tag" : "Tagen"} pünktlich (${pct(s.share)}).`,
  stopVerdictDetail: (s) =>
    [
      s.veryLate ? `${onDays(s.veryLate)} 5 Minuten oder mehr zu spät` : null,
      s.cancelled ? `${onDays(s.cancelled)} ausgefallen` : null,
      s.unknown ? `${onDays(s.unknown)} keine Messung` : null
    ]
      .filter(Boolean)
      .join(", "),
  noDeparture: "Diese Linie fährt an diesen Tagen um diese Zeit nicht regelmässig von dieser Haltestelle ab.",
  notMeasuredDeparture: (time) =>
    `Die Abfahrt um ${time} findet an diesen Tagen statt, aber wir haben in diesem Zeitraum keine Messung davon.`,
  runsBetween: (first, last) => `An diesen Tagen fährt sie hier zwischen ${clock(first)} und ${clock(last)} ab.`,
  departuresAround: (at) => `Abfahrten um ${at}`,
  allDepartures: "Alle Abfahrten des Tages",
  allDeparturesNote:
    "Jeder Punkt ist eine geplante Abfahrt: der Anteil der Tage, an denen sie pünktlich war. Für Details antippen oder mit der Maus darauf zeigen.",
  departureTip: (time, s) => `${time}\nPünktlich: an ${s.onTime} von ${s.known} ${s.known === 1 ? "Tag" : "Tagen"} (${pct(s.share)})`,
  daysOnTime: (s) => `${s.onTime} von ${s.known} (${pct(s.share)})`,
  depHeaders: ["Abfahrt", "Pünktlich", "Tage", "5+ Min. zu spät", "Ausgefallen", "Keine Daten"],
  stopRule:
    "Hier zählt eine ausgefallene Abfahrt als Tag, an dem das Fahrzeug nicht pünktlich kam. Tage ohne Messung fehlen. Gezeigt werden nur Abfahrten, die im Zeitraum an mindestens 3 Tagen geplant waren.",
  stopCoverage: (c) =>
    `Von ${num(c.days)} geplanten Abfahrten in dieser Auswahl haben wir ${pct(c.measured / c.days)} gemessen, ${pct(c.cancelled / c.days, 1)} fielen aus, und für ${pct(c.unknown / c.days, 1)} gibt es keine Messung.`,
  lineAtStop: (l, stop) => `${de.lineTitle(l)} ab ${stop}`,
  weekdays: ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"],
  hour: "Stunde",
  share: "Anteil",
  dataAsOf: (meta) => `Daten bis ${date(meta.last_day)}.`
};

export const STRINGS = {de, en};
export const t = STRINGS[lang];
