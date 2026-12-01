"""Holt Tageswerte von Garmin Connect und speichert sie lokal.

Erstes Mal im Terminal ausführen (fragt nach Garmin-Login, speichert nur Tokens, nie das Passwort):
    .venv/bin/python garmin_sync.py --login
Danach:
    .venv/bin/python garmin_sync.py --days 60
"""
import argparse
import getpass
import sys
import warnings
from datetime import date, datetime, timedelta
from pathlib import Path

warnings.filterwarnings("ignore")

from garminconnect import Garmin  # noqa: E402

import db  # noqa: E402

TOKEN_DIR = str(db.DB_PATH.parent / "garmin_tokens")   # neben der Datenbank im Benutzerordner
TOKEN_FILE = Path(TOKEN_DIR) / "garmin_tokens.json"   # garminconnect >= 0.3 (ohne garth)


def g(d, *path):
    """Sicherer Zugriff auf verschachtelte Werte."""
    for p in path:
        if d is None:
            return None
        d = d.get(p) if isinstance(d, dict) else None
    return d


_transport = {"checked": False}


def _choose_transport():
    """garminconnect nimmt curl_cffi (gibt sich als Browser aus), sobald es installiert ist – auch ohne Ausweichweg.
    Hinter manchen Netzwerk-Erweiterungen (VPN, Tailscale, Firmen-Filter) hängt curl_cffi aber minutenlang,
    während normales requests sofort durchkommt. Dann für diesen Programmlauf auf requests umschalten."""
    if _transport["checked"]:
        return
    _transport["checked"] = True
    try:
        from garminconnect import client as gc_client
    except ImportError:
        return
    if not getattr(gc_client, "HAS_CFFI", False):
        return
    url = "https://sso.garmin.com/"
    try:
        gc_client.cffi_requests.get(url, impersonate="chrome", timeout=8)
        return   # curl_cffi geht – so lassen (bevorzugter Weg)
    except Exception as e:
        cffi_err = e
    try:
        import requests
        requests.get(url, timeout=8)
    except Exception:
        return   # gar kein Netz – nichts umstellen, der Fehler kommt dann aus der Anmeldung
    gc_client.HAS_CFFI = False
    print(f"Garmin: curl_cffi kommt nicht durch ({cffi_err.__class__.__name__}), nehme requests.", file=sys.stderr)


def _prepare_token_dir():
    """Ordner für die Anmeldung anlegen; alte garth-Tokens (bis garminconnect 0.2) entfernen – sie gelten nicht mehr."""
    d = Path(TOKEN_DIR)
    d.mkdir(parents=True, exist_ok=True)
    for old in ("oauth1_token.json", "oauth2_token.json"):
        (d / old).unlink(missing_ok=True)


def login_interactive():
    email = input("Garmin E-Mail: ").strip()
    pw = getpass.getpass("Garmin Passwort (wird nicht gespeichert): ")
    _prepare_token_dir()
    _choose_transport()
    api = Garmin(email, pw, prompt_mfa=lambda: input("Bestätigungscode: ").strip())
    api.login(TOKEN_DIR)   # meldet sich an und speichert die Tokens in TOKEN_DIR/garmin_tokens.json
    print(f"Angemeldet als {api.full_name}. Tokens gespeichert.")
    return api


def login_web(email, password, prompt_mfa):
    """Login aus der App. prompt_mfa() blockiert, bis der Code im Fenster eingegeben wurde.
    Gespeichert werden nur die Tokens, nie das Passwort."""
    _prepare_token_dir()
    _choose_transport()
    api = Garmin(email, password, prompt_mfa=prompt_mfa)
    api.login(TOKEN_DIR)
    if not TOKEN_FILE.exists():
        raise RuntimeError("Anmeldung gelungen, aber die Tokens konnten nicht gespeichert werden.")
    api = get_api()  # prüft, dass die gespeicherten Tokens funktionieren
    return api.full_name or api.display_name


def is_connected():
    return TOKEN_FILE.exists()


def logout():
    import shutil
    shutil.rmtree(TOKEN_DIR, ignore_errors=True)


def get_api():
    _choose_transport()
    api = Garmin()
    api.login(TOKEN_DIR)
    return api


def safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:  # einzelne fehlende Werte sollen den Sync nicht abbrechen
        print(f"  ! {fn.__name__}: {e}", file=sys.stderr)
        return None


def parse_stress(summary):
    """Stress-/Erholungsdauer (Sekunden) und Body-Battery-Aufladung aus der Tageszusammenfassung."""
    return {
        "stress_rest_s": summary.get("restStressDuration"),
        "stress_low_s": summary.get("lowStressDuration"),
        "stress_med_s": summary.get("mediumStressDuration"),
        "stress_high_s": summary.get("highStressDuration"),
        "stress_act_s": summary.get("activityStressDuration"),
        "bb_sleep_charge": summary.get("bodyBatteryDuringSleep"),
        "bb_wake": summary.get("bodyBatteryAtWakeTime"),
    }


