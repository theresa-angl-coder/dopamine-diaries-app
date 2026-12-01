"""Uhrdaten aus Dateien: Apple-Health-Export (Export.zip bzw. export.xml) und einfache CSV-Dateien.

Schreibt in dieselben Tabellen wie garmin_sync.py (`daily`, `hr_day`, `activities`), damit die Auswertung
nichts davon wissen muss. Ein erneuter Import desselben Exports überschreibt nur (upsert), doppelt nichts.

Apple Health:
- Die export.xml kann mehrere hundert MB groß sein. Sie wird streamend gelesen (iterparse); im Speicher
  bleiben nur Tageswerte, je Tag ein Puls-Raster aus 1440 Minuten und die Schlaf-Abschnitte.
- Zeiten: Apple schreibt jede Angabe mit Zeitzone („2026-11-20 07:12:00 +0100“). Verwendet wird die
  Uhrzeit, wie sie dort steht (= Ortszeit des iPhones). Workouts mit HKTimeZone werden in diese Zone umgerechnet.
- HRV: Apple misst SDNN, Garmin RMSSD. Die Werte landen deshalb in der eigenen Spalte `hrv_sdnn`.
- Stress und Body Battery gibt es bei Apple nicht; diese Spalten bleiben leer.
"""
import csv
import hashlib
import io
import json
import re
import zipfile
from array import array
from collections import defaultdict
from datetime import date, datetime, timedelta
from xml.etree.ElementTree import ParseError, iterparse

import db

HK = "HKQuantityTypeIdentifier"
# Tageswerte als Mittelwert
MEAN_TYPES = {HK + "RestingHeartRate": "resting_hr", HK + "HeartRateVariabilitySDNN": "hrv_sdnn",
              HK + "RespiratoryRate": "resp_avg", HK + "OxygenSaturation": "spo2_avg"}
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
STAGES = {"HKCategoryValueSleepAnalysisAsleepCore": "light", "HKCategoryValueSleepAnalysisAsleepDeep": "deep",
          "HKCategoryValueSleepAnalysisAsleepREM": "rem", "HKCategoryValueSleepAnalysisAsleepUnspecified": "asleep",
          "HKCategoryValueSleepAnalysisAsleep": "asleep", "HKCategoryValueSleepAnalysisAwake": "awake",
          "HKCategoryValueSleepAnalysisInBed": "inbed", "0": "inbed", "1": "asleep", "2": "awake"}
ASLEEP = ("light", "deep", "rem", "asleep")
NIGHT_SHIFT = timedelta(hours=6)      # Schlaf, der nach 18 Uhr endet, zählt zur nächsten Nacht
BLOCK_GAP = timedelta(minutes=60)     # Abschnitte mit kürzerer Lücke gehören zum selben Schlaf

# Apple-Sportarten -> Typ wie bei Garmin (für db.default_sport_category) und deutscher Name
SPORTS = {
    "running": ("running", "Laufen"), "walking": ("walking", "Gehen"), "hiking": ("hiking", "Wandern"),
    "cycling": ("cycling", "Radfahren"), "swimming": ("swimming", "Schwimmen"),
    "traditional_strength_training": ("strength_training", "Krafttraining"),
    "functional_strength_training": ("strength_training", "Funktionelles Krafttraining"),
    "high_intensity_interval_training": ("hiit", "HIIT"), "cross_training": ("hiit", "Cross-Training"),
    "core_training": ("strength_training", "Core-Training"), "yoga": ("yoga", "Yoga"),
    "pilates": ("pilates", "Pilates"), "mind_and_body": ("meditation", "Achtsamkeit"),
    "climbing": ("climbing", "Klettern"), "downhill_skiing": ("skiing", "Ski alpin"),
    "cross_country_skiing": ("skiing", "Langlauf"), "snowboarding": ("snowboarding", "Snowboard"),
    "paddle_sports": ("paddling", "Paddeln"), "rowing": ("rowing", "Rudern"), "elliptical": ("elliptical", "Crosstrainer"),
    "stair_climbing": ("stair_climbing", "Treppensteigen"), "dance": ("dance", "Tanzen"),
    "cooldown": ("breathwork", "Cooldown"), "surfing_sports": ("surfing", "Surfen"),
}


