# Install ChemUnited

On Windows, ChemUnited comes as an installer that brings everything it needs. It's also available
on PyPI as the `chemunited` package, and its source is hosted on GitHub. The `chemunited` app
itself runs on Windows, macOS, and Linux — only the installer (Option 1 below) and the shortcuts
it creates are Windows-specific conveniences.

You don't need to be a programmer to install ChemUnited. If you're on Windows, start with
**Option 1** below — it handles everything for you. On macOS or Linux, use **Option 2**.

## Choose how to install

There are three ways to get ChemUnited onto your computer. They all end up in the same place —
a working `chemunited` command you can launch — but they differ in how much you need to already
have installed.

```mermaid
flowchart TD
    subgraph opt1["Option 1 - Windows installer (recommended)"]
        A1["Download ChemUnited-YYYY.MM.DD-setup.exe<br/>from the latest GitHub Release"] --> A2["Run it: all users or just me,<br/>with or without FlowChem Manager"]
        A2 --> A3["Installs ChemUnited with its own Python<br/>- nothing else needed"]
    end
    subgraph opt2["Option 2 - Install with pip (PyPI)"]
        B1["Install Python yourself<br/>(if you don't have it)"] --> B2["Run: pip install chemunited"]
    end
    subgraph opt3["Option 3 - Latest development version"]
        C1["Install Python yourself<br/>(if you don't have it)"] --> C2["Run: pip install git+...<br/>chemunited-orchestrator.git"]
    end
    A3 --> D["Launch ChemUnited"]
    B2 --> D
    C2 --> D
```

- **Option 1 — Windows installer**: the easiest path, and the one we recommend for most
  people. One file to run, nothing to install by hand first, and it can install FlowChem Manager
  for you too. **Windows only.**
- **Option 2 — pip install from PyPI**: works on Windows, macOS, and Linux. For readers already
  comfortable with Python and a terminal, who want ChemUnited inside a specific Python
  environment they manage themselves, or whose protocols import extra Python packages — and the
  only option if you're not on Windows.
- **Option 3 — Install from GitHub**: for readers who want the newest, not-yet-released changes.

## Option 1 — Windows installer (recommended)

<div class="warning-block">
  <strong>⚠️ Windows only</strong><br>
  The installer runs on Windows 10 and 11, 64-bit. If you're on macOS or Linux, use Option 2.
</div>

The installer brings its own private copy of Python with ChemUnited and every optional feature
(compound lookup, SiLA2 and OPC UA devices), so you don't need Python installed beforehand.

