import pytest

from chemunited.utils import version_check
from chemunited.utils.version_check import (
    UpdateAvailable,
    VersionCheckThread,
    app_update,
    newest_app_release,
)


def release(tag: str, *, draft: bool = False, prerelease: bool = False) -> dict:
    return {
        "tag_name": tag,
        "html_url": f"https://github.com/o/r/releases/tag/{tag}",
        "draft": draft,
        "prerelease": prerelease,
    }


RELEASES = [
    release("chemunited-workflow-v0.1.15"),
    release("v2026.12.18"),
    release("v2026.12.04"),
    release("v2026.12.18.1"),
    release("v2027.01.08", draft=True),
    release("v2027.01.09", prerelease=True),
    release("v0.0.3"),
    {"tag_name": None},
    "not a release",
]


def test_newest_app_release_is_the_latest_date():
    assert newest_app_release(RELEASES) == (
        "2026.12.18.1",
        "https://github.com/o/r/releases/tag/v2026.12.18.1",
    )


@pytest.mark.parametrize("releases", [[], [release("chemunited-v0.0.9")], None, {}])
def test_no_app_release_when_none_is_published(releases):
    assert newest_app_release(releases) is None


def test_newer_app_release_is_an_update():
    assert app_update("2026.12.04", RELEASES) == UpdateAvailable(
        "ChemUnited",
        "2026.12.04",
        "2026.12.18.1",
        "https://github.com/o/r/releases/tag/v2026.12.18.1",
    )


def test_same_day_releases_compare_by_their_number():
    releases = [release("v2026.12.18"), release("v2026.12.18.1")]

    assert app_update("2026.12.18", releases) is not None
    assert app_update("2026.12.18.1", releases) is None


@pytest.mark.parametrize("installed", ["2026.12.18.1", "2027.01.02", "not a version"])
def test_no_update_unless_the_release_is_newer(installed):
    assert app_update(installed, RELEASES) is None


def test_local_build_of_the_same_day_is_older_than_the_release():
    assert app_update("2026.12.18.1.dev0", RELEASES) is not None


def run_check(qtbot) -> list[list[UpdateAvailable]]:
    found: list[list[UpdateAvailable]] = []
    thread = VersionCheckThread()
    thread.updates_found.connect(found.append)
    thread.run()  # in this thread: no network, every request is faked
    return found


def test_installed_app_asks_github_for_app_releases(monkeypatch, qtbot):
    asked: list[str] = []

    def fake_get_json(url: str, **headers: str):
        asked.append(url)
        return RELEASES

    monkeypatch.setattr(version_check, "app_version", lambda: "2026.12.04")
    monkeypatch.setattr(version_check, "_get_json", fake_get_json)

    found = run_check(qtbot)

    assert asked == [version_check.RELEASES_API]
    assert [update.latest for update in found[0]] == ["2026.12.18.1"]


def test_installed_app_without_network_finds_nothing(monkeypatch, qtbot):
    def offline(url: str, **headers: str):
        raise OSError("no network")

    monkeypatch.setattr(version_check, "app_version", lambda: "2026.12.04")
    monkeypatch.setattr(version_check, "_get_json", offline)

    assert run_check(qtbot) == []


def test_pip_install_checks_each_package_on_pypi(monkeypatch, qtbot):
    installed = {name: "0.0.1" for name in version_check.TRACKED}
    latest = {name: "0.0.1" for name in version_check.TRACKED}
    latest["chemunited-workflow"] = "0.1.15"
    asked: list[str] = []

    def fake_get_json(url: str, **headers: str):
        asked.append(url)
        name = url.split("/pypi/")[1].split("/")[0]
        return {"info": {"version": latest[name]}}

    monkeypatch.setattr(version_check, "app_version", lambda: None)
    monkeypatch.setattr(version_check, "version", installed.__getitem__)
    monkeypatch.setattr(version_check, "_get_json", fake_get_json)

    found = run_check(qtbot)

    assert len(asked) == len(version_check.TRACKED)
    assert found == [[UpdateAvailable("chemunited-workflow", "0.0.1", "0.1.15")]]
