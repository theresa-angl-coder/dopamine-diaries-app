"""SQLite-Speicher für Garmin-Daten, Tagebuch und Medikamenten-Änderungen."""
import json
import re
from pathlib import Path

import meds
import paths

BASE_DIR = paths.RESOURCE_DIR
# Daten im Benutzerordner (siehe paths.py); TRACKER_DB überschreibt das (Demo, Tests)
DB_PATH = paths.db_path()

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily (
    date TEXT PRIMARY KEY,
    resting_hr REAL, min_hr REAL, max_hr REAL,
    hrv_night REAL, hrv_weekly REAL, hrv_status TEXT,
    sleep_sec REAL, deep_sec REAL, light_sec REAL, rem_sec REAL, awake_sec REAL,
    sleep_score REAL, sleep_start TEXT, sleep_end TEXT, sleep_avg_hr REAL,
    avg_stress REAL, max_stress REAL, bb_high REAL, bb_low REAL,
    steps REAL, resp_avg REAL, spo2_avg REAL
);
CREATE TABLE IF NOT EXISTS hr_day (
    date TEXT PRIMARY KEY,
    points TEXT            -- JSON-Liste [[minuten_seit_mitternacht, puls], ...]
);
CREATE TABLE IF NOT EXISTS activities (
    id TEXT PRIMARY KEY,
    date TEXT, start_local TEXT, type TEXT, name TEXT,
    duration_s REAL, distance_m REAL, avg_hr REAL, max_hr REAL,
    avg_speed REAL, training_load REAL
);
CREATE TABLE IF NOT EXISTS activity_feedback (
    activity_id TEXT PRIMARY KEY,
    rpe INTEGER,            -- 1-10, falls nicht von Garmin
    palpitations INTEGER,   -- 0 nein, 1 leicht, 2 deutlich
    dizziness INTEGER,      -- 0 nein, 1 leicht, 2 deutlich
    notes TEXT
);
CREATE TABLE IF NOT EXISTS raw (
    date TEXT, kind TEXT, json TEXT,
    PRIMARY KEY (date, kind)
);
CREATE TABLE IF NOT EXISTS diary (
    date TEXT PRIMARY KEY,
    med_taken INTEGER DEFAULT 1, med_time TEXT, dose_mg REAL,
    palpitations INTEGER, restlessness INTEGER, headache INTEGER,
    appetite_loss INTEGER, sleep_problems INTEGER, irritability INTEGER,
    mood INTEGER, focus INTEGER, energy INTEGER,
    caffeine INTEGER, alcohol INTEGER, training INTEGER,
    notes TEXT,
    dry_mouth INTEGER, tremor INTEGER,
    med_effect INTEGER, adhd_symptoms INTEGER, wear_off_time TEXT,
    sick INTEGER DEFAULT 0,
    bad_night INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS medication (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT, name TEXT, dose TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value TEXT
);
CREATE TABLE IF NOT EXISTS phases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT, start TEXT, end TEXT,          -- end leer = bis heute
    kind TEXT DEFAULT 'own',                  -- 'vorher' | 'med' (aus Dosis-Zeile) | 'own'
    med_id INTEGER
);
CREATE TABLE IF NOT EXISTS questions (
    key TEXT PRIMARY KEY,                     -- Spaltenname in diary
    label TEXT, kind TEXT,                    -- kind: 'effect' | 'side' | 'well'
    scale TEXT DEFAULT 'scale10',             -- 'scale10' (0–10) | 'level3' (nein / leicht / deutlich)
    hint_lo TEXT, hint_hi TEXT, note TEXT,
    position INTEGER, active INTEGER DEFAULT 1,
    custom INTEGER DEFAULT 0                  -- 1 = selbst hinzugefügt
);
CREATE TABLE IF NOT EXISTS periods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start TEXT, end TEXT,                     -- erster und letzter Tag der Periode
    estimated INTEGER DEFAULT 0               -- 1 = nicht notiert, aus den Uhrdaten geschätzt
);
CREATE TABLE IF NOT EXISTS graph_layout (    -- eigene Auswahl auf der Übersicht (leer = Voreinstellung)
    id TEXT PRIMARY KEY,                      -- Graph-Id aus graph_registry.GRAPHS
    section TEXT,                             -- 'top' | 'more' (unter dem Pfeil) | 'hidden'
    position INTEGER
);
"""

LEVELS = {0: "nein", 1: "leicht", 2: "deutlich"}


# Spalten, die in späteren Versionen dazukamen (für bestehende Datenbanken)
MIGRATIONS = {
    "diary": [("dry_mouth", "INTEGER"), ("tremor", "INTEGER"), ("med_effect", "INTEGER"),
              ("adhd_symptoms", "INTEGER"), ("wear_off_time", "TEXT"), ("sick", "INTEGER DEFAULT 0"),
              ("eff_focus", "INTEGER"), ("eff_start", "INTEGER"), ("eff_prioritize", "INTEGER"),
              ("eff_daily", "INTEGER"), ("focus_hours", "REAL"), ("cannabis", "INTEGER"),
              ("tummy", "INTEGER"), ("project_hours", "REAL"), ("tingly_head", "INTEGER"),
              ("hands", "INTEGER"), ("menses", "INTEGER"), ("rebound", "INTEGER"),
              ("extra_meds", "TEXT"),
              ("bad_night", "INTEGER DEFAULT 0"), ("weight_kg", "REAL")],   # schlechte Nacht: Tag zählt in den Zyklus-Graphen nicht   # JSON {Präparat: {"taken": 0/1, "time": "HH:MM"}} für weitere Medikamente
    "daily": [("stress_rest_s", "REAL"), ("stress_low_s", "REAL"), ("stress_med_s", "REAL"),
              ("stress_high_s", "REAL"), ("stress_act_s", "REAL"), ("bb_sleep_charge", "REAL"), ("bb_wake", "REAL"),
              ("hrv_sdnn", "REAL")],   # HRV als SDNN (Apple Health) – nicht mit RMSSD (Garmin, hrv_night) mischen
    "activities": [("rpe_garmin", "REAL"), ("source", "TEXT DEFAULT 'garmin'"), ("manual_cat", "TEXT"),
                   ("z1", "REAL"), ("z2", "REAL"), ("z3", "REAL"), ("z4", "REAL"), ("z5", "REAL"),
                   ("hr_from_day", "INTEGER DEFAULT 0"), ("bb_diff", "REAL")],
    "medication": [("substance", "TEXT"), ("drug_class", "TEXT"), ("stimulant", "INTEGER"),
                   ("unit", "TEXT DEFAULT 'mg'"), ("duration_h", "REAL"), ("preset", "TEXT"),
                   ("end", "TEXT")],                # letzter Tag (leer = läuft weiter bzw. bis zur nächsten Dosis)
    "activity_feedback": [("feel", "INTEGER")],   # Kraft: 1 stärker, 0 normal, -1 schwächer als sonst
}


# Garmin nennt Skitouren (auf der Uhr als Schneeschuh aufgezeichnet) „… Schneeschuhlaufen“ – in der App heißen sie Skitour
RENAME_ACTIVITY = (("Schneeschuhlaufen", "Skitour"), ("Schneeschuhwandern", "Skitour"))


def activity_name(name):
    for old, new in RENAME_ACTIVITY:
        name = name.replace(old, new) if name else name
    return name


def connect():
    """Verbindung zur Datenbank (verschlüsselt, falls ein Passwort gesetzt ist). Gesperrt: secure.Locked."""
    import secure
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = secure.connect_raw()
    con.executescript(SCHEMA)
    for table, cols in MIGRATIONS.items():
        have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, typ in cols:
            if name not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")
                if (table, name) == ("diary", "eff_focus"):  # alte Frage "Konzentration / Fokus" übernehmen
                    con.execute("UPDATE diary SET eff_focus = focus WHERE eff_focus IS NULL")
                if (table, name) == ("diary", "project_hours") and "ma_hours" in have:  # ältere Datenbanken
                    con.execute("UPDATE diary SET project_hours = ma_hours")
                con.commit()
    ensure_questions(con)
    for old, new in RENAME_ACTIVITY:   # schon gespeicherte Aktivitäten (nur, wenn noch welche so heißen)
        if con.execute("SELECT 1 FROM activities WHERE name LIKE ? LIMIT 1", (f"%{old}%",)).fetchone():
            con.execute("UPDATE activities SET name = REPLACE(name, ?, ?) WHERE name LIKE ?", (old, new, f"%{old}%"))
            con.commit()
    return con


# ---------- Medikamente: mehrere gleichzeitig möglich ----------
# Jede Zeile = ein Präparat mit Dosis ab `date`. Eine neuere Zeile mit demselben Namen löst die ältere ab;
# `end` setzt ein Präparat ab. Das Hauptmedikament (Einnahmezeit im Tagebuch, Puls rund um die Einnahme) ist
# das Stimulans, das am längsten läuft, sonst das am längsten laufende Präparat.

def med_rows(con):
    return [dict(r) for r in con.execute("SELECT * FROM medication ORDER BY date, id")]


def med_details(m):
    """Zeile + Angaben zum Wirkstoff (Wirkkurve, Wirkdauer, Stimulans)."""
    info = meds.class_info(m.get("drug_class"), m.get("stimulant"), m.get("duration_h"), m.get("preset"))
    return {**m, "label": med_phase_name(m["name"], m["dose"], m.get("unit")),
            "class_label": info["label"], "is_stimulant": info["stimulant"], "pk": info["pk"],
            "duration": info["duration_h"], "level_note": info.get("level_note")}


def _active(rows, day):
    first, latest = {}, {}
    for m in rows:
        if m["date"] <= day:
            first.setdefault(m["name"], m["date"])
            latest[m["name"]] = m
    act = [m for m in latest.values() if not m.get("end") or m["end"] >= day]
    act = [{**med_details(m), "first": first[m["name"]]} for m in act]
    act.sort(key=lambda m: (m["is_stimulant"] is not True, m["first"], m["id"]))
    return act


def active_meds(con, day):
    """Alle Präparate, die an diesem Tag gelten – Hauptmedikament zuerst."""
    return _active(med_rows(con), day)


def current_med(con, day):
    """Hauptmedikament an diesem Tag (oder None)."""
    act = active_meds(con, day)
    return act[0] if act else None


def regimens(con):
    """Zeiträume mit gleicher Medikation: [{start, end, meds, label}] (end leer = bis heute)."""
    from datetime import timedelta
    rows = med_rows(con)
    days = sorted({m["date"] for m in rows} | {_iso(_day(m["end"]) + timedelta(days=1)) for m in rows if m.get("end")})
    out = []
    for d in days:
        act = _active(rows, d)
        label = " + ".join(m["label"] for m in act)
        if out and out[-1]["label"] == label:
            continue
        if out:
            out[-1]["end"] = _iso(_day(d) - timedelta(days=1))
        out.append({"start": d, "end": None, "meds": act, "label": label})
    return [r for r in out if r["meds"]]


def med_names(con, day=None):
    """„Elvanse“ bzw. „Elvanse + Intuniv“ (heute geltende Präparate, sonst die zuletzt eingetragenen)."""
    from datetime import date
    act = active_meds(con, day or date.today().isoformat())
    if not act:
        regs = regimens(con)
        act = regs[-1]["meds"] if regs else []
    return " + ".join(m["name"] for m in act) or "Medikament"


def dose_label(dose, unit=None):
    """'30' -> '30 mg' (bzw. andere Einheit), '30 mg morgens' bleibt."""
    d = (dose or "").strip()
    return f"{d} {unit or 'mg'}" if d.replace(",", ".").replace(".", "", 1).isdigit() else d


def dose_number(dose):
    import re
    m = re.search(r"\d+(?:[.,]\d+)?", dose or "")
    return float(m.group().replace(",", ".")) if m else None


# ---------- Tagebuch-Fragen: kommen aus der Tabelle `questions`, nicht aus dem Code ----------
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
KINDS = {"effect": "Wirkung", "side": "Nebenwirkungen", "well": "Befinden"}


def _add_diary_column(con, key):
    have = {r["name"] for r in con.execute("PRAGMA table_info(diary)")}
    if key not in have and KEY_RE.match(key):
        con.execute(f"ALTER TABLE diary ADD COLUMN {key} INTEGER")


def add_questions(con, qs, active=1):
    """Fragen anlegen, die es noch nicht gibt (auch gelöschte bleiben gelöscht)."""
    have = {r["key"] for r in con.execute("SELECT key FROM questions")}
    pos = (con.execute("SELECT MAX(position) m FROM questions").fetchone()["m"] or 0) + 1
    for key, label, kind, scale, lo, hi, note in qs:
        if key in have:
            continue
        con.execute("INSERT INTO questions (key, label, kind, scale, hint_lo, hint_hi, note, position, active) "
                    "VALUES (?,?,?,?,?,?,?,?,?)", (key, label, kind, scale, lo, hi, note, pos, active))
        _add_diary_column(con, key)
        pos += 1


def latest_med(con):
    r = con.execute("SELECT * FROM medication ORDER BY date DESC, id DESC LIMIT 1").fetchone()
    return dict(r) if r else None


def ensure_questions(con):
    """Beim ersten Start: Voreinstellung je nach (letztem) Medikament anlegen. Danach nur fehlende Spalten ergänzen."""
    if not get_setting(con, "questions_seeded"):
        med = latest_med(con)
        add_questions(con, meds.default_questions(med.get("drug_class") if med else "ldx"))
        set_setting(con, "questions_seeded", "1")
        con.commit()
    for r in con.execute("SELECT key FROM questions").fetchall():
        _add_diary_column(con, r["key"])


def questions(con, kind=None, scale=None, active=True):
    sql, args = "SELECT * FROM questions WHERE 1=1", []
    if kind:
        sql += " AND kind=?"; args.append(kind)
    if scale:
        sql += " AND scale=?"; args.append(scale)
    if active is not None:
        sql += " AND active=?"; args.append(1 if active else 0)
    return [dict(r) for r in con.execute(sql + " ORDER BY position, key", args)]


def fields(con, kind):
    """Aktive 0–10-Fragen einer Gruppe als [(key, Text)] – für Auswertung und Graphen."""
    return [(q["key"], q["label"]) for q in questions(con, kind, "scale10")]


def question_keys(con):
    """Alle Spalten, die das Tagebuch speichern darf (auch gelöschte Fragen, damit nichts verloren geht)."""
    return [r["key"] for r in con.execute("SELECT key FROM questions") if KEY_RE.match(r["key"])]


def has_question(con, key):
    return bool(con.execute("SELECT 1 FROM questions WHERE key=? AND active=1", (key,)).fetchone())


def add_custom_question(con, label, kind):
    n = con.execute("SELECT COUNT(*) n FROM questions WHERE custom=1").fetchone()["n"] + 1
    key = f"q_{n}"
    while con.execute("SELECT 1 FROM questions WHERE key=?", (key,)).fetchone():
        n += 1
        key = f"q_{n}"
    add_questions(con, [(key, label, kind, "scale10", None, None, None)])
    con.execute("UPDATE questions SET custom=1 WHERE key=?", (key,))


def med_info(con):
    """Hauptmedikament heute (bzw. zuletzt) mit Wirkkurve, dazu alle anderen gleichzeitig genommenen."""
    from datetime import date
    act = active_meds(con, date.today().isoformat())
    if not act:
        regs = regimens(con)
        act = regs[-1]["meds"] if regs else []
    if not act:
        return None
    m = act[0]
    pub = lambda x: {"name": x["name"] or "Medikament", "label": x["label"], "substance": x.get("substance") or "",
                     "drug_class": x.get("drug_class") or "other", "class_label": x["class_label"],
                     "stimulant": x["is_stimulant"], "duration_h": x["duration"], "pk": x["pk"],
                     "level_note": x["level_note"], "unit": x.get("unit") or "mg"}
    return {**pub(m), "all": [pub(x) for x in act], "names": " + ".join(x["name"] for x in act)}


def project_name(con):
    return (get_setting(con, "project_name") or "").strip() or "Projekt"


def track_cycle(con):
    return get_setting(con, "track_cycle", "0") == "1"


def track_weight(con):
    return get_setting(con, "track_weight", "0") == "1"


SPORT_CATEGORIES = ["Cardio", "Kraft", "Abenteuer", "nicht zählen"]


def default_sport_category(typ):
    t = (typ or "").lower()
    if any(k in t for k in ("breath", "meditation", "yoga", "pilates", "walking")):
        return "nicht zählen"
    if any(k in t for k in ("hik", "climb", "boulder", "ski", "mountain", "kayak", "paddl",
                            "surf", "snow", "sail", "via_ferrata", "adventure")):
        return "Abenteuer"
    if any(k in t for k in ("strength", "hiit", "fitness_equipment", "crossfit")):
        return "Kraft"
    return "Cardio"


SPORT_LABELS = {"Cardio": "Rad / Cardio", "Kraft": "Kraft / Workout",
                "Abenteuer": "Draußen (Wandern, Skitour …)", "nicht zählen": "nicht zählen"}


def sport_category(con, typ, manual_cat=None):
    if manual_cat:
        return manual_cat
    return get_setting(con, "sport_cat_" + (typ or ""), None) or default_sport_category(typ)


def hrv_kind(con):
    """Welche HRV die Auswertung zeigt: 'rmssd' (Garmin, CSV „hrv“), sonst 'sdnn' (Apple Health), sonst None.
    Beide zusammen werden nie gemischt – sind RMSSD-Werte da, gilt nur RMSSD."""
    if con.execute("SELECT 1 FROM daily WHERE hrv_night IS NOT NULL LIMIT 1").fetchone():
        return "rmssd"
    if con.execute("SELECT 1 FROM daily WHERE hrv_sdnn IS NOT NULL LIMIT 1").fetchone():
        return "sdnn"
    return None


def upsert(con, table, row, key="date"):
    cols = list(row.keys())
    sql = (
        f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
        f"ON CONFLICT({key}) DO UPDATE SET "
        + ",".join(f"{c}=excluded.{c}" for c in cols if c != key)
    )
    con.execute(sql, [row[c] for c in cols])


def save_raw(con, date, kind, data):
    con.execute(
        "INSERT OR REPLACE INTO raw (date, kind, json) VALUES (?,?,?)",
        (date, kind, json.dumps(data)),
    )


def get_setting(con, key, default=None):
    r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def set_setting(con, key, value):
    con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", (key, value))


def hr_from_watch(con, day, start_local, minutes):
    """Ø und Max-Puls aus der Tagesmessung der Uhr für einen Zeitraum (für manuelle Einheiten)."""
    r = con.execute("SELECT points FROM hr_day WHERE date=?", (day,)).fetchone()
    if not r or not start_local or not minutes:
        return None, None
    m0 = int(start_local[11:13]) * 60 + int(start_local[14:16])
    vals = [hr for m, hr in json.loads(r["points"]) if m0 <= m <= m0 + minutes]
    if len(vals) < 3:
        return None, None
    return round(sum(vals) / len(vals)), max(vals)


def fill_manual_hr(con):
    """Manuelle Einheiten ohne Pulsangabe nachträglich mit Uhrdaten füllen."""
    for a in con.execute("SELECT * FROM activities WHERE source='manual' AND (avg_hr IS NULL OR hr_from_day=1)").fetchall():
        avg, mx = hr_from_watch(con, a["date"], a["start_local"], (a["duration_s"] or 0) / 60)
        if avg:
            con.execute("UPDATE activities SET avg_hr=?, max_hr=COALESCE(?, max_hr), hr_from_day=1 WHERE id=?",
                        (avg, mx, a["id"]))


# ---------- Phasen: frei benannte Zeiträume, von denen zwei miteinander verglichen werden ----------
ALL_MED = "all"  # Auswahl „seit Start“ = vom ersten Medikament bis heute


def _day(s):
    from datetime import date
    return date.fromisoformat(s)


def _iso(d):
    return d.isoformat()


def med_phase_name(name, dose, unit=None):
    return f"{(name or '').strip()} {dose_label(dose, unit)}".strip()


def sync_med_phases(con):
    """Zu jedem Zeitraum mit gleicher Medikation gibt es eine Phase (kind='med'), erkannt am Startdatum.
    Selbst vergebene Namen bleiben erhalten, solange das Startdatum gleich bleibt."""
    regs = regimens(con)
    have = {r["start"]: r for r in con.execute("SELECT * FROM phases WHERE kind='med'")}
    starts = {r["start"] for r in regs}
    for st, ph in have.items():
        if st not in starts:
            con.execute("DELETE FROM phases WHERE id=?", (ph["id"],))
    for r in regs:
        if r["start"] in have:
            con.execute("UPDATE phases SET end=? WHERE id=?", (r["end"], have[r["start"]]["id"]))
        else:
            con.execute("INSERT INTO phases (name, start, end, kind) VALUES (?,?,?,?)",
                        (r["label"], r["start"], r["end"], "med"))


def ensure_phases(con):
    """Beim ersten Mal: Phase „Vorher“ aus dem alten Vergleichszeitraum + eine Phase je Dosis anlegen."""
    from datetime import timedelta
    first = con.execute("SELECT date FROM medication ORDER BY date, id LIMIT 1").fetchone()
    if not get_setting(con, "phases_seeded") and first:
        days = int(get_setting(con, "baseline_days", "42"))
        s = _day(first["date"])
        con.execute("INSERT INTO phases (name, start, end, kind) VALUES (?,?,?,?)",
                    ("Vorher", _iso(s - timedelta(days=days)), _iso(s - timedelta(days=1)), "vorher"))
        set_setting(con, "phases_seeded", "1")
    sync_med_phases(con)
    con.commit()


def list_phases(con):
    ensure_phases(con)
    return [dict(r) for r in con.execute("SELECT * FROM phases ORDER BY start, id")]


def comparison(con):
    """Welche zwei Zeiträume verglichen werden: base (Vergleich) gegen med (seit Start oder eine Phase).
    Gibt Daten (date) und Beschriftungen zurück; ohne Medikament und ohne Phasen: None."""
    from datetime import date, timedelta
    phases = {str(p["id"]): p for p in list_phases(con)}
    first = con.execute("SELECT date, name FROM medication ORDER BY date, id LIMIT 1").fetchone()
    mn = med_names(con)
    vorher = next((p for p in phases.values() if p["kind"] == "vorher"), None)

    bp = phases.get(get_setting(con, "cmp_base") or "") or vorher
    med_key = get_setting(con, "cmp_med") or ALL_MED
    mp = phases.get(med_key) if med_key != ALL_MED else None

    if mp:
        m_from, m_to, m_label = _day(mp["start"]), (_day(mp["end"]) if mp["end"] else None), mp["name"]
    elif first:
        m_from, m_to, m_label = _day(first["date"]), None, f"seit {mn}"
    else:
        return None
    if bp:
        b_from = _day(bp["start"])
        b_to = _day(bp["end"]) if bp["end"] else m_from - timedelta(days=1)
        b_label = f"vor {mn}" if bp["kind"] == "vorher" else bp["name"]
    else:  # kein Vergleichszeitraum angelegt: wie früher die Tage vor Start
        days = int(get_setting(con, "baseline_days", "42"))
        b_from, b_to, b_label = m_from - timedelta(days=days), m_from - timedelta(days=1), f"vor {mn}"
    m_end = min(m_to, date.today()) if m_to else date.today()
    return {"base_from": b_from, "base_to": b_to, "base_label": b_label,
            "base_is_default": bool(bp is None or bp["kind"] == "vorher"),
            "base_id": str(bp["id"]) if bp else "", "med_id": str(mp["id"]) if mp else ALL_MED,
            "med_from": m_from, "med_to": m_to, "med_end": m_end, "med_label": m_label,
            "med_start": _day(first["date"]) if first else None}


def add_meds_from_form(con, f):
    """Ein oder mehrere Präparate ab einem Datum. Je Zeile: Auswahl aus der Liste oder „Anderes“ mit eigenen Angaben.
    Ein Präparat, das schon eingetragen ist, bekommt damit seine neue Dosis."""
    day = f.get("date") or ""
    if not day:
        return
    cols = {k: f.getlist(k) for k in ("preset", "dose", "name", "substance", "stimulant", "unit", "duration_h")}
    for i in range(len(cols["dose"])):
        g = lambda k: (cols[k][i] if i < len(cols[k]) else "") or ""
        dose, preset = g("dose").strip(), meds.PRESET_BY_KEY.get(g("preset"))
        if not dose:
            continue
        if preset:
            key, _, name, cls, _ = preset
            substance, stimulant, unit, duration = meds.CLASSES[cls]["label"], None, "mg", None
        else:
            name, key = g("name").strip(), None
            if not name:
                continue
            cls, substance = "other", g("substance").strip()
            stimulant = {"yes": 1, "no": 0}.get(g("stimulant"))
            unit = g("unit") if g("unit") in meds.UNITS else "mg"
            try:
                duration = float(g("duration_h").replace(",", ".")) or None
            except ValueError:
                duration = None
        con.execute("INSERT INTO medication (date, name, dose, notes, substance, drug_class, stimulant, unit, "
                    "duration_h, preset) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (day, name, dose, f.get("notes"), substance, cls, stimulant, unit, duration, key))
        # typische Nebenwirkungen des Wirkstoffs vorschlagen (bereits gelöschte bleiben gelöscht)
        add_questions(con, meds.default_questions(cls))
