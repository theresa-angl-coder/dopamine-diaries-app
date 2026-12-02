"""Lokale App: Tagebuch, Übersicht, Graphen, Arztbericht, Einstellungen. Läuft nur auf diesem Rechner."""
import json
import queue
import threading
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

import os
import sys

from flask import Flask, Response, abort, flash, jsonify, redirect, render_template, request, session, url_for

import analysis
import db
import graph_registry as GR
import intervals_sync
import meds
import paths
import pdf_export
import phone
import secure
import setup_routes

app = Flask(__name__, template_folder=str(paths.RESOURCE_DIR / "templates"),
            static_folder=str(paths.RESOURCE_DIR / "static"))
app.register_blueprint(setup_routes.bp)
# Anmelde-Cookie nur für den Handy-Zugang (das Fenster braucht keins)
app.secret_key = phone.secret_key(db.DB_PATH.parent)
app.config.update(SESSION_COOKIE_NAME="dd_phone", SESSION_COOKIE_SAMESITE="Lax",
                  PERMANENT_SESSION_LIFETIME=timedelta(days=90))
secure.try_keyring()   # mit Passwort: aus dem Schlüsselbund entsperren, sonst fragt /entsperren

# ohne Entsperren erreichbar
OPEN_ENDPOINTS = {"static", "setup.unlock", "setup.start_over", "setup.old_data"}
# während der Einrichtung nötig (Garmin-Anmeldung, Sicherung einspielen)
SETUP_ENDPOINTS = {"garmin_login", "garmin_mfa", "garmin_status", "sync_status", "garmin_logout",
                   "import_apple", "import_status", "import_csv", "import_template", "import_fit",
                   "intervals_connect", "intervals_disconnect", "watch_brand"}


# vom Handy aus gesperrt: Passwort, Sicherung, Einrichtung, Handy-Zugang selbst
PHONE_BLOCKED = {"phone_settings", "restart_app", "tailscale_start", "feedback_mail"}
# Desktop-App: Zeitstempel des Programms beim Start + Neustart-Funktion (von desktop.py gesetzt)
APP_STATE = {"exe_mtime": None, "restart": None}


FEEDBACK_MAIL = "theresa-angl@outlook.de"


def feedback_mailto():
    """mailto-Link fürs Feedback: Betreff + App-Version und System, sonst nichts (keine Tagebuch-Daten)."""
    import platform
    from urllib.parse import quote
    if sys.platform == "darwin":
        system = f"Mac ({'Apple-Chip' if platform.machine() == 'arm64' else 'Intel'}), macOS {platform.mac_ver()[0]}"
    elif sys.platform == "win32":
        system = f"Windows {platform.release()}"
    else:
        system = platform.platform()
    body = f"\n\n\n---\nDopamine Diaries {paths.APP_VERSION} · {system}\n"
    return f"mailto:{FEEDBACK_MAIL}?subject={quote('Feedback Dopamine Diaries')}&body={quote(body)}"


def update_ready():
    """Liegt eine neuere Version der App auf der Platte als die, die gerade läuft?"""
    if not APP_STATE["exe_mtime"]:
        return False
    try:
        return os.path.getmtime(sys.executable) > APP_STATE["exe_mtime"] + 1
    except OSError:
        return False
PHONE_STATE = {"allowed": False, "checked": False}   # allowed: nur die Desktop-App startet den Handy-Server


def phone_gate(ep):
    if ep in ("static", "phone_login"):
        return None
    if not secure.unlocked() or secure.state.get("must_change"):
        return render_template("phone_login.html", locked=True), 503
    con = db.connect()
    if not phone.enabled(con):
        return render_template("phone_login.html", disabled=True), 403
    if session.get("auth") != phone.token(con):
        return redirect(url_for("phone_login"))
    if ep.startswith("setup.") or ep in PHONE_BLOCKED:
        return render_template("phone_login.html", mac_only=True), 403
    return None


@app.before_request
def gate():
    ep = request.endpoint or ""
    if request.environ.get(phone.ENV_FLAG):
        r = phone_gate(ep)
        if r is not None:
            return r
    elif PHONE_STATE["allowed"] and not PHONE_STATE["checked"] and secure.unlocked():
        PHONE_STATE["checked"] = True   # nach dem Start bzw. Entsperren: Handy-Server starten, falls eingeschaltet
        phone.start_if_enabled(app)
    if ep in OPEN_ENDPOINTS:
        return None
    if not secure.unlocked() or secure.state.get("must_change"):
        return redirect(url_for("setup.unlock", mode="new" if secure.state.get("must_change") else "pw"))
    if ep.startswith("setup.") or ep in SETUP_ENDPOINTS:
        return None
    if not setup_routes.setup_done(db.connect()):
        return redirect(url_for("setup.wizard", step=1))
    return None
sync_state = {"running": False, "log": [], "error": None}


def fmt_date(s, with_weekday=False):
    d = datetime.strptime(s, "%Y-%m-%d")
    wd = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][d.weekday()]
    return (wd + " " if with_weekday else "") + d.strftime("%d.%m.%Y")


app.jinja_env.filters["de_date"] = fmt_date
app.jinja_env.tests["search"] = lambda value, pattern: __import__("re").search(pattern, value or "") is not None
app.jinja_env.filters["de_date_wd"] = lambda s: fmt_date(s, True)


