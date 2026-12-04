"""Checking for a newer ChemUnited.

A pip install updates package by package, so it compares each of the five
packages with PyPI. The app installed by the Windows installer updates only as
a whole, by running a newer installer: it compares its app version, the release
date, with the app releases on GitHub (tags ``vYYYY.MM.DD``).
"""

import re
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from json import loads
from typing import Any
from urllib.request import Request, urlopen

from packaging.version import InvalidVersion, Version
from PyQt5.QtCore import QThread, pyqtSignal

from chemunited.bundle import app_version

TRACKED = [
    "chemunited-core",
    "chemunited-workflow",
    "chemunited-sim",
    "chemunited-quantities",
    "chemunited",
]

APP_NAME = "ChemUnited"
RELEASES_API = (
    "https://api.github.com/repos/automatedchemistry/chemunited-orchestrator/"
    "releases?per_page=50"
)
# An app release's tag: its date, and .N for another release the same day.
APP_TAG = re.compile(r"v(\d{4}\.\d{2}\.\d{2}(?:\.\d+)?)")


@dataclass
class UpdateAvailable:
    package: str
    installed: str
    latest: str
    # The release page to download from, for the installed app's updates.
    url: str | None = None


def newest_app_release(releases: Any) -> tuple[str, str] | None:
    """The newest app release among GitHub's release records: (version, page)."""
    newest: tuple[Version, str, str] | None = None
    if not isinstance(releases, list):
        return None
    for release in releases:
        if not isinstance(release, dict):
            continue
        if release.get("draft") or release.get("prerelease"):
            continue
        match = APP_TAG.fullmatch(str(release.get("tag_name", "")))
        if match is None:
            continue
        candidate = Version(match.group(1))
        if newest is None or candidate > newest[0]:
            newest = (candidate, match.group(1), str(release.get("html_url") or ""))
    if newest is None:
        return None
    return newest[1], newest[2]


def app_update(installed: str, releases: Any) -> UpdateAvailable | None:
    """The newer app release to install over ``installed``, if there is one."""
    newest = newest_app_release(releases)
    if newest is None:
        return None
    latest, url = newest
    try:
        if Version(latest) <= Version(installed):
            return None
    except InvalidVersion:
        return None
    return UpdateAvailable(APP_NAME, installed, latest, url or None)


def _get_json(url: str, **headers: str) -> Any:
    request = Request(url, headers={"User-Agent": "chemunited-orchestrator", **headers})
    with urlopen(  # nosec B310 # fixed https URLs (pypi.org, api.github.com), not user-controlled
        request, timeout=5
    ) as response:
        return loads(response.read())


class VersionCheckThread(QThread):
    updates_found: pyqtSignal = pyqtSignal(list)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stop_requested = False

    def stop(self) -> None:
        """Ask run() to skip any package it hasn't started checking yet.

        Doesn't interrupt a urlopen() already in flight (bounded by its own
        5s timeout) - callers that need the thread fully stopped still need
        to wait() after this.
        """
        self._stop_requested = True

    def run(self) -> None:
        installed_app = app_version()
        if installed_app is not None:
            updates = self._app_updates(installed_app)
        else:
            updates = self._package_updates()
        if updates and not self._stop_requested:
            self.updates_found.emit(updates)

    def _app_updates(self, installed: str) -> list[UpdateAvailable]:
        try:
            releases = _get_json(RELEASES_API, Accept="application/vnd.github+json")
        except (
            Exception
        ):  # nosec B110 # best-effort update check; network/parse failures mean no update
            return []
        update = app_update(installed, releases)
        return [update] if update is not None else []

    def _package_updates(self) -> list[UpdateAvailable]:
        updates = []
        for pkg in TRACKED:
            if self._stop_requested:
                return []
            try:
                installed = Version(version(pkg))
            except PackageNotFoundError:
                continue
            try:
                latest = Version(
                    _get_json(f"https://pypi.org/pypi/{pkg}/json")["info"]["version"]
                )
                if latest > installed:
                    updates.append(UpdateAvailable(pkg, str(installed), str(latest)))
            except (
                Exception
            ):  # nosec B110 # best-effort update check; network/parse failures just skip the package
                pass
        return updates
