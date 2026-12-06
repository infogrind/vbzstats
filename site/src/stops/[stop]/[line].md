---
title: Line at stop
---

```js
import {t} from "../../components/strings.js";
import {pct} from "../../components/format.js";
import {departureRows, departureSlots, dayType, DAY_TYPES, clock} from "../../components/metrics.js";
import {param, dateParam, syncUrl, query, periodRange, DEFAULTS} from "../../components/state.js";
import {departuresChart} from "../../components/charts.js";
```

```js
const meta = await FileAttachment("../../data/meta.json").json();
const lines = await FileAttachment("../../data/lines.json").json();
const stop = await FileAttachment(`../../data/stops/${observable.params.stop}.json`).json();
const deps = departureRows(await FileAttachment(`../../data/departures/${observable.params.stop}/${observable.params.line}.json`).json(), meta.first_day);
const M = meta.metrics;
const line = lines.find((l) => l.line === observable.params.line);
const served = stop.lines.find((l) => l.line === line.line);
document.title = `${t.lineAtStop(line, stop.name)} – VBZ reliability`;
```

```js
display(html`<p><a href="./">← ${stop.name}</a> · <a href=${`../../lines/${encodeURIComponent(line.line)}`}>${t.lineTitle(line)}</a></p>`);
```

# <span class="badge big ${line.mode}">${line.line}</span> ${stop.name}

```js
if (line.mode === "night") display(html`<div class="card coverage-note"><p>${t.nightNote}</p></div>`);
```

```js
const now = new Date().toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit", timeZone: "Europe/Zurich"});
const todayType = dayType(new Date().toLocaleDateString("sv-SE", {timeZone: "Europe/Zurich"}));
const dirKeys = served.directions;
const periodInput = Inputs.radio(Object.keys(t.periods), {label: t.period, format: (k) => t.periods[k], value: param("period", Object.keys(t.periods), DEFAULTS.period)});
const thInput = Inputs.radio(Object.keys(t.thresholds), {label: t.threshold, format: (k) => t.thresholds[k], value: param("th", Object.keys(t.thresholds), DEFAULTS.th)});
const dirInput = Inputs.radio(dirKeys, {label: t.direction, format: (k) => t.towards(line.directions[k] ?? "?"), value: param("dir", dirKeys, dirKeys[0])});
const daysInput = Inputs.radio(DAY_TYPES, {label: t.days, format: (k) => t.dayTypes[k], value: param("days", DAY_TYPES, todayType)});
const atParam = param("at", null, null);
const atInput = Inputs.text({label: t.around, type: "time", value: atParam && /^\d\d:\d\d$/.test(atParam) ? atParam : now});
display(html`<div class="controls">${dirInput}${daysInput}${atInput}${periodInput}${thInput}</div>`);
const period = Generators.input(periodInput);
const th = Generators.input(thInput);
const dir = Generators.input(dirInput);
const days = Generators.input(daysInput);
const at = Generators.input(atInput);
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
syncUrl({period, from: period === "custom" ? from : null, to: period === "custom" ? to : null, th, dir, days, at}, DEFAULTS);
const rows = deps.filter((r) => r.day >= from && r.day <= to && String(r.direction_id) === dir && dayType(r.day) === days);
// regular departures only: scheduled on at least 3 days of the selection
const slots = departureSlots(rows, M, preset).filter((s) => s.days >= 3);
const [h, m] = (at || now).split(":").map(Number);
const atMinute = h * 60 + m + (h < 4 ? 24 * 60 : 0); // 00:30 belongs to the evening before
const nearest = slots.length ? slots.reduce((a, b) => (Math.abs(b.minute - atMinute) < Math.abs(a.minute - atMinute) ? b : a)) : null;
const span = [atMinute - 30, atMinute + 30];
const around = slots.filter((s) => s.minute >= span[0] && s.minute <= span[1]);
const cov = rows.reduce((c, r) => ({days: c.days + 1, measured: c.measured + (r.outcome === "measured"), cancelled: c.cancelled + (r.outcome === "cancelled"), unknown: c.unknown + (r.outcome === "unknown")}), {days: 0, measured: 0, cancelled: 0, unknown: 0});
const dirName = line.directions[dir] ?? "?";
```

<div class="verdict">${nearest && Math.abs(nearest.minute - atMinute) <= 30 && nearest.known
  ? html`${t.stopVerdict(line, stop.name, dirName, nearest, days)} <span class="muted">${t.stopVerdictDetail(nearest)}</span>`
  : html`${t.noDeparture}${slots.length ? html` <span class="muted">${t.runsBetween(slots[0].minute, slots[slots.length - 1].minute)}</span>` : ""}`}</div>

<p class="muted small">${t.stopRule} ${t.thresholdHelp(M.presets)}</p>

<div class="card">
  <h2>${t.departuresAround(clock(atMinute))}</h2>
  ${around.length ? html`<div class="table-wrap"><table class="ranking">
    <thead><tr>${t.depHeaders.map((x, i) => html`<th class=${i ? "num" : ""}>${x}</th>`)}</tr></thead>
    <tbody>${around.map((s) => html`<tr class=${s === nearest ? "current" : ""}>
      <td><b>${clock(s.minute)}</b></td>
      <td class="num"><span class="bar" style=${{"--v": s.share ?? 0}}></span>${s.known ? `${s.onTime} of ${s.known} (${pct(s.share)})` : "–"}</td>
      <td class="num">${s.days}</td>
      <td class="num">${s.veryLate}</td>
      <td class="num">${s.cancelled}</td>
      <td class="num muted">${s.unknown}</td>
    </tr>`)}</tbody>
  </table></div>` : html`<p class="muted">${t.noDeparture}</p>`}
</div>

<div class="card">
  <h2>${t.allDepartures}</h2>
  <p class="muted small">${t.allDeparturesNote}</p>
  ${slots.length ? resize((width) => departuresChart(slots, {width, highlight: span})) : html`<p class="muted">${t.noMeasurements}</p>`}
</div>

<div class="card coverage-note">
  <h2>${t.coverageTitle}</h2>
  <p>${cov.days ? t.stopCoverage(cov) : t.noMeasurements} <a href="../../methodology#coverage">More about the data</a>.</p>
</div>

<p class="muted small">${t.dataAsOf(meta)}</p>
