---
title: Line
---

```js
import {t} from "../components/strings.js";
import {pct, seconds, signedSeconds, date} from "../components/format.js";
import {fromColumns, sum, figures, inBand, seriesBy, weekStart, weekdayIndex} from "../components/metrics.js";
import {param, dateParam, syncUrl, query, periodRange, spanDays, DEFAULTS} from "../components/state.js";
import {distributionBar, trendChart, cancellationBars, heatmap, runtimeChart, lineMap} from "../components/charts.js";
```

```js
const meta = await FileAttachment("../data/meta.json").json();
const lines = await FileAttachment("../data/lines.json").json();
const lineFile = await FileAttachment(`../data/lines/${observable.params.line}.json`).json();
const stopsById = lineFile.stops;
const hourly = fromColumns(lineFile.hours, meta.first_day);
const sectionRows = fromColumns(lineFile.sections, meta.first_day);
const line = lines.find((l) => l.line === observable.params.line);
const M = meta.metrics;
// line_hour rows carry an hour; give them the pipeline's band (metrics.band_sql), which inBand maps to site bands
const bandOf = (h) => (h < 5 || h >= 24 ? "night" : h >= 6 && h < 9 ? "peak_am" : h >= 16 && h < 19 ? "peak_pm" : "offpeak");
for (const r of hourly) r.band = bandOf(r.hour);
document.title = t.pageTitle(t.lineTitle(line));
```

```js
// back to the ranking with the same period, time band and standard
display(html`<p><a href=${`../${query({...Object.fromEntries(new URLSearchParams(location.search)), dir: null}, {})}`}>${t.allLines}</a></p>`);
```

# <span class="badge big ${line.mode}">${line.line}</span> ${t.lineTitle(line)}

<p class="lead">${Object.values(line.directions).join(" ↔ ")}</p>

```js
if (!line.has_data) display(html`<div class="card coverage-note"><p>${line.scheduled ? t.noDataLine : t.notStartedLine}</p></div>`);
if (line.mode === "night") display(html`<div class="card coverage-note"><p>${t.nightNote}</p></div>`);
```

```js
const dirKeys = ["both", ...Object.keys(line.directions)];
const periodInput = Inputs.radio(Object.keys(t.periods), {label: t.period, format: (k) => t.periods[k], value: param("period", Object.keys(t.periods), DEFAULTS.period)});
const bandInput = Inputs.radio(Object.keys(t.bands), {label: t.band, format: (k) => t.bands[k], value: param("band", Object.keys(t.bands), DEFAULTS.band)});
const thInput = Inputs.radio(Object.keys(t.thresholds), {label: t.threshold, format: (k) => t.thresholds[k], value: param("th", Object.keys(t.thresholds), DEFAULTS.th)});
const dirInput = Inputs.radio(dirKeys, {label: t.direction, format: (k) => (k === "both" ? t.bothDirections : t.towards(line.directions[k])), value: param("dir", dirKeys, DEFAULTS.dir)});
display(html`<div class="controls">${periodInput}${bandInput}${thInput}${dirInput}</div>`);
const period = Generators.input(periodInput);
const band = Generators.input(bandInput);
const th = Generators.input(thInput);
const dir = Generators.input(dirInput);
```

```js
const custom = period === "custom"
  ? view(Inputs.form({
      from: Inputs.text({label: t.from, type: "date", min: meta.first_day, max: meta.last_day, value: dateParam("from", periodRange("30d", meta)[0], meta.first_day, meta.last_day)}),
      to: Inputs.text({label: t.to, type: "date", min: meta.first_day, max: meta.last_day, value: dateParam("to", meta.last_day, meta.first_day, meta.last_day)})
    }, {template: (o) => html`<div class="controls">${Object.values(o)}</div>`}))
  : null;
```

```js
const [from, to] = periodRange(period, meta, custom?.from || null, custom?.to || null);
const preset = {...M.presets[th], name: th};
const state = {period, from: period === "custom" ? from : null, to: period === "custom" ? to : null, band, th, dir};
syncUrl(state, DEFAULTS);
const inDir = (r) => dir === "both" || String(r.direction_id) === dir;
const inPeriod = (r) => r.day >= from && r.day <= to;
const rows = hourly.filter((r) => inPeriod(r) && inDir(r) && inBand(band)(r));
const f = figures(sum(rows, M.buckets), M, preset);
const weekly = spanDays(from, to) > 45;
```

