"""Build the ChemUnited Windows installer.

    python scripts/build_installer.py
    python scripts/build_installer.py --app-version 2026.12.18 --release
    python scripts/build_installer.py --check "C:\\Program Files\\ChemUnited"

The installer ships a private Python, the way FreeCAD does: the python.org
embeddable package, with ChemUnited's five packages and the versions pinned in
uv.lock in its site-packages. Users don't need Python installed. It can also
install FlowChem Manager, by running that app's own installer.

The build:

1. downloads the embeddable Python and checks its SHA-256,
2. installs the locked dependencies, every optional feature included, and the
   five workspace packages into it,
3. precompiles it and checks that the app, the dashboard and the simulator run
   with it,
4. compiles installer/chemunited.iss with Inno Setup 6 into
   dist/ChemUnited-<app version>-setup.exe, next to its release notes.

The app version is the release date, YYYY.MM.DD, with .N added for another
release the same day. The release workflow passes it from the vYYYY.MM.DD tag
with --release, which first checks that every package is a released version.
Other builds are labelled with today's date and .dev0.

It needs Windows and uv, plus Inno Setup 6 for step 4
(``winget install JRSoftware.InnoSetup``). Without Inno Setup it stops after
step 3; build/installer/stage then holds what the installer would install.

``--check FOLDER`` only runs the checks of step 3 against an installed copy,
and also starts the GUI. CI runs it after installing silently.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = PROJECT_ROOT / "build" / "installer"
STAGE_DIR = BUILD_DIR / "stage"
DIST_DIR = PROJECT_ROOT / "dist"
ISS_FILE = PROJECT_ROOT / "installer" / "chemunited.iss"
GUI_SOURCE = PROJECT_ROOT / "packages" / "chemunited-orchestrator" / "src"
ICON = GUI_SOURCE / "chemunited" / "shared" / "resources" / "icons" / "chemunited.ico"

# The python.org embeddable package that the installer ships. The SHA-256 is the
# one listed on https://www.python.org/downloads/release/python-31410/.
PYTHON_VERSION = "3.14.10"
PYTHON_SHA256 = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
PYTHON_MINOR = ".".join(PYTHON_VERSION.split(".")[:2])
PYTHON_URL = (
    f"https://www.python.org/ftp/python/{PYTHON_VERSION}/"
    f"python-{PYTHON_VERSION}-embed-amd64.zip"
)
# Wheels are picked with the build Python's own platform, which must be the
# embeddable Python's: 64-bit x86 CPython for Windows, with the GIL (cp314, not
# cp314t). uv's --python-platform would call the machine x86_64, but uv.lock's
# markers name it AMD64, as CPython does, and would pick Linux's Qt.
BUILD_PYTHON_PLATFORM = "win32 AMD64 cpython gil"
BUILD_PYTHON_CHECK = (
    "import platform, sys, sysconfig;"
    " gil = 'nogil' if sysconfig.get_config_var('Py_GIL_DISABLED') else 'gil';"
    " print(sys.platform, platform.machine(), sys.implementation.name, gil)"
)
# Locked packages published only as source (all pure Python). Everything else
# must come as a wheel, so the build never compiles anything.
SOURCE_ONLY: tuple[str, ...] = ()

# FlowChem Manager's installer, which ChemUnited's offers to run. The SHA-256 is
# the one GitHub lists for the asset on that flowchem-qt release.
FLOWCHEM_MANAGER_VERSION = "1.2.0"
FLOWCHEM_MANAGER_SHA256 = (
    "525e58de77326465fe3bec06bcd27f46d450941086ac558477e21bc7c130f84d"
)
FLOWCHEM_MANAGER_URL = (
    "https://github.com/automatedchemistry/flowchem-qt/releases/download/"
    f"v{FLOWCHEM_MANAGER_VERSION}/"
    f"FlowChem-Manager-{FLOWCHEM_MANAGER_VERSION}-setup.exe"
)

# The GUI's distribution, and its extra with every optional feature: the
# installed app can't add packages later.
GUI_DIST = "chemunited"
EXTRA = "all"


@dataclass(frozen=True)
class Package:
    """A workspace package that the installer builds from source."""

    folder: str  # its folder under packages/, also the name in its release tags
    dist: str  # its distribution name
    source: str  # the folder, inside its own, that its wheel is built from


PACKAGES = (
    Package("chemunited-quantities", "chemunited-quantities", "src"),
    Package("chemunited-core", "chemunited-core", "src"),
    Package("chemunited-workflow", "chemunited-workflow", "chemunited_workflow"),
    Package("chemunited-sim", "chemunited-sim", "src"),
    Package("chemunited-orchestrator", "chemunited", "src"),
)

# Must match MARKER, PYTHON_FLAGS and ERROR_LOG in chemunited.bundle. -I keeps
# the user's site-packages, which the ._pth file leaves on, from shadowing the
# bundle's.
BUNDLE_MARKER = "chemunited-bundle.json"
PYTHON_FLAGS = ("-I",)
ERROR_LOG = (".chemunited", "error.log")

# The app version: the release date, .N for another release the same day, and
# .devN for a build that is not a release.
APP_VERSION = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})(\.\d+)?(\.dev\d+)?")
# App release tags: v and an app version.
APP_TAG = re.compile(r"v(\d{4}\.\d{2}\.\d{2}(?:\.\d+)?)")

IMPORT_CHECK = (
    "import pathlib, site\n"
    "assert not site.ENABLE_USER_SITE, 'the user site-packages are on'\n"
    "import chemunited.setup, chemunited_workflow.cli, chemunited_sim.cli.main\n"
    "import PyQt5.QtWebEngineWidgets, PyQt5.Qsci, qfluentwidgets, qframelesswindow\n"
    "import win32api, win32job, pythoncom\n"
    "import CoolProp, sila2, asyncua\n"
    "import imageio_ffmpeg\n"
    "assert pathlib.Path(imageio_ffmpeg.get_ffmpeg_exe()).is_file(), 'no ffmpeg'\n"
    "from chemunited.bundle import app_version\n"
    "assert app_version(), 'the bundle marker is missing or unreadable'\n"
)
MODULE_CHECKS = ("chemunited", "chemunited_workflow.cli", "chemunited_sim.cli.main")
# Loads the Monaco editor's page, which starts QtWebEngineProcess.exe. Exits 0
# when it loads, 1 when it fails and 2 when it takes too long.
WEBENGINE_CHECK = (
    "import sys\n"
    "from pathlib import Path\n"
    "from PyQt5.QtCore import QTimer, QUrl\n"
    "from PyQt5.QtWebEngineWidgets import QWebEngineView\n"
    "from PyQt5.QtWidgets import QApplication\n"
    "import chemunited\n"
    "page = Path(chemunited.__file__).parent / 'shared/resources/monaco/editor.html'\n"
    "app = QApplication(sys.argv)\n"
    "view = QWebEngineView()\n"
    "view.loadFinished.connect(lambda ok: app.exit(0 if ok else 1))\n"
    "QTimer.singleShot(60_000, lambda: app.exit(2))\n"
    "view.load(QUrl.fromLocalFile(str(page)))\n"
    "sys.exit(app.exec_())\n"
)
GUI_CHECK_SECONDS = 45

# Windows paths can have at most 259 characters (MAX_PATH). The installer
# refuses install folders longer than MAX_APP_DIR_LENGTH, so every file must
# still fit after the longest folder allowed.
MAX_PATH = 259
MAX_APP_DIR_LENGTH = 110


class BuildError(Exception):
    pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the ChemUnited Windows installer."
    )
    parser.add_argument(
        "--check",
        metavar="FOLDER",
        type=Path,
        help="only check the ChemUnited installed in FOLDER, GUI included",
    )
    parser.add_argument(
        "--app-version",
        help="the release date, such as 2026.12.18 (default: today's date + .dev0)",
    )
    parser.add_argument(
        "--release",
        action="store_true",
        help="build a release: first check that it and every package are released",
    )
    flowchem = parser.add_mutually_exclusive_group()
    flowchem.add_argument(
        "--flowchem-manager",
        metavar="SETUP",
        type=Path,
        help="the FlowChem Manager installer to offer, instead of the pinned one",
    )
    flowchem.add_argument(
        "--without-flowchem-manager",
        action="store_true",
        help="build an installer that doesn't offer FlowChem Manager",
    )
    args = parser.parse_args(argv)
    try:
        if sys.platform != "win32":
            raise BuildError("The Windows installer can only be built on Windows.")
        if args.check:
            check(args.check / "python", gui=True)
            print(f"ChemUnited in {args.check} works.")
        else:
            if args.release and not args.app_version:
                raise BuildError("--release needs --app-version, the tag's date")
            build(
                args.app_version or default_app_version(),
                release=args.release,
                flowchem_manager=args.flowchem_manager,
                without_flowchem_manager=args.without_flowchem_manager,
            )
    except (BuildError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def build(
    app_version: str,
    *,
    release: bool,
    flowchem_manager: Path | None,
    without_flowchem_manager: bool,
) -> None:
    check_app_version(app_version, release=release)
    if release:
        check_release(app_version)
    uv = shutil.which("uv")
    if uv is None:
        raise BuildError(
            "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"
        )
    # Before the long part, so a missing FlowChem Manager installer stops it early.
    flowchem_setup = flowchem_manager_setup(flowchem_manager, without_flowchem_manager)
    print(f"Building ChemUnited {app_version} with Python {PYTHON_VERSION}")

    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    python_dir = STAGE_DIR / "python"
    site_packages = python_dir / "Lib" / "site-packages"
    with zipfile.ZipFile(download(PYTHON_URL, PYTHON_SHA256)) as archive:
        archive.extractall(python_dir)
    pth = python_dir / f"python{PYTHON_MINOR.replace('.', '')}._pth"
    pth.write_text(enable_site(pth.read_text(encoding="utf-8")), encoding="utf-8")
    site_packages.mkdir(parents=True)

    install_packages(uv, site_packages, build_wheels(uv))
    info = bundle_info(app_version, package_versions(), git_commit())
    marker = json.dumps(info, indent=2) + "\n"
    (python_dir / BUNDLE_MARKER).write_text(marker, encoding="utf-8")
    shutil.copy2(ICON, STAGE_DIR)
    shutil.copy2(PROJECT_ROOT / "LICENSE", STAGE_DIR / "LICENSE.txt")
    notices = third_party_notices(site_packages)
    (STAGE_DIR / "THIRD-PARTY-NOTICES.txt").write_text(notices, encoding="utf-8")

    # Program Files is read-only, so Python can't cache bytecode at runtime.
    python = str(python_dir / "python.exe")
    run(
        [python, *PYTHON_FLAGS, "-m", "compileall", "-q", "-j", "0"]
        + ["--invalidation-mode", "unchecked-hash", str(site_packages)]
    )
    check(python_dir, gui=False)
    check_path_lengths(
        str(path.relative_to(STAGE_DIR))
        for path in STAGE_DIR.rglob("*")
        if path.is_file()
    )

    DIST_DIR.mkdir(exist_ok=True)
    notes = release_notes(info, flowchem_manager_name(flowchem_setup))
    notes_file = DIST_DIR / f"ChemUnited-{app_version}-release-notes.md"
    notes_file.write_text(notes, encoding="utf-8")

    iscc = find_iscc()
    if iscc is None:
        print(
            f"Staged in {STAGE_DIR}. To build the installer, install Inno Setup 6"
            " (winget install JRSoftware.InnoSetup) and run this again."
        )
        return
    run([str(iscc), *iscc_defines(app_version, flowchem_setup), str(ISS_FILE)])
    print(f"Built {DIST_DIR / f'ChemUnited-{app_version}-setup.exe'}")


def default_app_version(today: date | None = None) -> str:
    """The version of a build that is not a release: today's, as a dev version."""
    return f"{(today or date.today()):%Y.%m.%d}.dev0"


