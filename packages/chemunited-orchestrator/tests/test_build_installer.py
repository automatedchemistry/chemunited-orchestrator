import importlib.util
import sys
from datetime import date
from email.message import Message
from pathlib import Path

import pytest

from chemunited import bundle

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "build_installer.py"


def load_build_script():
    spec = importlib.util.spec_from_file_location("build_installer", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # Registered before running it: its dataclasses look their module up.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


build_installer = load_build_script()


def test_build_marks_and_runs_the_bundle_the_way_the_app_expects():
    assert build_installer.BUNDLE_MARKER == bundle.MARKER
    assert build_installer.PYTHON_FLAGS == bundle.PYTHON_FLAGS
    assert build_installer.ERROR_LOG == bundle.ERROR_LOG


def test_bundle_info_is_what_the_app_reads():
    versions = {package: "1.0" for package in build_installer.PACKAGES}

    info = build_installer.bundle_info("2026.12.18", versions, "abc123")

    assert info["app_version"] == "2026.12.18"
    assert info["commit"] == "abc123"
    assert info["python"] == build_installer.PYTHON_VERSION
    assert info["packages"]["chemunited"] == "1.0"
    assert set(info["packages"]) == {p.dist for p in build_installer.PACKAGES}


@pytest.mark.parametrize(
    "version", ["2026.12.18", "2026.12.18.1", "2026.12.18.dev0", "2026.02.28.2.dev3"]
)
def test_app_versions_are_dates(version):
    build_installer.check_app_version(version, release=False)


@pytest.mark.parametrize(
    "version", ["v2026.12.18", "0.1.0", "2026.12.4", "2026-12-18", "2026.12.18rc1"]
)
def test_app_versions_that_arent_dates_fail(version):
    with pytest.raises(build_installer.BuildError, match="isn't a date"):
        build_installer.check_app_version(version, release=False)


@pytest.mark.parametrize("version", ["2026.13.01", "2026.02.30", "2026.00.10"])
def test_app_versions_must_be_real_dates(version):
    with pytest.raises(build_installer.BuildError, match="isn't a real date"):
        build_installer.check_app_version(version, release=False)


def test_releases_cant_be_development_versions():
    build_installer.check_app_version("2026.12.18.1", release=True)
    with pytest.raises(build_installer.BuildError, match="development version"):
        build_installer.check_app_version("2026.12.18.dev0", release=True)


def test_builds_that_arent_releases_are_todays_development_version():
    version = build_installer.default_app_version(date(2026, 12, 4))

    assert version == "2026.12.04.dev0"
    build_installer.check_app_version(version, release=False)


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("2026.12.04", "2026.12.4"),
        ("2026.12.18.1", "2026.12.18.1"),
        ("2026.12.04.dev0", "2026.12.4"),
        ("0.0.8", "0.0.8"),
        ("1.2.0rc1", "1.2.0"),
    ],
)
def test_file_version_keeps_the_numbers_without_leading_zeros(version, expected):
    assert build_installer.file_version(version) == expected


TAGS = [
    "v0.0.3",
    "v2026.12.04",
    "v2026.12.18",
    "chemunited-orchestrator-v0.0.9",
    "chemunited-workflow-v0.1.15",
]


@pytest.mark.parametrize("version", ["2026.12.18.1", "2026.12.19", "2027.01.02"])
def test_a_release_newer_than_the_others_passes(version):
    build_installer.check_newer_than_released(version, TAGS)


def test_the_tag_being_released_doesnt_count_against_it():
    build_installer.check_newer_than_released("2026.12.18", TAGS)


@pytest.mark.parametrize("version", ["2026.12.04.1", "2026.12.10"])
def test_a_release_older_than_another_fails(version):
    with pytest.raises(build_installer.BuildError, match="isn't newer than"):
        build_installer.check_newer_than_released(version, TAGS)


def package(dist: str):
    return next(p for p in build_installer.PACKAGES if p.dist == dist)


