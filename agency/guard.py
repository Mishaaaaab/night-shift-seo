"""Security work that is not part of one page: audit log, sign-in codes, backups and the deletion of old data."""
import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import struct
import sys
import threading
import time
from datetime import date, datetime, timedelta
from urllib.parse import quote

import store
import vault
from store import now, one, rows, run

KEEP_LOG, KEEP_LEADS, KEEP_MAILS = 90, 180, 90  # days
KEEP_BACKUPS = 14
BACKUPS = store.DATA / "backups"
here = threading.local()  # the address of the visitor, set for every request
alarm = None  # what sends an email to the owner, set by server.py
told = {}  # kind of alert: time of the last email about it
health = {"at": 0, "broken": None}


# Audit log. Every entry is signed together with the signature before it, so a changed or deleted entry breaks the chain.

def line(e):
    return json.dumps([e[k] for k in ("prev", "time", "who", "role", "action", "detail", "ip", "level")], ensure_ascii=False)


def note(action, detail="", user=None, who="", role="", level=""):
    """level is empty, "warn" or "alert". An alert also goes to the owner by email, at most once an hour for one kind."""
    user = user or {}
    entry = {"time": now(), "who": who or (f"{user['name']} (account {user['id']})" if user else "Visitor"), "role": role or user.get("role", ""),
             "action": action, "detail": detail[:300], "ip": getattr(here, "ip", ""), "level": level}
    with store.lock:
        last = one("SELECT mac FROM audit ORDER BY id DESC LIMIT 1")
        entry["prev"] = last["mac"] if last else ""
        store.insert("audit", **entry, mac=vault.sign("audit", line(entry)))
    if level == "alert" and alarm and time.time() - told.get(action, 0) > 3600:
        told[action] = time.time()
        alarm(f"Security alert: {action}", f"{entry['time']}\n{detail}\n\nThe whole log is on the Security page of the panel.")


def broken():
    """The id of the first entry that was changed or follows a deleted one, or None when the log is intact."""
    before = None
    for e in rows("SELECT * FROM audit ORDER BY id"):
        if (before is not None and e["prev"] != before) or not vault.signed("audit", line(e), e["mac"]):
            return e["id"]
        before = e["mac"]
    return None


