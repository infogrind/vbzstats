"""Build tiny ist-/plan-DAY.parquet files by hand, for metric tests with known answers."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from pipeline.config import TZ

TRAM = "85:3849"
BUS = "85:849"

PLAN_SCHEMA = (
    "trip_id VARCHAR, operator_id VARCHAR, line VARCHAR, direction_id INTEGER, stop_seq INTEGER, "
    "stop_visit INTEGER, stop_uic INTEGER, plan_arr TIMESTAMPTZ, plan_dep TIMESTAMPTZ"
)
IST_SCHEMA = (
    "trip_id VARCHAR, operator_id VARCHAR, line VARCHAR, is_cancelled BOOLEAN, stop_uic INTEGER, "
    "stop_seq INTEGER, stop_visit INTEGER, row_in_file BIGINT, plan_arr TIMESTAMPTZ, act_arr TIMESTAMPTZ, "
    "arr_status VARCHAR, plan_dep TIMESTAMPTZ, act_dep TIMESTAMPTZ, dep_status VARCHAR, dst_ambiguous BOOLEAN"
)

MISSING = object()  # an Ist-Daten stop that is not in the file


@dataclass
class Day:
    day: dt.date
    plan: list[tuple] = field(default_factory=list)
    ist: list[tuple] = field(default_factory=list)

    def at(self, hhmm: str, day_offset: int = 0) -> dt.datetime:
        t = dt.datetime.combine(self.day + dt.timedelta(days=day_offset), dt.time.fromisoformat(hhmm))
        return t.replace(tzinfo=TZ)

    def trip(
        self,
        trip_id: str,
        start: dt.datetime,
        stops: list[int],
        *,
        line: str = "4",
        operator: str = TRAM,
        direction: int = 0,
        step_min: int = 2,
        delays: list | None = None,
        status: list[str] | None = None,
        cancelled: bool = False,
        ist_id: str | None = None,
        in_plan: bool = True,
        in_ist: bool = True,
    ) -> None:
        """One trip. delays[k]: seconds of delay at stop k (departure; arrival at the last stop),
        or MISSING to leave the stop out of Ist-Daten. status[k] defaults to REAL."""
        n = len(stops)
        delays = delays if delays is not None else [0] * n
        status = status or ["REAL"] * n
        seq = 0
        for k, uic in enumerate(stops):
            t = start + dt.timedelta(minutes=step_min * k)
            arr = None if k == 0 else t
            dep = None if k == n - 1 else t
            if in_plan:
                self.plan.append((trip_id, operator, line, direction, k + 1, 1, uic, arr or t, dep or t))
            if not in_ist or delays[k] is MISSING:
                continue
            seq += 1
            d = dt.timedelta(seconds=delays[k])
            act_arr = arr + (d if k == n - 1 else dt.timedelta(0)) if arr else None
            act_dep = dep + d if dep else None
            st_arr = status[k] if arr else None
            st_dep = status[k] if dep else None
            self.ist.append(
                (ist_id or trip_id, operator, line, cancelled, uic, seq, 1, len(self.ist) + 1,
                 arr, act_arr, st_arr, dep, act_dep, st_dep, False)
            )  # fmt: skip

    def write(self, directory: Path) -> tuple[Path, Path]:
        con = duckdb.connect()
        con.execute("SET TimeZone = 'UTC'")
        out = []
        for name, schema, rows in (("ist", IST_SCHEMA, self.ist), ("plan", PLAN_SCHEMA, self.plan)):
            con.execute(f"CREATE TABLE {name} ({schema})")
            if rows:
                con.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(rows[0]))})", rows)
            path = directory / f"{name}-{self.day}.parquet"
            con.execute(f"COPY {name} TO '{path}' (FORMAT parquet)")
            out.append(path)
        return out[0], out[1]