def check_app_version(version: str, *, release: bool) -> None:
    """Check that an app version is a date, and a release one for a release."""
    match = APP_VERSION.fullmatch(version)
    if match is None:
        raise BuildError(
            f"App version {version!r} isn't a date like 2026.12.18"
            " (or 2026.12.18.1 for a second release that day)"
        )
    year, month, day = (int(part) for part in match.group(1, 2, 3))
    try:
        date(year, month, day)
    except ValueError:
        raise BuildError(f"App version {version!r} isn't a real date") from None
    if release and match.group(5):
        raise BuildError(f"A release can't have a development version: {version}")


def version_key(version: str) -> tuple[int, ...]:
    """A version's numbers, to order app versions."""
    return tuple(int(part) for part in file_version(version).split("."))


def check_newer_than_released(version: str, tags: Iterable[str]) -> None:
    """Check that an app release is newer than every other one."""
    released = [
        match.group(1)
        for tag in tags
        if (match := APP_TAG.fullmatch(tag)) and match.group(1) != version
    ]
    newest = max(released, key=version_key, default=None)
    if newest is not None and version_key(version) <= version_key(newest):
        raise BuildError(f"App version {version} isn't newer than the release {newest}")


def package_tag(package: Package, version: str) -> str:
    """The tag that a package's release workflow publishes a version from."""
    return f"{package.folder}-v{version}"


