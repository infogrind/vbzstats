// Charts. Colours: the validated palette (see docs and the dataviz checks in the Phase 3 commit);
// identity is never colour-alone: every chart has labels, a legend or a tooltip, and the numbers are also in text.
import * as Plot from "npm:@observablehq/plot";
import {html} from "npm:htl";
import {pct, num, seconds, signedSeconds, dateTick} from "./format.js";
import {t} from "./strings.js";

const dark = () => window.matchMedia("(prefers-color-scheme: dark)").matches;

// light / dark steps of the same hues
const PALETTE = {
  light: {
    early: "#00b894", onTime: "#257de0", late: "#f2a600", veryLate: "#ee7fac",
    seq: ["#cce3fd", "#0e3d7e"], div: ["#257de0", "#efefef", "#ec4647"], series: ["#257de0", "#f47230"],
    ink: "#191919"
  },
  dark: {
    early: "#00a888", onTime: "#338ced", late: "#d28e05", veryLate: "#e24d8b",
    seq: ["#1b3a5e", "#cce3fd"], div: ["#338ced", "#383838", "#eb6263"], series: ["#338ced", "#e76624"],
    ink: "#efefef"
  }
}; // prettier-ignore

// days between the first and last date of chart points (for the date tick format)
const spanOf = (points) => (points.length ? (Math.max(...points.map((d) => +d.date)) - Math.min(...points.map((d) => +d.date))) / 864e5 : 0);

export const colors = () => PALETTE[dark() ? "dark" : "light"];

// Screen readers: one image with a short summary per chart. Plot labels its <g> groups with aria-label,
// which is not allowed on an element without a role; the numbers are in the page text and tooltips anyway.
function labelled(chart, label) {
  for (const el of chart.querySelectorAll("g[aria-label]")) el.removeAttribute("aria-label");
  chart.setAttribute("role", "img");
  chart.setAttribute("aria-label", label);
  return chart;
}

// "low–high" of the finite values, for chart summaries
function range(values, format) {
  const v = values.filter((x) => x != null && isFinite(x));
  return v.length ? `${format(Math.min(...v))}–${format(Math.max(...v))}` : "";
}
const summary = (title, values, format) => [title, range(values, format)].filter(Boolean).join(": ");

// One stacked bar: early | on time | late | very late, with labels underneath (plain HTML).
export function distributionBar(f, preset) {
  const c = colors();
  const lateLabel = t.lateRange(preset);
  const parts = [
    {label: t.early, value: f.early, color: c.early},
    {label: t.onTime, value: f.onTime, color: c.onTime},
    {label: lateLabel, value: f.late, color: c.late},
    {label: t.veryLate, value: f.veryLate, color: c.veryLate}
  ];
  return html`<div class="dist">
    <div class="dist-bar" role="img" aria-label=${parts.map((p) => `${p.label} ${pct(p.value)}`).join(", ")}>
      ${parts.map(
        (p) => html`<span style=${{flexGrow: p.value ?? 0, background: p.color}} title=${`${p.label}: ${pct(p.value, 1)}`}></span>`
      )}
    </div>
    <div class="dist-legend">
      ${parts.map(
        (p) => html`<span><i style=${{background: p.color}}></i><b>${pct(p.value, p.value < 0.1 ? 1 : 0)}</b> ${p.label}</span>`
      )}
    </div>
  </div>`;
}

// Tiny trend line for the ranking table; y domain shared across lines so they compare.
export function sparkline(points, domain) {
  if (points.length < 2) return html`<span class="muted">–</span>`;
  const chart = Plot.plot({
    width: 110,
    height: 26,
    margin: 2,
    axis: null,
    x: {type: "utc"},
    y: {domain, clamp: true},
    marks: [
      Plot.lineY(points, {x: "date", y: "value", stroke: colors().onTime, strokeWidth: 1.5}),
      Plot.dot(points.slice(-1), {x: "date", y: "value", r: 2, fill: colors().onTime})
    ]
  });
  // decoration: the row already gives the figures
  for (const el of chart.querySelectorAll("g[aria-label]")) el.removeAttribute("aria-label");
  chart.setAttribute("aria-hidden", "true");
  return chart;
}

