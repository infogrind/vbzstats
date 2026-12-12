---
title: How reliable is VBZ?
---

```js
import {t} from "./components/strings.js";
import {pct, seconds, date} from "./components/format.js";
import {fromColumns, sum, figures, inBand, seriesBy, weekStart} from "./components/metrics.js";
import {param, dateParam, syncUrl, query, periodRange, spanDays, DEFAULTS} from "./components/state.js";
import {distributionBar, sparkline, trendChart} from "./components/charts.js";
```

```js
const meta = await FileAttachment("data/meta.json").json();
const lines = await FileAttachment("data/lines.json").json();
const M = meta.metrics;
document.title = t.pageTitle();
// The last 30 days by day, and the 12-month view by whole week (plus the days at its edges); the full year by
// day only for a custom period. See pipeline/site_data.py.
const recent = fromColumns(await FileAttachment("data/home/recent.json").json(), meta.first_day);
const loadWeeks = once(async () => fromColumns(await FileAttachment("data/home/weeks.json").json(), meta.first_day));
const loadDays = once(async () => fromColumns(await FileAttachment("data/home/days.json").json(), meta.first_day));
function once(f) {
  let p;
  return () => (p ??= f());
}
```

# ${t.siteTitle}

<p class="lead">${t.siteIntro}</p>

```js
const stopIndex = await FileAttachment("data/stop-index.json").json();
const norm = (x) => x.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const stopList = stopIndex.map(([uic, name, lines]) => ({uic, name, lines, key: norm(name)}));
const stopQuery = view(Inputs.text({label: t.findStop, placeholder: t.stopPlaceholder, type: "search", width: 320}));
```

```js
const words = norm(stopQuery).split(/\s+/).filter(Boolean);
const found = words.length ? stopList.filter((s) => words.every((w) => s.key.includes(w))).slice(0, 12) : [];
if (words.length) display(html`<div class="stop-search">${found.length
      ? html`<ul>${found.map((s) => html`<li><a href=${`./stops/${s.uic}/`}>${s.name}</a> <span class="muted small">${s.lines.join(" · ")}</span></li>`)}</ul>`
      : html`<p class="muted">${t.noStopFound}</p>`}</div>`);
```

```js
const periodInput = Inputs.radio(Object.keys(t.periods), {label: t.period, format: (k) => t.periods[k], value: param("period", Object.keys(t.periods), DEFAULTS.period)});
const bandInput = Inputs.radio(Object.keys(t.bands), {label: t.band, format: (k) => t.bands[k], value: param("band", Object.keys(t.bands), DEFAULTS.band)});
const thInput = Inputs.radio(Object.keys(t.thresholds), {label: t.threshold, format: (k) => t.thresholds[k], value: param("th", Object.keys(t.thresholds), DEFAULTS.th)});
display(html`<div class="controls">${periodInput}${bandInput}${thInput}</div>`);
const period = Generators.input(periodInput);
const band = Generators.input(bandInput);
const th = Generators.input(thInput);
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
const state = {period, from: period === "custom" ? from : null, to: period === "custom" ? to : null, band, th};
syncUrl({...state, mode, sort}, DEFAULTS);
const [weeksFrom, weeksTo] = meta.home.weeks;
const source =
  period === "custom" ? await loadDays()
  : period === "12m" ? [...(await loadWeeks()), ...recent.filter((r) => r.day < weeksFrom || r.day > weeksTo)]
  : recent;
const rows = source.filter((r) => r.day >= from && r.day <= to).filter(inBand(band));
const city = figures(sum(rows, M.buckets), M, preset);
const weekly = spanDays(from, to) > 45;
```

<p class="muted small">${t.bandHelp} ${t.thresholdHelp(M.presets)}</p>

<div class="verdict">${city.measured ? t.verdict(city, preset, t.periodLabel(period, from, to)) : t.noMeasurements}</div>

<div class="grid grid-cols-4 tiles">
  <div class="card tile"><h2>${t.onTime}</h2><div class="big">${pct(city.onTime)}</div><p>${t.onTimeExplain(city, preset)}</p></div>
  <div class="card tile"><h2>${t.veryLate}</h2><div class="big">${pct(city.veryLate, 1)}</div><p>${t.veryLateExplain(city)}</p></div>
  <div class="card tile"><h2>${t.cancelled}</h2><div class="big">${pct(city.cancelled, 1)}</div><p>${t.cancelledExplain(city)}</p></div>
  <div class="card tile"><h2>${t.extraWait}</h2><div class="big">${seconds(city.ewt)}</div><p>${t.ewtExplain(city)}</p></div>