def test_package_tags_use_the_package_folder():
    gui = package("chemunited")
    workflow = package("chemunited-workflow")

    assert build_installer.package_tag(gui, "0.0.9") == "chemunited-orchestrator-v0.0.9"
    assert build_installer.package_paths(workflow) == [
        "packages/chemunited-workflow/chemunited_workflow",
        "packages/chemunited-workflow/pyproject.toml",
    ]
    assert build_installer.package_paths(gui)[0] == (
        "packages/chemunited-orchestrator/src"
    )


def test_every_workspace_package_is_in_the_package_table():
    packages = SCRIPT.parents[1] / "packages"
    folders = {path.parent.name for path in packages.glob("*/pyproject.toml")}

    assert folders == {p.folder for p in build_installer.PACKAGES}
    for p in build_installer.PACKAGES:
        assert (packages / p.folder / p.source).is_dir()


def test_released_packages_have_no_problems():
    versions = {package("chemunited"): "0.0.9", package("chemunited-core"): "0.0.10"}
    tags = ["chemunited-orchestrator-v0.0.9", "chemunited-core-v0.0.10"]

    assert build_installer.release_problems(versions, tags, lambda t, p: []) == []


def test_untagged_and_changed_packages_are_problems():
    versions = {
        package("chemunited"): "0.0.9",
        package("chemunited-quantities"): "0.0.4",
    }
    tags = ["chemunited-orchestrator-v0.0.9"]
    changed = {"chemunited-orchestrator-v0.0.9": ["packages/x/src/a.py"]}

    problems = build_installer.release_problems(
        versions, tags, lambda tag, paths: changed.get(tag, [])
    )

    assert problems == [
        "chemunited changed since chemunited-orchestrator-v0.0.9, for example"
        " packages/x/src/a.py: release a new version of it first",
        "chemunited-quantities 0.0.4 has no release tag chemunited-quantities-v0.0.4",
    ]


def test_wheel_names_follow_the_distribution_names():
    assert build_installer.wheel_name(package("chemunited"), "0.0.9") == (
        "chemunited-0.0.9-py3-none-any.whl"
    )
    assert build_installer.wheel_name(package("chemunited-core"), "0.0.10") == (
        "chemunited_core-0.0.10-py3-none-any.whl"
    )


def test_iscc_defines_offer_flowchem_manager_only_when_given():
    setup = Path(r"C:\builds\FlowChem-Manager-0.0.8-setup.exe")

    without = build_installer.iscc_defines("2026.12.04", None)
    offered = build_installer.iscc_defines("2026.12.04", setup)

    assert "/DAppVersion=2026.12.04" in without
    assert "/DFileVersion=2026.12.4" in without
    assert not any(define.startswith("/DFlowChemSetup") for define in without)
    assert offered == [*without, f"/DFlowChemSetup={setup}"]


def test_flowchem_manager_is_named_with_the_version_in_its_file_name():
    name = build_installer.flowchem_manager_name

    assert name(Path("FlowChem-Manager-0.0.8-setup.exe")) == "FlowChem Manager 0.0.8"
    assert name(Path("my-build.exe")) == "FlowChem Manager"
    assert name(None) is None


def test_flowchem_manager_can_be_left_out():
    assert build_installer.flowchem_manager_setup(None, without=True) is None


def test_local_flowchem_manager_installer_is_used_as_given(tmp_path):
    setup = tmp_path / "FlowChem-Manager-0.0.9-setup.exe"
    setup.write_bytes(b"MZ")

    assert build_installer.flowchem_manager_setup(setup, without=False) == setup


def test_missing_local_flowchem_manager_installer_fails(tmp_path):
    with pytest.raises(build_installer.BuildError, match="not found"):
        build_installer.flowchem_manager_setup(tmp_path / "x.exe", without=False)


def test_unpinned_flowchem_manager_download_fails_with_the_way_out(monkeypatch):
    monkeypatch.setattr(build_installer, "FLOWCHEM_MANAGER_SHA256", "")

    with pytest.raises(build_installer.BuildError, match="--flowchem-manager"):
        build_installer.flowchem_manager_setup(None, without=False)


