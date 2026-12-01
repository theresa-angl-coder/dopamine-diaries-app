"""Workouts aus FIT-Dateien (Suunto, Polar, Coros, Wahoo … – Export je Training aus der Hersteller-App).

FIT ist ein Binärformat von Garmin/ANT, das fast alle Sportuhren für einzelne Trainings exportieren.
Gelesen werden nur die nötigen Nachrichten:
- session (18): Start, Dauer, Distanz, Ø/Max-Puls, Sportart → Tabelle `activities`
- record (20): Puls mit Zeitstempel → in den Puls-Tagesverlauf `hr_day` eingemischt
- activity (34): Ortszeit-Versatz (local_timestamp), damit Zeiten in Ortszeit stehen
Tageswerte (Schlaf, Ruhepuls, HRV) stehen nicht in Trainings-Dateien.
"""
import hashlib
import io
import json
import struct
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import db

FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)
BASE_FMT = {0x00: "B", 0x01: "b", 0x02: "B", 0x83: "h", 0x84: "H", 0x85: "i", 0x86: "I", 0x07: None,
            0x88: "f", 0x89: "d", 0x0A: "B", 0x8B: "H", 0x8C: "I", 0x0D: None, 0x8E: "q", 0x8F: "Q", 0x90: "Q"}
INVALID = {"B": 0xFF, "b": 0x7F, "h": 0x7FFF, "H": 0xFFFF, "i": 0x7FFFFFFF, "I": 0xFFFFFFFF,
           "q": 0x7FFFFFFFFFFFFFFF, "Q": 0xFFFFFFFFFFFFFFFF}
WANT = {18: "session", 20: "record", 34: "activity"}

# FIT-Sportart (sport, sub_sport) -> Typ wie bei Garmin (für db.default_sport_category) und Name
SPORTS = {1: ("running", "Laufen"), 2: ("cycling", "Radfahren"), 4: ("fitness_equipment", "Fitnessgeräte"),
          5: ("swimming", "Schwimmen"), 10: ("training", "Training"), 11: ("walking", "Gehen"),
          12: ("cross_country_skiing", "Langlauf"), 13: ("skiing", "Ski alpin"), 14: ("snowboarding", "Snowboard"),
          15: ("rowing", "Rudern"), 16: ("mountaineering", "Bergsteigen"), 17: ("hiking", "Wandern"),
          19: ("paddling", "Paddeln"), 21: ("e_biking", "E-Bike"), 30: ("inline_skating", "Inlineskaten"),
          31: ("rock_climbing", "Klettern"), 35: ("snowshoeing", "Schneeschuhwandern"),
          37: ("stand_up_paddleboarding", "SUP"), 38: ("surfing", "Surfen"), 41: ("kayaking", "Kajak"),
          47: ("boxing", "Boxen")}
SUB_SPORTS = {20: ("strength_training", "Krafttraining"), 26: ("cardio_training", "Cardio-Training"),
              43: ("yoga", "Yoga"), 44: ("pilates", "Pilates"), 70: ("hiit", "HIIT"), 37: ("ski_touring", "Skitour"),
              6: ("indoor_cycling", "Indoor-Rad"), 1: ("treadmill_running", "Laufband"), 3: ("trail_running", "Trailrun")}


class FitError(ValueError):
    pass


def _parse(data):
    """Liefert {"session": [...], "record": [...], "activity": [...]} als Listen von {Feldnummer: Wert}."""
    if len(data) < 12 or data[8:12] != b".FIT":
        raise FitError("keine FIT-Datei")
    hsize = data[0]
    size = struct.unpack_from("<I", data, 4)[0]
    end = min(hsize + size, len(data))
    pos, defs, out, last_ts = hsize, {}, defaultdict(list), None
    while pos < end:
        h = data[pos]
        pos += 1
        if h & 0x80:   # komprimierter Zeitstempel
            local, offset = (h >> 5) & 0x03, h & 0x1F
            if last_ts is not None:
                ts = (last_ts & ~0x1F) + offset
                if ts < last_ts:
                    ts += 0x20
                last_ts = ts
            d = defs.get(local)
            if not d:
                raise FitError("beschädigt")
            msg, pos = _read(data, pos, d)
            if last_ts is not None:
                msg.setdefault(253, last_ts)
            if d["name"]:
                out[d["name"]].append(msg)
            continue
        local = h & 0x0F
        if h & 0x40:   # Definition
            arch = data[pos + 1]
            endian = ">" if arch == 1 else "<"
            gnum, nf = struct.unpack_from(endian + "HB", data, pos + 2)
            pos += 5
            fields = []
            for i in range(nf):
                fnum, fsize, btype = data[pos], data[pos + 1], data[pos + 2]
                fields.append((fnum, fsize, btype))
                pos += 3
            dev = 0
            if h & 0x20:
                ndev = data[pos]
                pos += 1
                dev = sum(data[pos + 3 * i + 1] for i in range(ndev))
                pos += 3 * ndev
            defs[local] = {"endian": endian, "fields": fields, "dev": dev, "name": WANT.get(gnum)}
        else:
            d = defs.get(local)
            if not d:
                raise FitError("beschädigt")
            msg, pos = _read(data, pos, d)
            if 253 in msg:
                last_ts = msg[253]
            if d["name"]:
                out[d["name"]].append(msg)
    return out


