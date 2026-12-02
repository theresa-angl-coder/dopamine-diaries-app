"""Erzeugt erfundene Testdaten in data/demo.db (nur zum Ausprobieren und für Screenshots).
Start: TRACKER_DB=data/demo.db .venv/bin/python demo_data.py && TRACKER_DB=data/demo.db .venv/bin/python app.py
"""
import json
import os
import random
from datetime import date, datetime, timedelta, timezone

os.environ.setdefault("TRACKER_DB", "data/demo.db")
import db  # noqa: E402

random.seed(4)
if db.DB_PATH.exists():
    db.DB_PATH.unlink()
con = db.connect()
today = date.today()
start = today - timedelta(days=24)
MED_SQL = "INSERT INTO medication (date,name,dose,notes,substance,drug_class,unit,preset) VALUES (?,?,?,?,?,?,?,?)"
con.execute(MED_SQL, (start.isoformat(), "Elvanse", "20", "Beginn", "Lisdexamfetamin", "ldx", "mg", "elvanse"))
con.execute(MED_SQL, ((start + timedelta(days=14)).isoformat(), "Elvanse", "30", "Erhöhung", "Lisdexamfetamin", "ldx", "mg", "elvanse"))

d = today - timedelta(days=60)
while d <= today:
    on = d >= start
    k = (d - start).days if on else -1
    eff = (6 if k < 14 else 9) * (1 - 0.3 * min(k % 14, 10) / 10) if on else 0
    day = d.isoformat()
    db.upsert(con, "daily", {
        "date": day, "resting_hr": round(52 + eff + random.gauss(0, 2)),
        "hrv_night": round(68 - eff * 1.6 + random.gauss(0, 5)),
        "sleep_avg_hr": round(55 + eff * 0.7 + random.gauss(0, 2)),
        "sleep_sec": (7.4 - eff * 0.08 + random.gauss(0, 0.5)) * 3600,
        "deep_sec": (1.3 - eff * 0.03 + random.gauss(0, 0.2)) * 3600,
        "rem_sec": (1.6 - eff * 0.04 + random.gauss(0, 0.2)) * 3600,
        "light_sec": (4.0 + random.gauss(0, 0.4)) * 3600,
        "awake_sec": (0.3 + eff * 0.03 + abs(random.gauss(0, 0.1))) * 3600,
        "sleep_end": "06:%02d" % random.randint(0, 30),
        "sleep_score": round(80 - eff * 1.5 + random.gauss(0, 6)),
        "avg_stress": round(26 + eff * 1.3 + random.gauss(0, 4)),
        "bb_high": round(88 - eff + random.gauss(0, 5)), "steps": random.randint(6000, 15000),
        "stress_rest_s": (9 - eff * 0.15) * 3600, "stress_low_s": 2.4 * 3600, "stress_med_s": (0.8 + eff * 0.2) * 3600,
        "stress_high_s": (0.4 + eff * 0.15) * 3600, "stress_act_s": 4 * 3600, "bb_sleep_charge": round(52 - eff + random.gauss(0, 4)),
    })
    pts = []
    for m in range(0, 1440, 2):
        h = m / 60
        hr = 55 if h < 7 or h > 23 else 68 + 6 * (12 < h < 18)
        if on and 8 < h < 15:
            hr += eff * 1.4
        pts.append([m, round(hr + random.gauss(0, 4))])
    db.upsert(con, "hr_day", {"date": day, "points": json.dumps(pts)})
    # Stressverlauf im Garmin-Format (alle 3 min; Zeitstempel GMT, hier = lokal)
    t0 = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
    sv = []
    for m in range(0, 1440, 3):
        h = m / 60
        if h < 6.5 or h > 23:
            v = random.randint(5, 22)
        else:
            v = 28 + 14 * (16 < h < 20) + 10 * (8 < h < 10) + random.gauss(0, 14)
            if on and 9 < h < 15:
                v += eff * 3.5
            if random.random() < .08:
                v = -2
        sv.append([t0 + m * 60000, round(max(-2, min(99, v)))])
    db.save_raw(con, day, "stress", {"startTimestampGMT": f"{day}T00:00:00.0", "startTimestampLocal": f"{day}T00:00:00.0",
                                     "stressValuesArray": sv})
    if d.weekday() in (0, 4):
        db.upsert(con, "activities", {
            "id": day + "k", "date": day, "start_local": f"{day} 17:30:00", "type": "strength_training",
            "name": "Krafttraining", "duration_s": 3600, "avg_hr": round(105 + eff * 1.2 + random.gauss(0, 3)),
            "max_hr": 150, "avg_speed": 0}, key="id")
    if d.weekday() == 6 and d.day % 2:
        db.upsert(con, "activities", {
            "id": day + "h", "date": day, "start_local": f"{day} 10:00:00", "type": "hiking",
            "name": "Bergtour", "duration_s": 5 * 3600, "avg_hr": round(112 + eff + random.gauss(0, 3)),
            "max_hr": 160, "avg_speed": 0.9}, key="id")
    if d.weekday() in (1, 3, 5):
        speed = random.uniform(10, 12.5) / 3.6
        db.upsert(con, "activities", {
            "id": day, "date": day, "start_local": f"{day} 18:00:00", "type": "running", "name": "Lauf",
            "duration_s": 2700, "distance_m": speed * 2700, "avg_speed": speed,
            "avg_hr": round(100 + 4.5 * speed * 3.6 + eff * 0.9 + random.gauss(0, 2)),
            "max_hr": 175, "training_load": random.randint(60, 120)}, key="id")
    if on:
        se = lambda base: max(0, min(10, round(base * eff / 6 + random.gauss(0, 1))))
        db.upsert(con, "diary", {
            "date": day, "med_taken": 1, "med_time": "07:30", "dose_mg": 20 if k < 14 else 30,
            "dry_mouth": se(5), "tummy": se(2), "cannabis": 0,
            "eff_focus": random.randint(5, 9), "eff_start": random.randint(4, 8), "eff_prioritize": random.randint(4, 8),
            "eff_daily": random.randint(5, 9), "focus_hours": random.choice([2, 3, 3.5, 4, 5]),
            "project_hours": random.choice([0, 1, 1.5, 2]),
            "adhd_symptoms": max(0, min(10, round(6 - eff * 0.5 + random.gauss(0, 1.5)))),
            "wear_off_time": "16:%02d" % random.randint(0, 59) if random.random() < 0.6 else None,
            "rebound": max(0, min(10, round(4 + random.gauss(0, 2)))) if random.random() < 0.7 else None,
            "sick": 1 if k in (8, 9) else 0,
            "skin": random.choice([0, 0, 0, 1, 2]) if random.random() < .5 else 0, "menses": 1 if 18 <= k <= 22 else 0,
            "palpitations": se(4), "restlessness": se(3), "headache": se(2), "appetite_loss": se(5),
            "sleep_problems": se(4), "tingly_head": se(2), "mood": random.randint(5, 8),
            "focus": random.randint(6, 9), "energy": random.randint(4, 8),
            "caffeine": random.randint(0, 3), "alcohol": 0, "training": 2 if d.weekday() in (1, 3, 5) else 0,
            "notes": "Herzrasen beim Treppensteigen, ca. 11 Uhr" if k == 15 else None,
            "weight_kg": round(64.2 - k * 0.06 + (0.9 if 16 <= k <= 22 else 0) + random.gauss(0, .35), 1)
                         if random.random() < .6 else None})
        for aid in (day, day + "k", day + "h"):
            if con.execute("SELECT 1 FROM activities WHERE id=?", (aid,)).fetchone():
                db.upsert(con, "activity_feedback", {"activity_id": aid, "rpe": random.randint(4, 8),
                          "palpitations": 1 if eff > 6 and random.random() < .4 else 0,
                          "dizziness": 1 if random.random() < .1 else 0}, key="activity_id")
    d += timedelta(days=1)
db.set_setting(con, "last_sync", "Demo")
db.set_setting(con, "patient_name", "Demo-Person")
db.set_setting(con, "project_name", "Projekt")
db.set_setting(con, "track_cycle", "1")
db.set_setting(con, "track_weight", "1")
con.commit()
print("Demo-Daten erzeugt:", db.DB_PATH)
