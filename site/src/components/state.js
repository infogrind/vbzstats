// Page state lives in the URL, so every view can be shared as a link.
import {lang, DEFAULT_LANG} from "./lang.js";

export function param(name, allowed, fallback) {
  const v = new URLSearchParams(location.search).get(name);
  return v != null && (!allowed || allowed.includes(v)) ? v : fallback;
}

export function dateParam(name, fallback, first, last) {
  const v = param(name, null, null);
  return v && /^\d{4}-\d{2}-\d{2}$/.test(v) && v >= first && v <= last ? v : fallback;
}

// Replace the URL's query with these values (defaults are left out to keep links short).
export function syncUrl(values, defaults = {}) {
  history.replaceState(null, "", location.pathname + query(values, defaults) + location.hash);
}

export function query(values, defaults = {}) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(values)) if (v != null && v !== "" && v !== defaults[k]) q.set(k, v);
  // every link and every synced URL carries the page language (German, the default, is left out)
  if (!("lang" in values) && lang !== DEFAULT_LANG) q.set("lang", lang);
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const DEFAULTS = {period: "30d", band: "all", th: "official", mode: "all", sort: "onTime", dir: "both"};

function addDays(iso, n) {
  const d = new Date(iso + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

// [from, to] (inclusive ISO days) of a period, ending on the last day with data.
export function periodRange(period, meta, from, to) {
  const last = meta.last_day;
  const days = {"7d": 7, "30d": 30, "12m": 365}[period];
  if (days) return [maxDay(addDays(last, 1 - days), meta.first_day), last];
  return [from ?? addDays(last, -29), to ?? last];
}

function maxDay(a, b) {
  return a > b ? a : b;
}

export function spanDays(from, to) {
  return Math.round((new Date(to) - new Date(from)) / 864e5) + 1;
}
