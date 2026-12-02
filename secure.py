"""Passwort, Wiederherstellungs-Code und Verschlüsselung der Datenbank (SQLCipher).

Aufbau:
- Die Datenbank wird mit einem zufälligen Datenschlüssel (256 Bit) verschlüsselt.
- Dieser Schlüssel liegt zweimal „eingepackt“ in <Datenbank>.keys.json: einmal mit dem Passwort,
  einmal mit dem Wiederherstellungs-Code (PBKDF2-SHA256, 600 000 Durchläufe). Ohne eines von beiden lässt er sich nicht öffnen.
- Passwort und Code liegen zusätzlich im Schlüsselbund des Betriebssystems (Mac: Schlüsselbund,
  Windows: Anmeldeinformationsverwaltung). Dadurch öffnet sich die App ohne Eingabe, solange man am
  eigenen Benutzerkonto angemeldet ist. Mit „bei jedem Start fragen“ wird dort nichts gespeichert.
- Ohne Passwort gibt es keine .keys.json; die Datenbank ist dann eine normale SQLite-Datei.
"""
import hashlib
import hmac
import json
import os
import secrets
import shutil
from pathlib import Path

try:
    import sqlcipher3 as sqlite
except ImportError:  # ohne SQLCipher geht nur der unverschlüsselte Betrieb
    import sqlite3 as sqlite

try:
    import keyring
except ImportError:
    keyring = None

SERVICE = "Dopamine Diaries"
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # ohne 0/O, 1/I/L
MIN_PW = 8

HAS_CIPHER = sqlite.__name__ == "sqlcipher3"
state = {"key": None}   # Datenschlüssel (hex), solange die App entsperrt ist


class Locked(Exception):
    """Datenbank ist verschlüsselt und noch nicht entsperrt."""


# Passwort anbieten? Vorerst aus: Einrichtung und Einstellungen ohne Passwort. Wer schon eins hat, kann es weiter
# benutzen oder unter Einstellungen → Passwort entfernen.
OFFER_PASSWORD = False


def _db_path():
    import db
    return Path(db.DB_PATH)


def keys_path():
    p = _db_path()
    return p.with_name(p.stem + ".keys.json")


def encrypted():
    return keys_path().exists()


def unlocked():
    return not encrypted() or state["key"] is not None


def _load():
    return json.loads(keys_path().read_text(encoding="utf-8"))


def _save(k):
    p = keys_path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(k, indent=1), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


# ---------- Schlüssel ein- und auspacken ----------
KDF_ROUNDS = 600_000


def _kek(secret, salt, rounds=KDF_ROUNDS):
    return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, rounds, dklen=64)


def _wrap(dek, secret):
    salt = os.urandom(16)
    k = _kek(secret, salt)
    return {"kdf": "pbkdf2-sha256", "rounds": KDF_ROUNDS, "salt": salt.hex(),
            "wrapped": bytes(a ^ b for a, b in zip(dek, k[:32])).hex(),
            "check": hmac.new(k[32:], dek, "sha256").hexdigest()}


def _unwrap(entry, secret):
    k = _kek(secret, bytes.fromhex(entry["salt"]), entry.get("rounds", KDF_ROUNDS))
    dek = bytes(a ^ b for a, b in zip(bytes.fromhex(entry["wrapped"]), k[:32]))
    ok = hmac.compare_digest(hmac.new(k[32:], dek, "sha256").hexdigest(), entry["check"])
    return dek if ok else None


def normalize_code(code):
    return "".join(c for c in (code or "").upper() if c in CODE_ALPHABET)


def new_code():
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(16))
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def _fmt_code(code):
    raw = normalize_code(code)
    return "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))


# ---------- Schlüsselbund ----------
def _acct(what):
    return f"{_db_path().resolve()}:{what}"   # je Datenbank eigene Einträge (z. B. Demo getrennt)


def _kr_get(what):
    if not keyring:
        return None
    try:
        return keyring.get_password(SERVICE, _acct(what))
    except Exception:
        return None


def _kr_set(what, value):
    if not keyring:
        return False
    try:
        keyring.set_password(SERVICE, _acct(what), value)
        return True
    except Exception:
        return False


