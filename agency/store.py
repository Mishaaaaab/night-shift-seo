"""Database of the agency: clients, chats, tasks, posts and sessions. One SQLite file."""
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta

import vault

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
# AGENCY_DATA moves the data to another folder, for example in tests. Nothing is sent to Google then.
SANDBOX = "AGENCY_DATA" in os.environ
DATA = pathlib.Path(os.environ.get("AGENCY_DATA", HERE / "data"))
# The public version knows its own address, for example night-shift.onrender.com.
PUBLIC_HOST = os.environ.get("AGENCY_HOST") or os.environ.get("RENDER_EXTERNAL_HOSTNAME")
# Task IDs in the Google Sheet. Both versions may write to one sheet, so each has its own letters.
PREFIX = "NS" if PUBLIC_HOST else "PC"
CATALOG = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
PLANS = {p["id"]: p for p in CATALOG["plans"]}
SESSION_DAYS = 7
IDLE_MINUTES = 60  # without a click or a key press the session ends
PRIORITIES = ["High", "Normal", "Low"]
BOSS = "Boss"
lock = threading.RLock()
# Columns that are encrypted in the file. insert() does it by itself, an UPDATE needs vault.seal().
SEALED = {"messages": ["text"], "leads": ["name", "email", "message", "reason"], "lead_events": ["text"], "followups": ["note"],
          "proposals": ["content"], "mails": ["recipient"], "users": ["mfa_secret"]}

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY, company TEXT, website TEXT, about TEXT, plan TEXT,
  ai_paused INTEGER DEFAULT 0, needs_human INTEGER DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password TEXT, role TEXT,
  client_id INTEGER REFERENCES clients(id));
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER REFERENCES users(id), expires TEXT);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, client_id INTEGER, desk TEXT, sender TEXT, author TEXT,
  text TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, client_id INTEGER, title TEXT, brief TEXT, agent TEXT, status TEXT,
  result TEXT DEFAULT '', check_status TEXT DEFAULT '', check_note TEXT DEFAULT '', source TEXT, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY, client_id INTEGER, network TEXT, text TEXT, image TEXT,
  status TEXT, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, client_id INTEGER, time TEXT, agent TEXT, task TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS ai_calls(day TEXT PRIMARY KEY, count INTEGER);