def package_paths(package: Package) -> list[str]:
    """The files, relative to the repository, that a package's wheel comes from."""
    root = f"packages/{package.folder}"
    return [f"{root}/{package.source}", f"{root}/pyproject.toml"]


def release_problems(
    versions: Mapping[Package, str],
    tags: Iterable[str],
    changed_since: Callable[[str, list[str]], list[str]],
) -> list[str]:
    """Why packages in the working tree aren't released versions, if they aren't.

    A package is released when its version's tag exists and nothing its wheel
    comes from has changed since: the installer then ships what PyPI has.
    """
    existing = set(tags)
    problems = []
    for package, version in versions.items():
        tag = package_tag(package, version)
        if tag not in existing:
            problems.append(f"{package.dist} {version} has no release tag {tag}")
            continue
        changed = changed_since(tag, package_paths(package))
        if changed:
            problems.append(
                f"{package.dist} changed since {tag}, for example {changed[0]}:"
                " release a new version of it first"
            )
    return problems


def check_release(app_version: str) -> None:
    """Check that the tag is a new app release and every package is released."""
    tags = git("tag", "--list").split()
    check_newer_than_released(app_version, tags)
    problems = release_problems(package_versions(), tags, changed_since)
    if problems:
        raise BuildError(
            "Every package must be a released version before an app release:\n"
            + "\n".join(f"  - {problem}" for problem in problems)
        )