# ---------- Hilfen ----------
def _local(s):
    """'2026-11-20 07:12:00 +0100' -> naive Ortszeit (so wie sie dasteht)."""
    return datetime(int(s[0:4]), int(s[5:7]), int(s[8:10]), int(s[11:13]), int(s[14:16]), int(s[17:19]))


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _snake(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


class _Progress:
    """Datei-Hülle, die mitzählt, wie viel schon gelesen wurde. Entfernt außerdem den DOCTYPE-Block am
    Anfang (manche iOS-Versionen schreiben dort fehlerhafte Deklarationen; gebraucht wird er nicht)."""

    def __init__(self, f, total, cb):
        self.f, self.total, self.cb, self.done, self.head = f, total or 0, cb, 0, True
        self._last = -1

    def read(self, n=-1):
        b = self.f.read(n if n and n > 0 else 1 << 20)
        self.done += len(b)
        if self.head:
            b = self._strip_doctype(b)
        pct = int(self.done * 100 / self.total) if self.total else 0
        if pct != self._last:
            self._last = pct
            self.cb(min(pct, 99))
        return b

    def _strip_doctype(self, b):
        i = b.find(b"<!DOCTYPE")
        if i < 0:
            if b"<HealthData" in b or len(b) > 4096:
                self.head = False
            return b
        while b"]>" not in b[i:] and b"<HealthData" not in b[i:]:
            more = self.f.read(1 << 20)
            if not more:
                break
            self.done += len(more)
            b += more
        j = b.find(b"]>", i)
        k = b.find(b"<HealthData", i)
        end = j + 2 if j >= 0 and (k < 0 or j < k) else b.find(b">", i) + 1
        self.head = False
        return b[:i] + b[end:]


# ---------- Apple Health ----------
class AppleHealth:
    def __init__(self):
        self.means = defaultdict(lambda: defaultdict(list))   # Tag -> Spalte -> [Werte]
        self.steps = defaultdict(lambda: defaultdict(float))  # Tag -> Quelle -> Summe
        self.hr = {}                                          # Tag -> (Summen[1440], Anzahl[1440])
        self.sleep = []                                       # (Quelle, Start, Ende, Phase)
        self.workouts = []
        self.found_root = False

    # --- Lesen ---
    def feed(self, stream):
        depth, root = 0, None
        for ev, el in iterparse(stream, events=("start", "end")):
            if ev == "start":
                if depth == 0:
                    root = el
                    if el.tag != "HealthData":
                        raise ValueError("Das ist kein Apple-Health-Export (export.xml).")
                    self.found_root = True
                depth += 1
                continue
            depth -= 1
            if el.tag == "Record" and depth == 1:
                self.record(el.attrib)
            elif el.tag == "Workout" and depth == 1:
                self.workout(el)
            if depth == 1:
                root.clear()   # verarbeitete Elemente sofort freigeben

    def record(self, a):
        t, s = a.get("type", ""), a.get("startDate", "")
        if len(s) < 19:
            return
        if t == HK + "HeartRate":
            v = _num(a.get("value"))
            if v and 20 <= v <= 250:
                day = s[:10]
                if day not in self.hr:
                    self.hr[day] = (array("I", bytes(4 * 1440)), array("H", bytes(2 * 1440)))
                sums, cnt = self.hr[day]
                m = int(s[11:13]) * 60 + int(s[14:16])
                sums[m] += int(round(v))
                cnt[m] += 1
        elif t in MEAN_TYPES:
            v = _num(a.get("value"))
            if v is None:
                return
            col = MEAN_TYPES[t]
            if col == "spo2_avg" and v <= 1.0:
                v *= 100
            self.means[s[:10]][col].append(v)
        elif t == HK + "StepCount":
            v = _num(a.get("value"))
            if v:
                self.steps[s[:10]][a.get("sourceName", "")] += v
        elif t == SLEEP:
            st = STAGES.get(a.get("value", ""))
            e = a.get("endDate", "")
            if st and len(e) >= 19:
                self.sleep.append((a.get("sourceName", ""), _local(s), _local(e), st))

    def workout(self, el):
        a = el.attrib
        s, e = a.get("startDate", ""), a.get("endDate", "")
        if len(s) < 19:
            return
        tz = None
        for m in el.iter("MetadataEntry"):
            if m.get("key") == "HKTimeZone":
                tz = m.get("value")
        start = _local(s)
        if tz:
            try:
                from zoneinfo import ZoneInfo
                start = datetime.strptime(s, "%Y-%m-%d %H:%M:%S %z").astimezone(ZoneInfo(tz)).replace(tzinfo=None)
            except Exception:
                pass
        dur = _num(a.get("duration"))
        unit = a.get("durationUnit", "min")
        if dur is not None:
            dur *= {"min": 60, "s": 1, "sec": 1, "hr": 3600, "h": 3600}.get(unit, 60)
        elif len(e) >= 19:
            dur = (_local(e) - _local(s)).total_seconds()
        dist = self._meters(a.get("totalDistance"), a.get("totalDistanceUnit"))
        avg_hr = max_hr = None
        for st in el.iter("WorkoutStatistics"):
            typ = st.get("type", "")
            if typ == HK + "HeartRate":
                avg_hr, max_hr = _num(st.get("average")), _num(st.get("maximum"))
            elif typ.startswith(HK + "Distance") and dist is None:
                dist = self._meters(st.get("sum"), st.get("unit"))
        raw = a.get("workoutActivityType", "").replace("HKWorkoutActivityType", "")
        key = _snake(raw) or "other"
        typ, name = SPORTS.get(key, (key, raw or "Workout"))
        wid = "apple-" + hashlib.sha1(f"{s}|{raw}|{a.get('sourceName', '')}".encode()).hexdigest()[:16]
        self.workouts.append({"id": wid, "start": start, "s_raw": s, "type": typ, "name": name,
                              "duration_s": dur, "distance_m": dist, "avg_hr": avg_hr, "max_hr": max_hr})

    @staticmethod
    def _meters(v, unit):
        v = _num(v)
        if v is None:
            return None
        return v * {"km": 1000, "m": 1, "mi": 1609.344, "yd": 0.9144, "ft": 0.3048}.get(unit or "km", 1000)

    # --- Auswerten ---
    def hr_points(self, day):
        sums, cnt = self.hr[day]
        return [[m, round(sums[m] / cnt[m])] for m in range(1440) if cnt[m]]

    def hr_between(self, start, end):
        """Puls-Minutenwerte zwischen zwei Ortszeiten (auch über Mitternacht)."""
        vals, t = [], start.replace(second=0, microsecond=0)
        while t <= end:
            day = t.date().isoformat()
            if day in self.hr:
                sums, cnt = self.hr[day]
                m = t.hour * 60 + t.minute
                if cnt[m]:
                    vals.append(sums[m] / cnt[m])
            t += timedelta(minutes=1)
        return vals

    def nights(self):
        """{Aufwach-Datum: Spalten für daily}. Je Nacht eine Quelle (die mit Schlafphasen, sonst die längste),
        damit iPhone und Uhr nicht doppelt zählen. Nickerchen am Tag zählen nicht mit."""
        groups = defaultdict(lambda: defaultdict(list))
        for src, s, e, st in self.sleep:
            if e > s:
                groups[(e + NIGHT_SHIFT).date().isoformat()][src].append((s, e, st))
        out = {}
        for night, by_src in groups.items():
            def score(segs):
                staged = sum((e - s).total_seconds() for s, e, st in segs if st in ("light", "deep", "rem"))
                asleep = sum((e - s).total_seconds() for s, e, st in segs if st in ASLEEP)
                return (staged > 0, asleep, sum((e - s).total_seconds() for s, e, _ in segs))
            segs = sorted(max(by_src.values(), key=score))
            use_inbed = not any(st in ASLEEP for _, _, st in segs)
            segs = [x for x in segs if use_inbed or x[2] != "inbed"]
            blocks = []
            for s, e, st in segs:
                if blocks and s - blocks[-1]["end"] <= BLOCK_GAP:
                    blocks[-1]["segs"].append((s, e, st))
                    blocks[-1]["end"] = max(blocks[-1]["end"], e)
                else:
                    blocks.append({"end": e, "segs": [(s, e, st)]})
            dur = lambda b, kinds: sum((e - s).total_seconds() for s, e, st in b["segs"] if st in kinds)
            asleep_kinds = ("inbed",) if use_inbed else ASLEEP
            b = max(blocks, key=lambda b: dur(b, asleep_kinds))
            sl = [(s, e) for s, e, st in b["segs"] if st in asleep_kinds]
            if not sl:
                continue
            start, end = min(s for s, _ in sl), max(e for _, e in sl)
            row = {"sleep_sec": dur(b, asleep_kinds), "sleep_start": start.strftime("%H:%M"),
                   "sleep_end": end.strftime("%H:%M")}
            if not use_inbed:
                row["awake_sec"] = dur(b, ("awake",))
                if dur(b, ("light", "deep", "rem")):
                    row.update(light_sec=dur(b, ("light",)), deep_sec=dur(b, ("deep",)), rem_sec=dur(b, ("rem",)))
            hr = self.hr_between(start, end)
            if len(hr) >= 10:
                row["sleep_avg_hr"] = round(sum(hr) / len(hr), 1)
            out[night] = row
        return out

    def write(self, con):
        """Alles speichern. Gibt (Tage, Workouts) zurück."""
        rows = defaultdict(dict)
        for day, cols in self.means.items():
            for col, vals in cols.items():
                rows[day][col] = round(sum(vals) / len(vals), 1)
        for day, by_src in self.steps.items():
            rows[day]["steps"] = round(max(by_src.values()))   # iPhone und Uhr zählen dieselben Schritte
        for day, vals in self.nights().items():
            rows[day].update(vals)
        for day in self.hr:
            pts = self.hr_points(day)
            if pts:
                db.upsert(con, "hr_day", {"date": day, "points": json.dumps(pts)})
                rows[day]["min_hr"] = min(p[1] for p in pts)
                rows[day]["max_hr"] = max(p[1] for p in pts)
        for day, row in rows.items():
            db.upsert(con, "daily", {"date": day, **row})
        for w in self.workouts:
            avg, mx = w["avg_hr"], w["max_hr"]
            if avg is None and w["duration_s"]:
                vals = self.hr_between(_local(w["s_raw"]), _local(w["s_raw"]) + timedelta(seconds=w["duration_s"]))
                if len(vals) >= 3:
                    avg, mx = round(sum(vals) / len(vals)), round(max(vals))
            st = w["start"]
            db.upsert(con, "activities", {
                "id": w["id"], "date": st.date().isoformat(), "start_local": st.strftime("%Y-%m-%d %H:%M:%S"),
                "type": w["type"], "name": w["name"], "duration_s": w["duration_s"], "distance_m": w["distance_m"],
                "avg_hr": avg, "max_hr": mx,
                "avg_speed": (w["distance_m"] / w["duration_s"]) if w["distance_m"] and w["duration_s"] else None,
                "source": "apple"}, key="id")
        return len(set(rows) | set(self.hr)), len(self.workouts)


def open_apple_export(path):
    """(Datei-Objekt, Größe) der export.xml – aus der Export.zip oder direkt."""
    if zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        names = [i for i in z.infolist() if i.filename.replace("\\", "/").rsplit("/", 1)[-1].lower() == "export.xml"]
        if not names:
            raise ValueError("In der ZIP-Datei fehlt die export.xml. Bitte die Export.zip aus der Health-App wählen.")
        info = min(names, key=lambda i: i.filename.count("/"))
        return z.open(info), info.file_size
    import os
    return open(path, "rb"), os.path.getsize(path)


def import_apple(path, progress=lambda pct: None, log=lambda msg: None):
    """Liest einen Apple-Health-Export und speichert ihn. Gibt (Tage, Workouts) zurück."""
    f, size = open_apple_export(path)
    ah = AppleHealth()
    log("Lese Apple-Health-Export …")
    try:
        with f:
            ah.feed(_Progress(f, size, progress))
    except ParseError as e:
        if not ah.found_root:
            raise ValueError("Die Datei lässt sich nicht lesen – ist das ein Apple-Health-Export?") from e
        raise ValueError(f"Der Export ist beschädigt (Zeile {e.position[0]}). Bitte neu exportieren.") from e
    if not (ah.means or ah.steps or ah.hr or ah.sleep or ah.workouts):
        raise ValueError("Im Export sind keine Puls-, Schlaf-, Schritt- oder Workout-Daten.")
    log("Speichere …")
    progress(99)
    con = db.connect()
    days, workouts = ah.write(con)
    db.fill_manual_hr(con)
    mark_imported(con, "Apple Health: " + summary(days, workouts))
    con.commit()
    return days, workouts


def count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def summary(days, workouts):
    return f"{count(days, 'Tag', 'Tage')}, {count(workouts, 'Workout', 'Workouts')}"


def mark_imported(con, info):
    db.set_setting(con, "last_import", datetime.now().strftime("%d.%m.%Y %H:%M"))
    db.set_setting(con, "last_import_info", info)


# ---------- CSV ----------
# Spalte -> (Spalte in daily, Umrechnung, erlaubter Bereich, Beschreibung)
CSV_COLUMNS = {
    "ruhepuls": ("resting_hr", 1, (25, 200), "Ruhepuls in bpm"),
    "hrv": ("hrv_night", 1, (1, 300), "HRV in ms, wie die Uhr sie zeigt (RMSSD – z. B. Garmin, Fitbit, Oura, Polar)"),
    "hrv_sdnn": ("hrv_sdnn", 1, (1, 300), "HRV als SDNN in ms (Apple Watch) – nicht mit RMSSD mischen"),
    "schlaf_stunden": ("sleep_sec", 3600, (0, 24), "Schlaf gesamt in Stunden"),
    "tiefschlaf_h": ("deep_sec", 3600, (0, 24), "Tiefschlaf in Stunden"),
    "rem_h": ("rem_sec", 3600, (0, 24), "REM-Schlaf in Stunden"),
    "leichtschlaf_h": ("light_sec", 3600, (0, 24), "Leichtschlaf in Stunden"),
    "wach_h": ("awake_sec", 3600, (0, 24), "wach in der Nacht, Stunden"),
    "einschlafen": ("sleep_start", "time", None, "Uhrzeit HH:MM"),
    "aufwachen": ("sleep_end", "time", None, "Uhrzeit HH:MM"),
    "schritte": ("steps", 1, (0, 200000), "Schritte am Tag"),
    "atemfrequenz": ("resp_avg", 1, (4, 60), "Atemzüge pro Minute"),
    "spo2": ("spo2_avg", 1, (50, 100), "Sauerstoffsättigung in %"),
}
CSV_DAY_TEMPLATE = ["datum", "ruhepuls", "hrv", "schlaf_stunden", "tiefschlaf_h", "rem_h", "schritte"]
CSV_HR_TEMPLATE = ["zeitpunkt", "puls"]
MAX_ERRORS = 12


class CsvError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


def template_csv(kind):
    """Vorlage mit zwei erfundenen Beispielzeilen (Semikolon, Dezimalkomma – öffnet sich so direkt in Excel)."""
    if kind == "puls":
        rows = [CSV_HR_TEMPLATE, ["2026-11-20 08:00", "64"], ["2026-11-20 08:05", "71"]]
    else:
        rows = [CSV_DAY_TEMPLATE, ["2026-11-20", "58", "42", "7,5", "1,2", "1,6", "8200"],
                ["2026-11-21", "60", "39", "6,8", "1,0", "1,4", "10350"]]
    return "﻿" + "\r\n".join(";".join(r) for r in rows) + "\r\n"


def _decode(raw):
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    raise CsvError(["Die Datei ist keine Textdatei (CSV)."])


def _reader(text):
    first = text.split("\n", 1)[0]
    delim = max(";,\t", key=first.count)
    return csv.reader(io.StringIO(text), delimiter=delim)


def _parse_day(s):
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def _parse_time(s):
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})(?::\d{2})?", s.strip())
    if m and int(m[1]) < 24 and int(m[2]) < 60:
        return f"{int(m[1]):02d}:{m[2]}"
    return None


