"""Test des intervals.icu-Abgleichs mit nachgebauten Antworten (kein Netz).

Start:  .venv-build/bin/python tests/test_intervals.py   (oder .venv/bin/python)
Arbeitet nur in einem Temp-Ordner (TRACKER_DB) und mit einem Schlüsselbund im Speicher –
der echte Schlüsselbund des Rechners wird nie angefasst.
"""
import os
import runpy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="dd-test-"))
os.environ["TRACKER_DB"] = str(TMP / "demo.db")

import keyring  # noqa: E402
from keyring.backend import KeyringBackend  # noqa: E402


class MemoryKeyring(KeyringBackend):
    priority = 1
    store = {}

    def get_password(self, service, user):
        return self.store.get((service, user))

    def set_password(self, service, user, pw):
        self.store[(service, user)] = pw

    def delete_password(self, service, user):
        self.store.pop((service, user), None)


keyring.set_keyring(MemoryKeyring())   # vor dem Import der App (die beim Start den Schlüsselbund fragt)
runpy.run_path(str(ROOT / "demo_data.py"))

import app as A  # noqa: E402
import db  # noqa: E402
import secure  # noqa: E402

assert db.DB_PATH == (TMP / "demo.db").resolve(), db.DB_PATH
import json  # noqa: E402
import intervals_sync as I  # noqa: E402

# Antworten wie von intervals.icu (Feldnamen laut OpenAPI-Beschreibung), ohne Netz
FAKE = {
    "/athlete/0": {"id": "i123", "name": "Test Person"},
    "/athlete/0/wellness": [
        {"id": "2026-11-20", "restingHR": 52, "hrv": 61.5, "sleepSecs": 26400, "sleepScore": 81,
         "avgSleepingHR": 55.2, "steps": 8200, "spO2": 96, "respiration": 14.1},
        {"id": "2026-11-21", "restingHR": None, "sleepSecs": 0},   # leer → keine Zeile
    ],
    "/athlete/0/activities": [
        {"id": "a1", "start_date_local": "2026-11-20T17:30:00", "type": "Run", "name": "Abendlauf",
         "elapsed_time": 1800, "distance": 5000.0, "average_heartrate": 148, "max_heartrate": 171,
         "has_heartrate": True, "source": "SUUNTO"},
        {"id": "a2", "start_date_local": "2026-11-21T09:00:00", "type": "WeightTraining", "name": None,
         "elapsed_time": 2700, "has_heartrate": False, "source": "SUUNTO"},
        {"id": "s9", "source": "STRAVA"},   # Strava-Platzhalter
    ],
    "/activity/a1/streams": [{"type": "time", "data": [0, 30, 60, 90, 120]},
                             {"type": "heartrate", "data": [120, 130, 140, 150, 0]}],
}
calls = []


def fake_get(key, path, **params):
    calls.append(path)
    assert key == "testkey-123456"
    if path not in FAKE:
        raise I.IntervalsError("unbekannt " + path)
    return FAKE[path]


I._get = fake_get
con = db.connect()
con.execute("DELETE FROM daily WHERE date IN ('2026-11-20','2026-11-21')")
con.execute("DELETE FROM hr_day WHERE date='2026-11-20'")
con.commit()
assert I.connect(con, " testkey-123456 ") == "Test Person"
con.commit()
nd, na = I.run_sync(7, log=lambda m: None)
assert (nd, na) == (1, 2), (nd, na)
d = dict(con.execute("SELECT * FROM daily WHERE date='2026-11-20'").fetchone())
assert d["resting_hr"] == 52 and d["hrv_night"] == 61.5 and d["sleep_sec"] == 26400 and d["sleep_avg_hr"] == 55.2, d
assert con.execute("SELECT 1 FROM daily WHERE date='2026-11-21'").fetchone() is None
a = dict(con.execute("SELECT * FROM activities WHERE id='icu-a1'").fetchone())
assert a["type"] == "running" and a["start_local"] == "2026-11-20 17:30:00" and a["avg_hr"] == 148, a
w = dict(con.execute("SELECT * FROM activities WHERE id='icu-a2'").fetchone())
assert w["type"] == "strength_training" and w["name"] == "Krafttraining", w
pts = dict(json.loads(con.execute("SELECT points FROM hr_day WHERE date='2026-11-20'").fetchone()["points"]))
assert pts[17 * 60 + 30] == 125 and pts[17 * 60 + 31] == 145, pts
assert "/activity/a2/streams" not in calls
# zweiter Abgleich: keine Streams mehr für bekannte Trainings, nichts doppelt
calls.clear()
I.run_sync(7, log=lambda m: None)
assert not any(c.endswith("/streams") for c in calls), calls
assert con.execute("SELECT COUNT(*) FROM activities WHERE id LIKE 'icu-%'").fetchone()[0] == 2

db.set_setting(con, "watch", "other"); con.commit()
c = A.app.test_client()
h = c.get("/einstellungen").get_data(as_text=True)
assert "intervals.icu verbunden" in h and "als Test Person" in h
r = c.post("/intervals/disconnect").get_json()
assert r["ok"] and not I.is_connected()
r = c.post("/intervals/connect", data={"key": "x"}).get_json()
assert not r["ok"]
print("OK: intervals.icu-Abgleich (Tageswerte, Trainings, Puls, Strava-Platzhalter, Verbinden/Trennen)")