def changed_since(tag: str, paths: list[str]) -> list[str]:
    """Files under ``paths`` that differ from ``tag`` in the working tree."""
    changed = git("diff", "--name-only", tag, "--", *paths).split()
    untracked = git("ls-files", "--others", "--exclude-standard", "--", *paths)
    return changed + untracked.split()


def git(*args: str) -> str:
    command = ["git", *args]
    result = subprocess.run(
        command, cwd=PROJECT_ROOT, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise BuildError(f"{subprocess.list2cmdline(command)} failed: {result.stderr}")
    return result.stdout


def git_commit() -> str:
    """The commit the build is made from, marked when the working tree differs."""
    commit = git("rev-parse", "HEAD").strip()
    if git("status", "--porcelain", "--untracked-files=no").strip():
        commit += " (with local changes)"
    return commit


def package_versions() -> dict[Package, str]:
    versions = {}
    for package in PACKAGES:
        pyproject = PROJECT_ROOT / "packages" / package.folder / "pyproject.toml"
        with pyproject.open("rb") as file:
            versions[package] = str(tomllib.load(file)["project"]["version"])
    return versions


def bundle_info(
    app_version: str, versions: Mapping[Package, str], commit: str
) -> dict[str, Any]:
    """What chemunited-bundle.json records: chemunited.bundle reads it."""
    return {
        "app_version": app_version,
        "commit": commit,
        "python": PYTHON_VERSION,
        "packages": {package.dist: version for package, version in versions.items()},
    }


def release_notes(info: Mapping[str, Any], flowchem_manager: str | None) -> str:
    """The text of the app's GitHub release.

    ``flowchem_manager`` names the FlowChem Manager the installer offers, if any.
    """
    version = info["app_version"]
    lines = [
        f"ChemUnited {version} for Windows 10 and 11, 64-bit.",
        "",
        f"Download `ChemUnited-{version}-setup.exe` and run it. It brings its own"
        " Python, so nothing else needs to be installed. To update, run the newer"
        " installer: your settings are kept.",
        "",
    ]
    if flowchem_manager:
        lines += [
            f"It can also install {flowchem_manager}, which runs the FlowChem server"
            " for your lab devices. The option is ticked by default.",
            "",
        ]
    lines += ["| Package | Version |", "|---|---|"]
    lines += [f"| {name} | {ver} |" for name, ver in info["packages"].items()]
    lines += ["", f"Python {info['python']}, built from commit {info['commit']}."]
    return "\n".join(lines) + "\n"


def download(url: str, expected_sha256: str) -> Path:
    """A file from ``url``, downloaded once and checked against its hash."""
    path = BUILD_DIR / "downloads" / url.rsplit("/", 1)[1]
    if path.is_file() and sha256(path) == expected_sha256:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url}", flush=True)
    partial = path.with_name(path.name + ".part")
    with urllib.request.urlopen(url, timeout=60) as response:  # nosec B310
        with partial.open("wb") as file:
            shutil.copyfileobj(response, file)
    digest = sha256(partial)
    if digest != expected_sha256:
        partial.unlink()
        raise BuildError(f"{url} has SHA-256 {digest}, expected {expected_sha256}")
    partial.replace(path)
    return path


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def flowchem_manager_setup(path: Path | None, without: bool) -> Path | None:
    """The FlowChem Manager installer to offer, or None to offer none."""
    if without:
        return None
    if path is not None:
        if not path.is_file():
            raise BuildError(f"{path} not found")
        return path.resolve()
    if not FLOWCHEM_MANAGER_SHA256:
        raise BuildError(
            "FlowChem Manager's installer isn't pinned yet (FLOWCHEM_MANAGER_SHA256)."
            " Pass --flowchem-manager SETUP to offer a local one, or"
            " --without-flowchem-manager."
        )
    return download(FLOWCHEM_MANAGER_URL, FLOWCHEM_MANAGER_SHA256)