def _read(data, pos, d):
    msg = {}
    for fnum, fsize, btype in d["fields"]:
        fmt = BASE_FMT.get(btype)
        if fmt and fsize == struct.calcsize(fmt):
            v = struct.unpack_from(d["endian"] + fmt, data, pos)[0]
            if v != INVALID.get(fmt) and not (fmt in "fd" and v != v):
                msg[fnum] = v
        pos += fsize
    return msg, pos + d["dev"]


def _utc(ts):
    return FIT_EPOCH + timedelta(seconds=ts)


def read_fit(data):
    """Eine FIT-Datei -> (Workouts, {Datum: {Minute: Puls}}) in Ortszeit."""
    m = _parse(data)
    act = (m.get("activity") or [{}])[-1]
    if 253 in act and 5 in act:
        shift = timedelta(seconds=act[5] - act[253])   # local_timestamp − timestamp
        to_local = lambda ts: (_utc(ts) + shift).replace(tzinfo=None)
    else:   # ohne Angabe: Zeitzone dieses Rechners
        to_local = lambda ts: _utc(ts).astimezone().replace(tzinfo=None)
    hr = defaultdict(dict)
    rec_hr = []
    for r in m.get("record", []):
        if 253 in r and 3 in r and 20 <= r[3] <= 250:
            t = to_local(r[253])
            hr[t.date().isoformat()].setdefault(t.hour * 60 + t.minute, []).append(r[3])
            rec_hr.append((r[253], r[3]))
    workouts = []
    for s in m.get("session", []):
        st = s.get(2) or s.get(253)
        if st is None:
            continue
        dur = (s.get(7) or s.get(8) or 0) / 1000 or None
        typ, name = SUB_SPORTS.get(s.get(6)) or SPORTS.get(s.get(5)) or ("other", "Workout")
        avg, mx = s.get(16), s.get(17)
        if avg is None and dur:
            vals = [v for t, v in rec_hr if st <= t <= st + dur]
            if vals:
                avg, mx = round(sum(vals) / len(vals)), max(vals)
        start = to_local(st)
        dist = s.get(9) / 100 if s.get(9) else None
        workouts.append({"id": "fit-" + hashlib.sha1(f"{st}|{s.get(5)}|{s.get(6)}".encode()).hexdigest()[:16],
                         "date": start.date().isoformat(), "start_local": start.strftime("%Y-%m-%d %H:%M:%S"),
                         "type": typ, "name": db.activity_name(name), "duration_s": dur, "distance_m": dist,
                         "avg_hr": avg, "max_hr": mx,
                         "avg_speed": dist / dur if dist and dur else None, "source": "fit"})
    pts = {day: {mi: round(sum(v) / len(v)) for mi, v in mins.items()} for day, mins in hr.items()}
    return workouts, pts


def _files(name, data):
    """Einzelne .fit-Datei oder ZIP mit mehreren."""
    if data[:4] == b"PK\x03\x04":
        z = zipfile.ZipFile(io.BytesIO(data))
        for i in z.infolist():
            if i.filename.lower().endswith(".fit") and i.file_size < 50_000_000:
                yield i.filename.rsplit("/", 1)[-1], z.read(i)
    else:
        yield name, data


def import_fit(con, uploads):
    """uploads: [(Dateiname, Bytes)]. Gibt (Workouts, Fehler) zurück; fehlerhafte Dateien werden übersprungen."""
    n, errors = 0, []
    for upname, raw in uploads:
        try:
            files = list(_files(upname, raw))
        except zipfile.BadZipFile:
            errors.append(f"{upname}: ZIP-Datei lässt sich nicht öffnen.")
            continue
        if not files:
            errors.append(f"{upname}: keine .fit-Dateien darin.")
        for name, data in files:
            try:
                workouts, pts = read_fit(data)
            except (FitError, struct.error, IndexError):
                errors.append(f"{name}: keine gültige FIT-Datei.")
                continue
            if not workouts:
                errors.append(f"{name}: kein Training darin (nur Trainings-Dateien werden übernommen).")
                continue
            for w in workouts:
                db.upsert(con, "activities", w, key="id")
            for day, mins in pts.items():
                old = con.execute("SELECT points FROM hr_day WHERE date=?", (day,)).fetchone()
                merged = {m: v for m, v in json.loads(old["points"])} if old else {}
                merged.update(mins)
                db.upsert(con, "hr_day", {"date": day, "points": json.dumps(sorted([m, v] for m, v in merged.items()))})
            n += len(workouts)
    return n, errors