def _parse_float(s):
    s = s.strip().replace(" ", "").replace(" ", "")
    if "," in s and "." in s:          # 10.350,5 oder 10,350.5
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    else:
        s = s.replace(",", ".")
    return float(s)


def _header(row):
    return [re.sub(r"[^a-z0-9_]", "", (c or "").strip().lower().replace(" ", "_").replace("-", "_")) for c in row]


def parse_days_csv(raw):
    """Prüft eine Tageswerte-CSV. Gibt {Datum: {Spalte: Wert}} zurück oder wirft CsvError mit Zeile/Spalte."""
    rows = list(_reader(_decode(raw)))
    rows = [r for r in rows if any((c or "").strip() for c in r)]
    if not rows:
        raise CsvError(["Die Datei ist leer."])
    head = _header(rows[0])
    if "datum" not in head:
        raise CsvError(["Zeile 1: Spalte „datum“ fehlt. Bitte die Vorlage verwenden (erste Zeile = Spaltennamen)."])
    unknown = [c for c in head if c and c != "datum" and c not in CSV_COLUMNS]
    errors = [f"Zeile 1: Spalte „{c}“ ist unbekannt." for c in unknown]
    if not any(c in CSV_COLUMNS for c in head):
        errors.append("Zeile 1: keine bekannte Werte-Spalte (z. B. ruhepuls, schlaf_stunden, schritte).")
    out = {}
    for n, r in enumerate(rows[1:], start=2):
        cells = dict(zip(head, r))
        day = _parse_day(cells.get("datum", ""))
        if not day:
            errors.append(f"Zeile {n}, Spalte datum: „{cells.get('datum', '')}“ ist kein Datum (z. B. 2026-11-20 oder 20.11.2026).")
            continue
        if day > date.today().isoformat():
            errors.append(f"Zeile {n}, Spalte datum: {day} liegt in der Zukunft.")
            continue
        row = out.setdefault(day, {})
        for col, val in cells.items():
            if col not in CSV_COLUMNS or not (val or "").strip():
                continue
            target, conv, rng, _ = CSV_COLUMNS[col]
            if conv == "time":
                t = _parse_time(val)
                if not t:
                    errors.append(f"Zeile {n}, Spalte {col}: „{val}“ ist keine Uhrzeit (HH:MM).")
                else:
                    row[target] = t
                continue
            try:
                if col == "schritte" and re.fullmatch(r"\d{1,3}([.,' ]\d{3})+", val.strip()):
                    val = re.sub(r"\D", "", val)   # 10.350 Schritte = zehntausend, nicht zehn
                v = _parse_float(val)
            except ValueError:
                errors.append(f"Zeile {n}, Spalte {col}: „{val}“ ist keine Zahl.")
                continue
            if not rng[0] <= v <= rng[1]:
                errors.append(f"Zeile {n}, Spalte {col}: {val} liegt außerhalb von {rng[0]}–{rng[1]}.")
                continue
            row[target] = round(v * conv, 1)
        if len(errors) > MAX_ERRORS:
            break
    if errors:
        raise CsvError(errors[:MAX_ERRORS] + (["… und weitere."] if len(errors) > MAX_ERRORS else []))
    out = {d: r for d, r in out.items() if r}
    if not out:
        raise CsvError(["Keine Werte gefunden – alle Zellen sind leer."])
    return out