def flowchem_manager_name(setup: Path | None) -> str | None:
    """FlowChem Manager and its version, from its installer's file name."""
    if setup is None:
        return None
    match = re.fullmatch(r"FlowChem-Manager-(.+)-setup\.exe", setup.name, re.I)
    return f"FlowChem Manager {match.group(1)}" if match else "FlowChem Manager"


def enable_site(pth: str) -> str:
    """A ._pth file's text with ``import site`` turned on.

    The embeddable Python ignores its site-packages, and the .pth files in it
    (pywin32 needs its own), until then.
    """
    lines = [
        "import site" if line.strip() == "#import site" else line
        for line in pth.splitlines()
    ]
    if "import site" not in lines:
        lines.append("import site")
    return "\n".join(lines) + "\n"


def build_wheels(uv: str) -> list[Path]:
    """Wheels of the five workspace packages, built from the working tree."""
    wheel_dir = BUILD_DIR / "wheels"
    shutil.rmtree(wheel_dir, ignore_errors=True)
    run(
        [uv, "build", "--all-packages", "--wheel", "--out-dir", str(wheel_dir)],
        cwd=PROJECT_ROOT,
    )
    built = sorted(wheel_dir.glob("*.whl"))
    expected = [wheel_dir / wheel_name(p, v) for p, v in package_versions().items()]
    missing = [wheel.name for wheel in expected if wheel not in built]
    if missing or len(built) != len(expected):
        names = [wheel.name for wheel in built]
        raise BuildError(f"Expected the wheels {missing or expected}, built {names}")
    return expected


def wheel_name(package: Package, version: str) -> str:
    """The file name of a package's pure-Python wheel."""
    return f"{re.sub(r'[-_.]+', '_', package.dist).lower()}-{version}-py3-none-any.whl"


