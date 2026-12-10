---
title: Methodik / How we measure
---

```js
import {t} from "./components/strings.js";
import {date} from "./components/format.js";
const meta = await FileAttachment("data/meta.json").json();
const lines = await FileAttachment("data/lines.json").json();
const M = meta.metrics;
const P = M.presets;
const IMPL = {early: M.implausible.early_s / 60, late: M.implausible.late_s / 3600};
const byMode = (m) => lines.filter((l) => l.mode === m).map((l) => l.line).join(", ");
// lines that run but never send real-time data (not lines that have not started yet)
const noDataLines = lines.filter((l) => l.scheduled && !l.has_data).map((l) => l.line);
const noData = (and) => noDataLines.join(` ${and} `);
document.title = t.pageTitle(t.methodologyTitle);
```

<!-- Both languages; the page language is shown (see components/lang.js). Keep the two in step. -->

<div data-lang="de">

# So messen wir

Diese Seite zeigt, wie pünktlich und zuverlässig die Trams und Busse der VBZ waren, und zwar nur mit offenen Daten.
Hier steht, was jede Zahl bedeutet, woher die Daten kommen, was wir weglassen und warum. Wenn etwas unklar ist oder
falsch aussieht, [melden Sie es bitte](https://github.com/infogrind/vbzstats/issues). Was wir zuletzt geändert
haben, steht unter [Was ist neu](./changelog).

## Woher die Daten kommen

- **Was tatsächlich geschah:** die *Ist-Daten v2* von [opentransportdata.swiss](https://opentransportdata.swiss), der
  Schweizer Open-Data-Plattform für den öffentlichen Verkehr. Sie veröffentlicht jeden Tag eine Datei mit jedem Halt
  jeder Fahrt in der Schweiz vom Vortag: die geplante Zeit, die tatsächliche Zeit und ob die Fahrt ausfiel. Die
  tatsächlichen Zeiten erfasst das Echtzeitsystem der VBZ (dasselbe, das die Abfahrtsanzeigen speist).
- **Was geplant war:** der offizielle Fahrplan (*GTFS*) von derselben Plattform. Wir brauchen ihn, um zu wissen,
  welche Fahrten hätten stattfinden sollen: Eine Fahrt ganz ohne Echtzeitdaten fehlt in der ersten Datei einfach.
- Wir verarbeiten jeden Tag am Morgen danach. Die Daten reichen zurzeit vom ${date(meta.first_day)} bis zum ${date(meta.last_day)}.

## Welche Linien

Wir erfassen das **Stadtnetz** der VBZ:

- **Trams:** ${byMode("tram")}.
- **Busse:** ${byMode("bus")}. Einige davon (61, 66, 89, 99) verlassen für ein paar Haltestellen die Stadt; wir zählen die ganze Linie, denn die Linie ist das, was Fahrgäste erleben.
- **Nachtbusse:** ${byMode("night")}. Das sind die Nachtlinien mit mindestens der Hälfte ihrer Haltestellen in Zürich.
- **Seilbahn Rigiblick (23).**

Nicht dabei sind die Regionalbusse der VBZ (dreistellige Nummern), die vor allem ausserhalb der Stadt fahren, und
die Nachtlinien, für die dasselbe gilt (N16, N30, N34, N36, N79, N91). Diese Liste ist von Hand festgelegt und wird
bei jedem Fahrplanwechsel im Dezember geprüft.

Zum Fahrplanwechsel am 13. Dezember 2026: Neu sind der Bus 43 und der Nachtbus N80. Der Bus 73 und der Nachtbus N8
fallen weg, und das Tram 12 fährt ab dann für die Verkehrsbetriebe Glattal (VBG), nicht mehr für die VBZ. Diese drei
Linien zeigen wir weiter, mit ihren Daten bis zum Wechsel.

${noDataLines.length === 1 ? `Die Linie ${noData("und")} liefert gar keine Echtzeitdaten. Sie ist aufgeführt, aber wir können sie nicht messen.` : `Die Linien ${noData("und")} liefern gar keine Echtzeitdaten. Sie sind aufgeführt, aber wir können sie nicht messen.`}

## Pünktlich

Eine Abfahrt ist **pünktlich** nach der **Definition der VBZ**, wenn sie **weniger als ${P.official.late_s / 60} Minuten
zu spät** und **höchstens ${P.official.early_s / 60} Minute zu früh** erfolgt. So definieren es die VBZ selbst; diese
Zahl steht deshalb überall auf der Seite im Vordergrund.

Der **strenge** Massstab (unter «Massstab» auf «Streng» stellen) zählt eine Abfahrt nur dann als pünktlich, wenn sie
**weniger als ${P.strict.late_s / 60} Minute zu spät** und **gar nicht zu früh** erfolgt. Das kommt näher an das heran,
was jemand mit einem knappen Anschluss erlebt.

- **Verspätung** ist die tatsächliche minus die geplante Zeit. Geplante Zeiten sind auf die Minute veröffentlicht
  (12:04), tatsächliche Zeiten auf die Sekunde (12:04:50). Wir messen wie die VBZ an der veröffentlichten Minute.
  «Pünktlich» kann deshalb bis zu einer Minute enthalten, die der Fahrplan nicht zeigt.
- Wir nehmen an jeder Haltestelle die **Abfahrt**, ausser an der **Endhaltestelle einer Fahrt: dort die Ankunft**,
  denn dort steigt niemand ein. **Eine zu frühe Ankunft an der Endhaltestelle gilt als pünktlich**, weil deswegen
  niemand das Fahrzeug verpasst.
- **Zu frühe Abfahrten** zählen wir zusätzlich separat: Ein Fahrzeug, das mehr als ${P.official.early_s / 60} Minute
  zu früh abfährt, ist für Fahrgäste schlimmer als ein verspätetes, weil sie es verpassen.
- Die **geplante Zeit** ist die Zeit im **veröffentlichten Fahrplan**, den auch die Fahrgäste sehen. Die
  Echtzeitdaten enthalten manchmal einen am selben Tag geänderten internen Plan; den verwenden wir nicht.
- Wir zählen nur **gemessene** Zeiten (siehe [Was wir messen konnten](#coverage)). Prognosen und Schätzungen
  verwenden wir nie.
- **Unglaubwürdige Zeiten** lassen wir weg: eine Abfahrt mehr als ${IMPL.early} Minuten zu früh oder eine Zeit mehr
  als ${IMPL.late} Stunden zu spät. Fast immer fuhr dann ein Fahrzeug eine andere Fahrt als die, unter der es
  gemeldet war. Die Fahrt zählt als gefahren, aber ihre Zeit nicht als gemessen. Das betrifft etwa 2 von 1000
  Abfahrten.
- **Zusatzfahrten**, die nicht im Fahrplan stehen (von der Leitstelle eingesetzt oder Halte auf einer Umleitung),
  zählen, wenn sie gemessen wurden: Es sind echte Abfahrten, die Fahrgäste nehmen konnten.

## Wie spät

Wir zeigen keine durchschnittliche Verspätung, weil einige sehr späte Fahrten verdecken würden, wie die meisten
Fahrten verliefen. Stattdessen zeigen wir den Anteil der Abfahrten in jeder Stufe: **zu früh** (mehr als
${P.official.early_s / 60} Minute zu früh), **pünktlich**, **verspätet** (${P.official.late_s / 60} bis
${P.official.very_late_s / 60} Minuten) und **stark verspätet** (${P.official.very_late_s / 60} Minuten oder mehr).
Beim strengen Massstab verschieben sich die Stufen mit seinen Grenzen.

## Ausgefallene Fahrten

Wir vergleichen jede Fahrt im Fahrplan mit den Echtzeitdaten:

- **Ausgefallen:** Die VBZ haben die ganze Fahrt als ausgefallen markiert. Das ist die Ausfallquote, die überall
  steht.
- **Teilweise gefahren oder teilweise erfasst:** Die Fahrt fand statt, aber nicht an ihrer ersten oder letzten
  Haltestelle. Das kann eine vorzeitige Wende sein oder ein Ausfall der Echtzeitdaten unterwegs. Die Daten erlauben
  nicht, die beiden zu unterscheiden; wir zeigen diese Zahl deshalb separat und zählen sie nicht als ausgefallen.
- **Keine Daten:** Die Fahrt steht im Fahrplan, fehlt aber ganz in den Echtzeitdaten. Sie kann ohne Markierung
  ausgefallen oder nicht erfasst worden sein. Wir zählen sie bei der Abdeckung, nicht als ausgefallen.
- Fahrten, bei denen in der Mitte ein Halt fehlt, gelten als gefahren: Manche Linien haben eine Haltestelle, die das
  Echtzeitsystem nie meldet.

## Zusätzliche Wartezeit

Auf Linien mit dichtem Takt schauen die Leute nicht auf den Fahrplan: Sie gehen zur Haltestelle und warten auf das
nächste Fahrzeug. Für sie zählen unregelmässige Abstände mehr als Pünktlichkeit. Sollte alle 6 Minuten ein Tram
kommen, kommen aber zwei zusammen und dann 12 Minuten keines, kann jedes davon «pünktlich» sein, und die Fahrgäste
warten trotzdem länger.

Die **zusätzliche Wartezeit** sagt, wie viele Sekunden jemand, der zu einem zufälligen Zeitpunkt an die Haltestelle
kommt, im Schnitt länger wartete, als der Fahrplan verspricht. Für jede Haltestelle, Linie und Richtung nehmen wir
die Abstände zwischen den Abfahrten (h):

- *Versprochene Wartezeit* = Σh² / (2 Σh) über die geplanten Abstände.
- *Tatsächliche Wartezeit* = dasselbe über die tatsächlichen Abstände.
- *Zusätzliche Wartezeit* = tatsächliche minus versprochene.

Regeln:

- Wir berechnen sie nur, wo eine Linie von einer Haltestelle in einer Richtung **mindestens
  ${M.high_frequency_min_departures}-mal pro Stunde** fährt (alle 10 Minuten oder öfter). Auf selteneren Linien
  richten sich die Leute nach dem Fahrplan, und die Pünktlichkeit ist das bessere Mass.
- **Ausgefallene Fahrten** zählen: Sie hinterlassen eine grössere Lücke, und genau das erleben die Fahrgäste.
- **Abfahrten, über die wir nichts wissen** (keine Echtzeitdaten oder nur eine Prognose), unterbrechen die
  Rechnung: Wir vergleichen nur die Strecken davor und danach, und zwar die geplanten und die tatsächlichen Abstände
  über genau dieselbe Zeit. Sonst sähe eine Lücke in den Daten aus wie ein ausgefallenes Tram. Ein Ausfall direkt
  neben einer solchen Lücke zählt deshalb nicht: Wie lange man dort wartete, hängt am unbekannten Fahrzeug.
- **Zusatzfahrten** zählen bei den tatsächlichen Abständen mit, wenn sie in einer solchen Strecke fuhren: Ein
  Ersatzfahrzeug verkürzt die Wartezeit wirklich.
- Abstände über ${M.max_headway_s / 60} Minuten (die Nachtpause) zählen nicht.
- Für eine einzelne Stunde kann die Zahl leicht unter null liegen, weil jeder Abstand der Stunde der späteren
  Abfahrt zugerechnet wird. Über einen ganzen Tag gleicht sich das aus.

## Wo Verspätung entsteht

Auf jeder Linienseite färbt die Karte jeden Abschnitt zwischen zwei Haltestellen nach der **Verspätung, die ein
Fahrzeug dort im Schnitt aufbaute**: die Verspätung bei der Abfahrt an der nächsten Haltestelle minus die Verspätung
bei der Abfahrt an dieser. Rote Abschnitte bauen Verspätung auf, blaue holen etwas auf. Der Aufenthalt an der
nächsten Haltestelle ist eingerechnet.

Die Verspätung, die ein Fahrzeug schon bei der Abfahrt an seiner ersten Haltestelle hat, zählt für keinen Abschnitt.
Ein Abschnitt erscheint nur, wenn im gewählten Zeitraum mindestens 20 Fahrten darauf gemessen wurden.

## Geplante Fahrzeit

Jede Linienseite zeigt auch die **geplante** Zeit von der ersten bis zur letzten Haltestelle. Wird sie langsam länger,
bauen die VBZ Reserve in den Fahrplan ein: Die Pünktlichkeit steigt dann, ohne dass die Trams oder Busse schneller
werden. Wir zeigen sie, damit das sichtbar wird.

Damit wir Gleiches mit Gleichem vergleichen, folgen wir pro Richtung einer Strecke: der von der ersten zur letzten
Haltestelle, die im letzten Jahr die meisten Fahrten fuhren. Kürzere Fahrten (ins oder aus dem Depot, oder wenn eine
Linie wegen Bauarbeiten geteilt wird) zählen nicht, denn sie liessen den Durchschnitt sinken, obwohl der Fahrplan
nicht schneller wurde. Wochen, in denen weniger als 8 von 10 Fahrten die ganze Strecke fuhren, sind mit einem leeren
Kreis markiert; Wochen, in denen keine es tat, sind eine Lücke in der Linie.

## Ihre Abfahrt an einer Haltestelle

Jede Haltestelle hat pro Linie und Richtung eine Seite, die beantwortet: *«Wie oft war mein Tram um diese Zeit
pünktlich?»*

- Eine **Abfahrt** ist eine geplante Zeit im Fahrplan, zum Beispiel 07:56 montags bis freitags. Wir suchen sie an
  jedem Tag des gewählten Zeitraums mit derselben Art von Tag: Montag bis Freitag, Samstag oder Sonntag. Feiertage
  zählen nach ihrem Wochentag.
- Eine Abfahrt ist **pünktlich** nach derselben Regel wie überall (Definition der VBZ oder streng).
- Eine **ausgefallene** Abfahrt zählt als Tag, an dem das Fahrzeug nicht pünktlich kam: Für Sie an der Haltestelle
  kam es nicht.
- Tage, an denen die Abfahrt stattfand, aber **keine gemessene Zeit** hat, fehlen, weil wir nicht sagen können, ob
  sie pünktlich war. Die Seite sagt, wie viele es waren.
- Gezeigt werden nur Abfahrten, die im Zeitraum an **mindestens 3 Tagen** geplant waren. So erscheint eine einmalige
  Zusatzfahrt oder eine kurze Fahrplanänderung nicht als regelmässige Abfahrt.
- An der Endhaltestelle einer Fahrt gibt es keine Abfahrt, also auch keine Seite für diese Linie und Richtung.
- Haltestellen und Linien erscheinen nur, wenn die Linie die Haltestelle im letzten Jahr an mindestens 30 Tagen
  bediente.

## Tageszeit

- **Stosszeiten:** Montag bis Freitag, 06:00–09:00 und 16:00–19:00. Feiertage an einem Werktag zählen als Werktage.
- **Nacht:** nach Mitternacht und vor 05:00.
- **Übrige Zeit:** alle anderen Zeiten, auch am Wochenende.
- Eine Fahrt zählt an jeder Haltestelle zur Stunde ihrer geplanten Abfahrt dort.
- Ein Betriebstag dauert über Mitternacht hinaus: Ein Nachtbus um 00:30 gehört zum Abend davor. Alle Zeiten sind
  Zürcher Zeit.

## Die Nächte der Zeitumstellung

Wenn im März und im Oktober die Uhren umgestellt werden, liegen die Fahrplandaten und der tatsächliche Nachtbetrieb
nach 02:00 eine Stunde auseinander: Der Fahrplan zählt die verstrichene Zeit, die Nachtbusse fahren nach der Uhr.
Gemessen an diesem Fahrplan sähen die letzten Nachtbusse aus, als wären sie ausgefallen.

Wir lassen deshalb **in diesen zwei Nächten alles nach 02:00 weg**, auch die Fahrten, die in diese Zeit hineinfahren.
Das betrifft nur das Nachtnetz, zweimal im Jahr für ein paar Stunden.

<h2 id="coverage">Was wir messen konnten</h2>

Nicht jeder geplante Halt lässt sich messen. Jede Seite sagt deshalb, auf wie viel des geplanten Angebots sie
beruht:

- **Gemessen:** Das Fahrzeug hielt, und das Echtzeitsystem der VBZ erfasste die Zeit.
- **Keine Echtzeitdaten:** Der Halt fehlt in der Echtzeitdatei.
- **Ausgefallen:** Der Halt war als ausgefallen markiert.
- **Nur Prognose:** Der Halt steht in der Datei, aber nur mit einer Prognose oder Schätzung, nicht mit einer
  gemessenen Zeit.

**Nachtbusse werden nur bis etwa 02:30 gemessen.** Danach enthalten die Echtzeitdaten der VBZ für das Nachtnetz nur
noch Prognosen, und nach 04:00 fehlen die meisten Fahrten ganz. Die Pünktlichkeit der Nachtlinien beschreibt deshalb
nur die erste Hälfte der Nacht, und ihre Abdeckung liegt bei etwa 40 %.

Abgesehen davon werden typischerweise etwa 97 % aller geplanten Halte gemessen. Bei einigen Buslinien liegt der
Wert deutlich unter 90 %: Ihre Zahlen sind unsicherer, und die Spalte «Gemessen» der Rangliste zeigt das.

## Was wir noch nicht wissen

- **Bekannte Störungen** (Bauarbeiten, Umleitungen, Veranstaltungen) sind auf den meisten Grafiken noch nicht
  markiert. Sie sind aber auch nicht versteckt: Sie zeigen sich in den Zahlen der Tage, an denen sie stattfanden. Die
  geplante Fahrzeit markiert die Wochen, in denen viele Fahrten nicht die ganze Strecke fuhren.
- **Der interne Fahrplan der VBZ** hat vielleicht geplante Zeiten in Sekunden statt in ganzen Minuten. Wenn die VBZ
  daran messen, können ihre offiziellen Zahlen von unseren abweichen.
- **Fahrgastzahlen** sind nicht Teil der offenen Daten. Jede Abfahrt zählt gleich, ob das Tram voll oder leer war.

## Quellcode und Daten

Alles ist offen: der Code, der die Daten herunterlädt und verarbeitet, die Definition jeder Zahl und die
verarbeiteten Daten selbst liegen auf [GitHub](https://github.com/infogrind/vbzstats). Die Definitionen stehen in
[`pipeline/metrics.py`](https://github.com/infogrind/vbzstats/blob/main/pipeline/metrics.py); diese Seite folgt ihnen.

</div>

<div data-lang="en">

# How we measure

This site shows how punctual and reliable VBZ's trams and buses were, using only open data. This page explains
what every number means, where the data comes from, what we leave out and why. If something here is unclear or
looks wrong, please [open an issue](https://github.com/infogrind/vbzstats/issues). What we changed recently is
listed under [What’s new](./changelog).

## Where the data comes from

- **What actually happened:** *Ist-Daten v2* from [opentransportdata.swiss](https://opentransportdata.swiss), the
  Swiss open-data platform for public transport. Every day it publishes one file with every stop of every trip in
  Switzerland the day before: the planned time, the actual time, and whether the trip was cancelled. VBZ's real-time
  system (the same one that feeds the departure boards) records the actual times.
- **What was planned:** the official timetable (*GTFS*) from the same platform. We need it to know which trips should
  have run, because a trip without any real-time data is simply missing from the first file.
- We process every day the morning after. The data currently covers ${date(meta.first_day)} to ${date(meta.last_day)}.

## Which lines

We cover VBZ's **city network**:

- **Trams:** ${byMode("tram")}.
- **Buses:** ${byMode("bus")}. A few of them (61, 66, 89, 99) leave the city for some stops; we count the whole line, since a line is what passengers experience.
- **Night buses:** ${byMode("night")}. These are the night lines with at least half of their stops in Zurich.
- **Funicular Rigiblick (23).**

We leave out VBZ's regional buses (three-digit numbers), which run mostly outside the city, and the night lines
that do (N16, N30, N34, N36, N79, N91). This list is fixed by hand and checked at every timetable change in December.

At the timetable change on 13 December 2026, bus 43 and night bus N80 are new. Bus 73 and night bus N8 end, and
tram 12 is run by Verkehrsbetriebe Glattal (VBG) instead of VBZ from then on. We keep showing these three lines,
with their data up to the change.

${noDataLines.length === 1 ? `Line ${noData("and")} has no real-time data at all. It is listed, but we cannot measure it.` : `Lines ${noData("and")} have no real-time data at all. They are listed, but we cannot measure them.`}

## On time

A departure is **on time** by **VBZ's own standard** if it leaves **less than ${P.official.late_s / 60} minutes late**
and **no more than ${P.official.early_s / 60} minute early**. That is the definition VBZ uses itself, so this is the
headline figure everywhere on the site.

The **strict** standard (switch "Standard" to "Strict") counts a departure as on time only if it leaves **less than
${P.strict.late_s / 60} minute late** and **not early at all**. That is closer to what a passenger with a tight
connection experiences.

- **Delay** is the actual time minus the planned time. Planned times are published to the minute (12:04), actual
  times to the second (12:04:50). We measure against the published minute, as VBZ does. So "on time" can include
  up to a minute that the timetable does not show.
- We use the **departure** at every stop except the **last stop of a trip, where we use the arrival**: nobody boards
  there. **Arriving early at the last stop counts as on time**, because it cannot make anyone miss the vehicle.
- **Early departures** are counted separately as well: a vehicle that leaves more than ${P.official.early_s / 60} minute
  early is worse for passengers than one that is late, because they miss it.
- The **planned time** is the time in the **published timetable**, the one passengers see. The real-time data
  sometimes carries an internal plan changed on the day; we do not use it.
- We count only **measured** times (see [What we could measure](#coverage-en)). Forecasts and estimates are never used.
- **Times that are not credible** are left out: a departure more than ${IMPL.early} minutes early, or any time more
  than ${IMPL.late} hours late. Almost always, a vehicle then ran a different trip from the one it was logged
  against. The trip counts as run, but its time does not count as measured. This affects about 2 in 1,000
  departures.
- **Extra trips** that are not in the timetable (added by the dispatchers, or stops served on a diversion) count when
  they were measured: they are real departures that passengers could take.

## How late

We do not show an average delay, because a few very late trips would hide how most trips went. Instead we show
the share of departures in each band: **early** (more than ${P.official.early_s / 60} minute early),
**on time**, **late** (${P.official.late_s / 60} to ${P.official.very_late_s / 60} minutes) and **very late**
(${P.official.very_late_s / 60} minutes or more). Under the strict standard the bands move with its thresholds.

## Cancelled trips

We compare every trip in the timetable with the real-time data:

- **Cancelled:** VBZ marked the whole trip as cancelled. This is the cancellation rate shown everywhere.
- **Partly run or partly recorded:** the trip ran, but not at its first or its last stop. That may be a short turn
  (the vehicle turned back early) or a loss of real-time data on the way. The data does not let us tell the two
  apart, so we report this as a separate figure and do not count it as cancelled.
- **No data:** the trip is in the timetable but not in the real-time data at all. It may have been cancelled
  without being marked, or not recorded. We count it under coverage, not as cancelled.
- Trips with one stop missing in the middle count as run: some lines have a stop that the real-time system never reports.

## Extra waiting time

On frequent lines, people do not look at the timetable: they go to the stop and wait for the next vehicle. For them,
irregular gaps matter more than punctuality. If trams are due every 6 minutes but two come together and then
none for 12 minutes, every one of them can be "on time" and passengers still wait longer.

The **extra wait** is how many seconds longer a passenger who turns up at a random moment waited on average than
the timetable promises. For each stop, line and direction, we take the gaps between departures (h):

- *Promised wait* = Σh² / (2 Σh) over the scheduled gaps.
- *Actual wait* = the same over the actual gaps.
- *Extra wait* = actual minus promised.

Rules:

- We only compute it where a line runs **at least ${M.high_frequency_min_departures} times an hour** from a stop in one
  direction (every 10 minutes or more often). On less frequent lines, people plan around the timetable, and punctuality
  is the better measure.
- **Cancelled trips** count: they leave a bigger gap, which is exactly what passengers experience.
- **Departures we know nothing about** (no real-time data, or only a forecast) break the calculation: we compare
  only the stretches before and after, and the promised and actual gaps over exactly the same time. Otherwise a gap
  in the data would look like a cancelled tram. A cancellation right next to such a gap therefore does not count:
  how long people waited there depends on the vehicle we know nothing about.
- **Extra trips** count towards the actual gaps when they ran inside such a stretch: a replacement vehicle really
  does shorten the wait.
- Gaps longer than ${M.max_headway_s / 60} minutes (the night break) are ignored.
- For a single hour the figure can be slightly below zero, because each gap counts towards the hour of the later
  departure. Over a whole day this evens out.

## Where delay builds up

On each line page, the map colours every section between two stops by the **delay a vehicle gained there on
average**: the delay when leaving the next stop minus the delay when leaving this one. Red sections add delay;
blue sections make some of it up. This includes the time spent at the next stop.

The delay a vehicle already has when it leaves its first stop is not counted for any section. A section is shown
only if at least 20 trips were measured on it in the selected period.

## Scheduled running time

Each line page also shows the **scheduled** time from the first to the last stop. If that slowly grows, VBZ is adding
slack to the timetable: punctuality then improves without the trams or buses getting any faster. We show it so that
this is visible.

To compare like with like, we follow one route per direction: the one from first to last stop that most trips ran
in the past year. Shorter trips (to or from the depot, or when a line is split during construction) are left out,
because they would make the average drop although the timetable did not get faster. Weeks in which fewer than
8 in 10 trips ran the whole route are marked with a hollow dot; weeks in which none did are a gap in the line.

## Your departure from a stop

Each stop has a page per line and direction that answers: *"How often was my tram at around this time on time?"*

- One **departure** is one scheduled time in the timetable, for example 07:56 on weekdays. We look it up on every
  day of the selected period that has the same type of day: Monday to Friday, Saturdays or Sundays. Public holidays
  are counted by their weekday.
- A departure counts as **on time** under the same rule as everywhere else (VBZ's own, or the strict one).
- A **cancelled** departure counts as a day the vehicle did not come on time: for you at the stop, it did not come.
- Days on which the departure ran but **has no measured time** are left out, because we cannot tell whether it
  was on time. The page says how many these were.
- Only departures that were scheduled on **at least 3 days** of the period are shown, so a one-off extra trip
  or a short timetable change does not appear as a regular departure.
- The last stop of a trip has no departure, so it has no page for that line and direction.
- Stops and lines appear only if the line served the stop on at least 30 days of the past year.

## Time of day

- **Rush hours:** Monday to Friday, 06:00–09:00 and 16:00–19:00. Public holidays that fall on a weekday count as weekdays.
- **Night:** after midnight and before 05:00.
- **Off-peak:** all other times, including weekends.
- A trip counts towards the hour of its planned departure from each stop.
- An operating day runs past midnight: a night bus at 00:30 belongs to the evening before. All times are Zurich time.

## The clock-change nights

When the clocks change in March and October, the timetable data and the real night service disagree by an hour
after 02:00: the timetable counts elapsed time, while the night buses run by the clock. Measured against that
timetable, the last night buses would look cancelled.

We therefore leave out **everything after 02:00 on those two nights**, and the trips that run into that time.
That affects only the night network, for a few hours twice a year.

<h2 id="coverage-en">What we could measure</h2>

Not every planned stop can be measured. Every page therefore says how much of the scheduled service it is based on:

- **Measured:** the vehicle stopped there and VBZ's real-time system recorded the time.
- **No real-time data:** the stop is missing from the real-time file.
- **Cancelled:** the stop was marked cancelled.
- **Forecast only:** the stop is in the file, but only with a forecast or an estimate, not a measured time.

**Night buses are measured only until about 02:30.** After that, VBZ's real-time data for the night network holds
only forecasts, and after 04:00 most trips are missing from it altogether. The punctuality of night lines
therefore describes the first half of the night only, and their coverage is around 40%.

Apart from that, typically about 97% of all scheduled stops are measured. For some bus lines it is well below 90%: their figures are
less certain, and the "Measured" column of the ranking shows it.

## What we do not know yet

- **Known disruptions** (construction work, diversions, events) are not marked on most charts yet. They are not
  hidden either: they show up in the figures of the days they happened. The scheduled running time marks the weeks
  in which many trips did not run the whole route.
- **VBZ's internal timetable** may have planned times in seconds rather than whole minutes. If VBZ measures against
  those, its official figures can differ from ours.
- **Passenger numbers** are not part of the open data. Every departure counts the same, whether the tram was full or empty.

## Source code and data

Everything is open: the code that downloads and processes the data, the definitions of every figure, and the
processed data itself are on [GitHub](https://github.com/infogrind/vbzstats). The definitions live in
[`pipeline/metrics.py`](https://github.com/infogrind/vbzstats/blob/main/pipeline/metrics.py); this page follows them.

</div>
