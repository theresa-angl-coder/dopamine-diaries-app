"""Einrichtung beim ersten Start, Entsperren, Passwort und Code, Sicherung."""
import io
import json
import shutil
import time
import zipfile
from datetime import date, datetime

from flask import Blueprint, redirect, render_template, request, send_file, url_for

import db
import meds
import osauth
import secure

bp = Blueprint("setup", __name__)
STEPS = ["Passwort", "Medikament", "Fragen", "Smartwatch", "Zum Schluss"]


def setup_done(con):
    if db.get_setting(con, "setup_done") == "1":
        return True
    if con.execute("SELECT 1 FROM medication LIMIT 1").fetchone():   # ältere Datenbank: schon eingerichtet
        db.set_setting(con, "setup_done", "1")
        con.commit()
        return True
    return False


# ---------- Entsperren ----------
@bp.route("/entsperren", methods=["GET", "POST"])
def unlock():
    if secure.unlocked() and not secure.state.get("must_change"):
        return redirect(url_for("dashboard"))
    mode, error = request.values.get("mode", "pw"), None
    if request.method == "POST":
        if mode == "pw":
            if secure.unlock(request.form.get("password", "")):
                return redirect(url_for("dashboard"))
            time.sleep(1)
            error = "Das Passwort stimmt nicht."
        elif mode == "code":
            if secure.unlock_with_code(request.form.get("code", "")):
                secure.state["must_change"] = True
                return redirect(url_for("setup.unlock", mode="new"))
            time.sleep(1)
            error = "Der Code stimmt nicht."
        elif mode == "new" and secure.state.get("must_change"):
            pw, pw2 = request.form.get("password", ""), request.form.get("password2", "")
            if not secure.check_password(pw):
                error = f"Bitte mindestens {secure.MIN_PW} Zeichen."
            elif pw != pw2:
                error = "Die beiden Eingaben sind verschieden."
            else:
                secure.set_password(pw, ask=secure.ask_every_start())
                secure.state.pop("must_change", None)
                return redirect(url_for("dashboard"))
    return render_template("unlock.html", mode=mode, error=error, min_pw=secure.MIN_PW, has_old=bool(secure.old_versions()))


@bp.route("/neu-anfangen", methods=["POST"])
def start_over():
    if request.form.get("confirm", "").strip().upper() != "NEU ANFANGEN":
        return render_template("unlock.html", mode="lost", error="Bitte genau NEU ANFANGEN eintippen.",
                               min_pw=secure.MIN_PW, has_old=bool(secure.old_versions()))
    secure.start_over()
    return redirect(url_for("setup.wizard", step=1))


@bp.route("/alte-daten", methods=["GET", "POST"])
def old_data():
    """Beiseitegelegte Stände (nach „Neu anfangen“ oder Einspielen einer Sicherung) zurückholen."""
    error = None
    if request.method == "POST":
        if not request.form.get("confirm"):
            error = "Bitte bestätigen, dass die jetzigen Daten beiseitegelegt werden."
        elif secure.restore_old(request.form.get("id", "")):
            return redirect(url_for("dashboard"))
        else:
            error = "Diesen Stand gibt es nicht mehr."
    return render_template("old_data.html", versions=secure.old_versions(), error=error,
                           can_upload=secure.unlocked())


# ---------- Einrichtungs-Assistent ----------
def _proposals(con):
    """Vorgeschlagene Fragen für alle eingetragenen Medikamente (ohne Medikament: Voreinstellung Stimulans)."""
    classes = [r["drug_class"] for r in con.execute("SELECT DISTINCT drug_class FROM medication")] or ["ldx"]
    out, seen = [], set()
    for cls in classes:
        for q in meds.default_questions(cls):
            if q[0] not in seen:
                seen.add(q[0])
                out.append(q)
    # Rebound gilt, sobald ein Stimulans dabei ist
    if any(meds.CLASSES.get(c, {}).get("stimulant") is not False for c in classes) and "rebound" not in seen:
        out += [q for q in meds.BASE_QUESTIONS if q[0] == "rebound"]
    return out


@bp.route("/einrichtung")
def wizard_start():
    return redirect(url_for("setup.wizard", step=1))


