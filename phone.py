"""Zugriff vom Handy über Tailscale (freiwillig, standardmäßig aus).

So funktioniert es:
- Ein zweiter, kleiner Server derselben App läuft auf 127.0.0.1:PORT – also wie das Fenster nur auf diesem
  Rechner. Von außen (WLAN, Internet) ist er nicht erreichbar.
- `tailscale serve` reicht ihn verschlüsselt (HTTPS) an die eigenen Geräte im Tailscale-Netz weiter, z. B.
  https://mein-mac.tailxxxx.ts.net. Nicht `funnel` – die App ist nie öffentlich im Internet.
- Alles, was über diesen Server kommt, braucht das Handy-Passwort (eigenes Passwort, Anmeldung bleibt 90 Tage).
  Passwort, Sicherung und Einrichtung sind vom Handy aus gesperrt; das geht nur am Rechner.
- Ist die Datenbank verschlüsselt, muss die App am Rechner entsperrt sein.
- Der Server läuft nur, solange die App läuft. Am Mac läuft sie mit eingeschaltetem Handy-Zugang nach dem
  Schließen des Fensters im Dock weiter (Beenden mit ⌘Q oder Rechtsklick aufs Dock-Symbol).
"""
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

PORT = 5058
SETTING_ON = "phone_access"
SETTING_PW = "phone_pw"
MIN_PW = 6
ENV_FLAG = "dd.phone"            # in der WSGI-Umgebung: Anfrage kam über den Handy-Server

_server = {"srv": None, "thread": None, "error": None}
_fails = {"n": 0, "until": 0.0}  # Bremse gegen Durchprobieren von Passwörtern


# ---------- Einstellungen ----------
def enabled(con):
    import db
    return db.get_setting(con, SETTING_ON) == "1" and bool(db.get_setting(con, SETTING_PW))


def has_password(con):
    import db
    return bool(db.get_setting(con, SETTING_PW))


def set_password(con, pw):
    from werkzeug.security import generate_password_hash
    import db
    db.set_setting(con, SETTING_PW, generate_password_hash(pw, method="pbkdf2:sha256:600000"))


def check_password(con, pw):
    """Prüft das Handy-Passwort; nach 5 Fehlversuchen in Folge je 30 s Pause."""
    from werkzeug.security import check_password_hash
    import db
    if time.time() < _fails["until"]:
        return None   # gesperrt
    h = db.get_setting(con, SETTING_PW)
    if h and check_password_hash(h, pw or ""):
        _fails.update(n=0, until=0.0)
        return True
    _fails["n"] += 1
    if _fails["n"] >= 5:
        _fails["until"] = time.time() + 30
    return False


def token(con):
    """Kennung des aktuellen Passworts: Ein neues Passwort meldet alle Handys ab."""
    import db
    h = db.get_setting(con, SETTING_PW) or ""
    return hashlib.sha256(h.encode()).hexdigest()[:16]


def secret_key(data_dir):
    """Schlüssel für das Anmelde-Cookie, einmal erzeugt und im Datenordner abgelegt (nur für den Besitzer lesbar)."""
    p = Path(data_dir) / "phone_secret"
    try:
        if p.exists():
            return p.read_text().strip()
        p.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_hex(32)
        p.write_text(key)
        os.chmod(p, 0o600)
        return key
    except OSError:
        return secrets.token_hex(32)   # dann gilt die Anmeldung nur bis zum nächsten Start


# ---------- Server ----------
class _Mark:
    """Kennzeichnet Anfragen des Handy-Servers, damit die App sie anders behandelt als das Fenster."""

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        environ[ENV_FLAG] = True
        return self.app(environ, start_response)


def running():
    return _server["srv"] is not None


def start(app):
    if running():
        return True
    from werkzeug.serving import make_server
    try:
        srv = make_server("127.0.0.1", PORT, _Mark(app), threaded=True)
    except OSError:
        _server["error"] = f"Port {PORT} ist schon belegt (läuft noch eine andere Version der App?)."
        return False
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    _server.update(srv=srv, thread=t, error=None)
    return True


def stop():
    srv = _server["srv"]
    if srv:
        _server.update(srv=None, thread=None)
        threading.Thread(target=srv.shutdown, daemon=True).start()   # nicht aus einer Anfrage heraus blockieren


def start_if_enabled(app):
    import db
    import secure
    if not secure.unlocked():
        return False   # verschlüsselt und gesperrt: Einstellung noch nicht lesbar → nach dem Entsperren
    if enabled(db.connect()):
        return start(app)
    return False


def last_error():
    return _server["error"]


