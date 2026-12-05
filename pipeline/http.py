"""Small HTTP helpers on top of urllib (no extra dependency needed)."""

from __future__ import annotations

import io
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

from pipeline.config import USER_AGENT

CHUNK = 8 << 20


def open_url(url: str, *, timeout: int = 120, method: str | None = None, headers: dict[str, str] | None = None):
    # The opentransportdata.swiss firewall answers 403 to urllib's default User-Agent.
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


def retry(fn, *, attempts: int = 4, base_delay: float = 5.0):
    """Call fn(), retrying on network errors and 5xx answers with exponential backoff."""
    for i in range(attempts):
        try:
            return fn()
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == attempts - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i == attempts - 1:
                raise
        time.sleep(base_delay * 2**i)
    raise AssertionError("unreachable")


def get_text(url: str) -> str:
    def go() -> str:
        with open_url(url) as r:
            return r.read().decode("utf-8", "replace")

    return retry(go)


def download(url: str, dest: Path) -> Path:
    """Stream url to dest (via a temporary file, so a failed download never leaves a partial file)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")

    def go() -> None:
        with open_url(url, timeout=1800) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f, CHUNK)

    retry(go)
    tmp.replace(dest)
    return dest


class HttpRangeFile(io.RawIOBase):
    """Seekable read-only view of a remote file via HTTP Range requests.

    Lets zipfile read one member of a large remote ZIP without downloading all of it.
    Wrap it in io.BufferedReader with a large buffer to keep the number of requests low.
    """

    def __init__(self, url: str):
        self.url, self.pos = url, 0

        def head() -> int:
            with open_url(url, method="HEAD") as r:
                return int(r.headers["Content-Length"])

        self.size = retry(head)

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        self.pos = {io.SEEK_SET: offset, io.SEEK_CUR: self.pos + offset, io.SEEK_END: self.size + offset}[whence]
        return self.pos

    def readinto(self, b) -> int:
        if self.pos >= self.size or len(b) == 0:
            return 0
        end = min(self.pos + len(b), self.size) - 1

        def go() -> bytes:
            with open_url(self.url, timeout=300, headers={"Range": f"bytes={self.pos}-{end}"}) as r:
                return r.read()

        data = retry(go)
        b[: len(data)] = data
        self.pos += len(data)
        return len(data)
