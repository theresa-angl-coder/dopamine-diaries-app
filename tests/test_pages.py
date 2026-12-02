"""Seitentest mit dem Flask-Testclient: alle Seiten 200, auch mit verschlüsselter Datenbank.

Start:  .venv-build/bin/python tests/test_pages.py   (oder .venv/bin/python)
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
PAGES = ["/", "/tagebuch", "/graphen", "/graphen/anpassen", "/bericht", "/bericht?ausfuehrlich=1", "/einstellungen",
         "/einstellungen/passwort", "/sicherung/einspielen", "/alte-daten", "/api/diary",
         "/import/vorlage/tageswerte.csv", "/import/vorlage/puls.csv", "/sicherung",
         "/static/vendor/chart.umd.min.js", "/static/vendor/chartjs-plugin-annotation.min.js", "/static/fonts/fonts.css"]
c = A.app.test_client()
fails = []


def check(label):
    for p in PAGES:
        r = c.get(p)
        # ohne Passwort-Angebot leitet die Passwort-Seite unverschlüsselt zurück zu den Einstellungen
        if p == "/einstellungen/passwort" and not secure.OFFER_PASSWORD and not secure.encrypted() \
                and r.status_code == 302 and "/einstellungen" in r.headers.get("Location", ""):
            continue
        if r.status_code != 200:
            fails.append(f"{label} {p}: {r.status_code} {r.headers.get('Location', '')}")
    html = c.get("/bericht").get_data(as_text=True) + c.get("/").get_data(as_text=True)
    for ext in ("googleapis", "gstatic", "jsdelivr", "unpkg", "cdnjs"):
        if ext in html:
            fails.append(f"{label}: externer Verweis {ext}")


check("unverschlüsselt")

# Verschlüsseln, dann wie ein Neustart: gesperrt, aus dem (Speicher-)Schlüsselbund entsperren
code = secure.set_password("testpasswort-123")
assert code and secure.encrypted() and secure.keys_path().exists()
assert db.DB_PATH.read_bytes()[:16] != b"SQLite format 3\x00", "Datenbank ist nicht verschlüsselt"
secure.state["key"] = None
r = c.get("/")
assert r.status_code == 302 and "/entsperren" in r.headers["Location"], r.status_code
assert secure.try_keyring(), "Entsperren aus dem Schlüsselbund fehlgeschlagen"
check("verschlüsselt")

# Sicherung (verschlüsselt) herunterladen und wieder einspielen
z = c.get("/sicherung").data
import io  # noqa: E402
r = c.post("/sicherung/einspielen", data={"confirm": "1", "file": (io.BytesIO(z), "s.zip")},
           content_type="multipart/form-data")
assert r.status_code == 302, r.status_code
check("nach Einspielen")
assert MemoryKeyring.store, "Speicher-Schlüsselbund wurde nicht benutzt"

# Zugriff vom Handy: Anfragen über den Handy-Server (gekennzeichnet in der WSGI-Umgebung)
import phone  # noqa: E402
phone._run = lambda *a, **k: None   # echtes Tailscale nie anfassen
A.PHONE_STATE["allowed"] = False    # keinen echten Port öffnen
assert c.get("/einstellungen/handy").status_code == 200
pc = A.app.test_client()
pc.environ_base[phone.ENV_FLAG] = True
r = pc.get("/")
assert r.status_code == 403, f"Handy ohne Freigabe: {r.status_code}"
r = c.post("/einstellungen/handy", data={"action": "on"})
assert "zuerst ein Handy-Passwort" in r.get_data(as_text=True)
c.post("/einstellungen/handy", data={"action": "password", "password": "handy-pw-123", "password2": "handy-pw-123"})
c.post("/einstellungen/handy", data={"action": "on"})
assert phone.enabled(db.connect())
r = pc.get("/tagebuch")
assert r.status_code == 302 and "/handy/anmelden" in r.headers["Location"], r.status_code
r = pc.post("/handy/anmelden", data={"password": "falsch"})
assert "stimmt nicht" in r.get_data(as_text=True)
r = pc.post("/handy/anmelden", data={"password": "handy-pw-123"})
assert r.status_code == 302, r.status_code
for pg in ("/", "/tagebuch", "/graphen", "/einstellungen", "/api/diary"):
    r = pc.get(pg)
    if r.status_code != 200:
        fails.append(f"Handy {pg}: {r.status_code}")
for pg in ("/einstellungen/handy", "/einstellungen/passwort", "/sicherung", "/sicherung/einspielen", "/einrichtung/1"):
    r = pc.get(pg)
    if r.status_code != 403:
        fails.append(f"Handy darf {pg} nicht: {r.status_code}")
assert "Abmelden" in pc.get("/").get_data(as_text=True)
assert "Abmelden" not in c.get("/").get_data(as_text=True)
# neues Passwort meldet das Handy ab
c.post("/einstellungen/handy", data={"action": "password", "password": "handy-pw-456", "password2": "handy-pw-456"})
assert pc.get("/").status_code == 302
# gesperrt am Rechner → Handy sieht Hinweis
pc.post("/handy/anmelden", data={"password": "handy-pw-456"})
key = secure.state["key"]
secure.state["key"] = None
assert pc.get("/").status_code == 503
secure.state["key"] = key
assert pc.get("/").status_code == 200
c.post("/einstellungen/handy", data={"action": "off"})
assert pc.get("/").status_code == 403

if fails:
    print("FEHLER:\n  " + "\n  ".join(fails))
    sys.exit(1)
print(f"OK: {len(PAGES)} Seiten × 3 Durchgänge (unverschlüsselt, verschlüsselt, nach Einspielen) + Handy-Zugang – Daten in {TMP}")