CREATE TABLE IF NOT EXISTS scores(id INTEGER PRIMARY KEY, client_id INTEGER, time TEXT, score INTEGER, issues INTEGER, pages INTEGER);
CREATE TABLE IF NOT EXISTS summaries(client_id INTEGER, month TEXT, text TEXT, created TEXT, PRIMARY KEY(client_id, month));
CREATE TABLE IF NOT EXISTS mails(id INTEGER PRIMARY KEY, client_id INTEGER, recipient TEXT, subject TEXT, status TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, name TEXT, company TEXT, email TEXT, website TEXT, source TEXT, message TEXT,
  consent INTEGER DEFAULT 0, score INTEGER, reason TEXT DEFAULT '', status TEXT DEFAULT 'New', client_id INTEGER, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS lead_events(id INTEGER PRIMARY KEY, lead_id INTEGER, time TEXT, who TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS followups(id INTEGER PRIMARY KEY, lead_id INTEGER, day TEXT, kind TEXT, note TEXT, who TEXT, done INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY, lead_id INTEGER, client_id INTEGER, plan TEXT, title TEXT, price INTEGER,
  content TEXT, status TEXT DEFAULT 'Draft', token TEXT DEFAULT '', sent TEXT DEFAULT '', created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS daily_reports(day TEXT PRIMARY KEY, subject TEXT, text TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, who TEXT, role TEXT, action TEXT, detail TEXT, ip TEXT,
  level TEXT, prev TEXT, mac TEXT);
"""
# Columns added after the first version. A database that is already in use gets them at the next start.
ADDED = {"clients": {"notify": "INTEGER DEFAULT 0"}, "posts": {"day": "TEXT DEFAULT ''"},
         "tasks": {"rating": "INTEGER DEFAULT 0", "feedback": "TEXT DEFAULT ''", "priority": "TEXT DEFAULT 'Normal'",
                   "deadline": "TEXT DEFAULT ''", "assigned_by": "TEXT DEFAULT ''", "kind": "TEXT DEFAULT ''",
                   "go": "INTEGER DEFAULT 0", "after": "INTEGER DEFAULT 0", "started": "TEXT DEFAULT ''", "finished": "TEXT DEFAULT ''"},
         "users": {"disabled": "INTEGER DEFAULT 0", "mfa_on": "INTEGER DEFAULT 0", "mfa_secret": "TEXT DEFAULT ''",
                   "mfa_codes": "TEXT DEFAULT ''", "mfa_step": "INTEGER DEFAULT 0"},
         "sessions": {"seen": "TEXT DEFAULT ''"},
         "ledger": {"ref": "TEXT DEFAULT ''", "assigned_by": "TEXT DEFAULT ''", "priority": "TEXT DEFAULT 'Normal'",
                    "link": "TEXT DEFAULT ''", "finished": "TEXT DEFAULT ''", "changes": "INTEGER DEFAULT 1", "synced": "INTEGER DEFAULT 0"}}
# What an older database needs after it got the new columns. Safe to run at every start.
UPGRADE = """
UPDATE tasks SET status='blocked' WHERE status='failed';
UPDATE tasks SET finished=updated WHERE status='done' AND finished='';
UPDATE tasks SET assigned_by=CASE source WHEN 'chat' THEN 'Client Manager' WHEN 'admin' THEN 'Boss' ELSE 'Project Manager' END WHERE assigned_by='';
UPDATE ledger SET ref='OLD-' || id, synced=1, finished=time, assigned_by='Project Manager',
  status=CASE status WHEN 'Done' THEN 'Completed' WHEN 'Failed' THEN 'Blocked' ELSE status END WHERE ref='';
CREATE UNIQUE INDEX IF NOT EXISTS ledger_ref ON ledger(ref);
UPDATE sessions SET seen=datetime('now','localtime') WHERE seen='';
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    vault.load(DATA, PUBLIC_HOST)
    c = sqlite3.connect(DATA / "agency.db", check_same_thread=False, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA secure_delete=ON")  # deleted data is overwritten in the file
    c.executescript(SCHEMA)
    for table, columns in ADDED.items():
        known = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name not in known:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
    c.executescript(UPGRADE)
    protect(c)
    return c


def protect(c):
    """Encrypts what is still readable or was encrypted with an older key."""
    changed = 0
    for table, columns in SEALED.items() if vault.ready else ():
        for column in columns:
            for row_id, value in c.execute(f"SELECT id, {column} FROM {table} WHERE {column}!='' AND {column} NOT LIKE ?", (vault.current() + "%",)).fetchall():  # nosec B608 - names come from our code, values go in as ?
                try:
                    text = vault.unseal(value, strict=True)
                except ValueError as e:  # never write over data that a forgotten key could still open
                    raise SystemExit(f"{table}.{column}, row {row_id}: {e}. Put the old key back into AGENCY_DATA_KEY, after the new one and a comma.")
                c.execute(f"UPDATE {table} SET {column}=? WHERE id=?", (vault.seal(text), row_id))  # nosec B608 - names come from our code, values go in as ?
                changed += 1
    if changed:
        c.execute("VACUUM")  # no readable rest stays in the file


db = connect()


def rows(sql, *args):
    with lock:
        return [{k: vault.unseal(r[k]) for k in r.keys()} for r in db.execute(sql, args).fetchall()]


def one(sql, *args):
    found = rows(sql, *args)
    return found[0] if found else None


def run(sql, *args):
    """Returns the id of a new row, or the number of changed rows."""
    with lock:
        cursor = db.execute(sql, args)
        return cursor.lastrowid if sql.lstrip().upper().startswith("INSERT") else cursor.rowcount


def insert(table, **values):
    for column in SEALED.get(table, ()):
        if column in values:
            values[column] = vault.seal(values[column])
    return run(f"INSERT INTO {table}({','.join(values)}) VALUES({','.join('?' * len(values))})", *values.values())  # nosec B608 - names come from our code, values go in as ?


# Accounts

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


NOBODY = hash_password(secrets.token_hex(8))


def check_login(email, password):
    user = one("SELECT * FROM users WHERE email=?", email.strip().lower())
    stored = user["password"] if user else NOBODY  # same work for an unknown address
    good = hmac.compare_digest(hash_password(password, stored.split("$")[0]), stored)
    return user if user and good and not user["disabled"] else None


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(user_id):
    token = secrets.token_urlsafe(32)
    expires = (datetime.now() + timedelta(days=SESSION_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    insert("sessions", token=digest(token), user_id=user_id, expires=expires, seen=now())
    return token


def session_user(token, active=False):
    """The person behind a session. active means that the person did something, not only that the page is open."""
    if not token:
        return None
    key, idle = digest(token), (datetime.now() - timedelta(minutes=IDLE_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
    user = one("SELECT u.id, u.name, u.email, u.role, u.client_id, u.mfa_on, s.seen FROM sessions s JOIN users u ON u.id=s.user_id "
               "WHERE s.token=? AND s.expires>? AND s.seen>? AND u.disabled=0", key, now(), idle)
    if user and active and user["seen"] < now():
        run("UPDATE sessions SET seen=? WHERE token=?", now(), key)
    return user and {k: v for k, v in user.items() if k != "seen"}


def end_session(token):
    run("DELETE FROM sessions WHERE token=?", digest(token))


def add_client(company, website, about, plan, name, email, password, notify=0):
    """Returns the id of the new user. Raises ValueError when the email is taken."""
    email = email.strip().lower()
    with lock:
        if one("SELECT id FROM users WHERE email=?", email):
            raise ValueError("There is already an account with this email. Sign in instead")
        client_id = insert("clients", company=company, website=website, about=about, plan=plan, notify=notify, created=now())
        user_id = insert("users", name=name, email=email, password=hash_password(password), role="client", client_id=client_id)
        say(client_id, "client", "agent", "Client Manager",
            f"Hi, welcome to Night Shift SEO! I'm the client manager for {company}. "
            "Tell me what you need, and I'll pass it to the right person on the team.")
        greet_social(client_id)
    return user_id


def greet_social(client_id):
    client = one("SELECT * FROM clients WHERE id=?", client_id)
    if PLANS[client["plan"]]["posts"] and not one("SELECT id FROM messages WHERE client_id=? AND desk='social'", client_id):
        say(client_id, "social", "agent", "Social Media Manager",
            f"Hello! I look after social media for {client['company']}. What would you like to post about first?")


def forget_lead(lead_id):
    for table in ("lead_events", "followups", "proposals"):
        run(f"DELETE FROM {table} WHERE lead_id=?", lead_id)  # nosec B608 - names come from our code, values go in as ?
    run("DELETE FROM leads WHERE id=?", lead_id)


def forget_client(client_id):
    """Deletes a client and everything about them. The ledger keeps only which employee worked and when."""
    with lock:
        for lead in rows("SELECT id FROM leads WHERE client_id=?", client_id):
            forget_lead(lead["id"])
        run("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE client_id=?)", client_id)
        for table in ("users", "messages", "tasks", "posts", "scores", "summaries", "mails", "proposals"):
            run(f"DELETE FROM {table} WHERE client_id=?", client_id)  # nosec B608 - names come from our code, values go in as ?
        run("UPDATE ledger SET task='Deleted at the request of the client', link='', client_id=0, synced=0 WHERE client_id=?", client_id)
        run("DELETE FROM clients WHERE id=?", client_id)


# Work

def record(ref, agent, task, status, client_id=0, assigned_by=BOSS, priority="Normal", link="", finished=""):
    """One row of the ledger for one piece of work. The row is updated while the status changes."""
    run("INSERT INTO ledger(ref,client_id,time,agent,task,status,assigned_by,priority,link,finished) VALUES(?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(ref) DO UPDATE SET agent=excluded.agent, task=excluded.task, status=excluded.status, priority=excluded.priority, "
        "link=excluded.link, finished=excluded.finished, changes=changes+1, synced=0",
        f"{PREFIX}-{ref}", client_id, now(), agent, task, status, assigned_by, priority, link, finished)


def say(client_id, desk, sender, author, text):
    return insert("messages", client_id=client_id, desk=desk, sender=sender, author=author, text=text, created=now())


def usage(client):
    """How much of the monthly plan is used."""
    month, plan = now()[:7] + "%", PLANS[client["plan"]]
    count = lambda table, skip: one(f"SELECT COUNT(*) n FROM {table} WHERE client_id=? AND created LIKE ? AND status!=?",  # nosec B608 - names come from our code, values go in as ?
                                    client["id"], month, skip)["n"]
    tasks, posts = count("tasks", "cancelled"), count("posts", "rejected")
    tasks -= one("SELECT COUNT(*) n FROM tasks WHERE client_id=? AND created LIKE ? AND source='welcome' AND status!='cancelled'",
                 client["id"], month)["n"]  # the first audit is a part of joining
    return {"tasks_used": tasks, "tasks_limit": plan["tasks"], "tasks_left": max(0, plan["tasks"] - tasks),
            "posts_used": posts, "posts_limit": plan["posts"], "posts_left": max(0, plan["posts"] - posts)}


def add_score(client_id, score, issues, pages, time=None):
    """One point a day, or more when the score changes."""
    time, last = time or now(), one("SELECT * FROM scores WHERE client_id=? ORDER BY id DESC", client_id)
    if not last or last["time"][:10] != time[:10] or (last["score"], last["issues"]) != (score, issues):
        insert("scores", client_id=client_id, time=time, score=score, issues=issues, pages=pages)


def seed():
    """Fills an empty database with the demo. On the public version the demo password comes from the hosting settings."""
    data = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    if PUBLIC_HOST:
        for u in data["users"]:
            u["password"] = os.environ["AGENCY_DEMO_PASSWORD"]
            run("UPDATE users SET password=? WHERE email=?", hash_password(u["password"]), u["email"])
    if not one("SELECT id FROM users LIMIT 1"):
        seed_accounts(data)
    demo = one("SELECT client_id FROM users WHERE email=?", next(u["email"] for u in data["users"] if u["role"] == "client"))
    if demo and not one("SELECT id FROM scores WHERE client_id=?", demo["client_id"]):
        for s in data["scores"]:
            add_score(demo["client_id"], s["score"], s["issues"], s["pages"], s["time"])
        for p in data["posts"]:
            insert("posts", client_id=demo["client_id"], network=p["network"], text=p["text"], image=p["image"], status="draft",
                   day=(datetime.now() + timedelta(days=p["in_days"])).strftime("%Y-%m-%d"), created=now(), updated=now())


def seed_accounts(data):
    for u in data["users"]:
        if u["role"] == "admin":
            insert("users", name=u["name"], email=u["email"], password=hash_password(u["password"]), role="admin")
        else:
            add_client(**data["client"], name=u["name"], email=u["email"], password=u["password"])
    client_id = one("SELECT id FROM clients")["id"]
    for t in data["tasks"]:
        insert("tasks", client_id=client_id, title=t["title"], brief=t["brief"], agent=t["agent"], status="done",
               result=(ROOT / t["report"]).read_text(encoding="utf-8"), check_status="Done", check_note=t["note"],
               source="daily run", assigned_by="Project Manager", created=t["date"], updated=t["date"], started=t["date"], finished=t["date"])