def install_packages(uv: str, site_packages: Path, wheels: list[Path]) -> None:
    """Install the versions pinned in uv.lock, then the workspace packages."""
    requirements = BUILD_DIR / "requirements.txt"
    run(
        [uv, "export", "--locked", "--quiet", "--no-dev", "--no-emit-workspace"]
        + ["--package", GUI_DIST, "--extra", EXTRA]
        + ["--format", "requirements-txt", "--output-file", str(requirements)],
        cwd=PROJECT_ROOT,
    )
    install = [
        uv,
        "pip",
        "install",
        "--python",
        build_python(uv),
        "--target",
        str(site_packages),
        "--no-deps",
        "--only-binary",
        ":all:",
    ]
    for package in SOURCE_ONLY:
        install += ["--no-binary", package]
    # One call for all of them: PyQt5, PyQtWebEngine, QScintilla and their Qt
    # runtimes share the PyQt5 folder.
    run([*install, "--require-hashes", "--requirement", str(requirements)])
    run([*install, *(str(wheel) for wheel in wheels)])
    # Entry-point launchers hard-code the build machine's paths. The installed
    # app runs everything with python -m instead.
    for launchers in ("bin", "Scripts"):
        shutil.rmtree(site_packages / launchers, ignore_errors=True)


def build_python(uv: str) -> str:
    """A regular CPython with the embeddable Python's minor version and platform.

    uv picks wheels and reads markers with it, and builds the source-only
    packages, which the embeddable Python can't do. It is never a virtual
    environment, so a development .venv is left alone.
    """
    find = [uv, "python", "find", "--system", "--no-project", PYTHON_MINOR]
    found = subprocess.run(find, capture_output=True, text=True, check=False)
    if found.returncode != 0:
        run([uv, "python", "install", PYTHON_MINOR])
        found = subprocess.run(find, capture_output=True, text=True, check=True)
    python = found.stdout.strip()
    probe = [python, "-c", BUILD_PYTHON_CHECK]
    platform = subprocess.run(probe, capture_output=True, text=True, check=True)
    if platform.stdout.strip() != BUILD_PYTHON_PLATFORM:
        raise BuildError(
            f"{python} is {platform.stdout.strip()!r}, but the installer's Python"
            f" is {BUILD_PYTHON_PLATFORM!r}: build with 64-bit x86 CPython"
            f" {PYTHON_MINOR} for Windows."
        )
    return python


def third_party_notices(site_packages: Path) -> str:
    """What the installer redistributes, and under which licenses."""
    lines = [
        "ChemUnited includes Python and the packages listed below.",
        "",
        "Python's license is in python\\LICENSE.txt. Each package's license text",
        "is in its .dist-info folder in python\\Lib\\site-packages.",
        "",
    ]
    distributions = importlib.metadata.distributions(path=[str(site_packages)])
    for dist in sorted(distributions, key=lambda d: d.metadata["Name"].lower()):
        metadata = dist.metadata
        lines.append(
            f"{metadata['Name']} {metadata['Version']}: {license_of(metadata)}"
        )
    return "\n".join(lines) + "\n"


def license_of(metadata: Any) -> str:
    """A short license description from a package's core metadata."""
    expression = (metadata.get_all("License-Expression") or [""])[0]
    if expression:
        return str(expression)
    classifiers = [
        classifier.rsplit(" :: ", 1)[-1]
        for classifier in metadata.get_all("Classifier") or []
        if classifier.startswith("License :: ") and classifier.count(" :: ") > 1
    ]
    if classifiers:
        return ", ".join(classifiers)
    text = str((metadata.get_all("License") or [""])[0]).strip()
    if text and "\n" not in text and len(text) <= 80:
        return text
    return "see its license file"


def check(python_dir: Path, *, gui: bool) -> None:
    """Check that the bundled Python runs the app, the dashboard and the simulator."""
    python = python_dir / "python.exe"
    if not python.is_file():
        raise BuildError(f"{python} not found")
    run([str(python), *PYTHON_FLAGS, "-c", IMPORT_CHECK])
    for module in MODULE_CHECKS:
        command = [str(python), *PYTHON_FLAGS, "-m", module, "--help"]
        run(command, stdout=subprocess.DEVNULL)
    if gui:
        check_webengine(python)
        check_gui(python_dir / "pythonw.exe")


