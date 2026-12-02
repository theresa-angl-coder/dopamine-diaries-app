"""Zyklus: Phasen je Tag, Ø-Zyklus, Tagebuchwerte und Sport-Form je Zyklustag.

Grundlage sind die eingetragenen Perioden (Tabelle periods + Häkchen „Periode“ im Tagebuch).
Der Eisprung wird je Zyklus geschätzt: Standard 14 Tage vor der nächsten Periode; steigt der Puls
(Ruhepuls / Schlafpuls im Vergleich zum eigenen 4-Wochen-Mittel) in diesem Fenster deutlich an,
gilt der Tag davor. So stört die allgemeine Puls-Erhöhung durch das Medikament nicht.
Alle Zyklen werden nach Phasen auf einen Ø-Zyklus ausgerichtet (Periode → Eisprung → nächste Periode).
"""
import json
from datetime import date, timedelta
from statistics import mean, median, pstdev

import db

MIN_L, MAX_L = 20, 45          # kürzere/längere Abstände gelten als fehlender Eintrag, nicht als Zyklus


def _d(s):
    return date.fromisoformat(s)


def periods(con, diary):
    """[(erster Tag, letzter Tag, geschätzt)] aus Tabelle + Tagebuch-Häkchen."""
    rows = [(_d(r["start"]), _d(r["end"] or r["start"]), bool(r["estimated"]))
            for r in con.execute("SELECT * FROM periods ORDER BY start")]
    groups = []
    for d in sorted(_d(k) for k, e in diary.items() if e.get("menses")):
        if groups and (d - groups[-1][1]).days <= 2:
            groups[-1][1] = d
        else:
            groups.append([d, d])
    for s, e in groups:
        hit = [i for i, (a, b, _) in enumerate(rows) if a - timedelta(days=4) <= s <= b + timedelta(days=4)]
        if hit:  # Tagebuch bestätigt/verlängert einen (evtl. geschätzten) Eintrag
            a, b, _ = rows[hit[0]]
            rows[hit[0]] = (min(a, s), max(b, e), False)
        else:
            rows.append((s, e, False))
    return sorted(rows)


def _signal(daily, bad):
    """Puls-Abweichung vom eigenen ±14-Tage-Mittel (Ruhepuls und Schlafpuls gemittelt)."""
    out = {}
    for key in ("resting_hr", "sleep_avg_hr"):
        vals = {_d(r["date"]): r[key] for r in daily if r.get(key) and r["date"] not in bad}
        for d, v in vals.items():
            base = [vals[x] for x in (d + timedelta(days=j) for j in range(-14, 15) if j) if x in vals]
            if len(base) >= 8:
                out.setdefault(d, []).append(v - mean(base))
    return {d: mean(v) for d, v in out.items()}


def _ovulation(sig, start, L, med_dates):
    """0-basierter Zyklustag des Eisprungs; None = Standard verwenden."""
    if any(start - timedelta(days=14) < m <= start + timedelta(days=L + 14) for m in med_dates):
        return None  # Dosisänderung verschiebt das Puls-Niveau → Signal unzuverlässig
    best, best_c = 0.8, None
    for c in range(max(8, L - 19), L - 9):
        pre = [sig[x] for x in (start + timedelta(days=c - j) for j in range(1, 5)) if x in sig]
        post = [sig[x] for x in (start + timedelta(days=c + j) for j in range(0, 4)) if x in sig]
        if len(pre) >= 2 and len(post) >= 2 and mean(post) - mean(pre) > best:
            best, best_c = mean(post) - mean(pre), c
    return best_c - 1 if best_c else None


