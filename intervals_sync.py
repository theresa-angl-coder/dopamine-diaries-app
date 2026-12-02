"""Holt Uhrdaten über intervals.icu (Suunto, Polar, Coros, Wahoo, Oura … – alles, was dort verbunden ist).

intervals.icu ist eine kostenlose Trainingsseite. Die Uhr wird dort einmal verbunden; danach liefert die
Schnittstelle mit einem persönlichen Schlüssel (Einstellungen → Developer Settings → API Key):
- Tageswerte (wellness): Ruhepuls, HRV, Schlafdauer, Schlafwert, Ø Puls im Schlaf, Schritte, SpO2, Atmung → `daily`
- Trainings (activities): Sportart, Dauer, Distanz, Ø/Max-Puls → `activities`
- Puls während der Trainings (streams) → in den Puls-Tagesverlauf `hr_day` eingemischt
Einen Puls-Verlauf über den ganzen Tag und Stresswerte gibt es dort nicht.
Trainings, die nur über Strava zu intervals.icu kommen, gibt die Schnittstelle nicht heraus.

Anmeldung: HTTP Basic mit Benutzer „API_KEY“ und dem Schlüssel als Passwort; Athleten-Nr. „0“ = ich selbst.
"""
import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

import db

BASE = "https://intervals.icu/api/v1"
# Cloudflare vor intervals.icu blockt teils den Standard-Kennzeichner von Python → normaler Browser-Name
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) DopamineDiaries"

# intervals.icu-Sportart -> Typ wie bei Garmin (für db.default_sport_category) und Name
SPORTS = {
    "Run": ("running", "Laufen"), "TrailRun": ("trail_running", "Trailrun"), "VirtualRun": ("treadmill_running", "Laufband"),
    "Ride": ("cycling", "Radfahren"), "VirtualRide": ("indoor_cycling", "Indoor-Rad"),
    "MountainBikeRide": ("mountain_biking", "Mountainbike"), "GravelRide": ("gravel_cycling", "Gravel"),
    "EBikeRide": ("e_biking", "E-Bike"), "EMountainBikeRide": ("e_biking", "E-Mountainbike"),
    "Swim": ("lap_swimming", "Schwimmen"), "OpenWaterSwim": ("open_water_swimming", "Freiwasser"),
    "Walk": ("walking", "Gehen"), "Hike": ("hiking", "Wandern"),
    "WeightTraining": ("strength_training", "Krafttraining"), "Workout": ("training", "Training"),
    "Crossfit": ("hiit", "Crossfit"), "HighIntensityIntervalTraining": ("hiit", "HIIT"),
    "Yoga": ("yoga", "Yoga"), "Pilates": ("pilates", "Pilates"),
    "Elliptical": ("elliptical", "Crosstrainer"), "StairStepper": ("stair_climbing", "Stepper"),
    "Rowing": ("rowing", "Rudern"), "VirtualRow": ("indoor_rowing", "Rudergerät"),
    "NordicSki": ("cross_country_skiing", "Langlauf"), "VirtualSki": ("cross_country_skiing", "Langlauf indoor"),
    "AlpineSki": ("skiing", "Ski alpin"), "BackcountrySki": ("ski_touring", "Skitour"),
    "Snowboard": ("snowboarding", "Snowboard"), "Snowshoe": ("snowshoeing", "Schneeschuhwandern"),
    "RockClimbing": ("rock_climbing", "Klettern"), "Kayaking": ("kayaking", "Kajak"), "Canoeing": ("paddling", "Kanu"),
    "StandUpPaddling": ("stand_up_paddleboarding", "SUP"), "Surfing": ("surfing", "Surfen"),
    "Kitesurf": ("kitesurfing", "Kitesurfen"), "Windsurf": ("windsurfing", "Windsurfen"), "Sail": ("sailing", "Segeln"),
    "InlineSkate": ("inline_skating", "Inlineskaten"), "IceSkate": ("skating", "Eislaufen"),
    "Golf": ("golf", "Golf"), "Tennis": ("tennis", "Tennis"), "Badminton": ("badminton", "Badminton"),
    "Squash": ("squash", "Squash"), "Soccer": ("soccer", "Fußball"), "Velomobile": ("cycling", "Velomobil"),
    "Handcycle": ("cycling", "Handbike"), "Wheelchair": ("wheelchair", "Rollstuhl"),
}


