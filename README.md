# Dopamine Diaries

**Deutsch** · [English](README.en.md)

Desktop-App für Mac und Windows, die ein tägliches Tagebuch zur ADHS-Medikation mit Werten einer Smartwatch
(z. B. Garmin) zusammenbringt und daraus Graphen und einen Bericht für die Ärztin oder den Arzt macht.
Alle Daten bleiben auf dem eigenen Rechner.

> Noch in Arbeit (Version 0.5). Fertige Installer: [Downloads](https://github.com/theresa-angl-coder/dopamine-diaries-download/releases/latest).
> Keine medizinische Beratung: Die App zeigt nur, was du einträgst und was die Uhr misst.

| Übersicht | Tagebuch |
|---|---|
| ![Übersicht mit Auffälligkeiten und den wichtigsten Graphen](docs/screenshots/uebersicht.png) | ![Tagebuch mit Reglern für Wirkung und Nebenwirkungen](docs/screenshots/tagebuch.png) |
| **Graphen** | **Arztbericht** |
| ![Galerie aller Graphen](docs/screenshots/graphen.png) | ![Kurzer Arztbericht, höchstens zwei Seiten](docs/screenshots/bericht.png) |

*Bildschirmfotos mit erfundenen Demo-Daten.*

## Installieren (Mac)

1. Passende Datei öffnen – Mac mit Apple-Chip (M1 und neuer): `Dopamine Diaries Mac (Apple-Chip).dmg`,
   älterer Mac mit Intel-Prozessor: `Dopamine Diaries Mac (Intel).dmg` – und **Dopamine Diaries** in den Ordner **Programme** ziehen.
2. **Beim ersten Start:** Die App ist (noch) nicht von Apple signiert. Deshalb im Ordner Programme
   **Rechtsklick (oder Ctrl-Klick) auf Dopamine Diaries → Öffnen** und im Hinweis nochmals **Öffnen** wählen.
   Danach startet sie normal per Doppelklick. Falls macOS nur „Abbrechen“ / „In den Papierkorb“ anbietet:
   **Systemeinstellungen → Datenschutz & Sicherheit**, ganz unten bei „Dopamine Diaries wurde blockiert“
   auf **Dennoch öffnen** klicken.
3. Die App öffnet sich in einem eigenen Fenster und braucht kein Internet (außer zum Laden der Garmin-Daten).
   Fenster schließen beendet die App.

Welcher Chip? Apfel-Menü → **Über diesen Mac**: steht dort „Chip Apple M…“, die normale Version nehmen,
bei „Prozessor … Intel“ die Intel-Version. Apple-Chip ab macOS 11, Intel ab macOS 10.15.

## Installieren (Windows)

1. `Dopamine-Diaries-Windows-Setup-<Version>.exe` starten. Es braucht keine Administrator-Rechte; installiert wird nur
   für dein Benutzerkonto (Startmenü, auf Wunsch Desktop-Symbol, Deinstallieren über „Apps“ in den Einstellungen).
2. **Warnung „Der Computer wurde durch Windows geschützt“ (SmartScreen):** Die App ist nicht signiert.
   Auf **Weitere Informationen → Trotzdem ausführen** klicken.
3. Die App braucht Microsofts **WebView2** (in Windows 11 eingebaut, in Windows 10 meist schon da).
   Fehlt es, bietet der Installer die Download-Seite an.

Windows 10 und 11 (64 Bit).

## Wo die Daten liegen

Datenbank, Schlüsseldatei (bei gesetztem Passwort) und Garmin-Anmeldung liegen im Benutzerordner, nicht im App-Ordner:

- Mac: `~/Library/Application Support/Dopamine Diaries` (im Finder: Gehe zu → Gehe zum Ordner …)
- Windows: `%APPDATA%\Dopamine Diaries`

**Umstieg von einer älteren Entwicklungs-Version:** Früher lagen die Daten im App-Ordner unter `data/`.
Sie werden nicht automatisch verschoben. Zum Übernehmen die App beenden und `data/tracker.db` (und, falls vorhanden,
`data/tracker.keys.json`) in den Ordner oben kopieren. Die Garmin-Anmeldung danach einfach neu machen.
Alternativ: in der alten Version unter Einstellungen eine Sicherung herunterladen und in der neuen einspielen.

## Ausprobieren (Entwicklung)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Mit erfundenen Testdaten im Browser (`TRACKER_DB` überschreibt den Datenordner):

```bash
.venv/bin/python demo_data.py && TRACKER_DB=data/demo.db .venv/bin/python app.py
```

Danach im Browser http://127.0.0.1:5057 öffnen. Die App ist nur auf diesem Rechner erreichbar.

Im eigenen Fenster (wie die fertige App) und zum Bauen braucht es Python ≥ 3.10, z. B. über [uv](https://docs.astral.sh/uv/):

```bash
uv venv --python 3.12 .venv-build && uv pip install --python .venv-build/bin/python -r requirements-build.txt
```

```bash
TRACKER_DB=data/demo.db .venv-build/bin/python desktop.py
```

Mac-App und DMG bauen (Ergebnis in `build/dist/`):

```bash
tools/build_mac.sh
```

Intel-Version (Ergebnis in `build/dist-intel/`). Auf einem Mac mit Apple-Chip wird sie über Rosetta gebaut und braucht
eine eigene Bau-Umgebung mit Intel-Python:

```bash
uv venv --python cpython-3.12-macos-x86_64 .venv-build-intel && uv pip install --python .venv-build-intel/bin/python -r requirements-build.txt
```

```bash
tools/build_mac.sh intel
```

Windows-Installer: wird auf GitHub gebaut (`.github/workflows/windows.yml`) – unter **Actions → Windows-Installer →
Run workflow** oder automatisch bei einem Versions-Tag (`v0.6.0` …). Die `.exe` liegt danach beim Lauf unter
„Artifacts“. Lokal auf Windows geht es auch: `python tools/make_icon.py --ico build/icon.ico`, dann PyInstaller mit
`tools/dopamine_diaries.spec` und Inno Setup mit `tools/windows_installer.iss`.

Seitentest (auch mit verschlüsselter Datenbank; nutzt einen Temp-Ordner und einen Schlüsselbund im Speicher):

```bash
.venv-build/bin/python tests/test_pages.py
```

## Einrichtung

Beim ersten Start führt ein Assistent durch fünf Schritte (alles später unter **Einstellungen** änderbar):

1. **Passwort (freiwillig):** verschlüsselt die Daten (SQLCipher). Es liegt im Schlüsselbund des Rechners
   (Mac: Schlüsselbund, Windows: Anmeldeinformationsverwaltung), die App öffnet sich also ohne Eingabe.
   Dazu gibt es einen **Wiederherstellungs-Code** zum Aufschreiben. Gehen Passwort, Code und Schlüsselbund
   verloren, lassen sich die Daten nicht mehr öffnen.
2. **Medikament:** aus der Liste (Elvanse, Medikinet retard, Ritalin LA, Concerta, Kinecteen,
   Methylphenidat unretardiert, Strattera, Intuniv) oder „Anderes …“; auch mehrere gleichzeitig.
3. **Wirkungen und Nebenwirkungen:** Vorschlag passend zum Wirkstoff, abwählen oder eigene hinzufügen.
4. **Smartwatch:** Garmin, andere Uhr (Datei-Import: Apple-Health-Export, FIT-Dateien z. B. von Suunto, oder CSV-Vorlage) oder ohne Uhr.
5. **Zum Schluss:** Periode mittracken, Name des Projekts, Name im Arztbericht.

Unter **Einstellungen → Passwort und Sicherung**: Passwort und Code ansehen (nach Bestätigung mit
Touch ID / Windows Hello, sonst mit dem App-Passwort), Passwort ändern oder entfernen, neuen Code erzeugen,
„bei jedem Start fragen“, Sicherung herunterladen und einspielen.

## Zugriff vom Handy (freiwillig)

Mit [Tailscale](https://tailscale.com) lässt sich das Tagebuch auch vom Handy aus ausfüllen. Die Einträge landen
direkt in der App am Rechner. Einrichten unter **Einstellungen → Zugriff vom Handy**: Handy-Passwort festlegen,
einschalten, dann am Handy die Tailscale-App installieren (iPhone und Android) und mit demselben Konto
anmelden, den QR-Code scannen bzw. die angezeigte `https://…ts.net`-Adresse öffnen.

- Ein zweiter Server läuft auf `127.0.0.1:5058`; `tailscale serve` reicht ihn nur an die eigenen Geräte weiter
  (nicht öffentlich). Passwort, Sicherung und Einrichtung sind vom Handy aus gesperrt.
- Das Handy erreicht die App nur, solange sie am Rechner läuft und der Rechner wach ist. Am Mac läuft die App mit
  eingeschaltetem Handy-Zugang nach dem Schließen des Fensters im Dock weiter (⌘Q beendet).

## Was die App vergleicht

- **Phasen:** frei benannte Zeiträume, z. B. „Vorher“, „Urlaub“, „Pause“. „Vorher“ entsteht automatisch,
  jede Dosis ist automatisch eine Phase.
- **Vergleich:** eine Vergleichsphase (Karo-Muster) gegen „seit Start“ oder gegen eine andere Phase.
- **Uhrwerte:** Ruhepuls, HRV in der Nacht, Puls im Schlaf, Schlaf, Stress; Puls im Tagesverlauf ohne Sport.

## Technik in Kürze

- `desktop.py` (eigenes Fenster mit pywebview, Flask auf freiem Port), `app.py` (Flask; im Browser Port 5057), `paths.py` (Datenordner), `analysis.py` (Auswertung), `db.py` (SQLite/SQLCipher), `meds.py` (Medikamente,
  Wirkkurven, Voreinstellung der Fragen), `secure.py` (Passwort, Code, Verschlüsselung), `osauth.py`
  (Touch ID / Windows Hello), `setup_routes.py` (Einrichtung, Entsperren, Sicherung), `cycle.py` (Zyklus),
  `garmin_sync.py`, `static/diary.js`, `static/charts.js`.
- Daten liegen im Benutzerordner (siehe oben), Demo-Daten in `data/`; beides wird nie versioniert.
- Chart.js, das Annotation-Plugin und die Schriften werden mitgeliefert (`static/vendor/`, `static/fonts/`,
  Lizenzen in `static/vendor/LIZENZEN.md`) – beim Öffnen geht keine Anfrage ins Internet.
- Die Garmin-Anbindung nutzt die inoffizielle Bibliothek `garminconnect` und kann ausfallen, wenn Garmin etwas ändert.
  Ab Version 0.3 (ohne `garth`, braucht Python ≥ 3.12) meldet sie sich wie die Garmin-iPhone-App an; die alte
  `garth`-Anmeldung lehnt Garmin mit „zu viele Anmeldeversuche“ (429) ab. Alte Anmeldungen gelten nicht mehr –
  einmal neu bei Garmin anmelden. Hängt `curl_cffi` im Netz (z. B. hinter VPN), nimmt die App automatisch `requests`.

## Fehler melden, Ideen, Mitmachen

Fehler und Wünsche bitte als [Issue](../../issues) eintragen. Pull Requests sind willkommen.
Geplant: englische Oberfläche, Hinweis auf neue Versionen, signierte Mac-Version.

## Lizenz

GPL-3.0, siehe [LICENSE](LICENSE).

Die optische Pulsmessung am Handgelenk ersetzt kein EKG. Bei Brustschmerz, Ohnmacht oder starkem
Herzrasen in Ruhe bitte sofort ärztlich abklären lassen.