@app.url_defaults
def static_version(endpoint, values):
    """Dateien in /static bekommen ?v=<Änderungszeit>, damit nach einem Update keine alte Version
    aus dem Zwischenspeicher kommt."""
    if endpoint == "static" and "filename" in values and "v" not in values:
        try:
            values["v"] = int(os.path.getmtime(os.path.join(app.static_folder, values["filename"])))
        except OSError:
            pass


@app.context_processor
def inject():
    if not secure.unlocked():
        return {"today": date.today().isoformat(), "demo": "demo" in str(db.DB_PATH), "locked": True}
    con = db.connect()
    return {
        "watch": db.get_setting(con, "watch", ""),
        "encrypted": secure.encrypted(),
        "offer_pw": secure.OFFER_PASSWORD or secure.encrypted(),
        "last_sync": db.get_setting(con, "last_sync"),
        "last_import": db.get_setting(con, "last_import"),
        "last_import_info": db.get_setting(con, "last_import_info"),
        "intervals_name": db.get_setting(con, "intervals_name", "") if intervals_sync.is_connected(con) else "",
        "watch_brand": db.get_setting(con, "watch_brand", ""),
        "today": date.today().isoformat(),
        "demo": "demo" in str(db.DB_PATH),
        "on_phone": bool(request.environ.get(phone.ENV_FLAG)),
        "update_ready": not request.environ.get(phone.ENV_FLAG) and update_ready(),
        "ts_problem": tailscale_reminder(con),
        "app_version": paths.APP_VERSION,
        "feedback_mail": FEEDBACK_MAIL,
    }


def tailscale_reminder(con):
    """Erinnerung im Fenster, wenn der Handy-Zugang an ist, Tailscale aber nicht läuft."""
    if request.environ.get(phone.ENV_FLAG) or request.endpoint in ("phone_settings", "static"):
        return None
    if not phone.enabled(con):
        return None
    return phone.tailscale_problem()


@app.route("/")
def dashboard():
    con = db.connect()
    a = analysis.analyse(con)
    today_entry = con.execute("SELECT 1 FROM diary WHERE date=?", (date.today().isoformat(),)).fetchone()
    import garmin_sync
    has_tokens = garmin_sync.is_connected() or intervals_sync.is_connected(con)
    day = request.args.get("tag") or date.today().isoformat()
    d = datetime.strptime(day, "%Y-%m-%d").date()
    profile = analysis.day_profile(con, a, day)
    day_row = next((x for x in a["intake"]["per_day"] if x["date"] == day), None)
    # automatisch neue Uhrdaten holen, wenn der letzte Abgleich über 2 Stunden her ist
    last = db.get_setting(con, "last_sync_iso")
    stale = has_tokens and (not last or datetime.now() - datetime.fromisoformat(last) > timedelta(hours=2))
    mi = db.med_info(con)
    graphs = GR.items(con, a, mi, order=GR.layout(con))
    waiting = [g for g in graphs if g["reason"] and g["section"] != "hidden" and not GR.is_permanent(g["reason"])]
    shown = [g for g in graphs if not g["reason"]]
    return render_template(
        "dashboard.html", a=a, today_done=bool(today_entry), has_tokens=has_tokens,
        top=[g for g in shown if g["section"] == "top"], more=[g for g in shown if g["section"] == "more"],
        waiting=waiting, day_nav=True,
        day=day, profile=profile, day_row=day_row, auto_sync=stale,
        prev_day=(d - timedelta(days=1)).isoformat(), next_day=(d + timedelta(days=1)).isoformat(),
        grid=analysis.side_effect_grid(con), med_info=mi,
        med_today=" + ".join(m["label"] for m in db.active_meds(con, date.today().isoformat())),
        day_count=(date.today() - datetime.strptime(a["start"], "%Y-%m-%d").date()).days + 1 if a["start"] else None,
        base_from=a["cmp"]["base_from"] if a["cmp"] else None)


def day_activities(con, day):
    rows = con.execute(
        "SELECT a.*, f.rpe, f.palpitations, f.dizziness, f.feel, f.notes AS fb_notes FROM activities a "
        "LEFT JOIN activity_feedback f ON f.activity_id = a.id WHERE a.date=? ORDER BY a.start_local",
        (day,)).fetchall()
    out = []
    for r in rows:
        a = dict(r)
        a["cat"] = db.sport_category(con, a["type"], a.get("manual_cat"))
        if a["cat"] == "nicht zählen":
            continue
        a["cat_label"] = db.SPORT_LABELS.get(a["cat"], a["cat"])
        a["time"] = (a["start_local"] or "")[11:16]
        a["minutes"] = round((a["duration_s"] or 0) / 60)
        out.append(a)
    return out


def _int(v):
    return int(v) if v not in (None, "") else None


DIARY_EXTRA_INT = ["caffeine", "alcohol", "cannabis"]


@app.route("/tagebuch")
def diary():
    """Nur die Hülle: das Formular baut static/diary.js aus den Fragen der Einstellungen."""
    return render_template("diary.html")


