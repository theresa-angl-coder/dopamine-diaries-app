"""Desktop-Einstieg: Flask läuft unsichtbar im Hintergrund, pywebview zeigt die App in einem eigenen Fenster.

Start (Entwicklung):  .venv-build/bin/python desktop.py      (Demo: TRACKER_DB=data/demo.db davor)
Fenster zu = App beendet. Die App ist nur auf diesem Rechner erreichbar (127.0.0.1, freier Port).
Ausnahme Handy-Zugang (phone.py): Ist er eingeschaltet, läuft am Mac die App nach dem Schließen des Fensters im
Dock weiter (Klick aufs Dock-Symbol zeigt das Fenster wieder, ⌘Q beendet).

Downloads (Sicherung, CSV-Vorlagen): Links mit `download`-Attribut bzw. Antworten, die das Fenster nicht
anzeigen kann, öffnen über ALLOW_DOWNLOADS den Speichern-Dialog des Systems. Datei-Uploads nutzen den
Öffnen-Dialog des Systems. Arztbericht als PDF: pdf_export.py (unsichtbares Fenster, ohne Druckdialog).
"""
import os
import socket
import sys
import threading

# garminconnect → garth bringt logfire mit; dessen pydantic-Plugin liest Quelltext und scheitert im gebauten
# Paket. Wir brauchen es nicht (keine Telemetrie) – daher abschalten, bevor pydantic geladen wird.
os.environ.setdefault("PYDANTIC_DISABLE_PLUGINS", "__all__")

import webview
from werkzeug.serving import make_server

import app as flask_app

TITLE = "Dopamine Diaries"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _window_check():
    """Lädt den Fensterteil von pywebview für dieses System (Mac: Cocoa, Windows: WinForms + WebView2),
    ohne ein Fenster zu öffnen – zeigt, ob alles dafür im Paket steckt."""
    try:
        if sys.platform == "darwin":
            import webview.platforms.cocoa  # noqa: F401
        elif sys.platform == "win32":
            import webview.platforms.winforms  # noqa: F401
        return True
    except Exception as e:   # noqa: BLE001 – Fehlertext ins Ergebnis
        return f"{type(e).__name__}: {e}"


def selftest():
    """Kurzer Check des gebauten Pakets ohne Fenster: `… --selbsttest` gibt JSON aus
    (bzw. schreibt es in die Datei aus der Umgebungsvariable DD_SELBSTTEST_DATEI)."""
    import json
    import osauth
    import secure
    import garmin_sync
    import garminconnect
    from curl_cffi import requests as _cffi  # noqa: F401  (Garmin-Anmeldung)
    c = flask_app.app.test_client()
    out = json.dumps({"osauth": osauth.available(), "osauth_label": osauth.label(), "sqlcipher": secure.HAS_CIPHER,
                      "keyring": secure.keyring_available(), "db": str(flask_app.db.DB_PATH),
                      "resources": str(flask_app.paths.RESOURCE_DIR),
                      "garminconnect": getattr(garminconnect, "__version__", "?"), "garmin_tokens": garmin_sync.TOKEN_FILE.name,
                      "fenster": _window_check(),
                      "pages": {p: c.get(p).status_code for p in ("/", "/bericht", "/static/vendor/chart.umd.min.js")},
                      # nur mit --netz: prüft, dass curl_cffi (Garmin-Anmeldung) im Paket Verbindungen aufbauen kann
                      "netz": _cffi.get("https://sso.garmin.com/", impersonate="chrome", timeout=20).status_code
                      if "--netz" in sys.argv else None})
    # Windows-App ohne Konsole: Ergebnis in die Datei aus DD_SELBSTTEST_DATEI schreiben (für den Bau auf GitHub)
    target = os.environ.get("DD_SELBSTTEST_DATEI")
    if target:
        with open(target, "w", encoding="utf-8") as f:
            f.write(out)
    else:
        print(out)


