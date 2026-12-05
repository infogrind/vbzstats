"""GitHub Release storage, through the `gh` CLI (preinstalled and authenticated in GitHub Actions).

Layout:
    release data-YYYY-MM : ist-YYYY-MM-DD.parquet, plan-YYYY-MM-DD.parquet   (one release per month)
    release gtfs-vbz-YYYY-MM : gtfs-vbz-fpYYYY-YYYYMMDD.zip  (VBZ subset per GTFS version, by publication month)
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path
from urllib.error import HTTPError

from pipeline.http import download

ASSET_URL = "https://github.com/{repo}/releases/download/{tag}/{name}"

log = logging.getLogger(__name__)


class Releases:
    def __init__(self, repo: str | None = None):
        self.repo = repo or os.environ.get("GITHUB_REPOSITORY")
        self._assets: dict[str, set[str]] = {}

    def _gh(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        cmd = ["gh", *args] + (["--repo", self.repo] if self.repo else [])
        return subprocess.run(cmd, check=check, capture_output=True, text=True)

    def assets(self, tag: str) -> set[str]:
        """Names of the assets of a release (empty if the release does not exist)."""
        if tag not in self._assets:
            r = self._gh("release", "view", tag, "--json", "assets", check=False)
            self._assets[tag] = {a["name"] for a in json.loads(r.stdout)["assets"]} if r.returncode == 0 else set()
        return self._assets[tag]

    def ensure(self, tag: str, title: str, notes: str) -> None:
        if self._gh("release", "view", tag, "--json", "tagName", check=False).returncode == 0:
            return
        r = self._gh("release", "create", tag, "--title", title, "--notes", notes, "--latest=false", check=False)
        # Another job may have created it at the same moment; that is fine.
        if r.returncode != 0 and self._gh("release", "view", tag, "--json", "tagName", check=False).returncode != 0:
            raise RuntimeError(f"could not create release {tag}: {r.stderr.strip()}")

    def upload(self, tag: str, files: list[Path]) -> None:
        log.info("upload to %s: %s", tag, ", ".join(f.name for f in files))
        r = self._gh("release", "upload", tag, *map(str, files), "--clobber", check=False)
        if r.returncode != 0:
            raise RuntimeError(f"upload to {tag} failed: {r.stderr.strip()}")
        self._assets.setdefault(tag, set()).update(f.name for f in files)

    def download(self, tag: str, name: str, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        # The public download URL first: it does not count against the API rate limit, which a backfill
        # exhausts (the gh CLI then reports a throttled lookup as "release not found").
        if self.repo:
            try:
                return download(ASSET_URL.format(repo=self.repo, tag=tag, name=name), dest_dir / name)
            except (HTTPError, OSError) as e:
                log.info("public download of %s/%s failed (%s); trying the API", tag, name, e)
        r = self._gh("release", "download", tag, "--pattern", name, "--dir", str(dest_dir), "--clobber", check=False)
        if r.returncode != 0:
            raise RuntimeError(f"download {tag}/{name} failed: {r.stderr.strip()}")
        return dest_dir / name
