"""Release storage: rate limits are waited out, and a failed lookup never reads as "nothing published"."""

from __future__ import annotations

import subprocess

import pytest

from pipeline import store

LIMIT = "HTTP 403: API rate limit exceeded for installation."


class FakeGh:
    """Answers `gh` calls from a list of (returncode, stdout, stderr); `gh api rate_limit` gets its own answer."""

    def __init__(self, answers, reset_in=30):
        self.answers = list(answers)
        self.calls = []
        self.reset_in = reset_in

    def __call__(self, cmd, **kw):
        if cmd[1:3] == ["api", "rate_limit"]:
            return subprocess.CompletedProcess(cmd, 0, f"{1000 + self.reset_in}\n", "")
        self.calls.append(cmd)
        code, out, err = self.answers.pop(0)
        return subprocess.CompletedProcess(cmd, code, out, err)


@pytest.fixture
def fake(monkeypatch):
    sleeps = []
    monkeypatch.setattr(store.time, "sleep", sleeps.append)
    monkeypatch.setattr(store.time, "time", lambda: 1000.0)

    def install(answers):
        gh = FakeGh(answers)
        monkeypatch.setattr(store.subprocess, "run", gh)
        return gh, sleeps

    return install


def test_rate_limit_is_waited_out(fake):
    gh, sleeps = fake([(1, "", LIMIT), (0, '{"assets": [{"name": "a.parquet"}]}', "")])
    assert store.Releases("o/r").assets("agg-2026-09") == {"a.parquet"}
    assert len(gh.calls) == 2
    assert sleeps == [40.0]  # until the reset (30 s) plus 10 s


def test_upload_retries_after_rate_limit(fake):
    gh, sleeps = fake([(1, "", LIMIT), (1, "", LIMIT), (0, "", "")])
    store.Releases("o/r").upload("agg-2026-09", [])
    assert len(gh.calls) == 3 and len(sleeps) == 2


def test_secondary_rate_limit_backs_off(fake):
    gh, sleeps = fake([(1, "", "You have exceeded a secondary rate limit"), (0, "", "")])
    store.Releases("o/r").upload("agg-2026-09", [])
    assert sleeps == [60.0]


def test_missing_release_has_no_assets(fake):
    fake([(1, "", "release not found")])
    assert store.Releases("o/r").assets("data-2030-01") == set()


def test_failed_lookup_is_an_error_not_an_empty_release(fake):
    fake([(1, "", "HTTP 502: Bad Gateway")])
    with pytest.raises(RuntimeError, match="could not list release"):
        store.Releases("o/r").assets("data-2026-12")


def test_gives_up_after_repeated_rate_limits(fake):
    fake([(1, "", LIMIT)] * store.RATE_LIMIT_TRIES)
    with pytest.raises(RuntimeError, match="could not list release"):
        store.Releases("o/r").assets("data-2026-12")