def check_webengine(python: Path) -> None:
    """Check that QtWebEngine, which the code editor uses, loads a page."""
    command = [str(python), *PYTHON_FLAGS, "-c", WEBENGINE_CHECK]
    print(f"+ {subprocess.list2cmdline(command[:-1])} <load the Monaco editor page>")
    code = subprocess.run(command, check=False).returncode
    if code != 0:
        reason = {1: "failed to load it", 2: "took more than a minute"}
        raise BuildError(
            "QtWebEngine couldn't load the Monaco editor's page: "
            + reason.get(code, f"exited with code {code}")
        )


def check_gui(pythonw: Path) -> None:
    """Start the GUI and check that it is still running a while later."""
    error_log = Path.home().joinpath(*ERROR_LOG)
    logged = error_log.stat().st_size if error_log.is_file() else 0
    command = [str(pythonw), *PYTHON_FLAGS, "-m", "chemunited"]
    print(f"+ {subprocess.list2cmdline(command)}", flush=True)
    process = subprocess.Popen(command)
    try:
        exit_code = process.wait(timeout=GUI_CHECK_SECONDS)
    except subprocess.TimeoutExpired:
        print(f"The GUI is running after {GUI_CHECK_SECONDS} s.")
        return
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    errors = ""
    if error_log.is_file():
        errors = error_log.read_bytes()[logged:].decode(errors="replace")
    raise BuildError(
        f"The GUI exited with code {exit_code} within {GUI_CHECK_SECONDS} s.\n{errors}"
    )


def check_path_lengths(relative_paths: Iterable[str]) -> None:
    """Check that the installed files fit in MAX_PATH in any allowed folder."""
    longest = max(relative_paths, key=len)
    if MAX_APP_DIR_LENGTH + 1 + len(longest) > MAX_PATH:
        raise BuildError(
            f"{longest} has {len(longest)} characters: installed in a folder of"
            f" {MAX_APP_DIR_LENGTH}, its path would be longer than Windows allows."
            " Lower MAX_APP_DIR_LENGTH."
        )


def iscc_candidates(environ: Mapping[str, str]) -> list[Path]:
    """Where Inno Setup 6 puts ISCC.exe: installed for all users, then for one."""
    bases = [environ.get("ProgramFiles(x86)"), environ.get("ProgramFiles")]
    local_app_data = environ.get("LOCALAPPDATA")
    if local_app_data:
        bases.append(str(Path(local_app_data) / "Programs"))
    return [Path(base) / "Inno Setup 6" / "ISCC.exe" for base in bases if base]


def find_iscc() -> Path | None:
    on_path = shutil.which("iscc")
    if on_path:
        return Path(on_path)
    return next((path for path in iscc_candidates(os.environ) if path.is_file()), None)


def iscc_defines(app_version: str, flowchem_setup: Path | None) -> list[str]:
    """What the installer script needs to know, as ISCC /D options."""
    defines = [
        f"/DAppVersion={app_version}",
        f"/DFileVersion={file_version(app_version)}",
        f"/DMaxAppDirLength={MAX_APP_DIR_LENGTH}",
        f"/DStageDir={STAGE_DIR}",
        f"/DOutputDir={DIST_DIR}",
    ]
    if flowchem_setup is not None:
        defines.append(f"/DFlowChemSetup={flowchem_setup}")
    return defines


def file_version(version: str) -> str:
    """The numbers a version starts with, as Windows file versions need them."""
    match = re.match(r"\d+(\.\d+){0,3}", version)
    if match is None:
        raise BuildError(f"Version {version!r} doesn't start with a number")
    return ".".join(str(int(part)) for part in match.group(0).split("."))


def run(command: list[str], **kwargs: Any) -> None:
    print(f"+ {subprocess.list2cmdline(command)}", flush=True)
    subprocess.run(command, check=True, **kwargs)


if __name__ == "__main__":
    raise SystemExit(main())