def compute(con, daily, diary, acts, med_start):
    today = date.today()
    per = periods(con, diary)
    if not per:
        return None
    starts = [p[0] for p in per]
    bad = {d for d, e in diary.items() if e.get("bad_night")}   # nur, was im Tagebuch angekreuzt ist
    sig = _signal(daily, bad)
    med_dates = [_d(r["date"]) for r in con.execute("SELECT date FROM medication")]

    cycles = []
    for (s, e, est), nxt in zip(per, starts[1:] + [None]):
        L = (nxt - s).days if nxt else None
        if L is not None and not (MIN_L <= L <= MAX_L):
            continue
        cycles.append({"start": s, "L": L, "P": (e - s).days + 1, "est": est})
    done = [c for c in cycles if c["L"]]
    Lavg = round(median([c["L"] for c in done])) if done else 28
    Pavg = round(median([c["P"] for c in cycles])) if cycles else 5
    for c in done:
        c["O"] = _ovulation(sig, c["start"], c["L"], med_dates)
        c["O_fit"] = c["O"] is not None
        if c["O"] is None:
            c["O"] = c["L"] - 15
    Oavg = round(median([c["O"] for c in done])) if done else Lavg - 15
    Oavg = max(Pavg + 2, min(Lavg - 8, Oavg))

    # laufender Zyklus (letzte Periode, noch keine nächste)
    last = per[-1][0]
    run_days = (today - last).days + 1
    if cycles and cycles[-1]["start"] == last and run_days <= MAX_L + 15:
        cycles[-1].update({"L": max(Lavg, run_days), "O": Oavg + max(0, run_days - Lavg), "running": True})

    def to_bin(k, c):
        L, O = c["L"], c["O"]
        pos = k * Oavg / O if k <= O else Oavg + (k - O) * (Lavg - 1 - Oavg) / max(1, L - 1 - O)
        return max(0, min(Lavg - 1, round(pos)))

    day_bin = {}
    for i, c in enumerate(cycles):
        if not c.get("L"):
            continue
        for k in range(c["L"]):
            d = c["start"] + timedelta(days=k)
            if d > today:
                break
            day_bin[d.isoformat()] = (to_bin(k, c), i)

    # Phasen auf dem Ø-Zyklus (1-basierte Tage)
    ov = Oavg + 1
    phases = [("Periode", 1, Pavg), ("Follikelphase", Pavg + 1, ov - 2), ("Eisprung", ov - 1, ov + 1),
              ("Lutealphase", ov + 2, Lavg - 5), ("vor der Periode", Lavg - 4, Lavg)]
    phases = [{"name": n, "from": a, "to": b} for n, a, b in phases if b >= a]

    # Tagebuch je Zyklustag (nur seit Medikament, ohne Krankheit und schlechte Nächte)
    # Wirkung ohne „ADHS-Symptome“ (umgekehrte Skala), Nebenwirkungen ohne Rebound und Reizbarkeit (eigene Linien)
    eff = [k for k, _ in db.fields(con, "effect") if k != "adhd_symptoms"]
    side = [k for k, _ in db.fields(con, "side") if k not in ("rebound", "irritability")]
    keys = {"eff": eff, "side": side, "mood": ["mood"], "irr": ["irritability"]}
    acc = {k: [[] for _ in range(Lavg)] for k in keys}
    used_cycles, skipped = set(), 0
    bad_pts = {k: [] for k in keys}   # Tage nach schlechter Nacht: nur als Punkt zeigen, nicht in die Kurve
    phase_of = lambda b: next((p["name"] for p in phases if p["from"] <= b + 1 <= p["to"]), None)
    reb = {p["name"]: {"n": 0, "light": 0, "strong": 0} for p in phases}
    for d, e in diary.items():
        if d in day_bin and e.get("rebound") is not None and (not med_start or d >= med_start) \
                and e.get("med_taken") and not e.get("sick"):
            r = reb.get(phase_of(day_bin[d][0]))
            if r is not None:   # Rebound: 1–4 leicht, ab 5 deutlich (Skala 0–10)
                r["n"] += 1
                if e["rebound"] >= 5:
                    r["strong"] += 1
                elif e["rebound"] >= 1:
                    r["light"] += 1
    for d, e in diary.items():
        if d not in day_bin or (med_start and d < med_start) or e.get("sick") or not e.get("med_taken"):
            continue
        b, ci = day_bin[d]
        if d in bad:
            skipped += 1
            for k, fields in keys.items():
                v = [e[f] for f in fields if e.get(f) is not None]
                if v:
                    bad_pts[k].append([b + 1, round(mean(v), 1), d])
            continue
        for k, fields in keys.items():
            v = [e[f] for f in fields if e.get(f) is not None]
            if v:
                acc[k][b].append(mean(v))
                used_cycles.add(ci)

    def smooth(lists):
        raw = [mean(x) if x else None for x in lists]
        out = []
        for i in range(Lavg):
            w = [raw[(i + j) % Lavg] for j in (-1, 0, 1) if raw[(i + j) % Lavg] is not None]
            out.append(round(mean(w), 1) if w and raw[i] is not None or len(w) >= 2 else None)
        return out

    lens = sorted(c["L"] for c in done)
    q = (lambda p: lens[min(len(lens) - 1, int(p * (len(lens) - 1) + .5))]) if lens else (lambda p: Lavg)
    nxt = last + timedelta(days=Lavg)
    today_bin = day_bin.get(today.isoformat())

    return {
        "L": Lavg, "P": Pavg, "O": ov, "phases": phases,
        "n_cycles": len(done), "n_fit": sum(1 for c in done if c.get("O_fit")),
        "n_diary_cycles": len(used_cycles), "skipped_nights": skipped,
        "series": {k: smooth(v) for k, v in acc.items()}, "n": [len(x) for x in acc["eff"]],
        "bad_points": bad_pts,
        "today": today_bin[0] + 1 if today_bin else None,
        "today_phase": phase_of(today_bin[0]) if today_bin else None,
        "rebound": [{"name": k, **v} for k, v in reb.items()],
        "last_start": last.isoformat(), "last_estimated": per[-1][2],
        "next": nxt.isoformat(), "next_from": (last + timedelta(days=q(.25))).isoformat(),
        "next_to": (last + timedelta(days=q(.75))).isoformat(),
        "lengths": [c["L"] for c in done],
        # Zyklustag je Tagebuch-Tag (für die Zykluskurve in Graphen mit Datumsachse)
        "day_by_date": {d: b + 1 for d, (b, _) in day_bin.items() if d in diary},
        # Phase je Tag der letzten 60 Tage (für „Puls heute“ beim Blättern)
        "phase_by_date": {d: phase_of(b) for d, (b, _) in day_bin.items()
                          if d >= (today - timedelta(days=60)).isoformat()},
    }, day_bin, phases


