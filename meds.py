"""Medikamente zur Auswahl und die Voreinstellung der Tagebuch-Fragen je Wirkstoffgruppe.

Nichts hier ist fest für eine Person: Medikament, Dosis und Fragen kommen aus den Einstellungen.
Die Liste unten ist nur der Vorschlag, mit dem die App startet.
"""

# Wirkkurven: einfaches Modell für den Blutspiegel, gezeigt in % vom Maximum (Durchschnittskurve, kein Messwert).
# half_life_h = Halbwertszeit; parts = Anteile der Dosis:
#   {"frac", "ka", "lag"}  = Aufnahme erster Ordnung (ka pro Stunde), ab lag Stunden nach Einnahme
#   {"frac", "zero": [von, bis]} = gleichmäßige Freisetzung zwischen von und bis Stunden (z. B. OROS-Tablette)
# Werte angelehnt an die Fachinformationen (Tmax, Halbwertszeit, Freisetzungsanteile), bewusst vereinfacht.
PK_LDX = {"half_life_h": 11, "parts": [{"frac": 1, "ka": 0.6, "lag": 0}]}           # d-Amphetamin: Tmax ≈ 4 h
MPH_HL = 2.5                                                                          # Methylphenidat: t½ ≈ 2–3 h
PK_MPH = {"half_life_h": MPH_HL, "parts": [{"frac": 1, "ka": 1.2, "lag": 0}]}        # Tmax ≈ 1,5 h
PK_MEDIKINET = {"half_life_h": MPH_HL, "parts": [{"frac": .5, "ka": 1.2, "lag": 0},  # 50 % sofort, 50 % magensaftresistent:
                                                  {"frac": .5, "ka": 1.2, "lag": 2.5}]}  # Gipfel ≈ 1,5 h und ≈ 4 h
PK_RITALIN_LA = {"half_life_h": MPH_HL, "parts": [{"frac": .5, "ka": 1.2, "lag": 0},  # 50 % sofort, 50 % nach ≈ 4 h:
                                                   {"frac": .5, "ka": 1.2, "lag": 4}]}  # Gipfel ≈ 2 h und ≈ 5,5 h
PK_OROS = {"half_life_h": MPH_HL, "parts": [{"frac": .22, "ka": 1.2, "lag": 0},      # 22 % Hülle sofort,
                                             {"frac": .78, "zero": [1.5, 7.5]}]}     # 78 % gleichmäßig, Tmax ≈ 6–8 h
PK_ATX = {"half_life_h": 5.2, "parts": [{"frac": 1, "ka": 1.5, "lag": 0}]}           # Tmax ≈ 1–2 h, t½ ≈ 5 h
PK_GFC = {"half_life_h": 18, "parts": [{"frac": 1, "ka": 0.58, "lag": 0}]}           # Retard: Tmax ≈ 5 h, t½ ≈ 18 h

# Wirkstoffgruppen. duration_h = übliche Wirkdauer (für Graphen ohne Tagebuchangabe „Wirkung ließ nach“).
# pk = Wirkkurve der Gruppe (Präparate können eine eigene haben, siehe PRESETS).
# level_note = Hinweis, wenn der Blutspiegel nicht der Wirkung entspricht.
CLASSES = {
    "ldx": {"label": "Lisdexamfetamin", "stimulant": True, "duration_h": 13, "pk": PK_LDX},
    "mph_retard": {"label": "Methylphenidat retard", "stimulant": True, "duration_h": 10, "pk": PK_OROS},
    "mph": {"label": "Methylphenidat (unretardiert)", "stimulant": True, "duration_h": 4, "pk": PK_MPH},
    "atx": {"label": "Atomoxetin", "stimulant": False, "duration_h": None, "pk": PK_ATX,
            "level_note": "Atomoxetin wirkt über Wochen gleichmäßig; die Kurve zeigt nur den Blutspiegel."},
    "gfc": {"label": "Guanfacin", "stimulant": False, "duration_h": None, "pk": PK_GFC,
            "level_note": "Guanfacin wirkt über Wochen gleichmäßig; die Kurve zeigt nur den Blutspiegel."},
    "other": {"label": "anderes Mittel", "stimulant": None, "duration_h": None, "pk": None},
}

