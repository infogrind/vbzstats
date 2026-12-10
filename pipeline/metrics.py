"""Metric definitions. The methodology page mirrors this file; change both together.

Everything starts from stop events (one scheduled stop of one trip), built in pipeline/events.py.
The pipeline stores additive counts and sums (pipeline/aggregate.py), so every metric below can be
computed for any period, line, stop or time band by summing first and dividing last.

Reference time of an event
    The departure, except at the last stop of a trip, where it is the arrival.
    The first stop's arrival and the last stop's departure do not exist.

Delay
    actual reference time - published planned minute, in seconds (data-notes §4: planned times are whole
    minutes, so a delay carries up to a minute of rounding; VBZ measures against the same minute).
    The planned time is the published timetable (GTFS), the one passengers see. Ist-Daten's own planned
    time is used only for extra trips, which have no GTFS time: on scheduled trips it is sometimes broken
    (frozen at one later minute for the rest of a trip during disruptions; data-notes §10).
    At the last stop only lateness counts: an early arrival at the terminus does no harm and counts as 0.

Measured
    The trip ran at that stop (present in Ist-Daten, not flagged cancelled) and the reference time has
    status REAL. Forecast (PROGNOSE), estimated (GESCHAETZT) and unknown times are never used for
    punctuality; they show up in coverage as "present but not measured".
    Not credible, and so not measured either: a departure more than IMPLAUSIBLE_EARLY_S early, or any time
    more than IMPLAUSIBLE_LATE_S late. These are almost always a vehicle running in another trip's slot
    during a disruption, or a glitch, not a passenger-facing early or late departure.

Punctuality (VBZ's own definition = the OFFICIAL preset)
    On time: less than 2 min late and not more than 1 min early (-60 s <= delay < 120 s).
    Share of measured events. The STRICT preset: less than 1 min late, not early at all.

Early departures
    Departures more than `early_s` early, as a share of measured departures (last-stop arrivals excluded).

Delay distribution
    Shares of measured events that were early / on time / late (late_s to 5 min) / very late (5 min or more).

Cancellations (per scheduled trip, from GTFS)
    cancelled  : Ist-Daten has the trip, and every one of its stops is flagged cancelled.
    partial    : "partly not run or not recorded": the trip ran at some stops, but not at its first or
                 its last stop (short turn, late start, or real-time data lost on the way; data-notes §6).
    no_data    : Ist-Daten has no row of the trip at all (cancelled or not recorded: we cannot tell).
    ran        : everything else, including trips with a few stops missing in the middle.
    Headline cancellation rate = cancelled / scheduled. `partial` and `no_data` are reported separately.

Excess wait time (EWT), high-frequency service only
    Per stop, line and direction, the departures in time order give headways h (seconds between two
    departures). SWT = sum(h^2) / (2 sum(h)) from the scheduled times, AWT the same from the actual
    times, EWT = AWT - SWT: the extra minutes a passenger turning up at random waited on average.
    - A cell (stop, line, direction, hour of the day) is high-frequency if it has at least 6 scheduled
      departures (headway 10 min or less). Only such cells contribute.
    - Cancelled trips are missing from the actual series and so widen its headways.
    - Departures whose fate we do not know (no data, or not measured) cut the day into segments, and both
      series cover exactly the same segments, so missing real-time data does not look like a cancellation.
      A cancelled departure at either end of a segment is dropped (the wait across it depends on a vehicle
      we know nothing about). Details: aggregate._headways.
    - Measured extra trips inside a segment count in the actual series (a replacement vehicle shortens the wait).
    - Scheduled gaps over 60 min (overnight breaks) end a segment.
    - Each headway counts towards the hour of its later departure, so a single hour can show a slightly
      negative EWT; over a day the two series cover the same time and this evens out.

Delay added per section
    For consecutive stops n -> n+1 of a scheduled trip, both measured: delay(n+1) - delay(n), using the raw
    delay (the last stop's early arrival is not set to 0 here). The delay a trip already has when it leaves
    its first stop is not "added" by any section; it is reported separately (first-stop delay).

Coverage
    Scheduled events (GTFS) -> present in Ist-Daten -> ran (not cancelled) -> measured (REAL).
    Unplanned events (extra trips, diversions) are counted separately.

Schedule padding watch
    Scheduled end-to-end running time (last stop arrival - first stop departure) of each scheduled trip.

Time of day
    `hour` is the wall-clock hour (Europe/Zurich) of the scheduled reference time, counted from the start of
    the operating day: 00:30 after midnight on a trip of the previous day is hour 24.
    Bands: night (before 05:00, or after midnight = hour >= 24), peak_am (06-09), peak_pm (16-19),
    offpeak (the rest). The site treats peaks as weekday-only; that is a view choice, the band is stored as is.

DST
    Events whose planned or actual time falls in the repeated hour of the autumn clock change
    (02:00-02:59, Europe/Zurich) are left out of every event metric (data-notes §9.2).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

# Histogram of the punctuality delay (seconds). Every threshold preset must sit on these edges, so that
# the stored counts can be re-read under any preset without going back to the events.
EDGES = (-60, 0, 60, 120, 300)
BUCKETS = ("d_lt_m60", "d_m60_0", "d_0_60", "d_60_120", "d_120_300", "d_ge_300")

# A measured time this far off the timetable is not credible (see "Measured" above).
IMPLAUSIBLE_EARLY_S = 300  # departures only: arriving early at the last stop is normal
IMPLAUSIBLE_LATE_S = 2 * 3600

HIGH_FREQUENCY_MIN_DEPARTURES = 6  # per hour, at one stop, one line, one direction (headway <= 10 min)
MAX_HEADWAY_S = 3600

BANDS = ("night", "peak_am", "peak_pm", "offpeak")


@dataclass(frozen=True)
class Thresholds:
    name: str
    early_s: int  # a departure more than this many seconds early is "early", not on time
    late_s: int  # on time if less than this many seconds late
    very_late_s: int = 300

    def __post_init__(self) -> None:
        for edge in (-self.early_s, self.late_s, self.very_late_s):
            if edge not in EDGES:
                raise ValueError(f"{self.name}: threshold {edge} s is not a histogram edge {EDGES}")
        if not -self.early_s < self.late_s < self.very_late_s:
            raise ValueError(f"{self.name}: thresholds out of order")


OFFICIAL = Thresholds("official", early_s=60, late_s=120)
STRICT = Thresholds("strict", early_s=0, late_s=60)
PRESETS = {t.name: t for t in (OFFICIAL, STRICT)}


def bucket_sql(delay: str) -> str:
    """SQL: the histogram bucket index (0..5) of a punctuality delay in seconds."""
    cases = " ".join(f"WHEN {delay} < {e} THEN {i}" for i, e in enumerate(EDGES))
    return f"CASE {cases} ELSE {len(EDGES)} END"


def _bucket_range(lo: float, hi: float) -> list[str]:
    """Bucket names covering [lo, hi)."""
    bounds = (float("-inf"), *EDGES, float("inf"))
    return [name for name, a, b in zip(BUCKETS, bounds[:-1], bounds[1:], strict=True) if a >= lo and b <= hi]


def delay_shares(counts: Mapping[str, float], th: Thresholds = OFFICIAL) -> dict[str, float | None]:
    """Punctuality figures from summed histogram counts (BUCKETS) and `m_dep` (measured departures).

    on_time / early / late / very_late are shares of all measured events and add up to 1.
    early_departures is the share of measured departures (the separate early-departure rate).
    """
    total = sum(counts[b] for b in BUCKETS)
    early = sum(counts[b] for b in _bucket_range(float("-inf"), -th.early_s))
    parts = {
        "on_time": sum(counts[b] for b in _bucket_range(-th.early_s, th.late_s)),
        "early": early,
        "late": sum(counts[b] for b in _bucket_range(th.late_s, th.very_late_s)),
        "very_late": sum(counts[b] for b in _bucket_range(th.very_late_s, float("inf"))),
    }
    out: dict[str, float | None] = {k: (v / total if total else None) for k, v in parts.items()}
    out["early_departures"] = early / counts["m_dep"] if counts.get("m_dep") else None
    out["measured"] = total
    return out


def wait_time(h_sum: float, h_sum2: float) -> float | None:
    """Average wait (seconds) of a passenger arriving at random: sum(h^2) / (2 sum(h))."""
    return h_sum2 / (2 * h_sum) if h_sum else None


def excess_wait(hs_sum: float, hs_sum2: float, ha_sum: float, ha_sum2: float) -> float | None:
    """EWT = AWT - SWT in seconds (None without high-frequency service)."""
    swt, awt = wait_time(hs_sum, hs_sum2), wait_time(ha_sum, ha_sum2)
    return None if swt is None or awt is None else awt - swt


def band_sql(hour: str) -> str:
    """SQL: the time band of an operating-day hour (see module docstring)."""
    return (
        f"CASE WHEN {hour} < 5 OR {hour} >= 24 THEN 'night' "
        f"WHEN {hour} >= 6 AND {hour} < 9 THEN 'peak_am' "
        f"WHEN {hour} >= 16 AND {hour} < 19 THEN 'peak_pm' ELSE 'offpeak' END"
    )


# SQL: the outcome of a scheduled trip from its per-trip counts (see "Cancellations" above).
TRIP_OUTCOME_SQL = """CASE
    WHEN n_present = 0 THEN 'no_data'
    WHEN n_ran = 0 THEN 'cancelled'
    WHEN NOT first_ran OR NOT last_ran THEN 'partial'
    ELSE 'ran' END"""
TRIP_OUTCOMES = ("ran", "partial", "cancelled", "no_data")