// Share on time per day: faint dots for single days, a 7-day average line (or weekly values for long spans).
export function trendChart(points, {width, weekly = false}) {
  const c = colors();
  return labelled(Plot.plot({
    width,
    height: 220,
    marginLeft: 44,
    x: {type: "utc", label: null, tickFormat: dateTick(spanOf(points)), ...(points.length <= 14 ? {ticks: "day"} : {})},
    y: {label: t.onTime, tickFormat: (d) => pct(d), grid: true, nice: true},
    marks: [
      weekly
        ? Plot.lineY(points, {x: "date", y: "value", stroke: c.onTime, strokeWidth: 2})
        : [
            Plot.dot(points, {x: "date", y: "value", r: 2, fill: c.onTime, fillOpacity: 0.35}),
            Plot.lineY(points, Plot.windowY({k: 7, anchor: "end"}, {x: "date", y: "value", stroke: c.onTime, strokeWidth: 2}))
          ],
      Plot.tip(
        points,
        Plot.pointerX({
          x: "date",
          y: "value",
          title: (d) => `${d.label}\n${t.onTime}: ${pct(d.value, 1)}\n${t.measured}: ${num(d.measured)}`
        })
      )
    ]
  }), summary(t.cityTrend, points.map((d) => d.value), (d) => pct(d)));
}

// Weekly share of cancelled trips.
export function cancellationBars(points, {width}) {
  return labelled(Plot.plot({
    width,
    height: 160,
    marginLeft: 44,
    x: {type: "utc", label: null, tickFormat: dateTick(spanOf(points))},
    y: {label: t.cancelled, tickFormat: (d) => pct(d, d < 0.1 ? 1 : 0), grid: true},
    marks: [
      Plot.rectY(points, {x: "date", y: "value", interval: "week", fill: colors().late, inset: 1, rx: 2}),
      Plot.ruleY([0]),
      Plot.tip(points, Plot.pointerX({x: "date", y: "value", title: (d) => `${t.weekOf(d.label)}\n${t.cancelled}: ${pct(d.value, 1)}`}))
    ]
  }), summary(t.cancellationsTitle, points.map((d) => d.value), (d) => pct(d, 1)));
}

// Hour x weekday grid of the share on time.
export function heatmap(cells, {width}) {
  const c = colors();
  const hours = [...new Set(cells.map((d) => d.hour))].sort((a, b) => a - b);
  const label = (h) => String(h % 24).padStart(2, "0") + (h >= 24 ? "⁺¹" : "");
  return labelled(Plot.plot({
    width,
    height: 230,
    marginLeft: 40,
    padding: 0.06,
    x: {type: "band", domain: hours, tickFormat: label, label: t.hour, ticks: hours.filter((h) => h % 3 === 0)},
    y: {type: "band", domain: t.weekdays, label: null},
    color: {type: "linear", range: c.seq, legend: true, label: t.onTime, tickFormat: (d) => pct(d), nice: true},
    marks: [
      Plot.cell(cells, {
        x: "hour",
        y: (d) => t.weekdays[d.weekday],
        fill: "value",
        rx: 2,
        tip: true,
        title: (d) => `${t.weekdays[d.weekday]} ${label(d.hour)}:00–${label(d.hour + 1)}:00\n${t.onTime}: ${pct(d.value, 1)}\n${t.measured}: ${num(d.measured)}`
      })
    ]
  }), summary(t.heatmapTitle, cells.map((d) => d.value), (d) => pct(d)));
}