def _clean_entry(con, d):
    day = d["date"]
    datetime.strptime(day, "%Y-%m-%d")  # prüft das Format
    med = db.current_med(con, day)
    fh, mh = d.get("focus_hours"), d.get("project_hours")
    row = {"date": day, "med_taken": 1 if d.get("med_taken") else 0,
           "med_time": d.get("med_time") or None,
           "dose_mg": db.dose_number(med["dose"]) if med else None,
           "wear_off_time": d.get("wear_off_time") or None,
           "focus_hours": float(str(fh).replace(",", ".")) if fh not in (None, "") else None,
           "project_hours": float(str(mh).replace(",", ".")) if mh not in (None, "") else None,
           "sick": 1 if d.get("sick") else 0,
           "bad_night": 1 if d.get("bad_night") else 0,
           "extra_meds": json.dumps({str(k)[:80]: {"taken": 1 if (v or {}).get("taken") else 0,
                                                   "time": (v or {}).get("time") or None}
                                     for k, v in (d.get("extra_meds") or {}).items()}) if d.get("extra_meds") else None,
           "menses": 1 if d.get("menses") else 0,
           "notes": (d.get("notes") or "").strip() or None}
    if "weight_kg" in d:   # nur wenn Gewicht abgefragt wird; sonst alten Wert behalten
        row["weight_kg"] = _weight(d.get("weight_kg"))
    for key in db.question_keys(con) + DIARY_EXTRA_INT:
        if key in d:   # nur übermittelte Fragen ändern; gelöschte Fragen behalten ihre alten Werte
            row[key] = _int(d.get(key))
    return row


def _weight(v):
    """kg mit Komma oder Punkt; unplausible Werte werden verworfen."""
    try:
        kg = round(float(str(v).replace(",", ".")), 1)
    except (TypeError, ValueError):
        return None
    return kg if 20 <= kg <= 400 else None


def _save_activity(con, a):
    aid = str(a["id"])
    if not aid.startswith("manual-"):
        abort(400)
    day = a["date"]
    db.upsert(con, "activities", {
        "id": aid, "date": day, "start_local": f"{day} {a.get('time') or '12:00'}:00",
        "type": "manual", "name": a.get("name") or db.SPORT_LABELS.get(a["cat"], a["cat"]),
        "duration_s": float(a.get("minutes") or 0) * 60, "avg_hr": _int(a.get("avg_hr")),
        "max_hr": _int(a.get("max_hr")), "source": "manual", "manual_cat": a["cat"],
        "hr_from_day": 0}, key="id")


@app.route("/api/sync", methods=["POST"])
def api_sync():
    """Nimmt gesammelte Änderungen aus dem Tagebuch entgegen. Jede Operation ist wiederholbar."""
    con = db.connect()
    done = []
    for op in (request.get_json(force=True) or {}).get("ops", []):
        kind, d = op.get("kind"), op.get("data") or {}
        if kind == "diary":
            db.upsert(con, "diary", _clean_entry(con, d))
            for aid, fb in (d.get("feedback") or {}).items():
                db.upsert(con, "activity_feedback", {
                    "activity_id": aid, "rpe": _int(fb.get("rpe")), "palpitations": _int(fb.get("palp")),
                    "dizziness": _int(fb.get("dizzy")), "feel": _int(fb.get("feel")),
                    "notes": (fb.get("notes") or "").strip() or None}, key="activity_id")
        elif kind == "activity_add":
            _save_activity(con, d)
            db.upsert(con, "activity_feedback", {
                "activity_id": d["id"], "rpe": _int(d.get("rpe")), "palpitations": _int(d.get("palp")),
                "dizziness": _int(d.get("dizzy")), "notes": None}, key="activity_id")
        elif kind == "activity_delete" and str(d.get("id", "")).startswith("manual-"):
            con.execute("DELETE FROM activities WHERE id=?", (d["id"],))
            con.execute("DELETE FROM activity_feedback WHERE activity_id=?", (d["id"],))
        done.append(op.get("op_id"))
    db.fill_manual_hr(con)
    con.commit()
    return jsonify({"ok": True, "done": done})


@app.route("/api/diary")
def api_diary():
    """Alles, was das Tagebuch braucht – für die letzten 30 Tage."""
    con = db.connect()
    today = date.today()
    since = (today - timedelta(days=30)).isoformat()
    entries = {r["date"]: dict(r) for r in con.execute("SELECT * FROM diary WHERE date>=?", (since,))}
    for e in entries.values():
        e["extra_meds"] = json.loads(e["extra_meds"]) if e.get("extra_meds") else {}
    acts = {}
    for i in range(31):
        d = (today - timedelta(days=i)).isoformat()
        lst = day_activities(con, d)
        if lst:
            acts[d] = [{k: x.get(k) for k in ("id", "time", "name", "cat", "cat_label", "minutes", "avg_hr", "max_hr",
                                               "rpe_garmin", "rpe", "palpitations", "dizziness", "feel", "fb_notes",
                                               "source", "hr_from_day")} for x in lst]
    med_rows = [{"id": m["id"], "date": m["date"], "end": m["end"], "name": m["name"],
                 "dose": db.dose_label(m["dose"], m["unit"]), "stim": m["is_stimulant"] is True}
                for m in map(db.med_details, db.med_rows(con))]
    sdnn = db.hrv_kind(con) == "sdnn"
    garmin = {r["date"]: {"resting_hr": r["resting_hr"], "hrv": r["hrv_sdnn"] if sdnn else r["hrv_night"],
                          "hrv_label": "HRV-SDNN" if sdnn else "HRV",
                          "sleep_h": round(r["sleep_sec"] / 3600, 1) if r["sleep_sec"] else None,
                          "stress": r["avg_stress"]}
              for r in con.execute("SELECT * FROM daily WHERE date>=?", (since,))}
    return jsonify({
        "today": today.isoformat(), "fetched": datetime.now().strftime("%d.%m. %H:%M"),
        "entries": entries, "activities": acts, "meds": med_rows, "garmin": garmin,
        "questions": [{k: q[k] for k in ("key", "label", "kind", "scale", "hint_lo", "hint_hi", "note")}
                      for q in db.questions(con)],
        "project_name": db.project_name(con), "track_cycle": db.track_cycle(con), "track_weight": db.track_weight(con),
        "sport_labels": {k: v for k, v in db.SPORT_LABELS.items() if k != "nicht zählen"},
    })