<div class="verdict">${f.measured ? t.lineVerdict(f, t.periodLabel(period, from, to)) : t.noMeasurements}</div>

```js
// the four headline figures; a line with nothing measured has only the notes above
if (f.measured) display(html`<div class="grid grid-cols-4 tiles">
  <div class="card tile"><h2>${t.onTime}</h2><div class="big">${pct(f.onTime)}</div><p>${t.onTimeExplain(f, preset)}</p></div>
  <div class="card tile"><h2>${t.veryLate}</h2><div class="big">${pct(f.veryLate, 1)}</div><p>${t.veryLateExplain(f)}</p></div>
  <div class="card tile"><h2>${t.cancelled}</h2><div class="big">${pct(f.cancelled, 1)}</div><p>${t.cancelledExplain(f)}</p></div>
  <div class="card tile"><h2>${t.extraWait}</h2><div class="big">${seconds(f.ewt)}</div><p>${t.ewtExplain(f)}</p></div>
</div>`);
```

<div class="card">
  <h2>${t.distribution}</h2>
  <p class="muted small">${t.distributionNote}</p>
  ${f.measured ? distributionBar(f, preset) : html`<p class="muted">${t.noMeasurements}</p>`}
</div>

<div class="card coverage-note">
  <h2>${t.coverageTitle}</h2>
  <p>${t.coverage(f)} ${html`<a href=${`../methodology#${t.coverageAnchor}`}>${t.moreAboutData}</a>`}.</p>
</div>

## ${t.mapTitle}

<p class="muted small">${t.mapNote}</p>

```js
// sections: sum over the period, band and direction; mean delay added per measured trip
const MIN_TRIPS = 20;
const ROUTE_SHARE = 0.2; // a section is on the map if at least 20% as many trips ran on it as on the busiest one
const secRows = sectionRows.filter((r) => inPeriod(r) && inDir(r) && inBand(band)(r));
const mapsByDir = d3.groups(secRows, (r) => r.direction_id).sort(([a], [b]) => a - b).map(([d, rs]) => {
  const sections = d3.rollups(rs, (v) => ({n: d3.sum(v, (r) => r.n), added: d3.sum(v, (r) => r.added_sum_s)}), (r) => `${r.from_uic}-${r.to_uic}`)
    .map(([k, v]) => {
      const [a, b] = k.split("-");
      const s1 = stopsById[a], s2 = stopsById[b];
      return s1 && s2 && v.n >= MIN_TRIPS
        ? {fromId: a, toId: b, from: s1.name, to: s2.name, lon1: s1.lon, lat1: s1.lat, lon2: s2.lon, lat2: s2.lat, n: v.n, added: v.added / v.n}
        : null;
    })
    .filter(Boolean);
  // the regular route only: diversions in the period leave sections run by few trips
  const busiest = d3.max(sections, (s) => s.n) ?? 0;
  const regular = sections.filter((s) => s.n >= ROUTE_SHARE * busiest);
  const ids = new Set(regular.flatMap((s) => [s.fromId, s.toId]));
  const terminus = line.directions[d];
  const stops = [...ids].map((id) => stopsById[id]).filter(Boolean).map((s) => ({...s, terminal: s.name === terminus}));
  return {dir: d, name: terminus, sections: regular, stops};
});
const extent = d3.quantile(mapsByDir.flatMap((m) => m.sections.map((s) => Math.abs(s.added))), 0.95) ?? 30;
```

```js
display(html`<div class="grid grid-cols-2">${mapsByDir.map((m) => html`<div class="card">
  <h3>${t.towards(m.name)}</h3>
  ${m.sections.length ? lineMap(m.sections, m.stops, {width: Math.min(width, 640), extent}) : html`<p class="muted">${t.noMeasurements}</p>`}
  <h4>${t.topSections}</h4>
  <ol class="small">${m.sections.filter((s) => s.added > 0).sort((a, b) => b.added - a.added).slice(0, 5)
    .map((s) => html`<li>${t.sectionLine(s.from, s.to, signedSeconds(s.added))}</li>`)}</ol>
</div>`)}</div>`);
```

## ${t.heatmapTitle}

<p class="muted small">${t.heatmapNote}</p>

```js
const heatRows = hourly.filter((r) => inPeriod(r) && inDir(r));
const cells = seriesBy(heatRows, (r) => `${weekdayIndex(r.day)}|${String(r.hour).padStart(2, "0")}`, M, preset)
  .map(([k, g]) => ({weekday: +k.split("|")[0], hour: +k.split("|")[1], value: g.measured >= 30 ? g.onTime : null, measured: g.measured}))
  .filter((d) => d.measured > 0);
```

<div class="card">${cells.some((d) => d.value != null) ? resize((width) => heatmap(cells, {width})) : html`<p class="muted">${t.noMeasurements}</p>`}</div>

## ${t.trend}

```js
const points = seriesBy(rows, (r) => (weekly ? weekStart(r.day) : r.day), M, preset)
  .filter(([, g]) => g.measured > 0)
  .map(([k, g]) => ({date: new Date(k), label: weekly ? t.weekOf(k) : date(k), value: g.onTime, measured: g.measured}));
const weeks = seriesBy(rows, (r) => weekStart(r.day), M, preset)
  .filter(([, g]) => g.cancelled != null)
  .map(([k, g]) => ({date: new Date(k), label: k, value: g.cancelled}));
// scheduled running time on the regular route only; weeks where many trips ran a shorter or other route are marked
const FULL_ROUTE_SHARE = 0.8;
const routeRows = fromColumns(lineFile.runtimes, meta.first_day).filter((r) => inPeriod(r) && inBand(band)(r));
const allTrips = d3.rollup(hourly.filter((r) => inPeriod(r) && inBand(band)(r)), (v) => d3.sum(v, (r) => r.runtime_n), (r) => weekStart(r.day), (r) => String(r.direction_id));
const onRoute = d3.rollup(routeRows, (v) => ({n: d3.sum(v, (r) => r.runtime_n), s: d3.sum(v, (r) => r.runtime_sum_s)}), (r) => weekStart(r.day), (r) => String(r.direction_id));
const runtime = [...allTrips]
  .flatMap(([week, byDir]) => [...byDir].filter(([d, n]) => line.directions[d] && lineFile.routes[d] && n > 0).map(([d, n]) => {
    const r = onRoute.get(week)?.get(d);
    return {date: new Date(week), label: t.weekOf(week), name: t.towards(line.directions[d]), minutes: r?.n ? r.s / r.n / 60 : NaN, share: (r?.n ?? 0) / n, partial: (r?.n ?? 0) / n < FULL_ROUTE_SHARE};
  }))
  .sort((a, b) => a.date - b.date);
const routeNames = Object.fromEntries(Object.entries(lineFile.routes).map(([d, [a, b]]) => [d, [lineFile.stops[a]?.name ?? a, lineFile.stops[b]?.name ?? b]]));
```

<div class="card">
  <h3>${t.cityTrend}</h3>
  <p class="muted small">${weekly ? t.weeklyNote : t.dailyNote}</p>
  ${points.length ? resize((width) => trendChart(points, {width, weekly})) : html`<p class="muted">${t.noMeasurements}</p>`}
</div>

<div class="card">
  <h3>${t.cancellationsTitle}</h3>
  ${resize((width) => cancellationBars(weeks, {width}))}
</div>

<div class="card">
  <h3>${t.runtimeTitle}</h3>
  <p class="muted small">${t.runtimeNote(Object.values(routeNames))}</p>
  ${runtime.some((d) => !isNaN(d.minutes)) ? resize((width) => runtimeChart(runtime, line.directions, {width})) : html`<p class="muted">${t.noRuntime}</p>`}
</div>

## ${t.stopsOfLine}

```js
display(html`<div class="grid grid-cols-2">${Object.entries(lineFile.sequences).filter(([d]) => line.directions[d]).map(([d, seq]) => html`<div class="card">
  <h3>${t.towards(line.directions[d])}</h3>
  <ol class="small">${seq.map((uic) => {
    const s = stopsById[uic];
    const served = s && lineFile.served[d].includes(String(uic));
    return html`<li>${served ? html`<a href=${`../stops/${uic}/${encodeURIComponent(line.line)}${query({period, th, dir: d}, DEFAULTS)}`}>${s.name}</a>` : s?.name ?? uic}</li>`;
  })}</ol>
</div>`)}</div>`);
```

<p class="muted small">${t.dataAsOf(meta)}</p>
