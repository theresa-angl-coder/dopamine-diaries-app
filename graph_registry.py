"""Alle Graphen an einer Stelle: Titel, Farbe, was sie brauchen, und wo sie auf der Übersicht stehen.

Die Übersicht zeigt zuerst die wichtigsten Graphen, der Rest steht hinter „Weitere Graphen ↓“.
Was wohin gehört, bestimmt die Voreinstellung (mit bzw. ohne Uhr) oder die eigene Auswahl
(Tabelle `graph_layout`: Bereich + Position je Graph). Die Seite „Graphen“ zeigt immer alle.
"""
import db

SECTIONS = ("top", "more", "hidden")
SECTION_LABELS = {"top": "Übersicht", "more": "weitere Graphen", "hidden": "ausgeblendet"}

# id, Titel, Theme, braucht – Reihenfolge = Reihenfolge auf der Seite „Graphen“
# braucht: watch = Uhrdaten überhaupt · hr = Puls-Tagesverlauf · rhr = Ruhepuls/HRV · sleep = Schlaf von der Uhr ·
#   stress = Stresswerte (nur Garmin) · start = Medikament mit Startdatum · diary = einige Tagebuch-Tage
GRAPHS = [
    ("flags", "Auffälligkeiten", "cyan", ()),
    ("day", "Puls heute", "black", ("watch", "hr")),
    ("heart", "Ruhepuls und HRV pro Woche", "black", ("watch", "rhr")),
    ("curve", "Puls rund um die Einnahme", "black", ("watch", "hr", "start")),
    ("rebound", "Wirkung und Rebound", "black", ("start",)),
    ("cycle", "Zyklus und Medikament", "white", ("cycle",)),
    ("rcycle", "Rebound im Zyklus", "black", ("cycle", "q:rebound")),
    ("rise", "Pulsanstieg pro Tag", "black", ("watch", "hr", "start")),
    ("radar", "Allgemein vorher vs. nachher", "yellow", ("watch", "start")),
    ("sleepw", "Schlaf pro Woche", "pink", ("watch", "sleep")),
    ("sleep", "Schlaf pro Nacht", "pink", ("watch", "sleep")),
    ("isleep", "Einnahmezeit und Schlaf", "pink", ("watch", "sleep", "start")),
    ("sleepq", "Schlaf: gefühlt und laut Uhr", "pink", ("q:sleep_problems", "diary")),
    ("skin", "Stress und Haut", "white", ("watch", "stress", "q:skin")),
    ("stress", "Stressstufen pro Woche", "cyan", ("watch", "stress")),
    ("sun", "Ø 24 Stunden", "cyan", ("watch", "stress")),
    ("srose", "Stress nach Uhrzeit", "cyan", ("watch", "stress")),
    ("cal", "Nebenwirkungen: Kalender", "cyan", ("start",)),
    ("heat", "Nebenwirkungen: letzte 14 Tage", "cyan", ("start", "diary")),
    ("sidefan", "Nebenwirkungen: Verlauf", "cyan", ("start", "diary")),
    ("siderad", "Nebenwirkungen je Woche", "cyan", ("start", "diary")),
    ("dfan", "Tagebuch: Verlauf", "cyan", ("diary",)),
    ("pair", "Sport: Puls vorher vs. seit", "white", ("watch", "sport")),
    ("scycle", "Sport im Zyklus", "white", ("cycle", "watch", "sport")),
    ("work", "Stunden konzentriert drangeblieben", "yellow", ("work",)),
    ("weight", "Gewicht pro Woche", "white", ("weight",)),
]
BY_ID = {g[0]: g for g in GRAPHS}

# Voreinstellung: diese stehen oben (in dieser Reihenfolge), alles andere unter dem Pfeil
TOP_WATCH = ["flags", "heart", "curve", "sleepw", "dfan", "siderad"]
TOP_NO_WATCH = ["flags", "dfan", "siderad", "cal", "sleepq", "work"]

MIN_DIARY_DAYS = 3
NO_GARMIN_STRESS = "Stresswerte liefern nur Garmin-Uhren"


def is_permanent(reason):
    """Gründe, die sich mit der Zeit nicht von selbst erledigen (zählen nicht als „wartet auf Daten“)."""
    return bool(reason) and ("ohne Uhr" in reason or reason == NO_GARMIN_STRESS)


def needs_watch(reason):
    """Ausgegraut, weil Uhrdaten fehlen (diese Graphen fasst die Seite „Graphen“ zusammen)."""
    return bool(reason) and ("Uhr" in reason or reason == NO_GARMIN_STRESS)


def default_layout(watch):
    top = TOP_NO_WATCH if watch == "none" else TOP_WATCH
    rest = [g[0] for g in GRAPHS if g[0] not in top]
    return [(i, "top") for i in top] + [(i, "more") for i in rest]


def is_custom(con):
    return con.execute("SELECT 1 FROM graph_layout LIMIT 1").fetchone() is not None


def layout(con):
    """[(id, Bereich)] in Anzeige-Reihenfolge. Eigene Auswahl, sonst Voreinstellung; neue Graphen
    (nach einem Update) kommen an ihre Stelle aus der Voreinstellung, ans Ende des Bereichs."""
    default = default_layout(db.get_setting(con, "watch", ""))
    rows = con.execute("SELECT id, section FROM graph_layout ORDER BY position").fetchall()
    if not rows:
        return default
    saved = [(r["id"], r["section"]) for r in rows if r["id"] in BY_ID and r["section"] in SECTIONS]
    have = {i for i, _ in saved}
    saved += [(i, s) for i, s in default if i not in have]
    return sorted(saved, key=lambda x: SECTIONS.index(x[1]))   # stabil: Reihenfolge im Bereich bleibt