@app.route("/einstellungen", methods=["GET", "POST"])
def settings():
    con = db.connect()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add_med":
            db.add_meds_from_form(con, request.form)
        elif action == "del_med":
            con.execute("DELETE FROM medication WHERE id=?", (request.form["id"],))
        elif action == "end_med":   # absetzen: letzter Einnahmetag (leer = wieder aufheben)
            end = request.form.get("end") or None
            m = con.execute("SELECT date FROM medication WHERE id=?", (request.form["id"],)).fetchone()
            if m and (not end or end >= m["date"]):
                con.execute("UPDATE medication SET end=? WHERE id=?", (end, request.form["id"]))
        elif action in ("add_phase", "edit_phase"):
            name = (request.form.get("name") or "").strip()
            start, end = request.form.get("start") or "", request.form.get("end") or None
            if name and start and (not end or end >= start):
                if action == "add_phase":
                    con.execute("INSERT INTO phases (name, start, end, kind) VALUES (?,?,?,'own')", (name, start, end))
                else:  # Dosis-Phasen: nur der Name ist änderbar, Daten kommen aus den Dosis-Zeilen
                    con.execute("UPDATE phases SET name=?, start=CASE WHEN kind='med' THEN start ELSE ? END, "
                                "end=CASE WHEN kind='med' THEN end ELSE ? END WHERE id=?",
                                (name, start, end, request.form["id"]))
        elif action == "del_phase":
            con.execute("DELETE FROM phases WHERE id=? AND kind!='med'", (request.form["id"],))
        elif action == "add_period":
            start, end = request.form.get("start") or "", request.form.get("end") or None
            if start and (not end or end >= start):
                con.execute("INSERT INTO periods (start, end, estimated) VALUES (?,?,0)", (start, end or start))
        elif action == "edit_period":
            start, end = request.form.get("start") or "", request.form.get("end") or None
            if start and (not end or end >= start):
                con.execute("UPDATE periods SET start=?, end=?, estimated=0 WHERE id=?", (start, end or start, request.form["id"]))
        elif action == "del_period":
            con.execute("DELETE FROM periods WHERE id=?", (request.form["id"],))
        elif action == "compare":
            db.set_setting(con, "cmp_base", request.form.get("cmp_base") or "")
            db.set_setting(con, "cmp_med", request.form.get("cmp_med") or db.ALL_MED)
        elif action == "sport":
            for k, v in request.form.items():
                if k.startswith("cat_") and v in db.SPORT_CATEGORIES:
                    db.set_setting(con, "sport_cat_" + k[4:], v)
        elif action == "del_question":
            con.execute("UPDATE questions SET active=0 WHERE key=?", (request.form["key"],))
        elif action == "restore_question":
            con.execute("UPDATE questions SET active=1 WHERE key=?", (request.form["key"],))
        elif action == "rename_question":
            label = (request.form.get("label") or "").strip()
            if label:
                con.execute("UPDATE questions SET label=? WHERE key=?", (label[:80], request.form["key"]))
        elif action == "move_question":
            _move_question(con, request.form["key"], -1 if request.form.get("dir") == "up" else 1)
        elif action == "add_question":
            label, kind = (request.form.get("label") or "").strip(), request.form.get("kind")
            if label and kind in db.KINDS:
                db.add_custom_question(con, label[:80], kind)
        elif action == "suggest_questions":
            mi = db.med_info(con)
            qs = meds.default_questions(mi["drug_class"] if mi else "ldx")
            db.add_questions(con, qs)
            keys = [q[0] for q in qs]
            con.execute(f"UPDATE questions SET active=1 WHERE key IN ({','.join('?' * len(keys))})", keys)
        elif action == "general":
            db.set_setting(con, "sport_baseline_days", request.form.get("sport_baseline_days") or "365")
            db.set_setting(con, "patient_name", request.form.get("patient_name", ""))
            db.set_setting(con, "project_name", (request.form.get("project_name") or "").strip()[:40])
            db.set_setting(con, "track_cycle", "1" if request.form.get("track_cycle") else "0")
            db.set_setting(con, "track_weight", "1" if request.form.get("track_weight") else "0")
            if request.form.get("watch") in ("garmin", "other", "none"):
                db.set_setting(con, "watch", request.form["watch"])
        db.sync_med_phases(con)
        con.commit()
        if "question" in (action or ""):   # Unterkategorie der geänderten Frage aufgeklappt lassen
            q = con.execute("SELECT kind FROM questions WHERE key=?", (request.form.get("key"),)).fetchone()
            kind = q["kind"] if q else request.form.get("kind")
            if kind in db.KINDS:
                return redirect(url_for("settings") + "#fragen-" + kind)
        anchor = {"compare": "#phasen", "general": "#allgemein", "sport": "#sport"}.get(action or "") or (
            "#phasen" if "phase" in (action or "") else "#periode" if "period" in (action or "")
            else "#fragen" if "question" in (action or "") else "#medikament" if "med" in (action or "") else "")
        return redirect(url_for("settings") + anchor)
    import garmin_sync
    med_rows = db.med_rows(con)
    active_ids = {m["id"] for m in db.active_meds(con, date.today().isoformat())}
    sport_types = [
        {"type": r["type"], "n": r["n"], "example": r["example"], "cat": db.sport_category(con, r["type"])}
        for r in con.execute("SELECT type, COUNT(*) n, MAX(name) example FROM activities "
                             "GROUP BY type ORDER BY n DESC")]
    return render_template("settings.html", meds=med_rows, active_ids=active_ids, sport_types=sport_types,
                           presets=meds.PRESETS, classes=meds.CLASSES, units=meds.UNITS, med_info=db.med_info(con),
                           questions=db.questions(con, active=None), kinds=db.KINDS,
                           project_name=db.get_setting(con, "project_name", ""), track_cycle=db.track_cycle(con), track_weight=db.track_weight(con),
                           sport_categories=db.SPORT_CATEGORIES, sport_labels=db.SPORT_LABELS, dose_label=db.dose_label,
                           garmin_connected=garmin_sync.is_connected(),
                           garmin_name=db.get_setting(con, "garmin_name", ""),
                           phases=db.list_phases(con),
                           periods=con.execute("SELECT * FROM periods ORDER BY start DESC").fetchall(), cmp=db.comparison(con), ALL_MED=db.ALL_MED,
                           sport_baseline_days=db.get_setting(con, "sport_baseline_days", "365"),
                           patient_name=db.get_setting(con, "patient_name", ""), has_old=bool(secure.old_versions()),
                           phone_on=phone.enabled(con))