</div>

<div class="card">
  <h2>${t.distribution}</h2>
  <p class="muted small">${t.distributionNote}</p>
  ${distributionBar(city, preset)}
</div>

<div class="card coverage-note">
  <h2>${t.coverageTitle}</h2>
  <p>${t.coverage(city)} ${html`<a href=${`./methodology#${t.coverageAnchor}`}>${t.moreAboutData}</a>`}.</p>
</div>

```js
const dayPoints = seriesBy(rows, (r) => (weekly ? weekStart(r.day) : r.day), M, preset)
  .filter(([, f]) => f.measured > 0)
  .map(([k, f]) => ({date: new Date(k), label: weekly ? t.weekOf(k) : date(k), value: f.onTime, measured: f.measured}));
```

<div class="card">
  <h2>${t.cityTrend}</h2>
  <p class="muted small">${weekly ? t.weeklyNote : t.dailyNote}</p>
  ${resize((width) => trendChart(dayPoints, {width, weekly}))}
</div>

## ${t.ranking}

```js
const modeInput = Inputs.radio(Object.keys(t.modes), {label: t.mode, format: (k) => t.modes[k], value: param("mode", Object.keys(t.modes), DEFAULTS.mode)});
const sortInput = Inputs.select(Object.keys(t.sorts), {label: t.sortBy, format: (k) => t.sorts[k], value: param("sort", Object.keys(t.sorts), DEFAULTS.sort)});
display(html`<div class="controls">${modeInput}${sortInput}</div>`);
const mode = Generators.input(modeInput);
const sort = Generators.input(sortInput);
```

```js
const byLine = d3.group(rows, (r) => r.line);
const ranked = lines
  .filter((l) => mode === "all" || l.mode === mode)
  .map((l) => {
    const rs = byLine.get(l.line) ?? [];
    const f = figures(sum(rs, M.buckets), M, preset);
    const spark = seriesBy(rs, (r) => (weekly ? weekStart(r.day) : r.day), M, preset)
      .filter(([, g]) => g.measured >= 20)
      .map(([k, g]) => ({date: new Date(k), value: g.onTime}));
    return {...l, f, spark};
  });
// best first; lines without a figure (no data, or no frequent service) always last
const by = (key, sign) => (a, b) =>
  (a.f[key] == null) - (b.f[key] == null) || (a.f[key] == null ? 0 : sign * (a.f[key] - b.f[key]));
const order = {onTime: by("onTime", -1), cancelled: by("cancelled", 1), ewt: by("ewt", 1), line: () => 0}[sort];
ranked.sort(order);
const sparkDomain = [Math.min(0.5, d3.min(ranked.flatMap((l) => l.spark), (d) => d.value) ?? 0.5), 1];
const link = (l) => `./lines/${encodeURIComponent(l.line)}${query(state, DEFAULTS)}`;
```

<p class="muted small">${t.rankingNote}</p>

<div class="table-wrap">
<table class="ranking">
<thead><tr>
  <th>${t.lineHeader}</th><th class="num">${t.onTime}</th><th>${t.trend}</th><th class="num">${t.veryLate}</th>
  <th class="num">${t.cancelled}</th><th class="num">${t.extraWait}</th><th class="num">${t.measured}</th>
</tr></thead>
<tbody>${ranked.map((l) => l.f.measured
  ? html`<tr>
      <td><a class="badge ${l.mode}" href=${link(l)}>${l.line}</a></td>
      <td class="num"><span class="bar" style=${{"--v": l.f.onTime}}></span>${pct(l.f.onTime)}</td>
      <td>${sparkline(l.spark, sparkDomain)}</td>
      <td class="num">${pct(l.f.veryLate, 1)}</td>
      <td class="num">${pct(l.f.cancelled, 1)}</td>
      <td class="num">${l.f.ewt == null ? "–" : seconds(l.f.ewt)}</td>
      <td class="num muted">${pct(l.f.measuredOfSched)}</td>
    </tr>`
  : html`<tr class="muted">
      <td><a class="badge ${l.mode}" href=${link(l)}>${l.line}</a></td>
      <td colspan="5">${!l.scheduled ? t.notStarted : l.has_data ? t.noMeasuredInPeriod : t.noData}</td>
      <td class="num">${pct(l.f.measuredOfSched ?? 0)}</td>
    </tr>`)}</tbody>
</table>
</div>

<p class="muted small">${t.measuredNote} ${t.dataAsOf(meta)}</p>