# Auswahlliste: (Schlüssel, Anzeige, Präparatname, Wirkstoffgruppe, eigene Wirkkurve oder None)
PRESETS = [
    ("elvanse", "Elvanse (Lisdexamfetamin)", "Elvanse", "ldx", None),
    ("medikinet_retard", "Medikinet retard (Methylphenidat)", "Medikinet retard", "mph_retard", PK_MEDIKINET),
    ("ritalin_la", "Ritalin LA (Methylphenidat)", "Ritalin LA", "mph_retard", PK_RITALIN_LA),
    ("concerta", "Concerta (Methylphenidat)", "Concerta", "mph_retard", PK_OROS),
    ("kinecteen", "Kinecteen (Methylphenidat)", "Kinecteen", "mph_retard", PK_OROS),
    ("mph", "Methylphenidat unretardiert (z. B. Ritalin, Medikinet)", "Methylphenidat", "mph", None),
    ("strattera", "Strattera (Atomoxetin)", "Strattera", "atx", None),
    ("intuniv", "Intuniv (Guanfacin)", "Intuniv", "gfc", None),
]
PRESET_BY_KEY = {p[0]: p for p in PRESETS}

UNITS = ["mg", "ml", "Tabletten"]

# Fragen: key, Text, Gruppe (effect / side / well), Skala (scale10 = 0–10, level3 = nein / leicht / deutlich),
# Hinweis links, Hinweis rechts, Erklärung darunter
BASE_QUESTIONS = [
    ("eff_focus", "Konzentration & bei einer Sache bleiben", "effect", "scale10", None, None, None),
    ("eff_start", "Aufgaben anfangen", "effect", "scale10", None, None, None),
    ("eff_prioritize", "Prioritäten setzen", "effect", "scale10", None, None, None),
    ("eff_daily", "Alltag & Aufgaben bewältigen", "effect", "scale10", None, None, None),
    ("adhd_symptoms", "ADHS-Symptome trotz Medikament", "effect", "scale10", "0 = keine", "10 = wie ohne Medikament",
     "Durchhänger, Wirkungslöcher, alte Symptome zurück."),
    ("palpitations", "Herzklopfen / Herzrasen", "side", "scale10", None, None, None),
    ("restlessness", "Innere Unruhe", "side", "scale10", None, None, None),
    ("headache", "Kopfschmerzen", "side", "scale10", None, None, None),
    ("appetite_loss", "Appetitlosigkeit", "side", "scale10", None, None, None),
    ("sleep_problems", "Schlafprobleme", "side", "scale10", None, None, None),
    ("tingly_head", "Kribbelnder Kopf", "side", "scale10", None, None, None),
    ("dry_mouth", "Mundtrockenheit", "side", "scale10", None, None, None),
    ("tummy", "Funny Tummy", "side", "scale10", None, None, None),
    ("irritability", "Reizbarkeit", "side", "scale10", None, None, None),
    ("rebound", "Rebound beim Nachlassen", "side", "scale10", "0 = keiner", "10 = sehr stark",
     "Beim Nachlassen: müde, gereizt, niedergeschlagen, unruhig, Symptome stärker als sonst."),
    ("skin", "Haut schlechter", "side", "level3", None, None, None),
    ("mood", "Stimmung", "well", "scale10", None, None, None),
    ("energy", "Energie", "well", "scale10", None, None, None),
]

# Zusätzliche typische Nebenwirkungen je Wirkstoffgruppe
EXTRA_QUESTIONS = {
    "atx": [("nausea", "Übelkeit", "side", "scale10", None, None, None),
            ("tiredness", "Müdigkeit", "side", "scale10", None, None, None)],
    "gfc": [("tiredness", "Müdigkeit", "side", "scale10", None, None, None),
            ("dizziness_day", "Schwindel / Benommenheit", "side", "scale10", None, None, None)],
}

# Nur bei Stimulanzien sinnvoll (Wirkung lässt am Nachmittag/Abend nach)
STIMULANT_ONLY = {"rebound"}


def default_questions(drug_class):
    """Vorgeschlagene Fragen für eine Wirkstoffgruppe (Reihenfolge = Anzeige im Tagebuch)."""
    cls = CLASSES.get(drug_class) or CLASSES["other"]
    qs = [q for q in BASE_QUESTIONS if cls["stimulant"] is not False or q[0] not in STIMULANT_ONLY]
    extra = EXTRA_QUESTIONS.get(drug_class, [])
    # Zusatzfragen vor „Haut“ einreihen, damit die 0–10-Fragen zusammenstehen
    i = next((n for n, q in enumerate(qs) if q[0] == "skin"), len(qs))
    return qs[:i] + extra + qs[i:]


def class_info(drug_class, stimulant=None, duration_h=None, preset=None):
    """Angaben zur Gruppe bzw. zum Präparat; bei „anderes Mittel“ zählen die eigenen Angaben."""
    info = dict(CLASSES.get(drug_class) or CLASSES["other"])
    p = PRESET_BY_KEY.get(preset or "")
    if p and p[4]:
        info["pk"] = p[4]
    if stimulant is not None:
        info["stimulant"] = bool(stimulant)
    if duration_h:
        info["duration_h"] = duration_h
    return info
