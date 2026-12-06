// Number and date formatting for laypeople, in the page language (Swiss conventions in German: 1’234.5).
import {locale} from "./lang.js";

const percent = [0, 1, 2].map((d) => new Intl.NumberFormat(locale, {style: "percent", minimumFractionDigits: d, maximumFractionDigits: d}));
const integer = new Intl.NumberFormat(locale, {maximumFractionDigits: 0});
const decimal1 = new Intl.NumberFormat(locale, {minimumFractionDigits: 1, maximumFractionDigits: 1});

export function pct(x, digits = 0) {
  if (x == null || !isFinite(x)) return "–";
  return percent[digits].format(x);
}

export function num(n) {
  return n == null || !isFinite(n) ? "–" : integer.format(n);
}

export function num1(x) {
  return x == null || !isFinite(x) ? "–" : decimal1.format(x);
}

export function seconds(s) {
  if (s == null || !isFinite(s)) return "–";
  const sign = s < 0 ? "−" : "";
  const a = Math.abs(s);
  return a < 90 ? `${sign}${Math.round(a)} s` : `${sign}${decimal1.format(a / 60)} min`;
}

export function signedSeconds(s) {
  if (s == null || !isFinite(s)) return "–";
  return (s > 0 ? "+" : "") + seconds(s);
}

const longDate = new Intl.DateTimeFormat(locale, {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});
const shortDate = new Intl.DateTimeFormat(locale, {day: "numeric", month: "short", timeZone: "UTC"});
const monthYear = new Intl.DateTimeFormat(locale, {month: "short", year: "numeric", timeZone: "UTC"});
const monthOnly = new Intl.DateTimeFormat(locale, {month: "short", timeZone: "UTC"});

export function date(iso) {
  return longDate.format(new Date(iso + "T00:00:00Z"));
}

// Axis ticks for a time axis: day and month for short spans, months (with the year in January) for long ones.
export function dateTick(spanDays) {
  return (d) =>
    spanDays > 70 ? (d.getUTCMonth() === 0 ? monthYear : monthOnly).format(d) : shortDate.format(d);
}
