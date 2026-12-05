// Number and date formatting for laypeople.

export function pct(x, digits = 0) {
  if (x == null || !isFinite(x)) return "–";
  return `${(x * 100).toFixed(digits)}%`;
}

// "1 in 8 departures" for small shares, "62% of departures" for large ones, "no departures" for none.
export function shareOf(x, noun) {
  if (x == null || !isFinite(x)) return `– of ${noun}`;
  if (x <= 0) return `no ${noun}`;
  const n = Math.round(1 / x);
  return x >= 0.3 || n <= 1 ? `${pct(x)} of ${noun}` : `1 in ${n} ${noun}`;
}

export function seconds(s) {
  if (s == null || !isFinite(s)) return "–";
  const sign = s < 0 ? "−" : "";
  const a = Math.abs(s);
  return a < 90 ? `${sign}${Math.round(a)} s` : `${sign}${(a / 60).toFixed(1)} min`;
}

export function signedSeconds(s) {
  if (s == null || !isFinite(s)) return "–";
  return (s > 0 ? "+" : "") + seconds(s);
}

const longDate = new Intl.DateTimeFormat("en-GB", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});

export function date(iso) {
  return longDate.format(new Date(iso + "T00:00:00Z"));
}

export function dateRange(from, to) {
  return `${date(from)} to ${date(to)}`;
}