def state():
    """What the Security page shows."""
    if time.time() - health["at"] > 60:
        health.update(at=time.time(), broken=broken())
    copies = sorted(BACKUPS.glob("*.enc"))
    return {"log": rows("SELECT id, time, who, role, action, detail, ip, level FROM audit ORDER BY id DESC LIMIT 300"), "broken": health["broken"],
            "encrypted": vault.ready, "backups": len(copies), "last_backup": datetime.fromtimestamp(copies[-1].stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S") if copies else "",
            "keep": {"log": KEEP_LOG, "leads": KEEP_LEADS, "mails": KEEP_MAILS, "backups": KEEP_BACKUPS}, "idle": store.IDLE_MINUTES}


# Sign-in codes from an authenticator app (TOTP, RFC 6238)

def totp(secret, step):
    """Six digits for one half minute. SHA-1 is what the standard and the apps use, HMAC keeps it safe here."""
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = mac[-1] & 15
    return f"{(int.from_bytes(mac[at:at + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def check_code(user_id, code):
    """Accepts a code of this or the neighbouring half minute once, or one of the recovery codes once."""
    code = "".join(c for c in code.lower() if c.isalnum())
    with store.lock:
        u = one("SELECT mfa_secret, mfa_step, mfa_codes FROM users WHERE id=?", user_id)
        if not u["mfa_secret"]:
            return False
        step = int(time.time()) // 30
        for s in (step - 1, step, step + 1):
            if s > u["mfa_step"] and hmac.compare_digest(totp(u["mfa_secret"], s), code):
                run("UPDATE users SET mfa_step=? WHERE id=?", s, user_id)
                return True
        left, used = json.loads(u["mfa_codes"] or "[]"), store.digest(code)
        if used in left:
            run("UPDATE users SET mfa_codes=? WHERE id=?", json.dumps([c for c in left if c != used]), user_id)
            return True
    return False


def prepare_mfa(user):
    """Makes the secret. It counts only after the first right code, so nobody locks themselves out by a wrong scan."""
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    run("UPDATE users SET mfa_secret=?, mfa_step=0, mfa_codes='' WHERE id=? AND mfa_on=0", vault.seal(secret), user["id"])
    uri = f"otpauth://totp/{quote('Night Shift SEO:' + user['email'])}?secret={secret}&issuer={quote('Night Shift SEO')}"
    try:
        import segno
        picture = ["".join("1" if dark else "0" for dark in row) for row in segno.make(uri, error="m").matrix]
    except ImportError:
        picture = []  # the key can be typed by hand
    return {"key": " ".join(secret[i:i + 4] for i in range(0, len(secret), 4)), "qr": picture}


def switch_on(user_id):
    codes = [secrets.token_hex(5) for _ in range(8)]
    run("UPDATE users SET mfa_on=1, mfa_codes=? WHERE id=?", json.dumps([store.digest(c) for c in codes]), user_id)
    return [c[:5] + "-" + c[5:] for c in codes]


def switch_off(user_id):
    run("UPDATE users SET mfa_on=0, mfa_secret='', mfa_codes='', mfa_step=0 WHERE id=?", user_id)


# Backups: one encrypted copy of the whole database a day

def backup():
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    if not vault.ready:
        raise RuntimeError("The cryptography package is missing, and a copy is never saved without encryption")
    with store.lock:
        name, data = vault.encrypt(store.db.serialize(), "backup")
    path = BACKUPS / f"{datetime.now():%Y-%m-%d-%H%M%S}.{name}.enc"
    part = path.with_suffix(".part")
    part.write_bytes(data)
    part.replace(path)
    for old in sorted(BACKUPS.glob("*.enc"))[:-KEEP_BACKUPS]:
        old.unlink()
    return path


def open_backup(path):
    """The copy as a database in memory. Raises ValueError when it was changed or is damaged."""
    copy = sqlite3.connect(":memory:")
    copy.deserialize(vault.decrypt(path.name.split(".")[1], path.read_bytes(), "backup"))
    if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ValueError("The database inside this copy is damaged")
    return copy


def restore(path):
    """Puts a copy in place of the database. The present state is saved first."""
    copy = open_backup(path)
    before = backup()
    with store.lock:
        copy.backup(store.db)
    return before


# Every night

def clean():
    """Deletes what the privacy notice says we do not keep. Returns the number of deleted leads."""
    day = lambda days: str(date.today() - timedelta(days=days))
    old = rows("SELECT id FROM leads WHERE client_id IS NULL AND updated<?", day(KEEP_LEADS))
    for lead in old:
        store.forget_lead(lead["id"])
    run("DELETE FROM mails WHERE created<?", day(KEEP_MAILS))
    run("DELETE FROM sessions WHERE expires<?", now())
    run("DELETE FROM audit WHERE time<?", day(KEEP_LOG))
    if old:
        note("Old leads deleted", f"{len(old)} leads without contact for {KEEP_LEADS} days", who="System")
    return len(old)


def every_night():
    while True:
        try:
            if not any(p.name.startswith(str(date.today())) for p in BACKUPS.glob("*.enc")) and vault.ready:
                clean()
                backup()
                note("Backup made", f"{len(list(BACKUPS.glob('*.enc')))} copies are kept", who="System")
            if broken():
                note("The audit log was changed", f"The first wrong entry is number {broken()}", who="System", level="alert")
        except Exception as e:
            note("Nightly work failed", type(e).__name__, who="System", level="alert")
        time.sleep(3600)


def main(args):
    """python agency/guard.py backup | list | restore NAME | mfa-off EMAIL"""
    what, name = (args + ["", ""])[:2]
    if what == "backup":
        print("Saved:", backup().name)
    elif what == "list":
        for p in sorted(BACKUPS.glob("*.enc")):
            print(p.name, f"{p.stat().st_size / 1024:.0f} KB")
    elif what == "restore":
        if not (name and (BACKUPS / name).is_file() and (BACKUPS / name).parent == BACKUPS):
            sys.exit("There is no such copy. See them with: list")
        before = restore(BACKUPS / name)
        note("Database restored", f"From {name}. The state before it is in {before.name}", who="Owner on the server")
        print(f"Restored {name}. The state before it is saved in {before.name}")
    elif what == "mfa-off":
        user = one("SELECT * FROM users WHERE email=?", name.lower())
        if not user:
            sys.exit("There is no such account")
        switch_off(user["id"])
        note("Sign-in code switched off", f"For account {user['id']}", who="Owner on the server", level="warn")
        print("The account now signs in with the password only")
    else:
        sys.exit(main.__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