# ---------------- Sport-Form ----------------
def _group(a):
    t = (a.get("type") or "").lower()
    if a["cat"] == "Kraft":
        return "Kraft"
    if a["cat"] == "Cardio":
        return "Rad" if any(k in t for k in ("cycl", "bik")) and "indoor" not in t else "Cardio:" + t
    if "resort" in t:
        return None                                    # Piste mit Lift: keine Leistung messbar
    if any(k in t for k in ("snow_shoe", "backcountry", "ski_tour", "skimo")):
        return "Skitour"
    if any(k in t for k in ("hik", "walk", "mountaineer", "trail")):
        return "Wandern"
    return "Draußen:" + t


UNIT = {"Rad": "km/h", "Wandern": "Lkm/h", "Skitour": "Hm/h"}
PLAUSIBLE = {"Rad": 45, "Wandern": 9, "Skitour": 1000}


def _leistung(a, g, elev):
    h = (a.get("duration_s") or 0) / 3600
    if h < .2:
        return None
    gain, loss = elev.get(a["id"], (None, None))
    if g == "Rad":
        return a["avg_speed"] * 3.6 if a.get("avg_speed") and (a.get("distance_m") or 0) > 1000 else None
    if g == "Wandern":
        return ((a.get("distance_m") or 0) / 1000 + (gain or 0) / 100) / h if a.get("distance_m") else None
    if g == "Skitour":
        if not gain or gain < 100 or (loss or 0) > 2 * gain:
            return None                                # reine Abfahrt
        up_h = max(h * .5, h - (loss or 0) / 1200)     # Abfahrt ≈ 1200 Hm/h herausrechnen
        return gain / up_h
    return None