class IntervalsError(RuntimeError):
    pass


def _key(con):
    return db.get_setting(con, "intervals_key", "") or ""


def is_connected(con=None):
    con = con or db.connect()
    return bool(_key(con))


def _get(key, path, **params):
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    req = urllib.request.Request(f"{BASE}{path}" + (f"?{q}" if q else ""), headers={
        "Authorization": "Basic " + base64.b64encode(f"API_KEY:{key}".encode()).decode(),
        "Accept": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise IntervalsError("intervals.icu kennt diesen Schlüssel nicht. Bitte in Schritt 3 noch einmal den ganzen API Key kopieren und einfügen.") from None
        if e.code == 429:
            raise IntervalsError("intervals.icu: zu viele Abrufe – bitte später noch einmal.") from None
        raise IntervalsError(f"intervals.icu antwortet mit Fehler {e.code}.") from None
    except urllib.error.URLError as e:
        raise IntervalsError(f"intervals.icu nicht erreichbar ({e.reason}). Internetverbindung prüfen.") from None


def check_key(key):
    """Prüft den Schlüssel und gibt den Namen bei intervals.icu zurück."""
    me = _get(key.strip(), "/athlete/0") or {}
    return me.get("name") or " ".join(x for x in (me.get("firstname"), me.get("lastname")) if x) or "intervals.icu"


def connect(con, key):
    name = check_key(key)
    db.set_setting(con, "intervals_key", key.strip())
    db.set_setting(con, "intervals_name", name)
    return name


def disconnect(con):
    con.execute("DELETE FROM settings WHERE key IN ('intervals_key', 'intervals_name', 'intervals_synced_from')")


def _num(v, lo=None, hi=None):
    if v is None or isinstance(v, bool):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if v <= 0 or (lo is not None and v < lo) or (hi is not None and v > hi):
        return None
    return v


def wellness_row(w):
    """Ein Tag von intervals.icu → Spalten in `daily` (nur vorhandene Werte, damit nichts überschrieben wird)."""
    day = (w.get("id") or "")[:10]
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return None
    row = {
        "resting_hr": _num(w.get("restingHR"), 25, 150),
        "hrv_night": _num(w.get("hrv"), 1, 300),          # RMSSD
        "hrv_sdnn": _num(w.get("hrvSDNN"), 1, 400),
        "sleep_sec": _num(w.get("sleepSecs"), 600, 20 * 3600),
        "sleep_score": _num(w.get("sleepScore"), 0, 100),
        "sleep_avg_hr": _num(w.get("avgSleepingHR"), 25, 150),
        "steps": _num(w.get("steps")),
        "spo2_avg": _num(w.get("spO2"), 50, 100),
        "resp_avg": _num(w.get("respiration"), 3, 60),
    }
    row = {k: v for k, v in row.items() if v is not None}
    return {"date": day, **row} if row else None


def activity_row(a):
    """Ein Training von intervals.icu → Zeile in `activities` (None für leere Strava-Platzhalter)."""
    st = (a.get("start_date_local") or "").replace("T", " ")[:19]
    if not a.get("id") or len(st) < 16:
        return None
    typ, label = SPORTS.get(a.get("type") or "", ((a.get("type") or "other").lower(), a.get("type") or "Training"))
    dur = a.get("elapsed_time") or a.get("moving_time")
    return {
        "id": "icu-" + str(a["id"]), "date": st[:10], "start_local": st, "type": typ,
        "name": db.activity_name(a.get("name")) or label,
        "duration_s": dur, "distance_m": a.get("distance") or a.get("icu_distance"),
        "avg_hr": _num(a.get("average_heartrate"), 30, 250), "max_hr": _num(a.get("max_heartrate"), 30, 250),
        "avg_speed": a.get("average_speed"), "training_load": a.get("icu_training_load"),
        "source": "intervals",
    }


def hr_points(start_local, streams):
    """Puls-Stream eines Trainings → {Tag: {Minute seit Mitternacht: Ø Puls}}."""
    by = {s.get("type"): s.get("data") or [] for s in (streams or []) if isinstance(s, dict)}
    hr, t = by.get("heartrate") or [], by.get("time") or []
    if not hr:
        return {}
    if len(t) != len(hr):
        t = list(range(len(hr)))   # ohne Zeit-Stream: eine Messung pro Sekunde annehmen
    t0 = datetime.strptime(start_local[:19], "%Y-%m-%d %H:%M:%S" if len(start_local) >= 19 else "%Y-%m-%d %H:%M")
    acc = {}
    for s, v in zip(t, hr):
        if not v or s is None or not (30 <= v <= 250):
            continue
        ts = t0 + timedelta(seconds=s)
        acc.setdefault(ts.date().isoformat(), {}).setdefault(ts.hour * 60 + ts.minute, []).append(v)
    return {d: {m: round(sum(v) / len(v)) for m, v in mins.items()} for d, mins in acc.items()}


def _merge_hr(con, pts):
    for day, mins in pts.items():
        old = con.execute("SELECT points FROM hr_day WHERE date=?", (day,)).fetchone()
        merged = {m: v for m, v in json.loads(old["points"])} if old else {}
        merged.update(mins)
        db.upsert(con, "hr_day", {"date": day, "points": json.dumps(sorted([m, v] for m, v in merged.items()))})


def _history_start(con):
    """Wie weit zurück beim ersten Abgleich: Vergleichszeitraum vor dem Medikament (Sport: länger)."""
    med = con.execute("SELECT MIN(date) d FROM medication").fetchone()["d"]
    start = datetime.strptime(med, "%Y-%m-%d").date() if med else date.today()
    days = max(int(db.get_setting(con, "baseline_days", "90") or 90),
               int(db.get_setting(con, "sport_baseline_days", "365") or 365))
    return start - timedelta(days=days)


def run_sync(days=7, log=print):
    con = db.connect()
    key = _key(con)
    if not key:
        raise IntervalsError("Noch nicht mit intervals.icu verbunden.")
    today = date.today()
    start = today - timedelta(days=days - 1)
    done = db.get_setting(con, "intervals_synced_from")
    first = _history_start(con)
    if not done or done > first.isoformat():   # einmalig die ältere Zeit nachholen
        start = min(start, first)
        log(f"Hole Daten seit {start.strftime('%d.%m.%Y')} von intervals.icu (einmalig, dauert etwas) …")
    else:
        log("Hole Tageswerte von intervals.icu …")

    nd = 0
    for w in _get(key, "/athlete/0/wellness", oldest=start.isoformat(), newest=today.isoformat()) or []:
        row = wellness_row(w)
        if row:
            db.upsert(con, "daily", row)
            nd += 1
    con.commit()

    log("Hole Trainings …")
    acts = _get(key, "/athlete/0/activities", oldest=start.isoformat(), newest=today.isoformat() + "T23:59:59") or []
    na, skipped = 0, 0
    for a in acts:
        row = activity_row(a)
        if not row:
            skipped += 1
            continue
        known = con.execute("SELECT 1 FROM activities WHERE id=?", (row["id"],)).fetchone()
        db.upsert(con, "activities", row, key="id")
        na += 1
        if not known and a.get("has_heartrate") is not False:
            try:
                streams = _get(key, f"/activity/{a['id']}/streams", types="heartrate,time")
                _merge_hr(con, hr_points(row["start_local"], streams))
            except IntervalsError as e:
                log(f"Puls zu „{row['name']}“ fehlt: {e}")
        if na % 20 == 0:
            log(f"{na} Trainings …")
            con.commit()

    db.fill_manual_hr(con)
    if not done or done > first.isoformat():
        db.set_setting(con, "intervals_synced_from", first.isoformat())
    now = datetime.now()
    db.set_setting(con, "last_sync", now.strftime("%d.%m.%Y %H:%M"))
    db.set_setting(con, "last_sync_iso", now.isoformat(timespec="minutes"))
    con.commit()
    msg = f"Fertig: {nd} Tage, {na} Trainings von intervals.icu."
    if skipped:
        msg += f" {skipped} Trainings kamen über Strava – die gibt intervals.icu nicht weiter."
    log(msg)
    return nd, na
