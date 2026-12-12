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


NOT_FOUND = "gh: Not Found (HTTP 404)"


def test_rate_limit_is_waited_out(fake):
    gh, sleeps = fake([(1, "", LIMIT), (0, "7\n", ""), (0, "a.parquet\nb.parquet\n", "")])
    assert store.Releases("o/r").assets("agg-2026-09") == {"a.parquet", "b.parquet"}
    assert gh.calls[1][2] == "repos/o/r/releases/tags/agg-2026-09"
    assert gh.calls[2][2] == "repos/o/r/releases/7/assets?per_page=100&page=1"
    assert sleeps == [40.0]  # until the reset (30 s) plus 10 s


def test_assets_are_read_page_by_page(fake):
    page1 = "".join(f"f{i}\n" for i in range(100))
    gh, _ = fake([(0, "7", ""), (0, page1, ""), (0, "g\n", "")])
    assert len(store.Releases("o/r").assets("agg-2026-09")) == 101
    assert gh.calls[2][2].endswith("page=2")


def test_upload_retries_after_rate_limit(fake):
    gh, sleeps = fake([(1, "", LIMIT), (1, "", LIMIT), (0, "", "")])
    store.Releases("o/r").upload("agg-2026-09", [])
    assert len(gh.calls) == 3 and len(sleeps) == 2


def test_upload_retries_when_a_throttled_lookup_reads_as_not_found(fake):
    gh, _ = fake([(1, "", "release not found"), (0, "7", ""), (0, "", "")])
    store.Releases("o/r").upload("agg-2026-09", [])
    assert [c[1] for c in gh.calls] == ["release", "api", "release"]


def test_secondary_rate_limit_backs_off(fake):
    gh, sleeps = fake([(1, "", "You have exceeded a secondary rate limit"), (0, "", "")])
    store.Releases("o/r").upload("agg-2026-09", [])
    assert sleeps == [60.0]


def test_missing_release_has_no_assets(fake):
    fake([(1, "", NOT_FOUND)])
    assert store.Releases("o/r").assets("data-2030-01") == set()


def test_failed_lookup_is_an_error_not_an_empty_release(fake):
    fake([(1, "", "gh: Bad Gateway (HTTP 502)")])
    with pytest.raises(RuntimeError, match="could not look up release"):
        store.Releases("o/r").assets("data-2026-12")


def test_gives_up_after_repeated_rate_limits(fake):
    fake([(1, "", LIMIT)] * store.RATE_LIMIT_TRIES)
    with pytest.raises(RuntimeError, match="could not look up release"):
        store.Releases("o/r").assets("data-2026-12")