def parse_hr_csv(raw):
    """Puls-Tagesverlauf: zeitpunkt;puls. Gibt {Datum: {Minute: Puls}} zurück oder wirft CsvError."""
    rows = [r for r in _reader(_decode(raw)) if any((c or "").strip() for c in r)]
    if not rows:
        raise CsvError(["Die Datei ist leer."])
    head = _header(rows[0])
    if "zeitpunkt" not in head or "puls" not in head:
        raise CsvError(["Zeile 1: Spalten „zeitpunkt“ und „puls“ werden gebraucht. Bitte die Vorlage verwenden."])
    iz, ip = head.index("zeitpunkt"), head.index("puls")
    out, errors = defaultdict(dict), []
    for n, r in enumerate(rows[1:], start=2):
        ts = (r[iz] if iz < len(r) else "").strip()
        pv = (r[ip] if ip < len(r) else "").strip()
        m = re.fullmatch(r"(\S+)[ T](\d{1,2}[:.]\d{2}(?::\d{2})?)", ts)
        day, t = (_parse_day(m[1]), _parse_time(m[2])) if m else (None, None)
        if not day or not t:
            errors.append(f"Zeile {n}, Spalte zeitpunkt: „{ts}“ – erwartet z. B. 2026-11-20 08:15.")
        else:
            try:
                v = _parse_float(pv)
                if not 20 <= v <= 250:
                    errors.append(f"Zeile {n}, Spalte puls: {pv} liegt außerhalb von 20–250.")
                else:
                    out[day][int(t[:2]) * 60 + int(t[3:])] = round(v)
            except ValueError:
                errors.append(f"Zeile {n}, Spalte puls: „{pv}“ ist keine Zahl.")
        if len(errors) > MAX_ERRORS:
            break
    if errors:
        raise CsvError(errors[:MAX_ERRORS] + (["… und weitere."] if len(errors) > MAX_ERRORS else []))
    if not out:
        raise CsvError(["Keine Pulswerte gefunden."])
    return out


def import_days_csv(con, raw):
    data = parse_days_csv(raw)
    for day, row in data.items():
        db.upsert(con, "daily", {"date": day, **row})
    mark_imported(con, "CSV: " + count(len(data), "Tag", "Tage"))
    return len(data)


def import_hr_csv(con, raw):
    data = parse_hr_csv(raw)
    for day, pts in data.items():
        old = con.execute("SELECT points FROM hr_day WHERE date=?", (day,)).fetchone()
        merged = {m: v for m, v in json.loads(old["points"])} if old else {}
        merged.update(pts)
        points = sorted([m, v] for m, v in merged.items())
        db.upsert(con, "hr_day", {"date": day, "points": json.dumps(points)})
        db.upsert(con, "daily", {"date": day, "min_hr": min(v for _, v in points), "max_hr": max(v for _, v in points)})
    db.fill_manual_hr(con)
    mark_imported(con, "Puls-CSV: " + count(len(data), "Tag", "Tage"))
    return len(data)