@bp.route("/einrichtung/<int:step>", methods=["GET", "POST"])
def wizard(step):
    con = db.connect()
    step = max(1, min(step, len(STEPS)))
    offer_pw = secure.OFFER_PASSWORD or secure.encrypted()
    # ohne Passwort-Angebot fragt Schritt 1 nur den Namen (für den Arztbericht)
    ctx = {"step": step, "steps": STEPS if offer_pw else ["Name"] + STEPS[1:], "error": None}
    if request.method == "POST":
        f = request.form
        action = f.get("action")
        if step == 1 and action == "set_name":
            db.set_setting(con, "patient_name", (f.get("patient_name") or "").strip()[:80])
            con.commit()
            return redirect(url_for("setup.wizard", step=2))
        elif step == 1 and action == "set_pw":
            pw, pw2 = f.get("password", ""), f.get("password2", "")
            if not secure.check_password(pw):
                ctx["error"] = f"Bitte mindestens {secure.MIN_PW} Zeichen."
            elif pw != pw2:
                ctx["error"] = "Die beiden Eingaben sind verschieden."
            else:
                ctx["code"] = secure.set_password(pw, ask=bool(f.get("ask")))
                return render_template("setup.html", **ctx, **_ctx(con))
        elif step == 2 and action == "add_med":
            db.add_meds_from_form(con, f)
            db.sync_med_phases(con)
            con.commit()
            return redirect(url_for("setup.wizard", step=2))
        elif step == 2 and action == "del_med":
            con.execute("DELETE FROM medication WHERE id=?", (f.get("id"),))
            db.sync_med_phases(con)
            con.commit()
            return redirect(url_for("setup.wizard", step=2))
        elif step == 3:
            props = _proposals(con)
            db.add_questions(con, props)
            keep = set(f.getlist("keep"))
            for q in con.execute("SELECT key, custom FROM questions").fetchall():
                if not q["custom"]:
                    con.execute("UPDATE questions SET active=? WHERE key=?", (1 if q["key"] in keep else 0, q["key"]))
            for label, kind in zip(f.getlist("own_label"), f.getlist("own_kind")):
                if label.strip() and kind in db.KINDS:
                    db.add_custom_question(con, label.strip()[:80], kind)
            con.commit()
            return redirect(url_for("setup.wizard", step=4))
        elif step == 4:
            db.set_setting(con, "watch", f.get("watch") if f.get("watch") in ("garmin", "other", "none") else "none")
            con.commit()
            return redirect(url_for("setup.wizard", step=5))
        elif step == 5:
            db.set_setting(con, "track_cycle", "1" if f.get("track_cycle") else "0")
            db.set_setting(con, "track_weight", "1" if f.get("track_weight") else "0")
            db.set_setting(con, "project_name", (f.get("project_name") or "").strip()[:40])
            if "patient_name" in f:   # nur mit Passwort-Schritt; sonst kommt der Name aus Schritt 1
                db.set_setting(con, "patient_name", (f.get("patient_name") or "").strip()[:80])
            db.set_setting(con, "setup_done", "1")
            con.commit()
            if f.get("next") == "graphs":
                return redirect(url_for("graph_layout", einrichtung=1))
            return redirect(url_for("dashboard"))
    return render_template("setup.html", **ctx, **_ctx(con))


def _ctx(con):
    import garmin_sync
    return {
        "encrypted": secure.encrypted(), "offer_pw": secure.OFFER_PASSWORD or secure.encrypted(), "min_pw": secure.MIN_PW, "has_cipher": secure.HAS_CIPHER,
        "meds": db.med_rows(con), "presets": meds.PRESETS, "units": meds.UNITS, "dose_label": db.dose_label,
        "proposals": _proposals(con), "kinds": db.KINDS,
        "custom": [q for q in db.questions(con) if q["custom"]],
        "watch": db.get_setting(con, "watch", "garmin" if garmin_sync.is_connected() else ""),
        "garmin_connected": garmin_sync.is_connected(), "garmin_name": db.get_setting(con, "garmin_name", ""),
        "track_cycle": db.track_cycle(con), "track_weight": db.track_weight(con), "project_name": db.get_setting(con, "project_name", ""),
        "patient_name": db.get_setting(con, "patient_name", ""), "has_old": bool(secure.old_versions()),
    }