def _move_question(con, key, step):
    """Frage innerhalb ihrer Gruppe eine Stelle nach oben (-1) oder unten (+1) schieben."""
    q = con.execute("SELECT * FROM questions WHERE key=?", (key,)).fetchone()
    if not q:
        return
    group = [r["key"] for r in con.execute("SELECT key FROM questions WHERE kind=? AND active=1 "
                                           "ORDER BY position, key", (q["kind"],))]
    if key not in group:
        return
    i = group.index(key)
    j = i + step
    if 0 <= j < len(group):
        group[i], group[j] = group[j], group[i]
        allq = [r["key"] for r in con.execute("SELECT key FROM questions ORDER BY position, key")]
        slots = [n for n, k in enumerate(allq) if k in group]
        for n, k in zip(slots, group):
            allq[n] = k
        for pos, k in enumerate(allq, 1):
            con.execute("UPDATE questions SET position=? WHERE key=?", (pos, k))


@app.route("/verlauf")
def trends():
    return redirect(url_for("graphs"))   # Verläufe ist in „Übersicht“ und „Graphen“ aufgegangen


@app.route("/graphen")
def graphs():
    con = db.connect()
    a = analysis.analyse(con)
    day = date.today().isoformat()
    profile, mi = analysis.day_profile(con, a, day), db.med_info(con)
    graphs = [g for g in GR.items(con, a, mi, profile) if g["id"] != "flags"]
    no_watch = {}   # ohne Uhrdaten ausgegraut: nach Grund gruppiert, zum Aufklappen
    for g in graphs:
        if GR.needs_watch(g["reason"]):
            no_watch.setdefault(g["reason"], []).append(g)
    return render_template("graphs.html", a=a, profile=profile, grid=analysis.side_effect_grid(con),
                           med_info=mi, graphs=[g for g in graphs if not GR.needs_watch(g["reason"])],
                           no_watch=no_watch, n_no_watch=sum(map(len, no_watch.values())),
                           day=day, day_row=None)


@app.route("/graphen/anpassen", methods=["GET", "POST"])
def graph_layout():
    """Welche Graphen oben auf der Übersicht stehen, welche unter dem Pfeil, welche gar nicht."""
    con = db.connect()
    if request.method == "POST":
        if request.form.get("action") == "reset":
            GR.reset_layout(con)
        else:
            ids, secs = request.form.getlist("id"), request.form.getlist("section")
            GR.save_layout(con, list(zip(ids, secs)))
        con.commit()
        return redirect(request.form.get("next") or url_for("dashboard"))
    a = analysis.analyse(con)
    graphs = GR.items(con, a, db.med_info(con), order=GR.layout(con))
    return render_template("graph_layout.html", graphs=graphs, sections=GR.SECTION_LABELS,
                           custom=GR.is_custom(con), setup=request.args.get("einrichtung") == "1")


@app.route("/neu-starten", methods=["POST"])
def restart_app():
    """Neue Version laden: App beenden und gleich wieder öffnen (nur am Rechner, nicht vom Handy)."""
    if not APP_STATE["restart"]:
        abort(404)
    threading.Timer(.5, APP_STATE["restart"]).start()
    return "<p style='font:15px system-ui;padding:24px'>Die App startet neu …</p>"


REPORT_GRAPHS_DEFAULT = ["rise", "isleep", "sidefan", "cal", "pair"]