def _kr_del(what):
    if not keyring:
        return
    try:
        keyring.delete_password(SERVICE, _acct(what))
    except Exception:
        pass


def keyring_available():
    return keyring is not None


def ask_every_start():
    return encrypted() and bool(_load().get("ask"))


def stored_secrets():
    """Passwort und Code aus dem Schlüsselbund (nur zum Anzeigen nach Bestätigung)."""
    return {"password": _kr_get("password"), "code": _kr_get("code")}


# ---------- Datenbank umwandeln ----------
def _key_sql(hexkey):
    assert all(c in "0123456789abcdef" for c in hexkey)
    return f"\"x'{hexkey}'\""


def _export(src_key, dst_key):
    """Datenbank in eine neue Datei kopieren – verschlüsselt (dst_key) oder unverschlüsselt (None)."""
    p = _db_path()
    tmp = p.with_name(p.stem + ".neu.db")
    if tmp.exists():
        tmp.unlink()
    con = sqlite.connect(str(p))
    if src_key:
        con.execute(f"PRAGMA key = {_key_sql(src_key)}")
    con.execute(f"ATTACH DATABASE ? AS neu KEY {_key_sql(dst_key) if dst_key else chr(39) * 2}", (str(tmp),))
    con.execute("SELECT sqlcipher_export('neu')")
    con.execute("DETACH DATABASE neu")
    con.close()
    os.replace(tmp, p)


def check_password(pw):
    return len(pw or "") >= MIN_PW


# ---------- Aktionen ----------
def try_keyring():
    """Beim Start: mit dem Passwort aus dem Schlüsselbund entsperren (falls vorhanden und erlaubt)."""
    if not encrypted() or state["key"] or ask_every_start():
        return unlocked()
    pw = _kr_get("password")
    return bool(pw) and unlock(pw)


def unlock(pw):
    dek = _unwrap(_load()["password"], pw or "")
    if dek:
        state["key"] = dek.hex()
        if not ask_every_start() and _kr_get("password") != pw:
            _kr_set("password", pw)   # z. B. nach Einspielen einer Sicherung oder auf einem neuen Rechner
    return bool(dek)


def unlock_with_code(code):
    """Mit dem Wiederherstellungs-Code entsperren. Danach muss ein neues Passwort gesetzt werden."""
    dek = _unwrap(_load()["code"], normalize_code(code))
    if dek:
        state["key"] = dek.hex()
    return bool(dek)


def set_password(pw, ask=False):
    """Passwort festlegen (verschlüsselt die Datenbank) oder ändern. Gibt bei neuer Verschlüsselung
    den Wiederherstellungs-Code zurück, sonst None (der bisherige Code bleibt gültig)."""
    if not check_password(pw):
        raise ValueError("Passwort zu kurz")
    if not HAS_CIPHER:
        raise RuntimeError("SQLCipher fehlt – Verschlüsselung nicht möglich")
    code = None
    if encrypted():
        if not state["key"]:
            raise Locked()
        k = _load()
        k["password"] = _wrap(bytes.fromhex(state["key"]), pw)
        k["ask"] = bool(ask)
    else:
        # Reihenfolge wichtig: erst den Schlüssel sicher ablegen, dann verschlüsseln – sonst wären die Daten
        # bei einem Fehler mittendrin verschlüsselt, ohne dass es den Schlüssel gibt.
        dek = os.urandom(32)
        code = new_code()
        k = {"version": 1, "password": _wrap(dek, pw), "code": _wrap(dek, normalize_code(code)), "ask": bool(ask)}
        _save(k)
        try:
            _export(None, dek.hex())
        except Exception:
            keys_path().unlink()
            raise
        state["key"] = dek.hex()
    _save(k)
    if ask:
        _kr_del("password"), _kr_del("code")
    else:
        _kr_set("password", pw)
        if code:
            _kr_set("code", code)
    return code


def new_recovery_code():
    if not state["key"]:
        raise Locked()
    code = new_code()
    k = _load()
    k["code"] = _wrap(bytes.fromhex(state["key"]), normalize_code(code))
    _save(k)
    if not k.get("ask"):
        _kr_set("code", code)
    return code


