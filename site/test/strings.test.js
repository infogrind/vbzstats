// Both languages have the same texts, and the shares read naturally in each.
// (In Node there is no page, so numbers are formatted the German way: the default language.)
import assert from "node:assert/strict";
import {test} from "node:test";
import {STRINGS} from "../src/components/strings.js";

function shape(o) {
  return Object.fromEntries(
    Object.entries(o).map(([k, v]) => [k, Array.isArray(v) ? `array ${v.length}` : v && typeof v === "object" ? shape(v) : typeof v])
  );
}

test("German and English have the same keys, of the same kind", () => {
  assert.deepEqual(shape(STRINGS.de), shape(STRINGS.en));
});

test("shares read naturally", () => {
  const {de, en} = STRINGS;
  assert.equal(en.veryLateExplain({veryLate: 0.125}), "1 in 8 departures were 5 minutes late or more.");
  assert.equal(en.veryLateExplain({veryLate: 0}), "No departures were 5 minutes late or more.");
  assert.match(en.veryLateExplain({veryLate: 0.62}), /^62\s?% of departures were/);
  assert.equal(de.veryLateExplain({veryLate: 0.125}), "Bei 1 von 8 Abfahrten betrug die Verspätung 5 Minuten oder mehr.");
  assert.equal(de.veryLateExplain({veryLate: 0}), "Bei keiner der Abfahrten betrug die Verspätung 5 Minuten oder mehr.");
  assert.match(de.cancelledExplain({cancelled: 0.04, partial: 0.006}), /^Ausgefallen: 1 von 25 geplanten Fahrten\. Weitere 0\.6\s?% fuhren/);
});

test("the stop verdict in both languages", () => {
  const line = {line: "7", mode: "tram"};
  const s = {minute: 476, onTime: 19, known: 22, share: 19 / 22};
  assert.match(STRINGS.en.stopVerdict(line, "Paradeplatz", "Wollishoferplatz", s, "weekday"), /^Your tram 7 from Paradeplatz to Wollishoferplatz at 07:56 on weekdays was on time on 19 of 22 days \(86\s?%\)\.$/);
  assert.match(STRINGS.de.stopVerdict(line, "Paradeplatz", "Wollishoferplatz", s, "weekday"), /^Ihr Tram 7 ab Paradeplatz Richtung Wollishoferplatz um 07:56 montags bis freitags war an 19 von 22 Tagen pünktlich \(86\s?%\)\.$/);
  assert.equal(STRINGS.de.stopVerdictDetail({veryLate: 1, cancelled: 2, unknown: 0}), "an einem Tag 5 Minuten oder mehr zu spät, an 2 Tagen ausgefallen");
});