@app.route("/bericht")
def report():
    con = db.connect()
    a = analysis.analyse(con)
    full = request.args.get("ausfuehrlich") == "1"
    mi = db.med_info(con)
    day = date.today().isoformat()
    profile = analysis.day_profile(con, a, day)
    # Graphen für den ausführlichen Bericht: aus dem Auswahl-Fenster (wird gemerkt), sonst die zuletzt gewählten
    ready = [g for g in GR.items(con, a, mi, profile) if not g["reason"]]
    std = {g["id"]: dict(g, theme="white") for g in ready if g["id"] in ("rise", "dfan", "sidefan")}   # im kurzen Bericht
    in_short = {"flags", "heart", "curve", "sleepw", *std}
    choosable = [g for g in ready if g["id"] not in in_short]
    if request.args.get("auswahl") == "1":
        db.set_setting(con, "report_graphs", ",".join(request.args.getlist("g")))
        con.commit()
    saved = db.get_setting(con, "report_graphs", None)
    chosen = saved.split(",") if saved is not None else REPORT_GRAPHS_DEFAULT
    picked = [dict(g, theme="white") for g in choosable if g["id"] in chosen] if full else []

    def diary_rows(kind):
        """Ø seit Start und Ø der letzten Woche je Frage (0–10); Nebenwirkungen nur, wenn sie auftraten."""
        rows = []
        for r in a["symptom_table"]:
            if r["kind"] != kind or r.get("unit"):
                continue
            weeks = [w for w in r["weeks"] if w]
            n = sum(w["n"] for w in weeks)
            if not n:
                continue
            avg = sum(w["mean"] * w["n"] for w in weeks) / n
            if kind == "side" and avg <= 0:
                continue
            rows.append({"label": r["label"], "mean": round(avg, 1), "last": round(weeks[-1]["mean"], 1)})
        return sorted(rows, key=lambda x: -x["mean"]) if kind == "side" else rows

    return render_template("report.html", a=a, created=datetime.now().strftime("%d.%m.%Y"), med_info=mi,
                           patient_name=db.get_setting(con, "patient_name", ""), full=full,
                           has_watch=bool(a["n_days"]) or bool(a["table"]),
                           effects=diary_rows("effect"), sides=diary_rows("side"),
                           choosable=choosable, chosen=chosen, picked=picked, std=std, pdf=request.args.get("pdf") == "1",
                           pdf_ok=pdf_export.available(), day=day, profile=profile, day_row=None,
                           grid=analysis.side_effect_grid(con))