# ---------- Tailscale ----------
def tailscale_cli():
    p = shutil.which("tailscale")
    if p:
        return p
    for c in ("/Applications/Tailscale.app/Contents/MacOS/Tailscale",
              r"C:\Program Files\Tailscale\tailscale.exe"):
        if os.path.exists(c):
            return c
    return None


def _run(args, timeout=15):
    cli = tailscale_cli()
    if not cli:
        return None
    kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}   # kein Konsolenfenster
    # Mac: Das Programm in Tailscale.app startet ohne Terminal sonst als Fenster-App statt als Befehl
    env = {**os.environ, "TAILSCALE_BE_CLI": "1"}
    try:
        return subprocess.run([cli, *args], capture_output=True, text=True, timeout=timeout, env=env, **kw)
    except (OSError, subprocess.SubprocessError):
        return None


def tailscale_status():
    """{'installed', 'running', 'host', 'serving'} – host = Adresse dieses Rechners im Tailscale-Netz."""
    out = {"installed": bool(tailscale_cli()), "running": False, "host": None, "serving": False}
    r = _run(["status", "--json"])
    if not r or r.returncode != 0:
        return out
    try:
        st = json.loads(r.stdout)
    except ValueError:
        return out
    out["running"] = st.get("BackendState") == "Running"
    out["host"] = ((st.get("Self") or {}).get("DNSName") or "").rstrip(".") or None
    s = _run(["serve", "status", "--json"])
    if s and s.returncode == 0:
        out["serving"] = f"127.0.0.1:{PORT}" in s.stdout or f"localhost:{PORT}" in s.stdout
    return out


_ts_cache = {"t": 0.0, "val": None}


def tailscale_problem(max_age=60):
    """Für die Erinnerung im Fenster: None, wenn Tailscale bereit ist, sonst 'missing' / 'stopped' / 'no_serve'.
    Ergebnis wird kurz zwischengespeichert, damit nicht jede Seite Tailscale aufruft."""
    now = time.time()
    if _ts_cache["val"] is not None and now - _ts_cache["t"] < max_age:
        return _ts_cache["val"] or None
    ts = tailscale_status()
    val = "missing" if not ts["installed"] else "stopped" if not ts["running"] else "no_serve" if not ts["serving"] else ""
    _ts_cache.update(t=now, val=val)
    return val or None


def tailscale_problem_reset():
    _ts_cache.update(t=0.0, val=None)


def tailscale_start(wait=12):
    """Startet die Tailscale-App, wartet bis sie verbunden ist und richtet die Weiterleitung ein.
    Gibt None zurück oder einen Fehlertext."""
    tailscale_problem_reset()
    ts = tailscale_status()
    if not ts["installed"]:
        return "Tailscale ist auf diesem Rechner nicht installiert."
    if not ts["running"]:
        try:
            if sys.platform == "darwin":
                subprocess.run(["open", "-gja", "Tailscale"], timeout=10, capture_output=True)
            elif sys.platform == "win32":
                exe = r"C:\Program Files\Tailscale\tailscale-ipn.exe"
                if os.path.exists(exe):
                    subprocess.Popen([exe], creationflags=0x08000000)
        except (OSError, subprocess.SubprocessError):
            pass
        end = time.time() + wait
        while time.time() < end:
            time.sleep(1)
            ts = tailscale_status()
            if ts["running"]:
                break
        if not ts["running"]:
            return "Tailscale ist noch nicht verbunden. Bitte die Tailscale-App öffnen und dort verbinden."
    if not ts["serving"]:
        return tailscale_serve_on()
    return None


def tailscale_serve_on():
    """Leitet https://<rechner>.ts.net/ an den Handy-Server weiter (ersetzt eine frühere Weiterleitung auf 443)."""
    tailscale_problem_reset()
    r = _run(["serve", "--bg", "--https=443", f"http://127.0.0.1:{PORT}"], timeout=30)
    if r is None:
        return "Tailscale wurde nicht gefunden."
    if r.returncode != 0:
        return (r.stderr or r.stdout or "Tailscale-Fehler").strip().splitlines()[-1]
    return None


def tailscale_serve_off():
    r = _run(["serve", "--https=443", "off"], timeout=30)
    if r is None or r.returncode != 0:
        return "Weiterleitung konnte nicht entfernt werden."
    return None


def qr_svg(url):
    """QR-Code als SVG zum Einbetten (wird offline erzeugt); ohne segno: None."""
    try:
        import segno
    except ImportError:
        return None
    return segno.make(url, error="m").svg_inline(scale=5, border=3, dark="#111", light="#fff")