def backfill_stress(con):
    """Stresswerte aus bereits gespeicherten Rohdaten nachtragen (ohne neuen Abruf)."""
    import json
    for r in con.execute("SELECT r.date, r.json FROM raw r JOIN daily d ON d.date = r.date "
                         "WHERE r.kind='summary' AND d.stress_rest_s IS NULL").fetchall():
        row = parse_stress(json.loads(r["json"]))
        if any(v is not None for v in row.values()):
            db.upsert(con, "daily", {"date": r["date"], **row})


def sync_day(api, con, day: str):
    summary = safe(api.get_user_summary, day) or {}
    hrv = safe(api.get_hrv_data, day) or {}
    sleep = safe(api.get_sleep_data, day) or {}
    hr = safe(api.get_heart_rates, day) or {}
    resp = safe(api.get_respiration_data, day) or {}
    stress = safe(api.get_stress_data, day) or {}

    for kind, data in [("summary", summary), ("hrv", hrv), ("sleep", sleep),
                       ("hr", hr), ("resp", resp), ("stress", stress)]:
        if data:
            db.save_raw(con, day, kind, data)

    s = g(sleep, "dailySleepDTO") or {}
    sleep_hr = [p.get("value") for p in (sleep.get("sleepHeartRate") or []) if p.get("value")]

    def ts(ms):
        return datetime.fromtimestamp(ms / 1000).strftime("%H:%M") if ms else None

    row = {
        "date": day,
        "resting_hr": summary.get("restingHeartRate") or hr.get("restingHeartRate"),
        "min_hr": summary.get("minHeartRate"),
        "max_hr": summary.get("maxHeartRate"),
        "hrv_night": g(hrv, "hrvSummary", "lastNightAvg"),
        "hrv_weekly": g(hrv, "hrvSummary", "weeklyAvg"),
        "hrv_status": g(hrv, "hrvSummary", "status"),
        "sleep_sec": s.get("sleepTimeSeconds"),
        "deep_sec": s.get("deepSleepSeconds"),
        "light_sec": s.get("lightSleepSeconds"),
        "rem_sec": s.get("remSleepSeconds"),
        "awake_sec": s.get("awakeSleepSeconds"),
        "sleep_score": g(s, "sleepScores", "overall", "value"),
        # *TimestampLocal ist bereits Lokalzeit als "UTC"-ms kodiert
        "sleep_start": datetime.utcfromtimestamp(s["sleepStartTimestampLocal"] / 1000).strftime("%H:%M")
        if s.get("sleepStartTimestampLocal") else None,
        "sleep_end": datetime.utcfromtimestamp(s["sleepEndTimestampLocal"] / 1000).strftime("%H:%M")
        if s.get("sleepEndTimestampLocal") else None,
        "sleep_avg_hr": round(sum(sleep_hr) / len(sleep_hr), 1) if sleep_hr else None,
        "avg_stress": summary.get("averageStressLevel"),
        "max_stress": summary.get("maxStressLevel"),
        "bb_high": summary.get("bodyBatteryHighestValue"),
        "bb_low": summary.get("bodyBatteryLowestValue"),
        "steps": summary.get("totalSteps"),
        "resp_avg": resp.get("avgWakingRespirationValue") or summary.get("avgWakingRespirationValue"),
        "spo2_avg": summary.get("averageSpo2"),
        **parse_stress(summary),
    }
    # Garmin liefert negative Stresswerte für "keine Messung"
    for k in ("avg_stress", "max_stress"):
        if row[k] is not None and row[k] < 0:
            row[k] = None
    db.upsert(con, "daily", row)

    pts = []
    for t, v in hr.get("heartRateValues") or []:
        if t and v:
            lt = datetime.fromtimestamp(t / 1000)
            pts.append([lt.hour * 60 + lt.minute, v])
    if pts:
        import json
        db.upsert(con, "hr_day", {"date": day, "points": json.dumps(pts)})


