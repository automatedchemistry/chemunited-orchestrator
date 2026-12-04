<p align="center">
  <img src="packages/chemunited-orchestrator/src/chemunited/shared/resources/icons/chemunited.svg" alt="ChemUnited logo" width="160">
</p>

# ChemUnited

[![Pre-commit](https://github.com/automatedchemistry/chemunited-orchestrator/actions/workflows/pre-commit.yml/badge.svg)](https://github.com/automatedchemistry/chemunited-orchestrator/actions/workflows/pre-commit.yml)
[![Security Analysis](https://github.com/automatedchemistry/chemunited-orchestrator/actions/workflows/security.yml/badge.svg)](https://github.com/automatedchemistry/chemunited-orchestrator/actions/workflows/security.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A platform for designing, simulating, and executing chemical process workflows on real automated laboratory hardware. Built at the Max Planck Institute of Colloids and Interfaces for real lab automation, not a demo — every package here backs actual hardware-in-the-loop experiments.

## Install

Download `ChemUnited-<version>-setup.exe` from the [latest release](https://github.com/automatedchemistry/chemunited-orchestrator/releases/latest) and run it. The version is the release date, such as `2026.12.18`.

- **Windows 10 or 11, 64-bit.** The installer brings its own Python with ChemUnited and every optional feature (compound lookup, SiLA2 and OPC UA devices), so nothing else needs to be installed.
- Choose **Install for all users** (into `C:\Program Files`, needs administrator rights) or **Install for me only** (no administrator rights needed).
- **FlowChem Manager**, which runs the FlowChem server for your lab devices, is installed too unless you untick it. It is a separate app, with its own Start menu entry, uninstaller and updates.
- The installer isn't code-signed yet, so Windows SmartScreen may warn about it: click **More info**, then **Run anyway**.
- When you share the dashboard on your network, Windows Firewall may ask whether **Python** can use it. Allow it if other computers should reach the dashboard.
- To update, run a newer installer: the app's **Updates** button lights up when there is one, and opens its download page. To remove the app, use **Settings → Apps**. Your settings are kept either way.

The installed app can't add Python packages. If your own protocols import packages that ChemUnited doesn't include, use `windows_installer.bat` from the same release instead: it installs ChemUnited from PyPI into a virtual environment in your user folder, with no admin rights needed. See the [installation guide](https://chemunited-docs.readthedocs.io/en/latest/wellcome/install.html) for both, and for macOS and Linux.

## Documentation

Full user guide: **[chemunited-docs.readthedocs.io](https://chemunited-docs.readthedocs.io/en/latest/)**

## License

MIT — see [LICENSE](LICENSE). © Automated Chemistry, Max Planck Institute of Colloids and Interfaces.

---

## For developers

This repository is a [uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/) holding five independently-versioned, independently-published Python packages plus the Windows desktop app above. All five are pre-1.0 (`0.0.x`) and under active development.

### Packages & how they relate

```mermaid
flowchart BT
    Q[chemunited-quantities]
    C[chemunited-core]
    W[chemunited-workflow]
    S[chemunited-sim]
    O["chemunited (desktop app)"]
    Q --> C
    Q --> W
    C --> S
    W --> S
    S --> O
```

| Layer | Package directory | Install name | Depends on | What it does |
|---|---|---|---|---|
| 1 | [`packages/chemunited-quantities/`](packages/chemunited-quantities) | `chemunited-quantities` | — | Lab-aware physical quantity primitive (wraps [pint](https://pint.readthedocs.io/) with a chemistry-domain unit registry) |
| 2 | [`packages/chemunited-core/`](packages/chemunited-core) | `chemunited-core` | quantities | Core data models for orchestration, execution, and simulation of protocols |
| 2 | [`packages/chemunited-workflow/`](packages/chemunited-workflow) | `chemunited-workflow` | quantities | Conditional NetworkX-based workflow execution with loopbacks and parallel branches |
| 3 | [`packages/chemunited-sim/`](packages/chemunited-sim) | `chemunited-sim` | core, workflow | Dynamic simulation engine for fluidic automation platforms |
| 4 | [`packages/chemunited-orchestrator/`](packages/chemunited-orchestrator) | **`chemunited`** | core, workflow, sim | Desktop app for designing, simulating, and executing workflows on real hardware |

> `packages/chemunited-orchestrator/` installs as `pip install chemunited` — not `chemunited-orchestrator`. The directory is named after the repo; the PyPI package is named after the app.

These were five separate repositories until they were consolidated into one uv workspace, specifically so a cross-cutting change (e.g. a `chemunited-core` schema change consumed by `chemunited-sim`) can be developed, linted, type-checked, and reviewed as one pull request instead of five.

### Dev setup

```bash
git clone https://github.com/automatedchemistry/chemunited-orchestrator.git
cd chemunited-orchestrator
uv sync --all-extras
uv run pre-commit install
```

This installs all five packages editable into one shared `.venv`, resolving them against each other locally instead of PyPI. See each package's own README (linked in the table above) for package-specific dev/test commands.

Just want one package as a library elsewhere?

```bash
pip install chemunited-core
```

(swap in `chemunited-quantities`, `chemunited-workflow`, or `chemunited-sim` as needed)

### Repository layout

```
chemunited-orchestrator/
├── packages/                 five workspace packages (see table above)
├── docs-site/                Sphinx source for chemunited-docs.readthedocs.io
├── .github/workflows/        shared pre-commit + security CI, one publish workflow per package, the app release
├── installer/                Inno Setup script for the Windows installer
├── scripts/                  build_installer.py, which builds the Windows installer
├── windows_installer.bat     pip-based Windows installer script for the desktop app
├── example/                  sample .chemunited project files
├── .readthedocs.yaml         Read the Docs build config (points into docs-site/)
└── pyproject.toml            uv workspace root config
```

### Releases

There are two kinds of release, both from this repository:

- **Packages** version and publish to PyPI independently, triggered by pushing a `<package>-vX.Y.Z` tag (e.g. `chemunited-core-v0.0.7`). Their GitHub Releases aren't marked Latest.
- **The app**, the Windows installer, is versioned by its release date. Pushing a `vYYYY.MM.DD` tag (`vYYYY.MM.DD.1` for a second release that day) runs `release-app.yml`, which builds and tests the installer and publishes it as the GitHub Release "ChemUnited YYYY.MM.DD", marked Latest, together with `windows_installer.bat`.

The installer ships every package as it is at the tagged commit, plus the `uv.lock` pins. Release changed packages first: the build stops when a package has changed since its release tag. An app release can also carry nothing but a `uv.lock` update, such as a security fix in a dependency.

```bash
git tag v2026.12.18
git push origin v2026.12.18
```

### Building the Windows installer

On Windows, with [uv](https://docs.astral.sh/uv/) and [Inno Setup 6](https://jrsoftware.org/isinfo.php) installed (`winget install JRSoftware.InnoSetup`):

```powershell
python scripts\build_installer.py
```

The script downloads the python.org embeddable Python and installs into it the five packages and the versions pinned in `uv.lock`, every optional feature included. It checks that the app, the dashboard and the simulator run with it, and writes `dist\ChemUnited-<version>-setup.exe`. A build that isn't a release is labelled with today's date and `.dev0`. Without Inno Setup it stops before that last step, leaving the installer's contents in `build\installer\stage`.

- The installer offers FlowChem Manager by carrying that app's own installer, downloaded from a pinned [flowchem-qt](https://github.com/automatedchemistry/flowchem-qt) release. `--flowchem-manager PATH` offers a local build of it instead, and `--without-flowchem-manager` leaves it out.
- `--check FOLDER` checks an installed copy, GUI included.
- CI builds and tests the installer (`.github/workflows/installer.yml`) on pull requests that touch it.

PyQt5, PyQtWebEngine, QScintilla, PyQt-Fluent-Widgets and PyQt5-Frameless-Window are GPL-licensed, and Qt is LGPL. The installer redistributes them along with Python; `THIRD-PARTY-NOTICES.txt` in the install folder lists every bundled package and its license.
