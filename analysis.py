"""Auswertung: Vergleichszeitraum vor dem Medikament vs. Wochen danach."""
import json
from datetime import date, datetime, timedelta
from statistics import mean, median, pstdev

import cycle
import db

METRICS = [
    # key, Label, Einheit, Nachkommastellen, "höher ist schlechter?"
    ("resting_hr", "Ruhepuls", "bpm", 0, True),
    ("sleep_avg_hr", "Ø Puls im Schlaf", "bpm", 0, True),
    ("hrv_night", "HRV (Nacht-Ø)", "ms", 0, False),
    ("sleep_h", "Schlafdauer", "h", 1, False),
    ("deep_h", "Tiefschlaf", "h", 1, False),
    ("rem_h", "REM-Schlaf", "h", 1, False),
    ("sleep_score", "Schlafwert", "", 0, False),
    ("avg_stress", "Ø Stress", "", 0, True),
    ("bb_high", "Body Battery max.", "", 0, False),
]

# Zeitfenster relativ zur Einnahme (Minuten)
PRE_WINDOW = (-120, 0)
POST_WINDOWS = [("1–4 h", 60, 240), ("4–8 h", 240, 480), ("8–12 h", 480, 720)]
SPORT_RECOVERY_MIN = 45


def _d(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


def _min(t):
    """'HH:MM' -> Minuten seit Mitternacht; alles andere (leer, 'unklar') -> None."""
    if not t or len(t) < 5 or t[2] != ":":
        return None
    return int(t[:2]) * 60 + int(t[3:5])


def stats(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return {"mean": mean(vals), "sd": pstdev(vals) if len(vals) > 1 else 0, "n": len(vals)}


HRV_SDNN_LABEL = "HRV-SDNN (Apple, Tages-Ø)"


def load(con):
    daily = []
    sdnn = db.hrv_kind(con) == "sdnn"   # Apple misst SDNN statt RMSSD: eigene Beschriftung, nie gemischt
    for r in con.execute("SELECT * FROM daily ORDER BY date"):
        r = dict(r)
        if sdnn:
            r["hrv_night"] = r.get("hrv_sdnn")
        for k in ("sleep", "deep", "light", "rem", "awake"):
            v = r.get(k + "_sec")
            r[k + "_h"] = v / 3600 if v else None
        daily.append(r)
    diary = {r["date"]: dict(r) for r in con.execute("SELECT * FROM diary ORDER BY date")}
    # Medikations-Zeiträume (für Markierungen in den Graphen): label = alles, dose = kurz
    regs = db.regimens(con)
    single = len({m["name"] for r in regs for m in r["meds"]}) == 1 and all(len(r["meds"]) == 1 for r in regs)
    meds = [{"date": r["start"], "label": r["label"],
             "dose": db.dose_label(r["meds"][0]["dose"], r["meds"][0].get("unit")) if single else r["label"]}
            for r in regs]
    acts = []
    for r in con.execute("SELECT a.*, f.rpe, f.palpitations, f.dizziness, f.feel, f.notes AS fb_notes "
                         "FROM activities a LEFT JOIN activity_feedback f ON f.activity_id = a.id "
                         "ORDER BY a.start_local"):
        a = dict(r)
        a["cat"] = db.sport_category(con, a["type"], a.get("manual_cat"))
        a["rpe_any"] = a.get("rpe_garmin") or a.get("rpe")
        if a["cat"] != "nicht zählen":
            acts.append(a)
    return daily, diary, meds, acts


def analyse(con):
    daily, diary, meds, acts = load(con)
    today = date.today()
    # Vergleich zweier Phasen (Einstellungen): „base“ = Vergleichszeitraum, Wochen = Phase ab `start` bis `end`
    cmp = db.comparison(con)
    start = cmp["med_from"] if cmp else None
    end = cmp["med_end"] if cmp else today
    b_from, b_to = (cmp["base_from"], cmp["base_to"]) if cmp else (None, None)
    baseline_days = (b_to - b_from).days + 1 if cmp else int(db.get_setting(con, "baseline_days", "42"))
    sick = {d for d, e in diary.items() if e.get("sick")}

    def period(day_str):
        d = _d(day_str)
        if start is None:
            return None
        if b_from <= d <= b_to:
            return "base"
        if start <= d <= end:
            return (d - start).days // 7 + 1
        return None

    def in_med(day_str):
        return bool(start) and start <= _d(day_str) <= end

    n_weeks = ((end - start).days // 7 + 1) if start and end >= start else 0

    # --- Tabelle: Vergleichszeitraum vs. jede Woche (Krankheitstage ausgenommen) ---
    healthy = [r for r in daily if r["date"] not in sick]
    table = []
    hrv_kind = db.hrv_kind(con)
    for key, label, unit, dec, higher_bad in METRICS:
        if key == "hrv_night" and hrv_kind == "sdnn":
            label = HRV_SDNN_LABEL
        base = stats([r[key] for r in healthy if period(r["date"]) == "base"])
        since = stats([r[key] for r in healthy if isinstance(period(r["date"]), int)])
        weeks = []
        for w in range(1, n_weeks + 1):
            s = stats([r[key] for r in healthy if period(r["date"]) == w])
            cell = None
            if s:
                cell = {"mean": s["mean"], "n": s["n"]}
                if base:
                    delta = s["mean"] - base["mean"]
                    cell["delta"] = delta
                    thresh = max(base["sd"], 0.05 * abs(base["mean"]) or 1)
                    worse = delta > 0 if higher_bad else delta < 0
                    cell["flag"] = "worse" if (abs(delta) >= thresh and worse) else (
                        "better" if abs(delta) >= thresh else "")
            weeks.append(cell)
        if base or any(weeks):
            table.append({"key": key, "label": label, "unit": unit, "dec": dec,
                          "base": base, "since": since, "weeks": weeks})

    # --- Tagebuch-Wochenmittel ---
    symptom_table = []
    side_fields = db.fields(con, "side")
    groups = ([(k, l, "side") for k, l in side_fields]
              + [(k, l, "effect") for k, l in db.fields(con, "effect")]
              + [(k, l, "well") for k, l in db.fields(con, "well")])
    for key, label, kind in groups:
        weeks = [stats([e.get(key) for d, e in diary.items() if period(d) == w])
                 for w in range(1, n_weeks + 1)]
        if any(weeks):
            symptom_table.append({"key": key, "label": label, "kind": kind, "weeks": weeks,
                                  "side_effect": kind == "side"})
    fh = [stats([e.get("focus_hours") for d, e in diary.items() if period(d) == w]) for w in range(1, n_weeks + 1)]
    if any(fh):
        symptom_table.append({"key": "focus_hours", "label": "Stunden konzentriert drangeblieben", "kind": "effect",
                              "weeks": fh, "side_effect": False, "unit": "h"})
    symptom_table.sort(key=lambda r: {"effect": 0, "side": 1, "well": 2}[r["kind"]])
    wear_off = [_min(e["wear_off_time"]) for e in diary.values() if _min(e.get("wear_off_time"))]

    # --- Einnahmezeiten ---
    known = [_min(e["med_time"]) for e in diary.values() if e.get("med_time") and e.get("med_taken")]
    intake_median = median(known) if known else None

    def intake_for(day):
        """Einnahmezeit (Minuten) an einem Tag unter Medikation, sonst None."""
        e = diary.get(day)
        if e and not e.get("med_taken"):
            return None
        if e and e.get("med_time"):
            return _min(e["med_time"])
        return intake_median

    # --- Sport-Zeitfenster (werden aus Puls-Tagesverläufen entfernt) ---
    act_windows = {}
    for a in acts:
        if not a["start_local"] or not a["duration_s"]:
            continue
        st = datetime.strptime(a["start_local"][:16], "%Y-%m-%d %H:%M")
        m0 = st.hour * 60 + st.minute
        a["start_min"] = m0
        act_windows.setdefault(a["date"], []).append((m0 - 5, m0 + a["duration_s"] / 60 + SPORT_RECOVERY_MIN))

    # --- Puls vor vs. nach Einnahme, am selben Tag ---
    by_date = {r["date"]: r for r in daily}
    gaps = []
    for d in by_date:
        p = period(d)
        I, w = (intake_for(d) if p not in (None, "base") else None), _min(by_date[d].get("sleep_end"))
        if I is not None and w is not None and 0 <= I - w <= 240:
            gaps.append(I - w)
    wake_gap = median(gaps) if gaps else None
    per_day = []
    clock_base, clock_med = {}, {}
    aligned = {"base": {}, "med": {}}
    for r in con.execute("SELECT * FROM hr_day ORDER BY date"):
        day, p = r["date"], period(r["date"])
        if p is None or day in sick:
            continue
        grp = "base" if p == "base" else "med"
        wake = _min(by_date.get(day, {}).get("sleep_end"))
        # Ø-Tagesprofil nach Uhrzeit (ohne Sport), getrennt vor / seit dem Medikament
        wins0 = act_windows.get(day, [])
        target = clock_base if grp == "base" else clock_med
        for m, hr in json.loads(r["points"]):
            if not any(a <= m <= b for a, b in wins0):
                target.setdefault(int(m // 15), []).append(hr)
            # vorher: gleicher Abstand zum Aufwachen wie bei der üblichen Einnahme,
            # damit der normale Anstieg nach dem Aufstehen als Vergleich dient
            I = (wake + wake_gap) if (wake is not None and wake_gap is not None) else intake_median
        else:
            I = intake_for(day)
        if I is None:
            continue
        wake = wake or 0
        wins = act_windows.get(day, [])
        pts = [(m - I, hr) for m, hr in json.loads(r["points"])
               if m >= wake + 15 and not any(a <= m <= b for a, b in wins)]

        def win(lo, hi):
            v = [hr for rel, hr in pts if lo <= rel < hi]
            return round(mean(v), 1) if len(v) >= 10 else None

        row = {"date": day, "group": grp, "pre": win(*PRE_WINDOW),
               "post": [win(lo, hi) for _, lo, hi in POST_WINDOWS]}
        if row["pre"] is not None or any(row["post"]):
            per_day.append(row)
        for rel, hr in pts:
            if -120 <= rel < 840:
                aligned[grp].setdefault(int(rel // 30), []).append(hr)

    bins = list(range(-4, 28))
    aligned_curve = {
        "labels": [("Einnahme" if b == 0 else f"{b * 30 / 60:+.1f}".replace(".0", "").replace(".5", ",5") + " h") for b in bins],
        "base": [round(mean(aligned["base"][b]), 1) if len(aligned["base"].get(b, [])) >= 20 else None for b in bins],
        "med": [round(mean(aligned["med"][b]), 1) if len(aligned["med"].get(b, [])) >= 20 else None for b in bins],
    }

    def rise_stats(grp):
        out = []
        for i in range(len(POST_WINDOWS)):
            v = [d["post"][i] - d["pre"] for d in per_day
                 if d["group"] == grp and d["pre"] is not None and d["post"][i] is not None]
            out.append({"mean": mean(v), "n": len(v)} if v else None)
        return out

    # Wirkkurven aller heute genommenen Präparate, verschoben um ihre übliche Einnahmezeit (Ø Tagebuch)
    mi = db.med_info(con)
    extra_times = {}
    for e in diary.values():
        for name, x in (json.loads(e["extra_meds"]) if e.get("extra_meds") else {}).items():
            if x.get("taken") and _min(x.get("time")) is not None:
                extra_times.setdefault(name, []).append(_min(x["time"]))
    med_curves = []
    for i, m in enumerate((mi or {}).get("all", [])):
        t = intake_median if i == 0 else (median(extra_times[m["name"]]) if m["name"] in extra_times else None)
        off = 0 if i == 0 or t is None or intake_median is None else (t - intake_median) / 60
        med_curves.append({"name": m["name"], "pk": m["pk"], "offset_h": round(off, 2), "main": i == 0,
                           "time_known": i == 0 or t is not None})

    intake = {
        "clock_base": [round(mean(clock_base[b]), 1) if len(clock_base.get(b, [])) >= 20 else None
                       for b in range(96)],
        "clock_med": [round(mean(clock_med[b]), 1) if len(clock_med.get(b, [])) >= 3 else None
                      for b in range(96)],
        "median": intake_median,
        "per_day": [d for d in per_day if d["group"] == "med"],
        "rise_base": rise_stats("base"),
        "rise_med": rise_stats("med"),
        "pre_base": stats([d["pre"] for d in per_day if d["group"] == "base"]),
        "pre_med": stats([d["pre"] for d in per_day if d["group"] == "med"]),
        "windows": [w[0] for w in POST_WINDOWS],
        "curve": aligned_curve,
        "wear_off_median": median(wear_off) if wear_off else None,
        "wear_off_n": len(wear_off),
        "rebound": stats([e.get("rebound") for e in diary.values()]),
    }

    # --- Sport nach Kategorie (eigener, längerer Vergleichszeitraum) ---
    sport_days = int(db.get_setting(con, "sport_baseline_days", "365"))

    # Standard-Vergleich („vorher“): längerer Sport-Zeitraum vor Start; eigene Phase: genau deren Tage
    sb_from = (start - timedelta(days=sport_days)) if start and cmp["base_is_default"] else b_from
    sb_to = (start - timedelta(days=1)) if start and cmp["base_is_default"] else b_to

    def speriod(day_str):
        if not day_str or start is None:
            return None
        d = _d(day_str)
        if sb_from <= d <= sb_to:
            return "base"
        return "med" if start <= d <= end else None

    hr_cache = {}

    def recovery(a):
        """Puls 30–60 Min. nach Trainingsende minus Ruhepuls des Tages (kleiner = schnellere Erholung)."""
        if "start_min" not in a or not a["duration_s"]:
            return None
        if a["date"] not in hr_cache:
            r = con.execute("SELECT points FROM hr_day WHERE date=?", (a["date"],)).fetchone()
            hr_cache[a["date"]] = json.loads(r["points"]) if r else []
        end = a["start_min"] + a["duration_s"] / 60
        rest = (by_date.get(a["date"]) or {}).get("resting_hr")
        v = [hr for m, hr in hr_cache[a["date"]] if end + 30 <= m <= end + 60]
        others = [w for w in act_windows.get(a["date"], []) if w[0] < end + 60 and w[1] > end + 30 + SPORT_RECOVERY_MIN]
        if len(v) < 5 or not rest or others:
            return None
        return mean(v) - rest

    for a in acts:
        a["recovery"] = recovery(a)
        hours = (a["duration_s"] or 0) / 3600
        a["bb_per_h"] = (-a["bb_diff"] / hours) if a.get("bb_diff") is not None and hours > 0.25 else None

    # Puls bei gleicher Anstrengung: Erwartungswert aus RPE (lineare Regression im Vergleichszeitraum)
    rpe_model = {}
    for cat in ["Cardio", "Kraft", "Abenteuer"]:
        pts = [(a["rpe_any"], a["avg_hr"]) for a in acts
               if a["cat"] == cat and a["rpe_any"] and a["avg_hr"] and speriod(a["date"]) == "base"]
        if len(pts) >= 5:
            xs, ys = zip(*pts)
            mx, my = mean(xs), mean(ys)
            var = sum((x - mx) ** 2 for x in xs)
            rpe_model[cat] = (mx, my, sum((x - mx) * (y - my) for x, y in pts) / var if var else 0, len(pts))
    for a in acts:
        m = rpe_model.get(a["cat"])
        a["hr_vs_rpe"] = (a["avg_hr"] - (m[1] + m[2] * (a["rpe_any"] - m[0]))) if m and a["rpe_any"] and a["avg_hr"] else None

    synced_from = db.get_setting(con, "activities_synced_from")
    covered = sb_from if start else today
    if synced_from:
        covered = max(covered, _d(synced_from))
    base_weeks = max(1, ((sb_to - covered).days + 1) / 7) if start else 1
    med_weeks = max(1 / 7, ((end - start).days + 1) / 7) if start else 1
    sport_cats = []
    cat_base_hr = {}
    for cat in ["Cardio", "Kraft", "Abenteuer"]:
        b = [a for a in acts if a["cat"] == cat and speriod(a["date"]) == "base" and a["date"] not in sick]
        m = [a for a in acts if a["cat"] == cat and speriod(a["date"]) == "med" and a["date"] not in sick]
        if not b and not m:
            continue

        def agg(lst, weeks):
            def st(k):
                v = (stats([a.get(k) for a in lst]) or {}).get("mean")
                return None if v is None else round(v, 1) + 0.0  # kein "-0"
            return {"n": len(lst), "per_week": len(lst) / weeks,
                    "avg_hr": st("avg_hr"), "max_hr": st("max_hr"), "rpe": st("rpe_any"),
                    "recovery": st("recovery"), "bb_per_h": st("bb_per_h"), "hr_vs_rpe": st("hr_vs_rpe"),
                    "minutes": (stats([(a["duration_s"] or 0) / 60 for a in lst]) or {}).get("mean"),
                    "n_palp": len([a for a in lst if (a.get("palpitations") or 0) > 0]),
                    "n_dizzy": len([a for a in lst if (a.get("dizziness") or 0) > 0]),
                    "n_feedback": len([a for a in lst if a.get("palpitations") is not None])}

        cb, cm = agg(b, base_weeks), agg(m, med_weeks)
        cat_base_hr[cat] = cb["avg_hr"]
        sport_cats.append({"cat": cat, "base": cb, "med": cm,
                           "delta_hr": (cm["avg_hr"] - cb["avg_hr"]) if cm["avg_hr"] and cb["avg_hr"] else None,
                           "rpe_model_n": rpe_model.get(cat, (0, 0, 0, 0))[3]})

    sessions = []
    for a in acts:
        p = speriod(a["date"])
        if p is None:
            continue
        I = intake_for(a["date"]) if p != "base" else None
        zones = [a.get(f"z{i}") or 0 for i in range(1, 6)]
        total = sum(zones)
        sessions.append({
            "id": a["id"], "date": a["date"], "time": (a["start_local"] or "")[11:16], "cat": a["cat"],
            "name": a["name"], "period": p, "source": a.get("source") or "garmin",
            "hr_from_day": bool(a.get("hr_from_day")),
            "minutes": round((a["duration_s"] or 0) / 60), "avg_hr": a["avg_hr"], "max_hr": a["max_hr"],
            "rpe": a["rpe_any"], "rpe_from_watch": bool(a.get("rpe_garmin")),
            "recovery": round(a["recovery"]) if a["recovery"] is not None else None,
            "bb_per_h": round(a["bb_per_h"], 1) if a["bb_per_h"] is not None else None,
            "hr_vs_rpe": round(a["hr_vs_rpe"]) if a["hr_vs_rpe"] is not None else None,
            "palpitations": a.get("palpitations"), "dizziness": a.get("dizziness"), "notes": a.get("fb_notes"),
            "hard_share": round(100 * (zones[3] + zones[4]) / total) if total else None,
            "after_intake": round((a["start_min"] - I) / 60, 1) if I is not None and "start_min" in a else None,
            "delta": (a["avg_hr"] - cat_base_hr[a["cat"]]) if a["avg_hr"] and cat_base_hr.get(a["cat"]) else None,
            "sick": a["date"] in sick,
        })

    # Cardio: Puls bei gleicher Geschwindigkeit (häufigste Cardio-Sportart mit Tempo)
    speed_cmp = None
    typed = {}
    for a in acts:
        if (a["cat"] == "Cardio" and (a["avg_speed"] or 0) > 0.5 and a["avg_hr"]
                and period(a["date"]) is not None and (a["duration_s"] or 0) > 600 and a["date"] not in sick):
            typed.setdefault(a["type"], []).append(a)
    if typed:
        typ, lst = max(typed.items(), key=lambda kv: len(kv[1]))
        base_pts = [(a["avg_speed"] * 3.6, a["avg_hr"]) for a in lst if period(a["date"]) == "base"]
        med_pts = [(a["avg_speed"] * 3.6, a["avg_hr"]) for a in lst if period(a["date"]) != "base"]
        diff = None
        if len(base_pts) >= 4 and med_pts:
            xs, ys = zip(*base_pts)
            mx, my = mean(xs), mean(ys)
            var = sum((x - mx) ** 2 for x in xs)
            slope = sum((x - mx) * (y - my) for x, y in base_pts) / var if var else 0
            diff = mean([y - (my + slope * (x - mx)) for x, y in med_pts])
        names = {"running": "Laufen", "cycling": "Radfahren", "road_biking": "Rennrad",
                 "lap_swimming": "Schwimmen", "treadmill_running": "Laufband",
                 "indoor_cycling": "Indoor-Rad", "mountain_biking": "Mountainbike"}
        speed_cmp = {"type": names.get(typ, typ), "base": base_pts, "med": med_pts, "diff": diff,
                     "n_base": len(base_pts), "n_med": len(med_pts)}

    # --- Stress & Erholung: Ø Stunden pro Tag ---
    skeys = [("stress_rest_s", "Erholung"), ("stress_low_s", "niedrig"), ("stress_med_s", "mittel"),
             ("stress_high_s", "hoch"), ("stress_act_s", "Aktivität")]

    def stress_block(rows):
        out = {}
        for k, _ in skeys:
            st_ = stats([r.get(k) for r in rows])
            out[k] = round(st_["mean"] / 3600, 2) if st_ else None
        out["bb_sleep_charge"] = (stats([r.get("bb_sleep_charge") for r in rows]) or {}).get("mean")
        out["avg_stress"] = (stats([r.get("avg_stress") for r in rows]) or {}).get("mean")
        out["n"] = len([r for r in rows if r.get("stress_rest_s") is not None])
        return out

    stress = {"labels": [l for _, l in skeys], "keys": [k for k, _ in skeys],
              "base": stress_block([r for r in healthy if period(r["date"]) == "base"]),
              "weeks": [stress_block([r for r in healthy if period(r["date"]) == w]) for w in range(1, n_weeks + 1)]}
    stress["med"] = stress_block([r for r in healthy if period(r["date"]) not in (None, "base")])
    # „Haut schlechter“ (falls als Frage aktiv): Tage pro Woche (vorher: Ø Tage pro Woche)
    def skin_days(p):
        es = [e for d, e in diary.items() if period(d) == p and e.get("skin") is not None]
        return (len([e for e in es if e["skin"]]), len(es))
    hb, hb_n = skin_days("base")
    stress["skin"] = {"base": round(hb / hb_n * 7, 1) if hb_n >= 7 else None,
                       "weeks": [skin_days(w)[0] if skin_days(w)[1] else None for w in range(1, n_weeks + 1)]}

    # --- Ø 24 Stunden (Sunburst): Schlafphasen + Wachzeit nach Garmin-Stressstufe ---
    # Garmin zählt den Schlaf zur „Erholung“ – davon wird die Schlafzeit abgezogen, damit nichts doppelt zählt.
    # Rest bis 24 h = Uhr nicht getragen / keine Messung. Heute (unvollständig) und Teil-Tage (< 12 h Messung) fallen raus.
    day_keys = ["deep", "rem", "light", "bed_awake", "rest", "low", "med", "high", "act", "none"]

    def day_split(r):
        sl = [r.get(k) for k in ("deep_h", "rem_h", "light_h")]
        st_ = [(r.get(k) or 0) / 3600 for k, _ in skeys]
        if r["date"] >= today.isoformat() or not all(sl) or r.get("stress_rest_s") is None or sum(st_) < 12:
            return None
        asleep = sum(sl)
        bed = asleep + (r.get("awake_h") or 0)
        if bed >= 24:
            return None
        wake = [max(0.0, st_[0] - asleep)] + st_[1:]
        if sum(wake) > 24 - bed:
            f = (24 - bed) / sum(wake)
            wake = [v * f for v in wake]
        vals = sl + [r.get("awake_h") or 0] + wake + [24 - bed - sum(wake)]
        return dict(zip(day_keys, vals))

    def day_block(rows):
        ds = [x for x in (day_split(r) for r in rows) if x]
        return {"n": len(ds), **({k: round(mean(d[k] for d in ds), 2) for k in day_keys} if ds else {})}

    day24 = {"base": day_block([r for r in healthy if period(r["date"]) == "base"]),
             "med": day_block([r for r in healthy if period(r["date"]) not in (None, "base")])}

    # --- Stress nach Uhrzeit (Windrose): Ø Minuten pro Stunde in Stress niedrig / mittel / hoch ---
    # Garmin-Stresswerte alle ~3 min: 0–25 Erholung, 26–50 niedrig, 51–75 mittel, 76–100 hoch, < 0 = keine Messung/Bewegung.
    def stress_points(day):
        r = con.execute("SELECT json FROM raw WHERE date=? AND kind='stress'", (day,)).fetchone()
        if not r:
            return None
        js = json.loads(r["json"] or "{}")
        arr = js.get("stressValuesArray") or []
        try:
            off = (datetime.fromisoformat(js["startTimestampLocal"][:19]) - datetime.fromisoformat(js["startTimestampGMT"][:19])).total_seconds()
        except (KeyError, TypeError, ValueError):
            off = 0
        pts = [((ts / 1000 + off) % 86400 / 60, v) for ts, v in arr if ts is not None and v is not None]
        return pts if len(pts) >= 240 else None   # < ~12 h Messung → Teil-Tag

    def hour_block(rows):
        acc, n = [[0.0, 0.0, 0.0] for _ in range(24)], 0
        for r in rows:
            if r["date"] >= today.isoformat():
                continue
            pts = stress_points(r["date"])
            if not pts:
                continue
            n += 1
            step = 3.0
            for m, v in pts:
                lvl = 0 if 26 <= v <= 50 else 1 if 51 <= v <= 75 else 2 if v >= 76 else None
                if lvl is not None:
                    acc[int(m // 60) % 24][lvl] += step
        return {"n": n, "hours": [[round(x / n, 1) for x in h] for h in acc] if n else []}

    stress_hours = {"base": hour_block([r for r in healthy if period(r["date"]) == "base"]),
                    "med": hour_block([r for r in healthy if period(r["date"]) not in (None, "base")])}

    # --- Schlaf: Wochenmittel seit Start vs. vorher ---
    def sleep_block(rows, label):
        g_ = lambda k: (stats([r.get(k) for r in rows]) or {}).get("mean")
        return {"label": label, "deep_h": g_("deep_h"), "rem_h": g_("rem_h"), "light_h": g_("light_h"),
                "awake_h": g_("awake_h"), "sleep_h": g_("sleep_h"), "score": g_("sleep_score"),
                "hr": g_("sleep_avg_hr"), "n": len([r for r in rows if r.get("sleep_h")])}

    sleep_weeks = [sleep_block([r for r in healthy if period(r["date"]) == "base"], "vorher")]
    sleep_weeks += [sleep_block([r for r in healthy if period(r["date"]) == w], f"Woche {w}") for w in range(1, n_weeks + 1)]

    # --- auffällige Tage ---
    base_stats = {m[0]: stats([r[m[0]] for r in healthy if period(r["date"]) == "base"]) for m in METRICS}
    flagged = []
    all_days = sorted(set(by_date) | set(diary))
    for d in all_days:
        if not in_med(d):
            continue
        reasons = []
        r = by_date.get(d, {})
        if d in sick:
            reasons.append("krank")
        for key, label, unit, dec, higher_bad in METRICS[:3]:
            b, v = base_stats.get(key), r.get(key)
            if b and v is not None and b["sd"] > 0:
                z = (v - b["mean"]) / b["sd"]
                if (z >= 2 and higher_bad) or (z <= -2 and not higher_bad):
                    reasons.append(f"{label} {v:.0f} {unit} (normal {b['mean']:.0f})")
        e = diary.get(d)
        if e:
            for key, label in side_fields:
                if (e.get(key) or 0) >= 7:
                    reasons.append(f"{label}: {e[key]}/10")
            if (e.get("adhd_symptoms") or 0) >= 7:
                reasons.append(f"ADHS-Symptome trotz Medikament: {e['adhd_symptoms']}/10")
            if _min(e.get("wear_off_time")) is not None:
                reasons.append(f"Wirkung ließ nach um {e['wear_off_time']}")
        if reasons or (e and e.get("notes")):
            flagged.append({"date": d, "reasons": reasons, "notes": (e or {}).get("notes") or ""})

    # --- Tagesreihen für Diagramme ---
    lo = min(b_from, start) if start else (today - timedelta(days=60))
    series_days = [r for r in daily if _d(r["date"]) >= lo]
    series = {"dates": [r["date"] for r in series_days], "sick": sorted(d for d in sick if _d(d) >= lo)}
    for key in [m[0] for m in METRICS] + ["light_h", "awake_h", "bb_sleep_charge"]:
        series[key] = [round(r[key], 2) if r.get(key) is not None else None for r in series_days]
    diary_dates = sorted(d for d in diary if _d(d) >= lo)
    series["diary_dates"] = diary_dates
    for key, *_ in groups:
        series["d_" + key] = [diary[d].get(key) for d in diary_dates]
    series["d_focus_hours"] = [diary[d].get("focus_hours") for d in diary_dates]
    series["d_project_hours"] = [diary[d].get("project_hours") for d in diary_dates]
    series["d_med_taken"] = [diary[d].get("med_taken") for d in diary_dates]
    series["d_med_time"] = [diary[d].get("med_time") for d in diary_dates]
    series["d_skin"] = [diary[d].get("skin") for d in diary_dates] if db.has_question(con, "skin") else None
    series["d_menses"] = [diary[d].get("menses") for d in diary_dates] if db.track_cycle(con) else None
    series["sport_minutes"] = {}
    idx = {d: i for i, d in enumerate(series["dates"])}
    for a in acts:
        if a["date"] in idx:
            arr = series["sport_minutes"].setdefault(a["cat"], [0] * len(series["dates"]))
            arr[idx[a["date"]]] += round((a["duration_s"] or 0) / 60)

    result = {
        "start": start.isoformat() if start else None,
        "baseline_days": baseline_days,
        "n_weeks": n_weeks,
        "meds": meds,
        "table": table,
        "symptom_table": symptom_table,
        "flagged": flagged,
        "intake": intake,
        "sport_cats": sport_cats,
        "sport_days": sport_days,
        "stress": stress,
        "sleep_weeks": sleep_weeks,
        "day24": day24,
        "stress_hours": stress_hours,
        "sport_labels": db.SPORT_LABELS,
        "cat_base_hr": cat_base_hr,
        "sessions": sessions,
        "sport": speed_cmp,
        "series": series,
        "n_sick": len([d for d in sick if in_med(d)]),
        "n_diary": len([d for d in diary if in_med(d)]),
        "n_days": len([r for r in daily if in_med(r["date"])]),
        "med_start": cmp["med_start"].isoformat() if cmp and cmp["med_start"] else None,
        "med_info": mi,
        "med_curves": med_curves,
        "project_name": db.project_name(con),
        "has_rebound": db.has_question(con, "rebound"),
        "has_skin": db.has_question(con, "skin"),
        "hrv_kind": hrv_kind,
        "cmp": {"base_from": b_from.isoformat(), "base_to": b_to.isoformat(), "base_label": cmp["base_label"],
                "med_label": cmp["med_label"], "med_end": end.isoformat(),
                "med_open": cmp["med_to"] is None, "base_is_default": cmp["base_is_default"]} if cmp else None,
    }
    cyc = cycle.compute(con, daily, diary, acts, result["med_start"]) if db.track_cycle(con) else None
    if cyc:
        result["cycle"], day_bin, phases = cyc
        result["sport_cycle"] = cycle.sport_form(con, acts, daily, day_bin, phases)
    result["weight"] = weight_weeks(con, diary, result["med_start"]) if db.track_weight(con) else None
    result["flags"] = compute_flags(con, result)
    return result


def weight_weeks(con, diary, med_start, max_weeks=26):
    """Gewicht als Ø pro Kalenderwoche (Mo–So), dazu Appetitlosigkeit (Ø 0–10) und Wochen mit Periode.
    Vergleich: Ø vor dem Medikament (falls es Werte davor gibt), sonst die erste Woche mit Gewicht."""
    days = {d: e["weight_kg"] for d, e in diary.items() if e.get("weight_kg")}
    if not days:
        return None
    today = date.today()
    monday = lambda d: d - timedelta(days=d.weekday())
    first = max(monday(_d(min(days))), monday(today) - timedelta(weeks=max_weeks - 1))
    app_on = db.has_question(con, "appetite_loss")
    per_days = set()
    if db.track_cycle(con):
        for p in con.execute("SELECT start, end FROM periods"):
            d, e = _d(p["start"]), _d(p["end"] or p["start"])
            while d <= e:
                per_days.add(d.isoformat()); d += timedelta(days=1)
        per_days |= {d for d, e in diary.items() if e.get("menses")}
    weeks, wk = [], first
    while wk <= today:
        span = [(wk + timedelta(days=i)).isoformat() for i in range(7)]
        kg = [days[d] for d in span if d in days]
        app = [diary[d]["appetite_loss"] for d in span if d in diary and diary[d].get("appetite_loss") is not None]
        weeks.append({"from": span[0], "to": span[-1], "label": wk.strftime("%d.%m."),
                      "mean": round(mean(kg), 1) if kg else None, "n": len(kg), "min": min(kg) if kg else None,
                      "max": max(kg) if kg else None, "appetite": round(mean(app), 1) if app else None,
                      "period": any(d in per_days for d in span)})
        wk += timedelta(weeks=1)
    pre = [v for d, v in days.items() if med_start and d < med_start]
    base = stats(pre) if len(pre) >= 3 else None
    filled = [w for w in weeks if w["mean"] is not None]
    if base:
        ref, ref_label = base["mean"], "Ø vorher"
    else:
        ref, ref_label = filled[0]["mean"], "Woche ab " + filled[0]["label"]
    now = filled[-1]
    change = round(now["mean"] - ref, 1)
    pct = round(change / ref * 100, 1) if ref else 0
    # erst ab zwei Wochen Abstand zum Vergleich aussagekräftig
    enough = bool(base) or len(filled) >= 3
    return {"weeks": weeks, "base": base, "ref": round(ref, 1), "ref_label": ref_label, "now": now["mean"],
            "now_label": now["label"], "change": change, "pct": pct, "enough": enough, "has_appetite": app_on,
            "has_period": bool(per_days), "n": len(days)}


def day_profile(con, a, day):
    """Puls eines Tages (10-Min.-Mittel) + Ø vor dem Medikament nach Uhrzeit + Sport + Einnahme."""
    r = con.execute("SELECT points FROM hr_day WHERE date=?", (day,)).fetchone()
    bins = {}
    for m, hr in (json.loads(r["points"]) if r else []):
        bins.setdefault(int(m // 10), []).append(hr)
    day_pts = [round(mean(bins[b]), 1) if b in bins else None for b in range(144)]
    base = a["intake"]["clock_base"]
    base_10 = [base[(b * 10) // 15] for b in range(144)]
    medc = a["intake"]["clock_med"]
    med_10 = [medc[(b * 10) // 15] for b in range(144)]
    e = con.execute("SELECT med_time, med_taken FROM diary WHERE date=?", (day,)).fetchone()
    intake = _min(e["med_time"]) if e and e["med_taken"] else None
    if intake is None and a["med_start"] and day >= a["med_start"] and not (e and not e["med_taken"]):
        intake = a["intake"]["median"]
    sport = []
    for s in a["sessions"]:
        if s["date"] == day and s["time"]:
            m0 = _min(s["time"])
            sport.append({"from": m0 / 10, "to": (m0 + s["minutes"]) / 10, "label": s["name"] or s["cat"]})
    return {"date": day, "points": day_pts, "base": base_10, "med": med_10,
            "intake": intake / 10 if intake is not None else None, "sport": sport,
            "has_data": any(v is not None for v in day_pts)}


def side_effect_grid(con, days=14):
    """Matrix Nebenwirkungen x letzte Tage für die Übersicht."""
    today = date.today()
    dates = [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    rows = {r["date"]: dict(r) for r in con.execute(
        "SELECT * FROM diary WHERE date>=?", (dates[0],))}
    grid = []
    for key, label in db.fields(con, "side"):
        grid.append({"label": label, "vals": [rows.get(d, {}).get(key) for d in dates]})
    return {"dates": dates, "rows": grid}


def compute_flags(con, a):
    """Auffällige (warn) und bedenkliche (alert) Werte. Faustregeln, keine medizinischen Grenzwerte."""
    flags = []

    def add(level, title, detail):
        flags.append({"level": level, "title": title, "detail": detail})

    if not a["start"]:
        return flags
    rows = {t["key"]: t for t in a["table"]}

    def week_cmp(key, label, unit, higher_bad, abs_alert):
        r = rows.get(key)
        if not r or not r["base"] or not r["weeks"]:
            return
        cur = next((w for w in reversed(r["weeks"]) if w and w["n"] >= 2), None)
        if not cur:
            return
        b, sd = r["base"]["mean"], r["base"]["sd"] or 1
        d = cur["mean"] - b
        z = d / sd * (1 if higher_bad else -1)
        txt = f"{b:.0f} → {cur['mean']:.0f} {unit}"
        if z >= 2 or (abs_alert and abs(d) >= abs_alert and z > 0):
            add("alert", label, txt)
        elif z >= 1:
            add("warn", label, txt)

    week_cmp("resting_hr", "Ruhepuls", "bpm", True, 10)
    week_cmp("hrv_night", "HRV-SDNN" if a.get("hrv_kind") == "sdnn" else "HRV", "ms", False, None)
    week_cmp("sleep_avg_hr", "Puls im Schlaf", "bpm", True, 10)

    since = (date.today() - timedelta(days=7)).isoformat()
    high_rhr = con.execute("SELECT date, resting_hr FROM daily WHERE date>=? AND resting_hr>=100", (since,)).fetchall()
    for r in high_rhr:
        add("alert", "Ruhepuls über 100", f"{_d(r['date']).strftime('%d.%m.')}: {r['resting_hr']:.0f} bpm")

    sl = rows.get("sleep_h")
    if sl and sl["base"] and sl["weeks"] and sl["weeks"][-1] and sl["weeks"][-1]["n"] >= 2:
        d = sl["weeks"][-1]["mean"] - sl["base"]["mean"]
        txt = f"{sl['base']['mean']:.1f} → {sl['weeks'][-1]['mean']:.1f} h/Nacht".replace(".", ",")
        if d <= -2:
            add("alert", "Weniger Schlaf", txt)
        elif d <= -1:
            add("warn", "Weniger Schlaf", txt)

    I = a["intake"]
    rb, rm = I["rise_base"][0], I["rise_med"][0]
    if rb and rm:
        extra = rm["mean"] - rb["mean"]
        txt = f"1–4 h danach {rm['mean']:+.0f} bpm (vorher {rb['mean']:+.0f})"
        if extra >= 15:
            add("alert", "Puls nach Einnahme", txt)
        elif extra >= 8:
            add("warn", "Puls nach Einnahme", txt)
    for d in I["per_day"]:
        if d["date"] < since:
            continue
        top = max([v for v in d["post"] if v] or [0])
        if top >= 110:
            add("alert", "Puls in Ruhe über 110", f"{_d(d['date']).strftime('%d.%m.')}: Ø {top:.0f} bpm über Stunden")
        elif top >= 100:
            add("warn", "Puls in Ruhe über 100", f"{_d(d['date']).strftime('%d.%m.')}: Ø {top:.0f} bpm über Stunden")

    sb, sm = a["stress"]["base"], a["stress"]["med"]
    if sb.get("stress_high_s") and sm.get("stress_high_s") and sm["n"] >= 2:
        if sm["stress_high_s"] >= 2 * sb["stress_high_s"] and sm["stress_high_s"] - sb["stress_high_s"] >= 1:
            add("warn", "Hoher Stress", f"{sb['stress_high_s']:.1f} → {sm['stress_high_s']:.1f} h/Tag".replace(".", ","))

    diary = [dict(r) for r in con.execute("SELECT * FROM diary WHERE date>=?", (since,))]
    palp_days = [e for e in diary if (e.get("palpitations") or 0) >= 7]
    if len(palp_days) >= 3:
        add("alert", "Starkes Herzklopfen", f"an {len(palp_days)} von 7 Tagen")
    strong = sorted({lbl.split(" /")[0] for e in diary for k, lbl in db.fields(con, "side")
                     if (e.get(k) or 0) >= 7 and not (k == "palpitations" and len(palp_days) >= 3)})
    if strong:
        add("warn", "Nebenwirkungen ≥ 7/10", ", ".join(strong))
    adhd = [e["adhd_symptoms"] for e in diary if e.get("adhd_symptoms") is not None]
    if len(adhd) >= 3 and mean(adhd) >= 6:
        add("warn", "Wirkung reicht evtl. nicht", f"ADHS-Symptome Ø {mean(adhd):.0f}/10")

    for s in a["sessions"]:
        if s["period"] != "med":
            continue
        when = f"{_d(s['date']).strftime('%d.%m.')} ({s['name'] or a['sport_labels'].get(s['cat'], s['cat'])})"
        if (s["palpitations"] or 0) == 2 or (s["dizziness"] or 0) == 2:
            add("alert", "Beschwerden beim Sport",
                when + ": " + ", ".join(x for x, v in [("Herzklopfen", s["palpitations"]), ("Schwindel", s["dizziness"])] if v == 2))
        elif (s["palpitations"] or 0) == 1 or (s["dizziness"] or 0) == 1:
            add("warn", "Beschwerden beim Sport",
                when + ": " + ", ".join(x for x, v in [("Herzklopfen", s["palpitations"]), ("Schwindel", s["dizziness"])] if v == 1))
    for c in a["sport_cats"]:
        b, m = c["base"].get("recovery"), c["med"].get("recovery")
        if b is not None and m is not None and m - b >= 5:
            add("warn", f"Erholung nach Sport ({a['sport_labels'][c['cat']].split(' ')[0]})", f"{b:+.0f} → {m:+.0f} bpm")

    w = a.get("weight")
    if w and w["enough"] and abs(w["pct"]) >= 5:
        txt = f"{w['ref']:.1f} → {w['now']:.1f} kg ({w['pct']:+.1f} %)".replace(".", ",").replace("-", "−")
        add("alert" if w["pct"] <= -10 else "warn", "Gewicht gesunken" if w["pct"] < 0 else "Gewicht gestiegen", txt)

    # Gleiches Thema = ein Zettel: Angaben untereinander, Farbe nach der ernsteren Stufe
    topic = {"Puls in Ruhe über 110": "Puls in Ruhe über 100"}
    merged = {}
    for f in flags:
        t = topic.get(f["title"], f["title"])
        m = merged.setdefault(t, {"level": f["level"], "title": t, "details": []})
        if f["level"] == "alert":
            m["level"] = "alert"
        if f["detail"] not in m["details"]:
            m["details"].append(f["detail"])
    flags = list(merged.values())
    for f in flags:
        f["detail"] = " · ".join(f["details"])
    flags.sort(key=lambda f: 0 if f["level"] == "alert" else 1)
    return flags