def set_ask_every_start(ask, pw=None):
    """„Bei jedem Start fragen“: Passwort und Code nicht im Schlüsselbund halten. Zum Ausschalten braucht
    es das Passwort, damit es wieder im Schlüsselbund landet."""
    k = _load()
    if ask:
        _kr_del("password"), _kr_del("code")
    else:
        if not pw or not _unwrap(k["password"], pw):
            return False
        _kr_set("password", pw)
    k["ask"] = bool(ask)
    _save(k)
    return True


def remove_password():
    """Verschlüsselung aufheben: Datenbank wieder als normale Datei, Schlüssel und Einträge löschen."""
    if not state["key"]:
        raise Locked()
    _export(state["key"], None)   # ersetzt die Datei erst, wenn die Kopie fertig ist
    keys_path().unlink()
    _kr_del("password"), _kr_del("code")
    state["key"] = None


def verify_password(pw):
    return encrypted() and _unwrap(_load()["password"], pw or "") is not None


def start_over():
    """Neu anfangen: Datenbank und Schlüssel löschen (wenn Passwort und Code verloren sind)."""
    p = _db_path()
    stamp = __import__("datetime").datetime.now().strftime("%Y%m%d-%H%M%S")
    for f in (p, keys_path()):
        if f.exists():   # nicht endgültig löschen: falls der Code doch noch auftaucht
            shutil.move(str(f), str(f.with_name(f"{f.stem}.alt-{stamp}{f.suffix}")))
    _kr_del("password"), _kr_del("code")
    state["key"] = None


# Beiseitegelegte Stände: <name>.<art>-<JJJJMMTT-HHMMSS>.db (+ passende .keys-Datei, falls verschlüsselt)
OLD_KINDS = {"alt": "vor „Neu anfangen“", "vor-sicherung": "vor dem Einspielen einer Sicherung",
             "vor-wiederherstellen": "vor dem Wiederherstellen alter Daten"}


def _old_files(kind, stamp):
    p, k = _db_path(), keys_path()
    return (p.with_name(f"{p.stem}.{kind}-{stamp}{p.suffix}"), k.with_name(f"{k.stem}.{kind}-{stamp}{k.suffix}"))


def old_versions():
    """Beiseitegelegte Stände, neueste zuerst: [{id, kind, label, when, encrypted, size}]."""
    import re
    from datetime import datetime
    p = _db_path()
    rx = re.compile(re.escape(p.stem) + r"\.(" + "|".join(map(re.escape, OLD_KINDS)) + r")-(\d{8}-\d{6})" + re.escape(p.suffix) + "$")
    out = []
    for f in p.parent.glob(f"{p.stem}.*{p.suffix}"):
        m = rx.match(f.name)
        if m:
            kind, stamp = m.groups()
            out.append({"id": f"{kind}-{stamp}", "kind": kind, "label": OLD_KINDS[kind],
                        "when": datetime.strptime(stamp, "%Y%m%d-%H%M%S").strftime("%d.%m.%Y, %H:%M Uhr"),
                        "stamp": stamp, "encrypted": _old_files(kind, stamp)[1].exists(),
                        "size": f.stat().st_size})
    return sorted(out, key=lambda x: x["stamp"], reverse=True)


def restore_old(vid):
    """Einen beiseitegelegten Stand zurückholen. Der jetzige Stand wird ebenfalls nur beiseitegelegt."""
    v = next((x for x in old_versions() if x["id"] == vid), None)
    if not v:
        return False
    stamp = __import__("datetime").datetime.now().strftime("%Y%m%d-%H%M%S")
    src_db, src_keys = _old_files(v["kind"], v["stamp"])
    for f, dst in zip((_db_path(), keys_path()), _old_files("vor-wiederherstellen", stamp)):
        if f.exists():
            shutil.move(str(f), str(dst))
    shutil.move(str(src_db), str(_db_path()))
    if src_keys.exists():
        shutil.move(str(src_keys), str(keys_path()))
    state["key"] = None
    try_keyring()
    return True


def connect_raw():
    """Verbindung zur Datenbank – verschlüsselt, falls ein Passwort gesetzt ist."""
    if not unlocked():
        raise Locked()
    con = sqlite.connect(str(_db_path()), check_same_thread=False)
    if state["key"]:
        con.execute(f"PRAGMA key = {_key_sql(state['key'])}")
    con.row_factory = sqlite.Row
    return con
