# Dopamine Diaries

[Deutsch](README.md) · **English**

A desktop app for Mac and Windows that combines a daily ADHD medication diary with data from a smartwatch
(e.g. Garmin) and turns it into charts and a short report for your doctor.
All data stays on your own computer.

> **The app itself is in German for now.** An English interface is planned; texts are kept so that it can be added later.
> Work in progress (version 0.5). Ready-made installers: [Downloads](https://github.com/theresa-angl-coder/dopamine-diaries-download/releases/latest).
> Not medical advice: the app only shows what you enter and what your watch measures.

| Overview | Diary |
|---|---|
| ![Overview with notable changes and the most important charts](docs/screenshots/uebersicht.png) | ![Daily diary with sliders for effects and side effects](docs/screenshots/tagebuch.png) |
| **Charts** | **Doctor's report** |
| ![Gallery of all charts](docs/screenshots/graphen.png) | ![Short report for the doctor, max. two pages](docs/screenshots/bericht.png) |

*Screenshots show made-up demo data.*

## What it does

- **Diary:** a few sliders a day – effects (focus, getting started, priorities …), side effects (palpitations,
  restlessness, appetite, sleep …), mood and energy, time of intake and when it wore off. Every question can be
  removed, renamed or added during setup.
- **Smartwatch:** resting heart rate, overnight HRV, heart rate during sleep, sleep, stress and workouts –
  compared *before* vs. *since* starting the medication (or between any two phases, e.g. doses).
- **Notable changes:** rule-of-thumb flags (not a diagnosis), e.g. resting heart rate clearly up since the start.
- **Doctor's report:** at most two pages, printable or saved as PDF; a longer version is optional.
- **Cycle (optional):** period tracking with charts for effect, rebound and sport across cycle phases.
- **Medications:** Elvanse/Vyvanse (lisdexamfetamine), Medikinet retard, Ritalin LA, Concerta, Kinecteen,
  immediate-release methylphenidate, Strattera (atomoxetine), Intuniv (guanfacine) or any other; several at once.

## Install (Mac)

1. Pick the right file – Mac with Apple chip (M1 or newer): `Dopamine Diaries Mac (Apple-Chip).dmg`;
   older Mac with Intel processor: `Dopamine Diaries Mac (Intel).dmg`. Open it and drag **Dopamine Diaries** into
   **Applications**.
2. **First launch:** the app is not (yet) signed by Apple. In Applications, **right-click (or Ctrl-click)
   Dopamine Diaries → Open**, then **Open** again. After that it starts normally. If macOS only offers
   “Cancel” / “Move to Bin”: **System Settings → Privacy & Security**, at the bottom next to
   “Dopamine Diaries was blocked”, click **Open Anyway**.
3. The app opens in its own window and needs no internet (except to download Garmin data).
   Closing the window quits the app.

Which chip? Apple menu → **About This Mac**: “Chip Apple M…” → normal version, “Processor … Intel” → Intel version.
Apple chip from macOS 11, Intel from macOS 10.15.

## Install (Windows)

1. Run `Dopamine-Diaries-Windows-Setup-<version>.exe`. No administrator rights needed; it installs for your user account
   only (Start menu, optional desktop icon, uninstall via “Apps” in Settings).
2. **“Windows protected your PC” (SmartScreen):** the app is not signed. Click **More info → Run anyway**.
3. The app needs Microsoft **WebView2** (built into Windows 11, usually present on Windows 10).
   If it is missing, the installer offers the download page.

Windows 10 and 11 (64-bit).

## Where your data lives

The database, the key file (if you set a password) and the Garmin login are stored in your user folder,
not in the app folder:

- Mac: `~/Library/Application Support/Dopamine Diaries`
- Windows: `%APPDATA%\Dopamine Diaries`

Nothing is sent to anyone – except to Garmin, if you connect a Garmin watch. Uninstalling keeps your data;
delete that folder to remove it. Backups: **Einstellungen → Passwort und Sicherung** (Settings → Password and backup).

## Setup

A five-step assistant runs on first launch (everything can be changed later in the settings):

1. **Password (optional):** encrypts the data (SQLCipher). It is kept in the system keychain (Mac Keychain,
   Windows Credential Manager), so the app opens without typing it. You also get a **recovery code** to write
   down. If password, code and keychain are all lost, the data cannot be opened anymore – by anyone.
2. **Medication:** from the list or “other”, with dose and start date.
3. **Effects and side effects:** suggestions matching the substance; remove or add your own.
4. **Smartwatch:** Garmin (log in inside the app), another watch (file import: Apple Health export, FIT files
   e.g. from Suunto, Polar, Coros, or a CSV template) or none.
5. **Finally:** track your period, name of your project (“hours of focused work, of which for …”),
   name shown on the report.

Password and recovery code can be viewed after confirming with Touch ID / Windows Hello (or the app password).

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

With made-up demo data in the browser (`TRACKER_DB` overrides the data folder):

```bash
.venv/bin/python demo_data.py && TRACKER_DB=data/demo.db .venv/bin/python app.py
```

Then open http://127.0.0.1:5057. The app only listens on this computer.

The app window (as in the finished app) and building need Python ≥ 3.10, e.g. via [uv](https://docs.astral.sh/uv/):

```bash
uv venv --python 3.12 .venv-build && uv pip install --python .venv-build/bin/python -r requirements-build.txt
```

```bash
TRACKER_DB=data/demo.db .venv-build/bin/python desktop.py
```

Build the Mac app and DMG (output in `build/dist/`):

```bash
tools/build_mac.sh
```

Intel version (output in `build/dist-intel/`; on an Apple-chip Mac it is built through Rosetta with an Intel Python):

```bash
uv venv --python cpython-3.12-macos-x86_64 .venv-build-intel && uv pip install --python .venv-build-intel/bin/python -r requirements-build.txt
```

```bash
tools/build_mac.sh intel
```

Windows installer: built on GitHub (`.github/workflows/windows.yml`) via **Actions → Windows-Installer → Run workflow**
or automatically for a version tag (`v0.6.0` …); the `.exe` is attached to the run under “Artifacts”.

Page test (also with an encrypted database; uses a temp folder and an in-memory keychain):

```bash
.venv-build/bin/python tests/test_pages.py
```

## Tech in brief

- Python + Flask, shown in a native window with pywebview; packaged with PyInstaller (Mac `.dmg`, Windows installer
  with Inno Setup).
- SQLite, encrypted with SQLCipher when a password is set; the data key is wrapped (PBKDF2) in a key file next to
  the database, the password itself is kept in the system keychain.
- Chart.js, its annotation plugin and the fonts are bundled – opening the app makes no internet requests.
- The Garmin connection uses the unofficial `garminconnect` library and may break when Garmin changes things;
  file import is the fallback.

## Bugs, ideas, contributing

Please report bugs and wishes as an [issue](../../issues). Pull requests are welcome.
Planned: English interface, update notice, signed Mac version.

## License

GPL-3.0, see [LICENSE](LICENSE).

Optical wrist heart-rate measurement does not replace an ECG. For chest pain, fainting or a strongly racing heart
at rest, please see a doctor right away.