@app.route("/bericht.pdf")
def report_pdf():
    """Arztbericht als PDF-Datei (gleiche Auswahl wie die Seite), erzeugt von der Desktop-App."""
    if not pdf_export.available():
        return "PDF geht nur in der Desktop-App – bitte „Drucken“ nutzen.", 501
    args = [(k, v) for k, v in request.args.items(multi=True) if k not in ("pdf", "auswahl")]
    try:
        data = pdf_export.render("/bericht?" + urlencode(args + [("pdf", "1")]))
    except Exception as e:   # noqa: BLE001
        print("PDF fehlgeschlagen:", repr(e))
        return f"PDF konnte nicht erstellt werden ({e}). Bitte „Drucken“ nutzen.", 500
    name = f"Arztbericht-{date.today().isoformat()}.pdf"
    return Response(data, mimetype="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def start_sync(days):
    if sync_state["running"]:
        return
    sync_state.update(running=True, log=[], error=None)

    def work():
        import garmin_sync
        try:
            if garmin_sync.is_connected():
                garmin_sync.run_sync(days, log=sync_state["log"].append)
        except Exception as e:
            sync_state["error"] = (
                f"Abgleich fehlgeschlagen: {e}. Ggf. unter Einstellungen neu bei Garmin anmelden.")
        try:
            if intervals_sync.is_connected():
                intervals_sync.run_sync(days, log=sync_state["log"].append)
        except Exception as e:
            sync_state["error"] = f"Abgleich mit intervals.icu fehlgeschlagen: {e}"
        finally:
            sync_state["running"] = False

    threading.Thread(target=work, daemon=True).start()


@app.route("/sync", methods=["POST"])
def sync():
    import garmin_sync
    if not garmin_sync.is_connected() and not intervals_sync.is_connected():
        sync_state.update(running=False, log=[], error=(
            "Noch keine Uhr verbunden. Bitte unter „Einstellungen“ anmelden."))
        return jsonify(sync_state)
    start_sync(int(request.form.get("days", 7)))
    return jsonify(sync_state)


# --- Garmin-Login über die Web-Oberfläche ---
login_state = {"status": "idle", "message": ""}
mfa_queue = queue.Queue()


@app.route("/garmin/login", methods=["POST"])
def garmin_login():
    if login_state["status"] in ("running", "need_mfa"):
        return jsonify(login_state)
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    if not email or not password:
        login_state.update(status="error", message="Bitte E-Mail und Passwort eingeben.")
        return jsonify(login_state)
    while not mfa_queue.empty():
        mfa_queue.get_nowait()
    login_state.update(status="running", message="Melde bei Garmin an …")

    def prompt_mfa():
        login_state.update(status="need_mfa",
                           message="Garmin hat dir einen Bestätigungscode geschickt (E-Mail oder App).")
        try:
            return mfa_queue.get(timeout=300)
        except queue.Empty:
            raise RuntimeError("Kein Code innerhalb von 5 Minuten eingegeben")

    def work():
        import garmin_sync
        try:
            name = garmin_sync.login_web(email, password, prompt_mfa)
            con = db.connect()
            db.set_setting(con, "garmin_name", name or email)
            first = db.get_setting(con, "last_sync") is None
            con.commit()
            login_state.update(status="ok", message=f"Verbunden als {name or email}.")
            if first:  # beim ersten Mal gleich 90 Tage Vergleichsdaten holen
                start_sync(90)
        except Exception as e:
            msg = str(e) or e.__class__.__name__
            kind = e.__class__.__name__
            if kind == "GarminConnectTooManyRequestsError" or "429" in msg:
                msg = "Garmin blockiert gerade zu viele Anmeldeversuche. Bitte in 30–60 Minuten erneut versuchen."
            elif ("401" in msg or "AssertionError" in msg or isinstance(e, AssertionError)
                  or kind == "GarminConnectAuthenticationError"):
                msg = "Anmeldung abgelehnt. Bitte E-Mail, Passwort bzw. Code prüfen."
            print(f"Garmin-Anmeldung fehlgeschlagen: {kind}: {e}", file=__import__("sys").stderr)
            login_state.update(status="error", message=msg)

    threading.Thread(target=work, daemon=True).start()
    return jsonify(login_state)


@app.route("/garmin/mfa", methods=["POST"])
def garmin_mfa():
    code = request.form.get("code", "").strip()
    if login_state["status"] == "need_mfa" and code:
        login_state.update(status="running", message="Prüfe Code …")
        mfa_queue.put(code)
    return jsonify(login_state)


@app.route("/garmin/status")
def garmin_status():
    return jsonify({**login_state, "sync": sync_state})


@app.route("/garmin/logout", methods=["POST"])
def garmin_logout():
    import garmin_sync
    garmin_sync.logout()
    con = db.connect()
    con.execute("DELETE FROM settings WHERE key='garmin_name'")
    con.commit()
    login_state.update(status="idle", message="")
    return redirect(url_for("settings"))


@app.route("/intervals/connect", methods=["POST"])
def intervals_connect():
    """intervals.icu-Schlüssel prüfen, speichern und gleich abgleichen (beim ersten Mal mit Vergleichszeitraum)."""
    key = (request.form.get("key") or "").strip()
    if len(key) < 8:
        return jsonify({"ok": False, "error": "Bitte den API-Schlüssel von intervals.icu einfügen."})
    con = db.connect()
    try:
        name = intervals_sync.connect(con, key)
    except intervals_sync.IntervalsError as e:
        return jsonify({"ok": False, "error": str(e)})
    if db.get_setting(con, "watch", "") in ("", "none"):
        db.set_setting(con, "watch", "other")
    con.commit()
    start_sync(7)
    return jsonify({"ok": True, "name": name})


WATCH_BRANDS = {"suunto", "polar", "coros", "oura", "wahoo", "apple", "other"}


@app.route("/watch/brand", methods=["POST"])
def watch_brand():
    """Marke der Uhr merken (andere Uhr) – damit Einrichtung und Einstellungen gleich den passenden Weg zeigen."""
    brand = request.form.get("brand", "")
    if brand not in WATCH_BRANDS:
        return jsonify({"ok": False})
    con = db.connect()
    db.set_setting(con, "watch_brand", brand)
    con.commit()
    return jsonify({"ok": True})


@app.route("/intervals/disconnect", methods=["POST"])
def intervals_disconnect():
    con = db.connect()
    intervals_sync.disconnect(con)
    con.commit()
    return jsonify({"ok": True})


@app.route("/sync/status")
def sync_status():
    return jsonify(sync_state)


# --- Datei-Import (andere Uhren): Apple Health im Hintergrund, CSV sofort ---
import_state = {"running": False, "progress": 0, "message": "", "error": None, "result": None}


@app.route("/import/apple", methods=["POST"])
def import_apple():
    import tempfile
    import health_import
    if import_state["running"]:
        return jsonify(import_state)
    up = request.files.get("file")
    if not up or not up.filename:
        return jsonify({**import_state, "error": "Bitte die Export.zip aus der Health-App auswählen."})
    # Zwischenspeichern im Datenordner (nicht im System-Temp), nach dem Import sofort gelöscht
    db.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="import-", suffix=".tmp", dir=db.DB_PATH.parent)
    os.close(fd)
    up.save(path)
    import_state.update(running=True, progress=0, message="Lese Datei …", error=None, result=None)

    def work():
        try:
            days, workouts = health_import.import_apple(
                path, progress=lambda p: import_state.update(progress=p),
                log=lambda m: import_state.update(message=m))
            import_state.update(progress=100, result={"days": days, "workouts": workouts},
                                message=health_import.summary(days, workouts) + " importiert.")
        except ValueError as e:
            import_state["error"] = str(e)
        except Exception as e:   # unerwartet: trotzdem verständlich melden
            import_state["error"] = f"Import fehlgeschlagen ({e.__class__.__name__}: {e})."
        finally:
            import_state["running"] = False
            try:
                os.remove(path)
            except OSError:
                pass

    threading.Thread(target=work, daemon=True).start()
    return jsonify(import_state)


@app.route("/import/status")
def import_status():
    return jsonify(import_state)


@app.route("/import/csv", methods=["POST"])
def import_csv():
    import health_import
    up = request.files.get("file")
    if not up or not up.filename:
        return jsonify({"ok": False, "errors": ["Bitte eine CSV-Datei auswählen."]})
    con = db.connect()
    try:
        if request.form.get("kind") == "puls":
            n = health_import.import_hr_csv(con, up.read())
            msg = f"Puls-Tagesverlauf für {health_import.count(n, 'Tag', 'Tage')} importiert."
        else:
            n = health_import.import_days_csv(con, up.read())
            msg = health_import.count(n, "Tag", "Tage") + " importiert."
    except health_import.CsvError as e:
        con.rollback()
        return jsonify({"ok": False, "errors": e.errors})
    con.commit()
    return jsonify({"ok": True, "message": msg})


