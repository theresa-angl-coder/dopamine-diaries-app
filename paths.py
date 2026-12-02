"""Wo die App ihre Dateien findet und wo sie Daten ablegt.

- RESOURCE_DIR: mitgelieferte Dateien (templates/, static/). Im gebauten Paket (PyInstaller) liegen sie in
  sys._MEIPASS, sonst neben dem Code.
- data_dir(): persönliche Daten (Datenbank, Schlüsseldatei, Garmin-Anmeldung) im Benutzerordner:
  Mac  ~/Library/Application Support/Dopamine Diaries
  Windows  %APPDATA%\\Dopamine Diaries
  sonst  $XDG_DATA_HOME/dopamine-diaries (bzw. ~/.local/share/dopamine-diaries)
  Die Umgebungsvariable TRACKER_DB (Pfad zur Datenbank) überschreibt das, z. B. für Demo-Daten und Tests.
"""
import os
import sys
from pathlib import Path

APP_NAME = "Dopamine Diaries"
APP_VERSION = "0.5.1"   # einzige Stelle für die Versionsnummer (Bauplan + Windows-Workflow lesen sie hier)
CODE_DIR = Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", CODE_DIR))


def data_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_NAME
    base = os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")
    return Path(base) / "dopamine-diaries"


def db_path():
    env = os.environ.get("TRACKER_DB")
    return Path(env).expanduser().resolve() if env else data_dir() / "tracker.db"