1. Go to the [latest release](https://github.com/automatedchemistry/chemunited-orchestrator/releases/latest)
   page on GitHub and download `ChemUnited-<version>-setup.exe`. The version is the release
   date, for example `ChemUnited-2026.12.18-setup.exe`.
2. Run it. The installer isn't code-signed yet, so Windows SmartScreen may warn about it: click
   **More info**, then **Run anyway**.
3. Choose **Install for all users** (into `C:\Program Files`, needs administrator rights) or
   **Install for me only** (no administrator rights needed).
4. On the **Select Additional Tasks** page, keep **Install FlowChem Manager** ticked to install
   it too: it runs the FlowChem server that ChemUnited talks to (see
   [Setup Connectivity](../connectivity/connectivity.md)). The option is hidden when the same or
   a newer FlowChem Manager is already installed. You can also add a Desktop shortcut here.
5. Start **ChemUnited** from the Start menu, or from the Desktop shortcut if you chose one.

<div class="info-block">
  <strong>💡 Tip</strong><br>
  When you share the dashboard on your network, Windows Firewall may ask whether
  <strong>Python</strong> can use it. Allow it if other computers should reach the dashboard.
</div>

ChemUnited and FlowChem Manager are separate apps: each has its own entry in **Settings → Apps**,
its own uninstaller and its own updates. Removing ChemUnited leaves FlowChem Manager installed,
and your settings are kept either way.

The installed app runs on its own Python, which has no pip, so you can't add Python packages to it.
If your own protocols import packages that ChemUnited doesn't include, install with pip instead
(Option 2).

Once you've installed this way, you can skip straight to [Updating ChemUnited](#updating-chemunited)
further down whenever you want to upgrade — the rest of this page (pip, virtual environments, the
desktop shortcut menu) is for the other two install methods.

## Option 2 — Install with pip (PyPI)

This method is for readers who already work with Python, or who want more control over which
Python environment ChemUnited is installed into.

<div class="info-block">
  <strong>💡 Tip</strong><br>
  On Windows, <code>windows_installer.bat</code> from the
  <a href="https://github.com/automatedchemistry/chemunited-orchestrator/releases/latest">latest release</a>
  does all of this for you: double-click it, and it sets up Python, a virtual environment in your
  user folder and ChemUnited, and adds a Desktop shortcut, with no admin rights needed. Re-run it
  to upgrade.
</div>

### Installing Python

If you already have Python, skip to [Install ChemUnited with pip](#install-chemunited-with-pip)
below.

1. Go to [python.org/downloads](https://www.python.org/downloads/) and download the installer for
   your operating system. As an example of a specific version page, see
   [Python 3.14.7](https://www.python.org/downloads/release/python-3147/).
2. Run the installer. **On Windows, make sure to check the box labeled "Add python.exe to PATH"**
   at the bottom of the first install screen — this is the most common step people miss, and
   without it, typing `python` or `pip` in a terminal won't work.
3. Once installed, open a terminal (on Windows: **Command Prompt** or **PowerShell**, found via
   the Start menu) and check it worked by typing:

   ```shell
   python --version
   ```

   You should see something like `Python 3.14.7` printed back.

### Using a virtual environment (`.venv`)

<div class="info-block">
  <strong>💡 Tip</strong><br>
  We recommend installing ChemUnited inside a virtual environment (venv/conda) to avoid
  conflicts with other Python packages.
</div>

A virtual environment is a self-contained folder that keeps ChemUnited's dependencies separate
from anything else installed on your computer, so it can't interfere with — or be interfered with
by — other Python projects. To create and use one:

1. Open a terminal in the folder where you'd like the environment to live, and create it:

   ```shell
   python -m venv .venv
   ```

2. Activate it — this must be done every time you open a new terminal to use ChemUnited:

   ```shell
   # Windows (Command Prompt or PowerShell)
   .venv\Scripts\activate

   # macOS / Linux
   source .venv/bin/activate
   ```

   Your terminal prompt should now start with `(.venv)`, showing the environment is active.

### Install ChemUnited with pip

With Python (and optionally your `.venv`) ready, install ChemUnited:

```shell
pip install chemunited
```

To include every optional feature (compound lookup with CoolProp, SiLA2 and OPC UA devices), as
the Windows installer does:

```shell
pip install "chemunited[all]"
```

## Option 3 — Install the latest development version (GitHub)

If you want the most recent changes that may not yet be published on PyPI, install directly from
GitHub instead. This also requires Python — see
[Installing Python](#installing-python) above if you need it.

```shell
pip install git+https://github.com/automatedchemistry/chemunited-orchestrator.git
```

## Updating ChemUnited

ChemUnited is under active development (e.g., new components and features are added over time).
When a newer version exists, the **Updates** button at the bottom of the app's navigation bar
lights up; hover over it to see the versions.

- If you installed with **Option 1**, the Updates button opens the download page of the newer
  installer. Run that installer: it upgrades ChemUnited in place and keeps your settings. Until
  there is one, hovering over the button shows the version you have, which is its release date.
- If you installed with **Option 2 or 3** (pip), the Updates button upgrades the packages with pip.
  You can also do it yourself: activate the same environment you installed into, if any, and run:

  ```shell
  pip install chemunited --upgrade
  ```

- If you installed with `windows_installer.bat`, re-run it (downloaded again from the
  [latest release](https://github.com/automatedchemistry/chemunited-orchestrator/releases/latest)
  if you don't still have it) to upgrade.

## Create a Desktop Shortcut (Windows)

<div class="warning-block">
  <strong>⚠️ Windows only</strong><br>
  This feature is Windows-only — the menu item described below is hidden on other platforms.
</div>

<div class="info-block">
  <strong>💡 Note</strong><br>
  The Windows installer (Option 1) creates a Start menu shortcut, and a Desktop one if you ask for
  it, so the app it installs doesn't have this menu item. <code>windows_installer.bat</code> adds a
  Desktop shortcut for you too. This section is for readers who installed with pip (Options 2 or
  3) and want a shortcut without activating their environment and typing a command every time.
</div>

1. Launch ChemUnited as usual (`chemunited`, or `python -m chemunited`).
2. Open the **Project** menu and click **Create Desktop Shortcut...**.
3. Pick a destination folder in the dialog that appears — your Desktop, the Start Menu, or any
   other folder. The dialog opens on your Desktop by default.

This creates two files:

- A `chemunited.bat` launcher next to your ChemUnited installation, which starts the app with
  `pythonw.exe` (no console window) from the Python environment you're currently running in.
- A shortcut (`ChemUnited.lnk`) at the folder you picked, pointing at that launcher and using the
  ChemUnited application icon.

<div class="info-block">
  <strong>💡 Tip</strong><br>
  If a shortcut already exists at the chosen location, ChemUnited asks before replacing it. If you
  reinstall ChemUnited into a different virtual environment, regenerate the shortcut so it points
  at the new environment.
</div>