def save_layout(con, items):
    """items: [(id, Bereich)] in der gewünschten Reihenfolge."""
    con.execute("DELETE FROM graph_layout")
    pos = 0
    for gid, sec in items:
        if gid in BY_ID and sec in SECTIONS:
            pos += 1
            con.execute("INSERT OR REPLACE INTO graph_layout (id, section, position) VALUES (?,?,?)", (gid, sec, pos))


def reset_layout(con):
    con.execute("DELETE FROM graph_layout")


def reasons(con, a, profile=None):
    """{id: Grund} für Graphen, die gerade nichts Sinnvolles zeigen können (werden ausgegraut)."""
    watch = db.get_setting(con, "watch", "")
    one = lambda sql: con.execute(sql + " LIMIT 1").fetchone() is not None
    has_daily = one("SELECT 1 FROM daily") or one("SELECT 1 FROM hr_day")
    has = {"hr": lambda: one("SELECT 1 FROM hr_day"),
           "rhr": lambda: one("SELECT 1 FROM daily WHERE resting_hr IS NOT NULL OR hrv_night IS NOT NULL "
                              "OR hrv_sdnn IS NOT NULL"),
           "sleep": lambda: one("SELECT 1 FROM daily WHERE sleep_sec IS NOT NULL"),
           "stress": lambda: one("SELECT 1 FROM daily WHERE stress_rest_s IS NOT NULL OR avg_stress IS NOT NULL")}
    cache = {}
    n_diary = con.execute("SELECT COUNT(*) FROM diary").fetchone()[0]
    labels = {q["key"]: q["label"] for q in db.questions(con, active=None)}
    active = {q["key"] for q in db.questions(con)}
    S = a.get("series") or {}

    def why(need):
        if need == "watch":
            if watch == "none":
                return "braucht Uhrdaten – eingestellt ist „ohne Uhr“"
            if not has_daily:
                return "braucht Uhrdaten – noch keine " + ("importiert" if watch == "other" else "geladen")
        elif need in has:
            if need not in cache:
                cache[need] = has[need]()
            if not cache[need]:
                if need == "stress":
                    return NO_GARMIN_STRESS if watch != "garmin" else "braucht Stresswerte – noch keine geladen"
                return {"hr": "braucht den Puls-Tagesverlauf der Uhr", "rhr": "braucht Ruhepuls oder HRV der Uhr",
                        "sleep": "braucht Schlafdaten der Uhr"}[need] + " – noch keine da"
        elif need == "start":
            if not a.get("start"):
                return "braucht ein Medikament mit Startdatum"
        elif need == "cycle":
            if not db.track_cycle(con):
                return "Periode-Tracking ist aus"
            if not a.get("cycle"):
                return "noch zu wenige Perioden eingetragen"
        elif need.startswith("q:"):
            key = need[2:]
            if key not in active:
                return f"Frage „{labels.get(key, key)}“ ist gelöscht" if key in labels else "passende Tagebuch-Frage fehlt"
        elif need == "diary":
            if n_diary < MIN_DIARY_DAYS:
                return "noch zu wenige Tage im Tagebuch"
        elif need == "sport":
            if not a.get("sport_cats"):
                return "noch zu wenige Sporteinheiten mit Puls"
        elif need == "weight":
            if not db.track_weight(con):
                return "Gewicht-Abfrage ist aus (Einstellungen)"
            if not a.get("weight") or a["weight"]["n"] < 2:
                return "noch zu wenige Tage mit Gewicht"
        elif need == "work":
            if not any(v is not None for v in S.get("d_focus_hours") or []):
                return "noch keine Stunden im Tagebuch"
        return None

    out = {}
    for gid, _title, _th, needs in GRAPHS:
        r = next((x for x in map(why, needs) if x), None)
        if not r:   # Sonderfälle, die über „braucht“ hinausgehen
            if gid == "day" and profile is not None and not profile.get("has_data"):
                r = "heute noch keine Pulsdaten"
            elif gid == "rebound" and not (a.get("has_rebound") or any(c.get("pk") for c in a.get("med_curves") or [])):
                r = (f"Frage „{labels['rebound']}“ ist gelöscht" if "rebound" in labels else "Frage zum Rebound fehlt") \
                    + " und keine Wirkkurve hinterlegt"
            elif gid == "radar" and not a.get("table"):
                r = "noch zu wenige Tage mit Uhrdaten"
            elif gid == "siderad" and len([r for r in a.get("symptom_table") or [] if r["kind"] == "side"]) < 3:
                r = "braucht mindestens 3 Nebenwirkungs-Fragen"
            elif gid == "scycle" and not ((a.get("sport_cycle") or {}).get("points")):
                r = "noch zu wenige Sporteinheiten im Zyklus"
        if r:
            out[gid] = r
    return out


def titles(a, med_info):
    """Titel, die vom Medikament bzw. den Fragen abhängen."""
    mn = med_info["names"] if med_info else "Medikament"
    t = {g[0]: g[1] for g in GRAPHS}
    t["cycle"] = "Zyklus und " + mn
    if not a.get("n_days"):   # ohne Uhrdaten nur das Tagebuch
        t["sleepq"] = "Schlaf gefühlt"
    if not a.get("has_rebound"):
        t["rebound"] = "Wirkung über den Tag"
    return t


def items(con, a, med_info, profile=None, order=None):
    """Graphen als Dicts für die Vorlagen: id, title, theme, section, reason."""
    why, tt = reasons(con, a, profile), titles(a, med_info)
    order = order if order is not None else [(g[0], None) for g in GRAPHS]
    return [{"id": gid, "title": tt[gid], "theme": BY_ID[gid][2], "section": sec, "reason": why.get(gid)}
            for gid, sec in order]