def sync_activities(api, con, start: str, end: str):
    acts = safe(api.get_activities_by_date, start, end) or []
    recent = (date.today() - timedelta(days=3)).isoformat()
    for a in acts:
        aid = str(a.get("activityId"))
        st = a.get("startTimeLocal") or ""
        db.save_raw(con, aid, "activity", a)
        # RPE (Anstrengung 1-10) steht nur in den Details, wenn er auf der Uhr eingetragen wurde.
        # Details nur für neue oder ganz frische Einheiten abrufen (RPE wird oft nachträglich eingetragen).
        rpe = a.get("directWorkoutRpe")
        known = con.execute("SELECT rpe_garmin FROM activities WHERE id=?", (aid,)).fetchone()
        if rpe is None and known is not None and st[:10] < recent:
            rpe = known["rpe_garmin"] * 10 if known["rpe_garmin"] else None
        elif rpe is None:
            detail = safe(api.connectapi, f"/activity-service/activity/{aid}") or {}
            rpe = g(detail, "summaryDTO", "directWorkoutRpe")
        db.upsert(con, "activities", {
            "id": aid,
            "date": st[:10],
            "start_local": st,
            "type": g(a, "activityType", "typeKey"),
            "name": db.activity_name(a.get("activityName")),
            "duration_s": a.get("duration"),
            "distance_m": a.get("distance"),
            "avg_hr": a.get("averageHR"),
            "max_hr": a.get("maxHR"),
            "avg_speed": a.get("averageSpeed"),
            "training_load": a.get("activityTrainingLoad"),
            "rpe_garmin": rpe / 10 if rpe else None,  # Garmin speichert 10-100
            "z1": a.get("hrTimeInZone_1"), "z2": a.get("hrTimeInZone_2"), "z3": a.get("hrTimeInZone_3"),
            "z4": a.get("hrTimeInZone_4"), "z5": a.get("hrTimeInZone_5"),
            "bb_diff": a.get("differenceBodyBattery"),
        }, key="id")
    return len(acts)


def backfill_history(api, con, log):
    """Fehlende ältere Daten für die eingestellten Vergleichszeiträume nachholen."""
    med = con.execute("SELECT MIN(date) d FROM medication").fetchone()["d"]
    if not med:
        return
    start = datetime.strptime(med, "%Y-%m-%d").date()
    body_from = start - timedelta(days=int(db.get_setting(con, "baseline_days", "90")))
    sport_from = start - timedelta(days=int(db.get_setting(con, "sport_baseline_days", "365")))
    first = con.execute("SELECT MIN(date) d FROM daily").fetchone()["d"]
    first = datetime.strptime(first, "%Y-%m-%d").date() if first else date.today()
    d = body_from
    while d < first:
        log(f"Hole ältere Tageswerte {d.strftime('%d.%m.%Y')} …")
        sync_day(api, con, d.isoformat())
        con.commit()
        d += timedelta(days=1)
    done = db.get_setting(con, "activities_synced_from")
    if not done or done > sport_from.isoformat():
        log(f"Hole Sporteinheiten seit {sport_from.strftime('%d.%m.%Y')} (einmalig, dauert etwas) …")
        n = sync_activities(api, con, sport_from.isoformat(), date.today().isoformat())
        db.set_setting(con, "activities_synced_from", sport_from.isoformat())
        con.commit()
        log(f"{n} Sporteinheiten geladen.")


def backfill_stress_day(api, con, log):
    """Stressverlauf über den Tag (alle 3 min) für ältere Tage einmalig nachholen."""
    days = [r["date"] for r in con.execute(
        "SELECT d.date FROM daily d LEFT JOIN raw r ON r.date = d.date AND r.kind = 'stress' "
        "WHERE r.date IS NULL ORDER BY d.date DESC").fetchall()]
    for i, day in enumerate(days):
        if i % 10 == 0:
            log(f"Hole Stressverlauf {i + 1}/{len(days)} …")
        data = safe(api.get_stress_data, day)
        db.save_raw(con, day, "stress", data or {})   # auch leer speichern, damit nicht jedes Mal neu
        con.commit()


def run_sync(days: int = 7, log=print):
    api = get_api()
    con = db.connect()
    today = date.today()
    start = today - timedelta(days=days - 1)
    d = start
    while d <= today:
        log(f"Hole {d.isoformat()} …")
        sync_day(api, con, d.isoformat())
        con.commit()
        d += timedelta(days=1)
    backfill_stress(con)
    backfill_history(api, con, log)
    backfill_stress_day(api, con, log)
    n = sync_activities(api, con, start.isoformat(), today.isoformat())
    db.fill_manual_hr(con)
    db.set_setting(con, "last_sync", datetime.now().strftime("%d.%m.%Y %H:%M"))
    db.set_setting(con, "last_sync_iso", datetime.now().isoformat(timespec="minutes"))
    con.commit()
    log(f"Fertig: {days} Tage, {n} Aktivitäten.")
    return days, n


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--login", action="store_true", help="Bei Garmin anmelden")
    p.add_argument("--days", type=int, default=7, help="Wie viele Tage zurück abrufen")
    args = p.parse_args()
    if args.login:
        login_interactive()
    run_sync(args.days)
