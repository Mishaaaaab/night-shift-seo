"""Night Shift SEO: agency website, client portal and admin panel.

  python agency/server.py            then open http://localhost:8700

Without settings it runs on this computer only, and the employees work through Claude Code on your Claude plan.
With AGENCY_HOST (or on Render) it is the public version: https address, demo password from the settings, Claude API key.
"""
import csv
import io
import json
import os
import pathlib
import re
import sys
import threading
import time
from datetime import date
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import guard
import office
import sales
import staff
import store
import vault
from store import one, rows, run

PUBLIC = store.PUBLIC_HOST
PORT = int(os.environ.get("AGENCY_PORT") or os.environ.get("PORT") or "8700")
BIND = "0.0.0.0" if "RENDER" in os.environ else "127.0.0.1"  # elsewhere a web server on the same machine stands in front # nosec B104 - Render needs it, elsewhere only this machine
HOSTS = {PUBLIC} if PUBLIC else {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
ORIGINS = {f"https://{PUBLIC}"} if PUBLIC else {f"http://{h}" for h in HOSTS}
STATIC = store.HERE / "static"
PAGES = {"/": "index.html", "/login": "login.html", "/portal": "app.html", "/admin": "app.html", "/privacy": "privacy.html"}
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}
CSP = ("default-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
SAFE = [("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Content-Security-Policy", CSP), ("Referrer-Policy", "no-referrer"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"), ("Cross-Origin-Opener-Policy", "same-origin"),
        ("Cross-Origin-Resource-Policy", "same-origin")] + ([("Strict-Transport-Security", "max-age=31536000")] if PUBLIC else [])


class Refused(Exception):
    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


def text(data, key, limit, required=True):
    value = data.get(key)
    value = value.strip() if isinstance(value, str) else ""
    if required and not value:
        raise Refused(f"Please fill in: {key}")
    if len(value) > limit:
        raise Refused(f"Too long: {key}. The limit is {limit} characters")
    return value


def number(data, key):
    if type(data.get(key)) is not int:
        raise Refused(f"Missing: {key}")
    return data[key]


tries = {}  # what: times of the latest tries
tries_lock = threading.Lock()


def limited(what, most, seconds, add=True):
    """True when something happened too often. Protects the AI budget and the passwords."""
    with tries_lock:
        recent = tries[what] = [t for t in tries.get(what, []) if t > time.time() - seconds]
        if add and len(recent) < most:
            recent.append(time.time())
            return False
        return len(recent) >= most


# Public website

def catalog(user, data):
    team = [{"name": a["name"], "title": a["title"], "task": a["task"]} for a in staff.TEAM.values()]
    return {**store.CATALOG, "team": team, "shift": last_shift(), "role": user and user["role"], "public": bool(PUBLIC)}


def last_shift():
    """The latest daily report of every employee, straight from ledger.csv."""
    with (store.ROOT / "ledger.csv").open(encoding="utf-8") as f:
        latest = {r["Task Description"]: r for r in csv.DictReader(f)}
    found = [[latest[a["task"]]["Timestamp"], a["title"], a["task"], latest[a["task"]]["Status"]] for a in staff.TEAM.values() if a["task"] in latest]
    return sorted(found)


def free_audit(user, data):
    url = text(data, "website", 200)
    url = url if "://" in url else "https://" + url
    if limited("audit", 40, 3600):
        raise Refused("Too many checks right now. Try again in an hour", 429)
    try:
        staff.check_address(url)
        result = staff.audit(url, max_pages=5)
    except (ValueError, RuntimeError, OSError) as e:
        raise Refused(str(e))
    issues = {}
    for page in result["pages"]:
        for i in page["issues"]:
            issues.setdefault((i["code"], i["weight"]), set()).add(page["page"])
    top = sorted(issues.items(), key=lambda i: -i[0][1] * len(i[1]))[:5]
    return {"site": result["site"], "score": result["site_score"], "pages": len(result["pages"]), "issues": result["issue_count"],
            "top": [{"code": code, "pages": len(found)} for (code, _), found in top]}


def ask_offer(user, data):
    """The "Ask for an offer" form on the website. The lead goes to the Sales page of the panel."""
    contact = {k: text(data, k, n, required=k in ("name", "company", "message")) for k, n in
               (("name", 100), ("company", 100), ("website", 200), ("message", 1000))}
    email = text(data, "email", 200).lower()
    if not sales.good_email(email):
        raise Refused("Enter a valid email address")
    if data.get("consent") != "on":
        raise Refused("Please agree that we may answer you by email")
    if contact["website"] and "://" not in contact["website"]:
        contact["website"] = "https://" + contact["website"]
    if limited("lead", 10, 3600):
        raise Refused("Too many requests right now. Try again in an hour", 429)
    lead_id = sales.add_lead("Website form", "Website", True, email=email, **contact)
    sales.in_background(lead_id, sales.score_lead, "leads")
    staff.email(0, "owner", f"New lead {lead_id}", f"Open it: {staff.link('/admin#sales/' + str(lead_id))}")
    return {}


def offer(user, data):
    """What a person sees who came from the link in a proposal email."""
    p = sales.by_token(text(data, "token", 100))
    if not p:
        raise Refused("This link is not valid any more. Sign in to see your proposals", 404)
    lead = one("SELECT name, company, email, website FROM leads WHERE id=?", p["lead_id"])
    return {**lead, "plan": p["plan"], "title": p["title"], "price": p["price"], "content": p["content"], "currency": store.CATALOG["currency"]}


def login(user, data):
    """First step: email and password. The second step follows only for accounts that use an authenticator app."""
    email, password = text(data, "email", 200), text(data, "password", 200)
    known = one("SELECT id FROM users WHERE email=?", email.lower())
    whose = f"Account {known['id']}" if known else "Unknown email"  # what a visitor typed stays out of the log
    doors = {"login " + email.lower(): 10, "login from " + guard.here.ip: 30}
    if any(limited(door, most, 900, add=False) for door, most in doors.items()):
        raise Refused("Too many wrong passwords. Try again in 15 minutes", 429)
    found = store.check_login(email, password)
    if not found:
        for door in doors:
            limited(door, 30, 900)
        blocked = any(limited(door, most, 900, add=False) for door, most in doors.items())
        guard.note("Sign-in blocked" if blocked else "Wrong password", f"{whose}. No more tries for 15 minutes" if blocked else whose, level="alert" if blocked else "warn")
        raise Refused("Wrong email or password", 401)
    if found["mfa_on"]:
        return {"mfa": vault.ticket("sign-in", [found["id"], store.digest(found["password"])], 300)}
    return enter(found, "Password")


def enter(found, how):
    guard.note("Signed in", how, found)
    return {"_session": store.start_session(found["id"]), "role": found["role"]}


def right_code(user_id, data):
    """Checks a code from the authenticator app. Five wrong codes close the door for 15 minutes."""
    if limited(f"code {user_id}", 5, 900, add=False):
        raise Refused("Too many wrong codes. Try again in 15 minutes", 429)
    if not guard.check_code(user_id, text(data, "code", 20)):
        limited(f"code {user_id}", 5, 900)
        blocked = limited(f"code {user_id}", 5, 900, add=False)
        guard.note("Sign-in blocked" if blocked else "Wrong sign-in code", f"Account {user_id}", level="alert" if blocked else "warn")
        raise Refused("This code is not right. Wait for the next one and try again")


def login_code(user, data):
    """Second step: the code. The ticket proves that the password was right less than five minutes ago."""
    values = vault.open_ticket("sign-in", text(data, "ticket", 1000))
    found = one("SELECT * FROM users WHERE id=? AND disabled=0 AND mfa_on=1", values[0]) if values else None
    if not found or store.digest(found["password"]) != values[1]:
        raise Refused("This took too long. Enter your password again", 410)
    right_code(found["id"], data)
    return enter(found, "Password and code")


def same_person(user, data):
    """Asks for the password once more before something important."""
    if limited(f"password {user['id']}", 10, 900):
        raise Refused("Too many tries. Try again in 15 minutes", 429)
    if not store.check_login(user["email"], text(data, "password", 200)):
        raise Refused("The password is wrong")


def mfa(user, data):
    """Sign-in with a code from an authenticator app: start shows the key, on checks the first code, off needs both."""
    action = data.get("action")
    if action == "on":
        if user["mfa_on"]:
            raise Refused("The second step is already on")
        right_code(user["id"], data)
        codes = guard.switch_on(user["id"])
        run("DELETE FROM sessions WHERE user_id=?", user["id"])
        return {"codes": codes, "_session": store.start_session(user["id"])}
    if action not in ("start", "off") or (action == "start") == bool(user["mfa_on"]):
        raise Refused("Unknown action")
    same_person(user, data)
    if action == "start":
        return guard.prepare_mfa(user)
    right_code(user["id"], data)
    guard.switch_off(user["id"])
    return {}


def signup(user, data):
    email, password = text(data, "email", 200), text(data, "password", 200)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise Refused("Enter a valid email address")
    if len(password) < 8:
        raise Refused("The password needs at least 8 characters")
    if data.get("plan") not in store.PLANS:
        raise Refused("Choose a plan")
    website = text(data, "website", 200, required=False)
    if website and "://" not in website:
        website = "https://" + website
    try:
        details = [text(data, "company", 100), website, text(data, "about", 600, required=False), data["plan"], text(data, "name", 100)]
        if limited("signup", 20, 86400):
            raise Refused("Too many new accounts today. Try again tomorrow", 429)
        user_id = store.add_client(*details, email, password, notify=int(data.get("notify") == "on"))
    except ValueError as e:
        raise Refused(str(e))
    client_id = one("SELECT client_id FROM users WHERE id=?", user_id)["client_id"]
    sales.claim(text(data, "offer", 100, required=False), client_id)
    threading.Thread(target=staff.welcome, args=(client_id,), daemon=True).start()
    staff.email(client_id, "owner", f"New client: {details[0]}", f"Plan: {store.PLANS[data['plan']]['name']}\nOpen: {staff.link('/admin#clients/' + str(client_id))}")
    return {"_session": store.start_session(user_id), "role": "client"}


def demo(user, data):
    """The demo accounts from seed.json, shown on the sign-in page. The public version never shows a password."""
    return [{k: u[k] for k in (("role", "email") if PUBLIC else ("role", "email", "password"))}
            for u in json.loads((store.HERE / "seed.json").read_text(encoding="utf-8"))["users"]]


# Client portal

def thread(client_id, desk):
    return rows("SELECT id, sender, author, text, created FROM messages WHERE client_id=? AND desk=? "
                "ORDER BY id DESC LIMIT 200", client_id, desk)[::-1]


def typing(client_id):
    return [d for d in staff.DESKS if (client_id, d) in staff.typing]


def report(client_id):
    """What the monthly report is made of."""
    return {"scores": rows("SELECT time, score, issues, pages FROM scores WHERE client_id=? ORDER BY time, id", client_id),
            "summaries": {s["month"]: s["text"] for s in rows("SELECT month, text FROM summaries WHERE client_id=?", client_id)}}


def portal(user, data):
    client = staff.get_client(user["client_id"])
    tasks = rows("SELECT id, title, brief, agent, status, result, check_note, rating, feedback, deadline, created, updated FROM tasks "
                 "WHERE client_id=? AND status!='cancelled' ORDER BY updated DESC, id DESC", client["id"])
    for t in tasks:
        t["agent"] = staff.TEAM[t["agent"]]["title"]
        if t["status"] != "done":  # unfinished work and internal notes stay inside the agency
            t["result"] = t["check_note"] = ""
            t["status"] = "review" if t["status"] == "blocked" else t["status"]
    return {"user": user, "client": {k: client[k] for k in ("id", "company", "website", "about", "plan", "notify", "created")},
            "plans": store.CATALOG["plans"], "currency": store.CATALOG["currency"], "usage": store.usage(client), "tasks": tasks,
            "posts": rows("SELECT * FROM posts WHERE client_id=? ORDER BY id DESC", client["id"]),
            "proposals": rows("SELECT id, plan, title, price, content, status, updated FROM proposals WHERE client_id=? "
                              "AND status IN ('Sent','Accepted','Rejected') ORDER BY id DESC", client["id"]),
            "chats": {d: thread(client["id"], d) for d in staff.DESKS}, "typing": typing(client["id"]),
            "person": bool(client["ai_paused"]), **report(client["id"])}


def send(user, data):
    client, desk, message = staff.get_client(user["client_id"]), data.get("desk"), text(data, "text", 2000)
    if desk not in staff.DESKS:
        raise Refused("Unknown chat")
    if desk == "social" and not store.PLANS[client["plan"]]["posts"]:
        raise Refused("Your plan does not include social media")
    store.say(client["id"], desk, "client", user["name"], message)
    if client["ai_paused"]:
        staff.call_person(client["id"])
    else:
        staff.answer(client["id"], desk)
    return {}


def decide_post(user, data):
    status = {"approve": "approved", "reject": "rejected"}.get(data.get("decision"))
    if not status or not run("UPDATE posts SET status=?, updated=? WHERE id=? AND client_id=? AND status='draft'",
                             status, store.now(), number(data, "id"), user["client_id"]):
        raise Refused("This post has already been decided")
    staff.log_post(data["id"])
    return {}


def move_post(user, data):
    day = data.get("day")
    if not isinstance(day, str) or staff.good_day(day) != day:
        raise Refused("Choose a day from today to two months ahead")
    if not run("UPDATE posts SET day=?, updated=? WHERE id=? AND client_id=? AND status IN ('draft','approved')",
               day, store.now(), number(data, "id"), user["client_id"]):
        raise Refused("This post can no longer be moved")
    return {}


def rate(user, data):
    if number(data, "rating") not in range(1, 6):
        raise Refused("Choose from 1 to 5")
    if not run("UPDATE tasks SET rating=?, feedback=? WHERE id=? AND client_id=? AND status='done'",
               data["rating"], text(data, "feedback", 500, required=False), number(data, "id"), user["client_id"]):
        raise Refused("Only finished work can be rated")
    return {}


def decide_proposal(user, data):
    if not sales.decide(user["client_id"], number(data, "id"), bool(data.get("accept")), user["name"]):
        raise Refused("This proposal has already been decided")
    return {}


def account(user, data):
    """The client changes the company profile."""
    website = text(data, "website", 200, required=False)
    if website and "://" not in website:
        website = "https://" + website
    run("UPDATE clients SET company=?, website=?, about=? WHERE id=?", text(data, "company", 100), website,
        text(data, "about", 600, required=False), user["client_id"])
    run("UPDATE users SET name=? WHERE id=?", text(data, "name", 100), user["id"])
    return {}


def new_password(user, data):
    """Changes the own password. All other devices are signed out."""
    old, new = text(data, "old", 200), text(data, "new", 200)
    same_person(user, {"password": old})
    if len(new) < 8:
        raise Refused("The password needs at least 8 characters")
    run("UPDATE users SET password=? WHERE id=?", store.hash_password(new), user["id"])
    run("DELETE FROM sessions WHERE user_id=?", user["id"])
    return {"_session": store.start_session(user["id"])}


def my_data(user):
    """Everything we keep about the client, for the "Download my data" link (GDPR, articles 15 and 20)."""
    c = user["client_id"]
    leads = rows("SELECT name, company, email, website, source, message, consent, score, reason, status, created FROM leads WHERE client_id=?", c)
    return {"made": store.now(), "account": {k: user[k] for k in ("name", "email")}, "company": one("SELECT * FROM clients WHERE id=?", c), "requests": leads,
            **{t: rows(f"SELECT * FROM {t} WHERE client_id=? ORDER BY id", c) for t in ("messages", "posts", "scores", "mails")},  # nosec B608 - names come from our code, values go in as ?
            "tasks": rows("SELECT id, title, brief, status, CASE status WHEN 'done' THEN result ELSE '' END result, rating, feedback, created, updated FROM tasks WHERE client_id=?", c),
            "proposals": rows("SELECT id, title, plan, price, content, status, created FROM proposals WHERE client_id=? AND status IN ('Sent','Accepted','Rejected')", c)}


def forget_me(user, data):
    """Deletes the account and everything about the client (GDPR, article 17)."""
    if user["email"] in {u["email"] for u in demo(None, None)}:
        raise Refused("The demo account stays, because other visitors use it. Create your own account to try this")
    same_person(user, data)
    if user["mfa_on"]:
        right_code(user["id"], data)
    store.forget_client(user["client_id"])
    return {}


def set_notify(user, data):
    run("UPDATE clients SET notify=? WHERE id=?", int(bool(data.get("on"))), user["client_id"])
    return {}


def change_plan(user, data):
    plan, client = data.get("plan"), staff.get_client(user["client_id"])
    if plan not in store.PLANS:
        raise Refused("Choose a plan")
    if plan != client["plan"]:
        run("UPDATE clients SET plan=? WHERE id=?", plan, client["id"])
        store.say(client["id"], "client", "system", "Night Shift SEO", f"Your plan is now {store.PLANS[plan]['name']}.")
        store.greet_social(client["id"])
    return {}


# Admin panel

def admin(user, data):
    clients = rows("SELECT c.*, u.name contact, u.email FROM clients c LEFT JOIN users u ON u.id=(SELECT MIN(id) FROM users WHERE client_id=c.id) ORDER BY c.needs_human DESC, c.id")
    for c in clients:
        plan = store.PLANS[c["plan"]]
        c.update(usage=store.usage(c), plan_name=plan["name"], price=plan["price"], typing=typing(c["id"]),
                 chats={d: thread(c["id"], d) for d in staff.DESKS}, **report(c["id"]))
    tasks = rows("SELECT t.*, COALESCE(c.company, 'Our agency') company FROM tasks t LEFT JOIN clients c ON c.id=t.client_id "
                 "WHERE t.status!='cancelled' ORDER BY t.updated DESC, t.id DESC")
    busy = {t["agent"] for t in tasks if t["status"] == "running"} | {staff.DESKS[d] for _, d in list(staff.typing)} | set(office.thinking)
    if sales.busy:
        busy.add(sales.CLOSER)
    for t in tasks:
        t["agent_title"] = staff.TEAM[t["agent"]]["title"]
    team = [{"name": a["name"], "title": a["title"], "task": a["task"], "busy": a["name"] in busy,
             "rating": one("SELECT ROUND(AVG(rating), 1) average, COUNT(*) count FROM tasks WHERE agent=? AND rating>0", a["name"]),
             "last": one("SELECT time, task, status FROM ledger WHERE agent=? ORDER BY id DESC", a["title"])}
            for a in staff.TEAM.values()]
    calls = one("SELECT count FROM ai_calls WHERE day=?", store.now()[:10])
    boss = {name: [] for name in staff.TEAM}
    for m in rows("SELECT id, desk, sender, author, text, created FROM messages WHERE client_id=0 ORDER BY id DESC LIMIT 400")[::-1]:
        boss[m["desk"]].append(m)
    return {"user": user, "clients": clients, "tasks": tasks, "team": team, "prefix": store.PREFIX, "priorities": store.PRIORITIES,
            "numbers": office.numbers(), "boss": boss, "thinking": sorted(office.thinking), "sales": sales.everything(), "plans": store.CATALOG["plans"],
            "sheet": staff.sheet["state"], "reports": rows("SELECT * FROM daily_reports ORDER BY day DESC LIMIT 30"),
            "security": guard.state(),
            "users": rows("SELECT u.id, u.name, u.email, u.role, u.disabled, u.mfa_on, c.company FROM users u LEFT JOIN clients c ON c.id=u.client_id ORDER BY u.role, u.id"),
            "posts": rows("SELECT p.*, c.company FROM posts p JOIN clients c ON c.id=p.client_id ORDER BY p.id DESC"),
            "ledger": rows("SELECT ref, time, assigned_by, agent, task, priority, status, link, finished FROM ledger ORDER BY id DESC LIMIT 200"),
            "mails": rows("SELECT m.created, m.recipient, m.subject, m.status FROM mails m ORDER BY m.id DESC LIMIT 50"),
            "currency": store.CATALOG["currency"], "income": sum(c["price"] for c in clients),
            "ai_calls": calls["count"] if calls else 0, "ai_limit": staff.MAX_CALLS}


def known_client(data):
    client = staff.get_client(number(data, "client"))
    if not client:
        raise Refused("Unknown client")
    return client["id"]


def admin_send(user, data):
    client_id, message = known_client(data), text(data, "text", 2000)
    if data.get("desk") not in staff.DESKS:
        raise Refused("Unknown chat")
    run("UPDATE clients SET ai_paused=1, needs_human=0 WHERE id=?", client_id)
    store.say(client_id, data["desk"], "admin", user["name"], message)
    return {}


def admin_pause(user, data):
    client_id, paused = known_client(data), bool(data.get("paused"))
    run("UPDATE clients SET ai_paused=?, needs_human=0 WHERE id=?", int(paused), client_id)
    if not paused:
        for desk in staff.DESKS:
            staff.answer(client_id, desk)  # answers only when the client wrote last
    return {}


def admin_task(user, data):
    """The Boss gives a task to any employee. It goes into work at once, unless "later" is set."""
    if data.get("agent") not in staff.TEAM:
        raise Refused("Choose an employee")
    if data.get("priority", "Normal") not in store.PRIORITIES:
        raise Refused("Choose a priority")
    if data.get("deadline") and not staff.good_deadline(data["deadline"]):
        raise Refused("The deadline must be a day from today to one year ahead")
    client_id = known_client(data) if data.get("client") else 0
    task_id = staff.add_task(client_id, text(data, "title", 120), text(data, "brief", 4000), data["agent"], "admin", store.BOSS,
                             data.get("priority", "Normal"), data.get("deadline"), "plan" if data["agent"] == "project-manager" else "")
    if not data.get("later"):
        staff.start_task(task_id)
    return {"id": task_id}


def admin_chat(user, data):
    """The Boss writes to one of the eight employees."""
    if data.get("agent") not in staff.TEAM:
        raise Refused("Choose an employee")
    store.say(0, data["agent"], "admin", user["name"], text(data, "text", 2000))
    office.ask(data["agent"])
    return {}


def admin_report(user, data):
    return {"status": office.send_report()}


# Sales

def known_lead(data):
    lead = one("SELECT * FROM leads WHERE id=?", number(data, "lead"))
    if not lead:
        raise Refused("Unknown lead")
    return lead


def admin_lead(user, data):
    """A lead added by the Boss: a new company or an existing client."""
    if data.get("client"):
        c = one("SELECT c.id, c.company, c.website, c.about, COALESCE(u.name, '') name, COALESCE(u.email, '') email FROM clients c LEFT JOIN users u ON u.client_id=c.id WHERE c.id=? ORDER BY u.id", known_client(data))
        lead_id = sales.add_lead("Existing client", user["name"], True, c["id"], name=c["name"], company=c["company"], email=c["email"],
                                 website=c["website"], message=text(data, "message", 1000))
    else:
        email = text(data, "email", 200, required=False).lower()
        if email and not sales.good_email(email):
            raise Refused("Enter a valid email address")
        website = text(data, "website", 200, required=False)
        lead_id = sales.add_lead("Added by the Boss", user["name"], data.get("consent") == "on", name=text(data, "name", 100, required=False),
                                 company=text(data, "company", 100), email=email, message=text(data, "message", 1000, required=False),
                                 website="https://" + website if website and "://" not in website else website)
    sales.in_background(lead_id, sales.score_lead, 0)
    return {"id": lead_id}


def admin_find(user, data):
    task_id = staff.add_task(0, "Find leads: " + text(data, "what", 100), "Look for real companies on the web.", "lead-researcher", "admin", kind="leads")
    staff.start_task(task_id)
    return {"id": task_id}


def admin_lead_action(user, data):
    lead, action = known_lead(data), data.get("action")
    if action == "stage" and data.get("status") in sales.STAGES:
        sales.stage(lead["id"], data["status"], user["name"])
    elif action == "note":
        sales.event(lead["id"], user["name"], text(data, "text", 1000))
    elif action == "consent":
        run("UPDATE leads SET consent=?, updated=? WHERE id=?", int(bool(data.get("on"))), store.now(), lead["id"])
        sales.event(lead["id"], user["name"], "Agreed to get emails" if data.get("on") else "No longer wants emails")
    elif action == "follow-up" and data.get("kind") in sales.KINDS:
        day = staff.good_deadline(data.get("day"))
        if not day:
            raise Refused("Choose a day from today to one year ahead")
        store.insert("followups", lead_id=lead["id"], day=day, kind=data["kind"], note=text(data, "note", 300), who=user["name"])
    elif action == "done":
        if not run("UPDATE followups SET done=1 WHERE id=? AND lead_id=? AND done=0", number(data, "id"), lead["id"]):
            raise Refused("This is already done")
        sales.event(lead["id"], user["name"], "Follow-up done: " + one("SELECT note FROM followups WHERE id=?", data["id"])["note"])
        if lead["status"] == "New":
            sales.stage(lead["id"], "Contacted", user["name"])
    elif action in ("score", "propose"):
        work = (sales.score_lead, 0) if action == "score" else (sales.draft_proposal, text(data, "wish", 500, required=False))
        if not sales.in_background(lead["id"], *work):
            raise Refused("The Outbound Strategist is already working on this lead")
    elif action == "delete":  # a person may ask us to forget them
        store.forget_lead(lead["id"])
    else:
        raise Refused("Unknown action")
    return {}


def admin_proposal(user, data):
    p, action = one("SELECT * FROM proposals WHERE id=?", number(data, "id")), data.get("action")
    if not p:
        raise Refused("Unknown proposal")
    moved = True
    if action == "save":
        price = number(data, "price")
        if not 1 <= price <= 100_000:
            raise Refused("Enter a price from 1 to 100000")
        moved = run("UPDATE proposals SET title=?, price=?, content=?, status='Draft', updated=? WHERE id=? AND status IN ('Draft','Approved')",
                    text(data, "title", 120), price, vault.seal(text(data, "content", 6000)), store.now(), p["id"])
    elif action == "approve":
        moved = run("UPDATE proposals SET status='Approved', updated=? WHERE id=? AND status='Draft'", store.now(), p["id"])
    elif action == "reject":
        moved = run("UPDATE proposals SET status='Rejected', updated=? WHERE id=? AND status IN ('Draft','Approved')", store.now(), p["id"])
    elif action == "send":
        try:
            where = sales.send_proposal(p, user["name"])
        except ValueError as e:
            raise Refused(str(e))
        return {"where": where}
    else:
        raise Refused("Unknown action")
    if not moved:
        raise Refused("This proposal has already moved on")
    sales.event(p["lead_id"], user["name"], {"save": "Edited", "approve": "Approved", "reject": "Rejected"}[action] + f" proposal {p['id']}")
    sales.log_proposal(p["id"])
    return {}


# Accounts

def admin_user(user, data):
    """Adds an account, changes its name and email, switches it off or on."""
    action = data.get("action")
    if action == "add":
        name, email, password, role = text(data, "name", 100), text(data, "email", 200).lower(), text(data, "password", 200), data.get("role")
        if not sales.good_email(email):
            raise Refused("Enter a valid email address")
        if len(password) < 8:
            raise Refused("The password needs at least 8 characters")
        if role not in ("admin", "client"):
            raise Refused("Choose a role")
        client_id = known_client(data) if role == "client" else None
        if one("SELECT id FROM users WHERE email=?", email):
            raise Refused("There is already an account with this email")
        store.insert("users", name=name, email=email, password=store.hash_password(password), role=role, client_id=client_id)
        return {}
    target = one("SELECT * FROM users WHERE id=?", number(data, "id"))
    if not target:
        raise Refused("Unknown account")
    if action == "edit":
        email = text(data, "email", 200).lower()
        if not sales.good_email(email):
            raise Refused("Enter a valid email address")
        if one("SELECT id FROM users WHERE email=? AND id!=?", email, target["id"]):
            raise Refused("There is already an account with this email")
        run("UPDATE users SET name=?, email=? WHERE id=?", text(data, "name", 100), email, target["id"])
    elif action == "switch":
        if target["id"] == user["id"]:
            raise Refused("You cannot switch off your own account")
        run("UPDATE users SET disabled=? WHERE id=?", int(not target["disabled"]), target["id"])
        run("DELETE FROM sessions WHERE user_id=?", target["id"])
    elif action == "mfa-off":  # the person lost the phone and the recovery codes
        if target["id"] == user["id"]:
            raise Refused("Switch it off for yourself on the Security page, with a code")
        guard.switch_off(target["id"])
    else:
        raise Refused("Unknown action")
    return {}


# Export

def export(name):
    """Heading and rows of a CSV file."""
    if name == "tasks":
        return ["Task ID", "Timestamp", "Assigned By", "Agent Name", "Task Description", "Priority", "Status", "Output / Result Link", "Completion Time"], \
            [staff.sheet_row(r) for r in rows("SELECT * FROM ledger ORDER BY id")]
    if name == "leads":
        fields = ["id", "created", "name", "company", "email", "website", "source", "score", "status", "reason", "message", "consent"]
        return fields, [[r[f] for f in fields] for r in rows("SELECT * FROM leads ORDER BY id")]
    if name == "proposals":
        fields = ["id", "created", "company", "title", "plan", "price", "status", "updated"]
        return fields, [[r[f] for f in fields] for r in rows("SELECT p.*, l.company FROM proposals p JOIN leads l ON l.id=p.lead_id ORDER BY p.id")]
    if name == "team":
        fields = ["employee", "completed_today", "completed_this_week", "completed_in_total", "open", "blocked", "average_rating"]
        return fields, [[a[f] for f in fields] for a in office.numbers()["team"]]
    raise Refused("Page not found", 404)


def csv_file(name):
    heading, found = export(name)
    out = io.StringIO()
    safe = lambda v: "" if v is None else "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v  # a cell must not start a formula
    csv.writer(out).writerows([heading, *([safe(v) for v in r] for r in found)])
    return ("\ufeff" + out.getvalue()).encode()


def admin_task_action(user, data):
    task_id, action = number(data, "id"), data.get("action")
    if action == "run":
        done = run("UPDATE tasks SET check_note='', updated=? WHERE id=? AND status IN ('new','blocked')", store.now(), task_id) and staff.start_task(task_id)
    elif action == "approve":
        done = staff.move_task(task_id, ["review"], status="done", check_note="", finished=store.now())
        t = one("SELECT id, client_id, title FROM tasks WHERE id=?", task_id)
        if done and t["client_id"]:
            staff.work_ready(t)
            store.say(t["client_id"], "client", "system", "Night Shift SEO", f"Finished: {t['title']}. You can read it in Work.")
    elif action == "return":
        done = run("UPDATE tasks SET check_status='Needs review', check_note=? WHERE id=? AND status='review'",
                   text(data, "note", 1000), task_id) and staff.start_task(task_id)
    elif action == "cancel":
        done = staff.move_task(task_id, ["new", "blocked"], status="cancelled")
    elif action == "edit":  # the Boss corrects the result before approving it
        done = staff.move_task(task_id, ["review"], result=text(data, "result", 20000), check_note="Edited by the Boss")
    elif action == "block":
        done = staff.move_task(task_id, ["new", "review"], status="blocked", go=0, check_note=text(data, "note", 1000))
    elif action == "unblock":  # the note holds what was missing
        done = run("UPDATE tasks SET check_note=?, updated=? WHERE id=? AND status='blocked'", text(data, "note", 1000), store.now(), task_id) \
            and staff.start_task(task_id)
    else:
        raise Refused("Unknown action")
    if not done:
        raise Refused("This task has already moved on")
    return {}


def admin_post(user, data):
    if not run("UPDATE posts SET status='published', updated=? WHERE id=? AND status='approved'", store.now(), number(data, "id")):
        raise Refused("Only an approved post can be marked as published")
    staff.log_post(data["id"])
    return {}


def admin_summary(user, data):
    """Asks the Performance Analyst for the summary of one month. The request waits for the answer."""
    client_id, month = known_client(data), data.get("month")
    if not isinstance(month, str) or not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise Refused("Choose a month")
    like = month + "%"
    numbers = {"today": str(date.today()), "plan": store.PLANS[staff.get_client(client_id)["plan"]]["name"],
               "finished_work": rows("SELECT title, agent, updated, rating FROM tasks WHERE client_id=? AND status='done' AND updated LIKE ?", client_id, like),
               "work_in_progress": rows("SELECT title, agent FROM tasks WHERE client_id=? AND status IN ('new','running','review','blocked')", client_id),
               "posts": rows("SELECT network, status, COUNT(*) count FROM posts WHERE client_id=? AND day LIKE ? GROUP BY network, status", client_id, like),
               "site_scores": rows("SELECT time, score, issues, pages FROM scores WHERE client_id=? AND time LIKE ? ORDER BY time", client_id, like)}
    try:
        staff.summarize(client_id, month, numbers)
    except Exception as e:
        print(f"Summary failed: {type(e).__name__}: {e}", flush=True)
        raise Refused(f"The summary was not written: {str(e)[:200]}", 502)
    return {}


# Path: (role that may call it, function)
GET = {"/api/catalog": (None, catalog), "/api/demo": (None, demo), "/api/portal": ("client", portal), "/api/admin": ("admin", admin)}
POST = {"/api/audit": (None, free_audit), "/api/login": (None, login), "/api/login-code": (None, login_code), "/api/mfa": ("any", mfa),
        "/api/forget-me": ("client", forget_me), "/api/signup": (None, signup),
        "/api/send": ("client", send), "/api/post": ("client", decide_post), "/api/plan": ("client", change_plan),
        "/api/post-day": ("client", move_post), "/api/rate": ("client", rate), "/api/notify": ("client", set_notify),
        "/api/admin/send": ("admin", admin_send), "/api/admin/pause": ("admin", admin_pause), "/api/admin/task": ("admin", admin_task),
        "/api/admin/task-action": ("admin", admin_task_action), "/api/admin/post": ("admin", admin_post),
        "/api/admin/summary": ("admin", admin_summary), "/api/lead": (None, ask_offer), "/api/offer": (None, offer),
        "/api/proposal": ("client", decide_proposal), "/api/account": ("client", account), "/api/password": ("any", new_password),
        "/api/admin/chat": ("admin", admin_chat), "/api/admin/report": ("admin", admin_report), "/api/admin/lead": ("admin", admin_lead),
        "/api/admin/find": ("admin", admin_find), "/api/admin/lead-action": ("admin", admin_lead_action),
        "/api/admin/proposal": ("admin", admin_proposal), "/api/admin/user": ("admin", admin_user)}

# What the audit log says about every action, and which choices it may note down. Texts that people wrote, passwords and codes never go in.
ACTIONS = {"/api/signup": ("Account created", "plan"), "/api/send": ("Chat message", "desk"), "/api/post": ("Post decided", "id decision"),
           "/api/plan": ("Plan changed", "plan"), "/api/post-day": ("Post moved", "id day"), "/api/rate": ("Work rated", "id rating"),
           "/api/notify": ("Email setting changed", "on"), "/api/lead": ("Offer asked on the website", ""), "/api/proposal": ("Proposal answered by the client", "id accept"),
           "/api/account": ("Profile changed", ""), "/api/password": ("Password changed", ""), "/api/mfa": ("Second sign-in step", "action"),
           "/api/forget-me": ("Account and data deleted", ""), "/api/admin/send": ("Chat message to a client", "client desk"),
           "/api/admin/pause": ("Chat taken over or given back", "client paused"), "/api/admin/task": ("Task assigned", "agent priority deadline client"),
           "/api/admin/task-action": ("Task decision", "id action"), "/api/admin/post": ("Post decision", "id action"), "/api/admin/summary": ("Monthly summary", "client month"),
           "/api/admin/chat": ("Chat with an employee", "agent"), "/api/admin/report": ("Daily report sent", ""), "/api/admin/lead": ("Lead added", "client"),
           "/api/admin/find": ("Lead search started", ""), "/api/admin/lead-action": ("Lead changed", "lead action status kind day on"),
           "/api/admin/proposal": ("Proposal decision", "id action price"), "/api/admin/user": ("Account changed by the Boss", "id action role client")}


def log_action(path, user, data, result):
    """Who did what. The result can add the number of a new record or where a proposal went."""
    if path in ACTIONS:
        label, keys = ACTIONS[path]
        made = {"new id" if k == "id" else k: v for k, v in result.items() if k in ("id", "where")} if isinstance(result, dict) else {}
        found = {**{k: data[k] for k in keys.split() if type(data.get(k)) in (str, int, bool) and data[k] != ""}, **made}
        guard.note(label, ", ".join(f"{k}: {v}"[:80] for k, v in found.items()), user)


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "NightShift", ""
    timeout = 60  # a visitor who sends nothing must not hold a thread

    def log_message(self, *args):
        pass

    def token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("session")
        return cookie.value if cookie else ""

    def reply(self, code, body, kind, extra=()):
        self.send_response(code)
        for key, value in [("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), *SAFE, *extra]:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def cookie(self, value, age):
        return [("Set-Cookie", f"session={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}{'; Secure' if PUBLIC else ''}")]

    def visitor(self, role, path):
        """The signed-in person, when the role fits. Every request is checked here, whatever the page shows."""
        user = store.session_user(self.token(), active=self.command == "POST" or self.headers.get("X-Active") == "1")
        if role and not user:
            raise Refused("Please sign in", 401)
        if role and role not in ("any", user["role"]):
            if not limited(f"denied {user['id']}", 20, 3600):
                guard.note("Access denied", f"A {user['role']} asked for {path[:100]}", user, level="warn")
            raise Refused("Please sign in", 401)
        return user

    def api(self, route, path, data):
        role, action = route
        user = self.visitor(role, path)
        result, extra = action(user, data), []
        if self.command == "POST":
            log_action(path, user, data, result)
        elif path == "/api/admin" and not limited(f"seen {self.token()}", 1, 3600):
            guard.note("Panel opened", "Clients, chats, leads and proposals were shown", user)
        if isinstance(result, dict) and "_session" in result:
            extra = self.cookie(result.pop("_session"), store.SESSION_DAYS * 86400)
        self.reply(200, json.dumps(result, ensure_ascii=False).encode(), "application/json", extra)

    def download(self, name, body, kind):
        self.reply(200, body, kind, [("Content-Disposition", f'attachment; filename="{name}"')])

    def guarded(self, work):
        # On the server the request comes through Caddy, which puts the real address of the visitor last.
        guard.here.ip = self.headers.get("X-Forwarded-For", "").split(",")[-1].strip()[:45] if PUBLIC else self.client_address[0]
        try:
            path = urlparse(self.path).path
            if path == "/health":  # the hosting asks this, under any name
                return self.reply(200, b"ok", "text/plain")
            if self.headers.get("Host") not in HOSTS:
                raise Refused("Unknown host", 403)
            work(path)
        except Refused as e:
            self.reply(e.code, json.dumps({"error": str(e)}).encode(), "application/json")
        except ConnectionError:
            pass
        except Exception as e:
            print(f"Error in {self.path}: {type(e).__name__}: {e}", flush=True)
            self.reply(500, b'{"error": "Something went wrong on the server"}', "application/json")

    def do_GET(self):
        self.guarded(self.get)

    def do_POST(self):
        self.guarded(self.post)

    def get(self, path):
        if path in GET:
            return self.api(GET[path], path, {})
        if path == "/api/my-data":
            user = self.visitor("client", path)
            guard.note("Own data downloaded", "", user)
            return self.download(f"my-data-{date.today()}.json", json.dumps(my_data(user), ensure_ascii=False, indent=1).encode(), "application/json")
        if path.startswith("/api/admin/export/") and path.endswith(".csv"):
            user, name = self.visitor("admin", path), path.removeprefix("/api/admin/export/").removesuffix(".csv")
            body = csv_file(name)
            guard.note("Data exported", name, user)
            return self.download(f"{name}-{date.today()}.csv", body, "text/csv")
        if path in ("/portal", "/admin"):
            user = store.session_user(self.token(), active=True)
            if not user or user["role"] != {"/portal": "client", "/admin": "admin"}[path]:
                return self.reply(302, b"", "text/html", [("Location", "/login")])
        name = PAGES.get(path, path[1:])
        if not re.fullmatch(r"[a-z-]+\.(html|css|js|svg)", name) or not (STATIC / name).is_file():
            raise Refused("Page not found", 404)
        self.reply(200, (STATIC / name).read_bytes(), TYPES[(STATIC / name).suffix])

    def post(self, path):
        size = self.headers.get("Content-Length") or "0"
        size = int(size) if size.isdigit() else 50_001
        if size > 50_000:
            self.close_connection = True
            raise Refused("Too much data", 413)
        body = self.rfile.read(size)
        if self.headers.get("Origin") not in ORIGINS:
            raise Refused("Unknown origin", 403)
        if path == "/api/logout":
            user = store.session_user(self.token())
            if user:
                guard.note("Signed out", "", user)
            store.end_session(self.token())
            return self.reply(200, b"{}", "application/json", self.cookie("", 0))
        if path not in POST:
            raise Refused("Page not found", 404)
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise Refused("Expected JSON")
        self.api(POST[path], path, data)


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # on Windows two servers could otherwise share one port
    daemon_threads = True


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    if PUBLIC and len(os.environ.get("AGENCY_DEMO_PASSWORD", "")) < 10:
        sys.exit("Set AGENCY_DEMO_PASSWORD, at least 10 characters. It opens the demo accounts, the admin panel included.")
    try:
        server = Server((BIND, PORT), Handler)
    except OSError:
        sys.exit(f"Port {PORT} is busy. The agency is probably already running: http://localhost:{PORT}")
    store.seed()
    guard.alarm = lambda subject, body: staff.email(0, "owner", subject, body)
    staff.recover()
    if not store.SANDBOX or PUBLIC:
        threading.Thread(target=staff.watch, daemon=True).start()
        threading.Thread(target=staff.sync_sheet, daemon=True).start()
        threading.Thread(target=guard.every_night, daemon=True).start()
    if PUBLIC:
        threading.Thread(target=office.every_evening, daemon=True).start()
    print(f"Night Shift SEO is open at {staff.link('/')}\nStop it with Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Closed.")