@app.route("/import/fit", methods=["POST"])
def import_fit():
    """Trainings als FIT-Dateien (Suunto, Polar, Coros …), auch mehrere auf einmal oder als ZIP."""
    import fit_import
    import health_import
    ups = [(f.filename, f.read()) for f in request.files.getlist("file") if f and f.filename]
    if not ups:
        return jsonify({"ok": False, "errors": ["Bitte eine oder mehrere .fit-Dateien auswählen."]})
    con = db.connect()
    n, errors = fit_import.import_fit(con, ups)
    if n:
        db.fill_manual_hr(con)
        health_import.mark_imported(con, "FIT: " + health_import.count(n, "Training", "Trainings"))
    con.commit()
    msg = health_import.count(n, "Training", "Trainings") + " importiert."
    return jsonify({"ok": bool(n), "message": msg, "errors": errors})


@app.route("/import/vorlage/<kind>.csv")
def import_template(kind):
    import health_import
    if kind not in ("tageswerte", "puls"):
        abort(404)
    return app.response_class(health_import.template_csv("puls" if kind == "puls" else "tage"),
                              mimetype="text/csv",
                              headers={"Content-Disposition": f"attachment; filename=dopamine-diaries-{kind}.csv"})


# --- Zugriff vom Handy (siehe phone.py) ---
@app.route("/handy/anmelden", methods=["GET", "POST"])
def phone_login():
    if not request.environ.get(phone.ENV_FLAG):
        return redirect(url_for("dashboard"))
    con = db.connect()
    error = None
    if request.method == "POST":
        ok = phone.check_password(con, request.form.get("password", ""))
        if ok:
            session.clear()
            session.permanent = True
            session["auth"] = phone.token(con)
            return redirect(url_for("dashboard"))
        import time
        time.sleep(1)
        error = "Zu viele Versuche – bitte kurz warten." if ok is None else "Das Passwort stimmt nicht."
    return render_template("phone_login.html", error=error)


@app.route("/handy/abmelden", methods=["POST"])
def phone_logout():
    session.clear()
    return redirect(url_for("phone_login"))


@app.route("/einstellungen/handy", methods=["GET", "POST"])
def phone_settings():
    con = db.connect()
    msg, error = None, None
    if request.method == "POST":
        action = request.form.get("action")
        if action == "password":
            pw, pw2 = request.form.get("password", ""), request.form.get("password2", "")
            if len(pw) < phone.MIN_PW:
                error = f"Bitte mindestens {phone.MIN_PW} Zeichen."
            elif pw != pw2:
                error = "Die beiden Eingaben sind verschieden."
            else:
                phone.set_password(con, pw)
                msg = "Handy-Passwort gespeichert. Angemeldete Handys müssen sich neu anmelden."
        elif action == "on":
            if not phone.has_password(con):
                error = "Bitte zuerst ein Handy-Passwort festlegen."
            else:
                db.set_setting(con, phone.SETTING_ON, "1")
                if PHONE_STATE["allowed"] and not phone.start(app):
                    error = phone.last_error()
                ts = phone.tailscale_status()
                if ts["running"] and not error:
                    error = phone.tailscale_serve_on()
                msg = None if error else "Handy-Zugang ist eingeschaltet."
        elif action == "off":
            db.set_setting(con, phone.SETTING_ON, "0")
            phone.stop()
            if phone.tailscale_status()["serving"]:
                error = phone.tailscale_serve_off()
            msg = None if error else "Handy-Zugang ist ausgeschaltet."
        elif action == "serve":
            error = phone.tailscale_serve_on()
            msg = None if error else "Tailscale-Weiterleitung eingerichtet."
        con.commit()
    ts = phone.tailscale_status()
    qr = phone.qr_svg(f"https://{ts['host']}/") if ts["host"] else None
    return render_template("phone_settings.html", msg=msg, error=error, ts=ts, port=phone.PORT, qr=qr,
                           on=phone.enabled(con), has_pw=phone.has_password(con), running=phone.running(),
                           allowed=PHONE_STATE["allowed"], min_pw=phone.MIN_PW, mac=sys.platform == "darwin")


@app.route("/feedback/mail", methods=["POST"])
def feedback_mail():
    """Desktop-Fenster: das Mailprogramm über das System öffnen (mailto-Links öffnet pywebview nicht zuverlässig).
    Zusätzlich die Adresse in die Zwischenablage legen – ist kein Mailprogramm eingerichtet (z. B. Browser als
    Standard ohne Webmail), passiert beim Öffnen sonst einfach nichts."""
    import subprocess
    url, ok, copied = feedback_mailto(), False, False
    try:
        if sys.platform == "darwin":
            ok = subprocess.run(["open", url], timeout=10).returncode == 0
            copied = subprocess.run(["pbcopy"], input=FEEDBACK_MAIL.encode(), timeout=5).returncode == 0
        elif sys.platform == "win32":
            os.startfile(url)   # noqa: S606 – nur mailto an feste Adresse
            ok = True
            copied = subprocess.run(["clip"], input=FEEDBACK_MAIL.encode("utf-16-le"), timeout=5,
                                    creationflags=0x08000000).returncode == 0
        else:
            import webbrowser
            ok = webbrowser.open(url)
    except Exception:
        pass
    return jsonify(ok=bool(ok), copied=copied)


@app.route("/einstellungen/handy/tailscale-starten", methods=["POST"])
def tailscale_start():
    error = phone.tailscale_start()
    if error:
        flash(error)
    nxt = request.form.get("next") or ""
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("dashboard"))


if __name__ == "__main__":
    # Nur auf diesem Rechner erreichbar (kein Zugriff aus dem WLAN)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5057)), debug=False, threaded=True)