# ---------- Passwort und Code (Einstellungen) ----------
@bp.route("/einstellungen/passwort", methods=["GET", "POST"])
def security():
    if not secure.OFFER_PASSWORD and not secure.encrypted():
        return redirect(url_for("settings") + "#passwort")
    msg, error, shown, code = None, None, None, None
    if request.method == "POST":
        f, action = request.form, request.form.get("action")
        pw = f.get("password", "")
        if action == "show":
            ok = osauth.confirm()
            if ok is None:   # keine Rechner-Anmeldung verfügbar: mit dem App-Passwort bestätigen
                ok = secure.verify_password(f.get("current", ""))
                if not ok:
                    error = "Bitte zur Bestätigung das aktuelle Passwort eingeben."
            elif not ok:
                error = "Nicht bestätigt."
            if ok:
                shown = secure.stored_secrets()
        elif action in ("set_pw", "change_pw"):
            if action == "change_pw" and not secure.verify_password(f.get("current", "")):
                error = "Das aktuelle Passwort stimmt nicht."
            elif not secure.check_password(pw):
                error = f"Bitte mindestens {secure.MIN_PW} Zeichen."
            elif pw != f.get("password2", ""):
                error = "Die beiden Eingaben sind verschieden."
            else:
                code = secure.set_password(pw, ask=bool(f.get("ask")) if action == "set_pw" else secure.ask_every_start())
                msg = "Passwort festgelegt. Die Daten sind jetzt verschlüsselt." if code else "Passwort geändert."
        elif action == "new_code":
            if secure.verify_password(f.get("current", "")):
                code = secure.new_recovery_code()
                msg = "Neuer Wiederherstellungs-Code erzeugt. Der alte gilt nicht mehr."
            else:
                error = "Das aktuelle Passwort stimmt nicht."
        elif action == "ask":
            want = bool(f.get("ask"))
            if secure.set_ask_every_start(want, f.get("current")):
                msg = "Gespeichert."
            else:
                error = "Zum Ausschalten bitte das aktuelle Passwort eingeben."
        elif action == "remove":
            if secure.verify_password(f.get("current", "")):
                secure.remove_password()
                msg = "Passwort entfernt. Die Daten liegen wieder unverschlüsselt im Benutzerordner."
            else:
                error = "Das aktuelle Passwort stimmt nicht."
    return render_template("security.html", encrypted=secure.encrypted(), ask=secure.ask_every_start(),
                           has_cipher=secure.HAS_CIPHER, keyring_ok=secure.keyring_available(),
                           osauth_label=osauth.label(), osauth_ok=osauth.available(),
                           msg=msg, error=error, shown=shown, code=code, min_pw=secure.MIN_PW)


# ---------- Sicherung ----------
@bp.route("/sicherung")
def backup():
    p = db.DB_PATH
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(p, "dopamine-diaries.db")
        if secure.encrypted():
            z.write(secure.keys_path(), "dopamine-diaries.keys.json")
        z.writestr("LIESMICH.txt", "Sicherung von Dopamine Diaries vom " + datetime.now().strftime("%d.%m.%Y %H:%M") +
                   ".\nEinspielen: Einstellungen → Passwort und Sicherung → Sicherung einspielen.\n" +
                   ("Die Daten sind verschlüsselt; zum Öffnen braucht es das Passwort oder den Wiederherstellungs-Code.\n"
                    if secure.encrypted() else "Die Daten sind nicht verschlüsselt.\n"))
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"dopamine-diaries-sicherung-{date.today().isoformat()}.zip")


@bp.route("/sicherung/einspielen", methods=["GET", "POST"])
def restore():
    error = None
    if request.method == "POST":
        up = request.files.get("file")
        if not request.form.get("confirm"):
            error = "Bitte bestätigen, dass die jetzigen Daten ersetzt werden."
        elif not up:
            error = "Bitte eine Sicherungsdatei auswählen."
        else:
            try:
                z = zipfile.ZipFile(io.BytesIO(up.read()))
                names = set(z.namelist())
                if "dopamine-diaries.db" not in names:
                    raise ValueError
                keys = json.loads(z.read("dopamine-diaries.keys.json")) if "dopamine-diaries.keys.json" in names else None
                if keys is not None and not {"password", "code"} <= set(keys):
                    raise ValueError
            except Exception:
                error = "Das ist keine Sicherung von Dopamine Diaries."
            else:
                p, kp = db.DB_PATH, secure.keys_path()
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                for f in (p, kp):   # bisherigen Stand nicht löschen, nur beiseitelegen
                    if f.exists():
                        shutil.move(str(f), str(f.with_name(f"{f.stem}.vor-sicherung-{stamp}{f.suffix}")))
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(z.read("dopamine-diaries.db"))
                if keys is not None:
                    keys["ask"] = keys.get("ask", False)
                    kp.write_text(json.dumps(keys, indent=1), encoding="utf-8")
                secure.state["key"] = None
                secure.try_keyring()
                return redirect(url_for("dashboard"))
    return render_template("restore.html", error=error, encrypted=secure.encrypted())
