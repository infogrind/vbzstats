---
title: Was ist neu / What's new
---

```js
import {t} from "./components/strings.js";
document.title = t.pageTitle(t.changelogTitle);
```

<!-- Both languages; the page language is shown (see components/lang.js). Keep the two in step.
     Add an entry for every change a visitor can notice: a fix, a new feature, a changed rule, recalculated figures.
     Newest first. Tags: Neu/New, Verbessert/Improved, Korrigiert/Fixed, Daten/Data. -->

<div data-lang="de">

# Was ist neu

Wir verbessern diese Seite laufend. Hier steht, was sich geändert hat, auch wenn wir einen Fehler korrigiert haben.
Wie jede Zahl genau berechnet wird, steht unter [So messen wir](./methodology). Fehler oder Wünsche bitte
[hier melden](https://github.com/infogrind/vbzstats/issues).

## 10. Dezember 2026

- **Korrigiert:** Verspätungen messen wir jetzt am **veröffentlichten Fahrplan**, den auch die Fahrgäste sehen.
  Vorher nahmen wir die geplante Zeit aus den Echtzeitdaten. Diese enthalten manchmal einen am selben Tag geänderten
  internen Plan.
- **Korrigiert:** **Unglaubwürdige Zeiten** zählen nicht mehr: eine Abfahrt mehr als 5 Minuten zu früh oder eine
  Zeit mehr als 2 Stunden zu spät. Fast immer war ein Fahrzeug unter der falschen Fahrt gemeldet. Dadurch halbiert
  sich der Anteil zu früher Abfahrten etwa, und auf der Tramlinie 8 verschwinden Abschnitte, auf denen die Trams
  angeblich Minuten aufholten.
- **Korrigiert:** Die **zusätzliche Wartezeit** konnte an manchen Tagen unter null fallen, also kürzer als
  versprochen erscheinen. Grund: Bei Lücken in den Echtzeitdaten verglichen wir die geplanten und die tatsächlichen
  Abstände nicht über dieselbe Zeit. Jetzt vergleichen wir sie immer über genau dieselben Zeitspannen.
- **Daten:** Die Zahlen der letzten 12 Monate wurden mit diesen Regeln neu berechnet. Einzelne Werte können sich
  deshalb leicht von früher gezeigten unterscheiden.
- **Verbessert:** Verpasst die tägliche Aktualisierung einen Tag, holt sie ihn jetzt in den folgenden Tagen
  automatisch nach.

## 8. Dezember 2026

- **Korrigiert:** Linien, die am Wochenende eine andere Strecke fahren (zum Beispiel Bus 64, Tram 8 am Sonntag),
  zeigten manchmal die falsche Richtung oder Haltestellenliste. Wir nehmen diese jetzt aus der ganzen letzten Woche
  statt aus einem einzelnen Tag.
- **Korrigiert:** Auf der Haltestellenseite gehören Abfahrten kurz nach Mitternacht jetzt zum Betriebstag davor, wie
  im Fahrplan (bei Nachtlinien bis 6 Uhr).
- **Korrigiert:** Ohne Echtzeitdaten zeigen wir nicht mehr «0 % ausgefallen», sondern dass wir es nicht wissen.
  Linien ohne Zahlen stehen in der Rangliste jetzt zuunterst.

## 6. Dezember 2026

- **Neu:** Die Seite gibt es auch auf **Englisch**.
- **Neu:** Vorbereitet auf den **Fahrplanwechsel vom 13. Dezember 2026**: die neuen Linien 43 und N80; die Tramlinie
  12 betreiben ab dann die VBG, sie ist deshalb nicht mehr dabei; Bus 73 und N8 werden eingestellt.
- **Verbessert:** Besser zugänglich: stärkere Kontraste und Grafiken, die Bildschirmleser beschreiben können.
- **Verbessert:** Die Seiten laden schneller; beim ersten Aufruf werden weniger als 1 MB Daten geladen.
- **Verbessert:** Die geplante Fahrzeit einer Linie zählt nur noch Fahrten über die ganze übliche Strecke, nicht
  verkürzte Fahrten.

## 5. Dezember 2026

- **Neu:** Erste Version der Seite: Übersicht aller Linien, eine Seite pro Linie, die Haltestellenseite («Ihr Tram
  von dieser Haltestelle») und die Erklärung, wie wir messen.

</div>

<div data-lang="en">

# What's new

We keep improving this site. This page lists what has changed, including when we fixed a mistake. How every figure
is calculated is explained in [How we measure](./methodology). Please [report mistakes or
wishes here](https://github.com/infogrind/vbzstats/issues).

## 10 December 2026

- **Fixed:** delay is now measured against the **published timetable**, the one passengers see. Before, we took the
  planned time from the real-time data, which sometimes carries an internal plan changed on the day.
- **Fixed:** **times that are not credible** no longer count: a departure more than 5 minutes early, or any time more
  than 2 hours late. Almost always, a vehicle had been logged against the wrong trip. This roughly halves the share of
  early departures, and sections of tram 8 where trams seemed to make up minutes disappear.
- **Fixed:** the **extra waiting time** could drop below zero on some days, as if people waited less than promised.
  The reason: where the real-time data had gaps, we did not compare the promised and the actual gaps over the same
  time. Now we always compare them over exactly the same stretches.
- **Data:** the figures for the last 12 months were recalculated with these rules, so some may differ slightly from
  what was shown before.
- **Improved:** if the daily update misses a day, it now catches up automatically over the following days.

## 8 December 2026

- **Fixed:** lines that take a different route at weekends (for example bus 64, or tram 8 on Sundays) sometimes showed
  the wrong direction or stop list. We now take these from the whole last week instead of a single day.
- **Fixed:** on the stop page, departures just after midnight now belong to the previous operating day, as in the
  timetable (until 6 am for night lines).
- **Fixed:** without real-time data we no longer show "0% cancelled", but that we do not know. Lines without figures
  are now listed last in the ranking.

## 6 December 2026

- **New:** the site is now also in **English**.
- **New:** ready for the **timetable change of 13 December 2026**: the new lines 43 and N80; tram 12 is run by VBG from
  then on and drops out; bus 73 and N8 are discontinued.
- **Improved:** more accessible: stronger contrast, and charts that screen readers can describe.
- **Improved:** pages load faster; the first visit loads less than 1 MB of data.
- **Improved:** a line's scheduled running time now counts only trips over the whole regular route, not shortened
  ones.

## 5 December 2026

- **New:** first version of the site: an overview of all lines, a page per line, the stop page ("your tram from this
  stop") and the explanation of how we measure.

</div>