def test_release_notes_list_the_packages_and_flowchem_manager():
    versions = {package: "1.0" for package in build_installer.PACKAGES}
    info = build_installer.bundle_info("2026.12.18", versions, "abc123")

    notes = build_installer.release_notes(info, "FlowChem Manager 0.0.8")
    without = build_installer.release_notes(info, None)

    assert notes.startswith("ChemUnited 2026.12.18 for Windows")
    assert "ChemUnited-2026.12.18-setup.exe" in notes
    assert "FlowChem Manager 0.0.8" in notes
    assert "| chemunited-workflow | 1.0 |" in notes
    assert "commit abc123" in notes
    assert "FlowChem" not in without


def test_enable_site_uncomments_import_site():
    # python314._pth as the embeddable package ships it.
    pth = (
        "python314.zip\r\n.\r\n\r\n"
        "# Uncomment to run site.main() automatically\r\n#import site\r\n"
    )

    assert build_installer.enable_site(pth).splitlines() == [
        "python314.zip",
        ".",
        "",
        "# Uncomment to run site.main() automatically",
        "import site",
    ]


@pytest.mark.parametrize("pth", ["python314.zip\n.\n", "python314.zip\nimport site\n"])
def test_enable_site_leaves_exactly_one_import_site(pth):
    lines = build_installer.enable_site(pth).splitlines()

    assert lines.count("import site") == 1
    assert lines[0] == "python314.zip"


def test_iscc_is_looked_for_in_all_users_installs_first():
    environ = {
        "ProgramFiles(x86)": r"C:\Program Files (x86)",
        "ProgramFiles": r"C:\Program Files",
        "LOCALAPPDATA": r"C:\Users\me\AppData\Local",
    }
    # Joined like the script joins them, so that the test also holds on Linux CI,
    # where the backslashes in these folders aren't separators.
    iscc = Path("Inno Setup 6", "ISCC.exe")

    assert build_installer.iscc_candidates(environ) == [
        Path(r"C:\Program Files (x86)") / iscc,
        Path(r"C:\Program Files") / iscc,
        Path(r"C:\Users\me\AppData\Local") / "Programs" / iscc,
    ]


def test_iscc_candidates_skip_missing_folders():
    assert build_installer.iscc_candidates({}) == []


def metadata(fields: list[tuple[str, str]]) -> Message:
    message = Message()
    for name, value in fields:
        message[name] = value
    return message


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        (
            [
                ("License-Expression", "MIT"),
                ("Classifier", "License :: OSI Approved :: BSD License"),
            ],
            "MIT",
        ),
        (
            [
                ("Classifier", "Programming Language :: Python :: 3"),
                (
                    "Classifier",
                    "License :: OSI Approved :: GNU General Public License v3 (GPLv3)",
                ),
            ],
            "GNU General Public License v3 (GPLv3)",
        ),
        (
            [("Classifier", "License :: OSI Approved"), ("License", "BSD-3-Clause")],
            "BSD-3-Clause",
        ),
        ([("License", "Copyright (c) someone\nAll rights...")], "see its license file"),
        ([], "see its license file"),
    ],
)
def test_license_of_prefers_the_most_precise_field(fields, expected):
    assert build_installer.license_of(metadata(fields)) == expected


def test_installed_paths_fit_in_the_longest_allowed_install_folder():
    room = build_installer.MAX_PATH - build_installer.MAX_APP_DIR_LENGTH - 1

    build_installer.check_path_lengths(["python/python.exe", "x" * room])


def test_installed_paths_too_long_for_windows_fail_the_build():
    room = build_installer.MAX_PATH - build_installer.MAX_APP_DIR_LENGTH - 1

    with pytest.raises(build_installer.BuildError, match="Lower MAX_APP_DIR_LENGTH"):
        build_installer.check_path_lengths(["python/python.exe", "x" * (room + 1)])
