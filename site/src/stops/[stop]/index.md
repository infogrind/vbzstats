---
title: Stop
---

```js
import {t} from "../../components/strings.js";
import {query} from "../../components/state.js";
```

```js
const stops = await FileAttachment("../../data/stops.json").json();
const lines = await FileAttachment("../../data/lines.json").json();
const stop = stops[observable.params.stop];
const lineInfo = new Map(lines.map((l) => [l.line, l]));
document.title = `${stop.name} – VBZ reliability`;
// keep the period and standard of the page we came from
const keep = Object.fromEntries([...new URLSearchParams(location.search)].filter(([k]) => ["period", "from", "to", "th"].includes(k)));
```

<p><a href="../../">${t.allLines}</a></p>

# ${stop.name}

<p class="lead">${t.stopIntro}</p>

## ${t.linesAtStop}

```js
display(html`<ul class="stop-lines">${stop.lines.map((entry) => {
  const l = lineInfo.get(entry.line);
  return html`<li>
    <span class="badge ${l.mode}">${l.line}</span>
    ${entry.directions.map((d) => html`<a href=${`./${encodeURIComponent(l.line)}${query({...keep, dir: d}, {})}`}>${t.towards(l.directions[d] ?? "?")}</a>`)}
  </li>`;
})}</ul>`);
```