def sport_form(con, acts, daily, day_bin, phases):
    rest = {r["date"]: r["resting_hr"] for r in daily if r.get("resting_hr")}
    elev = {}
    for r in con.execute("SELECT date, json FROM raw WHERE kind='activity'"):
        try:
            j = json.loads(r["json"])
            elev[r["date"]] = (j.get("elevationGain"), j.get("elevationLoss"))
        except (TypeError, ValueError):
            pass

    def rhr(d):
        if d in rest:
            return rest[d]
        near = [rest[x] for x in ((_d(d) + timedelta(days=j)).isoformat() for j in range(-7, 8)) if x in rest]
        return median(near) if near else None

    items = []
    for a in acts:
        g = _group(a)
        if not g:
            continue
        r = rhr(a["date"])
        hr = a["avg_hr"] - r if a.get("avg_hr") and r else None
        lei = _leistung(a, g, elev)
        if lei is not None and not (0 < lei <= PLAUSIBLE.get(g, 1e9)):
            lei = None                                 # falsch zugeordnete Aktivität (z. B. Abfahrt als Wandern)
        items.append({"a": a, "g": g, "hr": hr if hr and hr > 10 else None, "lei": lei,
                      "eff": lei / hr if lei and hr and hr > 10 else None,
                      "rpe": a.get("rpe_any"), "rec": a.get("recovery"), "feel": a.get("feel")})

    def similar(it, need):
        d0, dur = _d(it["a"]["date"]), it["a"]["duration_s"] or 1
        pool = [x for x in items if x is not it and x["g"] == it["g"] and all(x[k] is not None for k in need)
                and abs((_d(x["a"]["date"]) - d0).days) <= 365]
        close = [x for x in pool if .6 <= (x["a"]["duration_s"] or 1) / dur <= 1.67]
        return close if len(close) >= 4 else pool if len(pool) >= 4 else None

    def pts(x, vals, higher_better=True):
        m, sd = mean(vals), pstdev(vals)
        sd = max(sd, abs(m) * .04, 1e-6)
        p = (x - m) / sd * 10 * (1 if higher_better else -1)
        return max(-30, min(30, round(p)))

    f1 = lambda v, n=1: f"{v:.{n}f}".replace(".", ",")
    out = []
    for it in items:
        a = it["a"]
        if a["date"] not in day_bin:
            continue
        parts = []
        if it["eff"] is not None:
            sim = similar(it, ["eff"])
            if sim:
                u = UNIT[it["g"]]
                parts.append({"label": "Leistung pro Puls", "pts": pts(it["eff"], [x["eff"] for x in sim]),
                              "today": f"{f1(it['lei'])} {u} bei Puls +{round(it['hr'])}",
                              "usual": f"{f1(mean(x['lei'] for x in sim))} {u} bei +{round(mean(x['hr'] for x in sim))}"})
        if it["rpe"] and it["hr"] is not None:
            sim = similar(it, ["rpe", "hr"])
            if sim:
                xs, ys = [x["rpe"] for x in sim], [x["hr"] for x in sim]
                mx, my = mean(xs), mean(ys)
                var = sum((x - mx) ** 2 for x in xs)
                b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / var if var else 0
                res = [y - (my + b * (x - mx)) for x, y in zip(xs, ys)]
                exp = my + b * (it["rpe"] - mx)
                parts.append({"label": f"Puls bei Anstrengung {round(it['rpe'])}", "pts": pts(it["hr"] - exp, res, False),
                              "today": f"+{round(it['hr'])} über Ruhepuls", "usual": f"+{round(exp)}"})
        if it["rec"] is not None:
            sim = similar(it, ["rec"])
            if sim:
                parts.append({"label": "Erholung danach", "pts": pts(it["rec"], [x["rec"] for x in sim], False),
                              "today": f"+{round(it['rec'])} über Ruhepuls", "usual": f"+{round(mean(x['rec'] for x in sim))}"})
        if it["g"] == "Kraft" and it["feel"] is not None:
            parts.append({"label": "Gefühl (Tagebuch)", "pts": it["feel"] * 10,
                          "today": {1: "stärker", 0: "normal", -1: "schwächer"}[it["feel"]], "usual": "normal"})
        if not parts:
            continue
        b = day_bin[a["date"]][0]
        out.append({"x": b + 1, "y": round(mean(p["pts"] for p in parts)), "cat": a["cat"], "group": it["g"].split(":")[0],
                    "date": a["date"], "name": a.get("name") or it["g"], "parts": parts})

    L = max((p["to"] for p in phases), default=28)
    trend = None
    if len(out) >= 8:
        trend = {"mean": [], "lo": [], "hi": []}
        for i in range(1, L + 1):   # geglättet: alle Einheiten ±3 Zyklustage (über das Zyklusende hinweg)
            w = sorted(p["y"] for p in out if min(abs(p["x"] - i), L - abs(p["x"] - i)) <= 3)
            ok = len(w) >= 4
            trend["mean"].append(round(mean(w), 1) if ok else None)
            trend["lo"].append(w[len(w) // 4] if ok else None)
            trend["hi"].append(w[(3 * len(w)) // 4] if ok else None)
    by_phase = []
    for ph in phases:
        v = [p["y"] for p in out if ph["from"] <= p["x"] <= ph["to"]]
        cats = {}
        for c in ("Kraft", "Cardio", "Abenteuer"):   # Ø je Sportart, ab 2 Einheiten
            w = [p["y"] for p in out if ph["from"] <= p["x"] <= ph["to"] and p["cat"] == c]
            cats[c] = {"mean": round(mean(w), 1) if len(w) >= 2 else None, "n": len(w)}
        by_phase.append({"name": ph["name"], "mean": round(mean(v)) if len(v) >= 3 else None, "n": len(v), "cats": cats})
    return {"points": out, "trend": trend, "by_phase": by_phase}