def _log_to_file():
    """Im gebauten Paket gibt es keine Konsole: Ausgaben und Fehler in eine Protokolldatei im Datenordner schreiben
    (enthält keine Passwörter; bei über 1 MB wird neu begonnen)."""
    log = flask_app.db.DB_PATH.parent / "dopamine-diaries.log"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        mode = "w" if log.exists() and log.stat().st_size > 1_000_000 else "a"
        f = open(log, mode, buffering=1, encoding="utf-8")
    except OSError:
        return
    sys.stdout = sys.stderr = f
    import datetime
    print(f"\n=== Start {datetime.datetime.now():%Y-%m-%d %H:%M:%S} ===")


QUIT = {"asked": False}


def _mac_keep_running(window):
    """Mac: Fenster schließen versteckt es nur, solange der Handy-Server läuft; ⌘Q / Dock → Beenden beendet wirklich,
    Klick aufs Dock-Symbol zeigt das Fenster wieder. Ergänzt dafür zwei Methoden im App-Delegate von pywebview."""
    import objc
    import Foundation
    from webview.platforms import cocoa
    BV = cocoa.BrowserView

    def applicationShouldTerminate_(self, app):
        QUIT["asked"] = True
        ok = all(BV.should_close(i.pywebview_window) for i in list(BV.instances.values()))
        if not ok:
            QUIT["asked"] = False
        return Foundation.YES if ok else Foundation.NO

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
        window.show()
        return Foundation.YES

    objc.classAddMethods(BV.AppDelegate, [
        objc.selector(applicationShouldTerminate_, selector=b"applicationShouldTerminate:", signature=b"I@:@"),
        objc.selector(applicationShouldHandleReopen_hasVisibleWindows_,
                      selector=b"applicationShouldHandleReopen:hasVisibleWindows:", signature=b"Z@:@Z"),
    ])

    def on_closing():
        import phone
        if phone.running() and not QUIT["asked"]:
            window.hide()
            return False   # nicht schließen, App läuft für das Handy weiter
        return True

    window.events.closing += on_closing


def _restart(window):
    """Neue Version laden: gleich wieder öffnen (nach kurzer Pause, damit diese Instanz Ports freigibt), dann beenden."""
    import subprocess
    exe = sys.executable
    if sys.platform == "darwin":
        bundle = os.path.abspath(os.path.join(os.path.dirname(exe), "..", ".."))
        subprocess.Popen(["/bin/sh", "-c", f'sleep 2; open "{bundle}"'], start_new_session=True)
    elif sys.platform == "win32":
        # ping statt timeout: timeout bricht ohne Konsole (DETACHED_PROCESS) sofort ab. Unter Windows noch ungetestet.
        subprocess.Popen(f'cmd /c ping -n 3 127.0.0.1 >nul & start "" "{exe}"', shell=True,
                         creationflags=0x00000008 | 0x00000200)   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    QUIT["asked"] = True   # Mac: nicht nur ins Dock verstecken
    window.destroy()


def main():
    if "--selbsttest" in sys.argv:
        return selftest()
    if getattr(sys, "frozen", False):
        _log_to_file()
    port = free_port()
    server = make_server("127.0.0.1", port, flask_app.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    import pdf_export
    pdf_export.BASE_URL["url"] = f"http://127.0.0.1:{port}"   # Arztbericht als PDF über ein unsichtbares Fenster

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    window = webview.create_window(TITLE, f"http://127.0.0.1:{port}/", width=1280, height=860, min_size=(900, 600),
                                   text_select=True)
    flask_app.PHONE_STATE["allowed"] = True
    if getattr(sys, "frozen", False):
        flask_app.APP_STATE["exe_mtime"] = os.path.getmtime(sys.executable)
        flask_app.APP_STATE["restart"] = lambda: _restart(window)   # Handy-Server darf starten (wenn in den Einstellungen eingeschaltet)
    if sys.platform == "darwin":
        try:
            _mac_keep_running(window)
        except Exception as e:   # noqa: BLE001 – dann eben ohne Weiterlaufen im Dock
            print("Weiterlaufen im Dock nicht verfügbar:", e)
    try:
        # Fenster-Speicher (Cookies, Cache) neben den Daten, nicht im App-Paket
        webview.start(private_mode=False, storage_path=str(flask_app.db.DB_PATH.parent / "webview"),
                      debug=os.environ.get("DD_DEBUG") == "1")
    finally:
        server.shutdown()
        import phone
        phone.stop()
    sys.exit(0)


if __name__ == "__main__":
    main()