// Average scheduled running time per week and direction.
export function runtimeChart(points, directionNames, {width}) {
  const c = colors();
  const names = Object.values(directionNames).map((n) => t.towards(n));
  return labelled(Plot.plot({
    width,
    height: 200,
    marginLeft: 44,
    x: {type: "utc", label: null, tickFormat: dateTick(spanOf(points))},
    y: {label: t.minutes, grid: true},
    color: {domain: names, range: c.series, legend: true},
    marks: [
      Plot.lineY(points, {x: "date", y: "minutes", stroke: "name", strokeWidth: 2}),
      Plot.dot(points.filter((d) => d.partial && !isNaN(d.minutes)), {x: "date", y: "minutes", stroke: "name", fill: "var(--theme-background)", r: 3.5, strokeWidth: 1.5}),
      Plot.tip(points.filter((d) => !isNaN(d.minutes)), Plot.pointerX({
        x: "date", y: "minutes", stroke: "name",
        title: (d) => `${d.label}\n${d.name}: ${d.minutes.toFixed(1)} ${t.minutes}` + (d.partial ? `\n${t.partialRoute(d.share)}` : "")
      })) // prettier-ignore
    ]
  }), summary(t.runtimeTitle, points.map((d) => d.minutes), (d) => `${num(Math.round(d))} ${t.minutes}`));
}

// The line on a plain map: each section coloured by the delay added there, stops as dots.
export function lineMap(sections, stops, {width, extent}) {
  const c = colors();
  const points = stops.map((s) => [s.lon, s.lat]);
  const m = Math.max(15, extent);
  const terminals = stops.filter((s) => s.terminal);
  return labelled(Plot.plot({
    width,
    height: Math.min(520, Math.max(300, width * 0.75)),
    projection: {type: "mercator", domain: {type: "MultiPoint", coordinates: points}, inset: 40},
    color: {
      type: "linear",
      domain: [-m, 0, m],
      range: c.div,
      clamp: true,
      legend: true,
      label: t.delayAddedLegend,
      tickFormat: (d) => (d > 0 ? "+" : "") + d
    },
    marks: [
      Plot.link(sections, {
        x1: "lon1", y1: "lat1", x2: "lon2", y2: "lat2",
        stroke: "added", strokeWidth: 6, strokeLinecap: "round",
        tip: true,
        title: (d) => t.sectionTip(d, signedSeconds(d.added))
      }), // prettier-ignore
      Plot.dot(stops, {x: "lon", y: "lat", r: 2.5, fill: "var(--theme-background)", stroke: c.ink, strokeWidth: 1, tip: true, title: "name"}),
      Plot.text(terminals, {x: "lon", y: "lat", text: "name", dy: -10, fontSize: 11, fill: c.ink, stroke: "var(--theme-background)", strokeWidth: 3})
    ]
  }), t.mapTitle);
}

export {seconds};

// Every scheduled departure of the day at one stop: the share of days it left on time.
export function departuresChart(slots, {width, highlight}) {
  const c = colors();
  const label = (m) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  // the highlighted window, cut to the hours the line runs so it never stretches the axis
  const first = slots[0]?.minute ?? 0, last = slots[slots.length - 1]?.minute ?? 0;
  const [lo, hi] = [Math.max(highlight[0], first - 15), Math.min(highlight[1], last + 15)];
  return labelled(Plot.plot({
    width,
    height: 220,
    marginLeft: 44,
    x: {label: null, ticks: hourTicks(slots, width < 600 ? 360 : 180), tickFormat: label},
    y: {domain: [0, 1], label: t.onTime, tickFormat: (d) => pct(d), grid: true},
    marks: [
      lo < hi ? Plot.rectX([0], {x1: lo, x2: hi, fill: "var(--theme-foreground-faintest)"}) : null,
      Plot.dot(slots, {
        x: "minute",
        y: "share",
        r: 3,
        fill: (d) => (d.minute >= lo && d.minute <= hi ? c.onTime : "currentColor"),
        fillOpacity: (d) => (d.minute >= lo && d.minute <= hi ? 1 : 0.35),
        tip: true,
        title: (d) => t.departureTip(label(d.minute), d)
      })
    ]
  }), summary(t.onTime, slots.map((d) => d.share), (d) => pct(d)));
}

function hourTicks(slots, step) {
  if (!slots.length) return [];
  const ticks = [];
  for (let m = Math.ceil(slots[0].minute / step) * step; m <= slots[slots.length - 1].minute; m += step) ticks.push(m);
  return ticks;
}
