"""Night Shift SEO: agency website, client portal and admin panel.

  python agency/server.py            then open http://localhost:8700

Without settings it runs on this computer only, and the employees work through Claude Code on your Claude plan.
With AGENCY_HOST (or on Render) it is the public version: https address, demo password from the settings, Claude API key.
"""
import csv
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
import staff
import store
from store import one, rows, run

PUBLIC = store.PUBLIC_HOST
PORT = int(os.environ.get("AGENCY_PORT") or os.environ.get("PORT") or "8700")
BIND = "0.0.0.0" if "RENDER" in os.environ else "127.0.0.1"  # elsewhere a web server on the same machine stands in front
HOSTS = {PUBLIC} if PUBLIC else {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
ORIGINS = {f"https://{PUBLIC}"} if PUBLIC else {f"http://{h}" for h in HOSTS}
STATIC = store.HERE / "static"
PAGES = {"/": "index.html", "/login": "login.html", "/portal": "app.html", "/admin": "app.html"}
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}
CSP = "default-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com"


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
        latest = {r[2]: r for r in list(csv.reader(f))[1:]}
    found = [[latest[a["task"]][0], a["title"], a["task"], latest[a["task"]][3]] for a in staff.TEAM.values() if a["task"] in latest]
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


def login(user, data):
    email, password = text(data, "email", 200), text(data, "password", 200)
    door = "login " + email.lower()
    if limited(door, 10, 900, add=False):
        raise Refused("Too many wrong passwords. Try again in 15 minutes", 429)
    found = store.check_login(email, password)
    if not found:
        limited(door, 10, 900)
        raise Refused("Wrong email or password", 401)
    return {"_session": store.start_session(found["id"]), "role": found["role"]}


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
    tasks = rows("SELECT id, title, brief, agent, status, result, check_note, rating, feedback, created, updated FROM tasks "
                 "WHERE client_id=? AND status!='cancelled' ORDER BY updated DESC, id DESC", client["id"])
    for t in tasks:
        t["agent"] = staff.TEAM[t["agent"]]["title"]
        if t["status"] != "done":  # unfinished work and internal notes stay inside the agency
            t["result"] = t["check_note"] = ""
            t["status"] = "review" if t["status"] == "failed" else t["status"]
    return {"user": user, "client": {k: client[k] for k in ("id", "company", "website", "about", "plan", "notify", "created")},
            "plans": store.CATALOG["plans"], "currency": store.CATALOG["currency"], "usage": store.usage(client), "tasks": tasks,
            "posts": rows("SELECT * FROM posts WHERE client_id=? ORDER BY id DESC", client["id"]),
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
    clients = rows("SELECT c.*, u.name contact, u.email FROM clients c JOIN users u ON u.client_id=c.id ORDER BY c.needs_human DESC, c.id")
    for c in clients:
        plan = store.PLANS[c["plan"]]
        c.update(usage=store.usage(c), plan_name=plan["name"], price=plan["price"], typing=typing(c["id"]),
                 chats={d: thread(c["id"], d) for d in staff.DESKS}, **report(c["id"]))
    tasks = rows("SELECT t.*, c.company FROM tasks t JOIN clients c ON c.id=t.client_id WHERE t.status!='cancelled' "
                 "ORDER BY t.updated DESC, t.id DESC")
    busy = {t["agent"] for t in tasks if t["status"] == "running"} | {staff.DESKS[d] for _, d in list(staff.typing)}
    for t in tasks:
        t["agent_title"] = staff.TEAM[t["agent"]]["title"]
    team = [{"name": a["name"], "title": a["title"], "task": a["task"], "busy": a["name"] in busy,
             "rating": one("SELECT ROUND(AVG(rating), 1) average, COUNT(*) count FROM tasks WHERE agent=? AND rating>0", a["name"]),
             "last": one("SELECT time, task, status FROM ledger WHERE agent=? ORDER BY id DESC", a["title"])}
            for a in staff.TEAM.values()]
    calls = one("SELECT count FROM ai_calls WHERE day=?", store.now()[:10])
    return {"user": user, "clients": clients, "tasks": tasks, "team": team, "workers": staff.WORKERS,
            "posts": rows("SELECT p.*, c.company FROM posts p JOIN clients c ON c.id=p.client_id ORDER BY p.id DESC"),
            "ledger": rows("SELECT time, agent, task, status FROM ledger ORDER BY id DESC LIMIT 100"),
            "mails": rows("SELECT m.created, m.recipient, m.subject, m.status, c.company FROM mails m JOIN clients c ON c.id=m.client_id ORDER BY m.id DESC LIMIT 50"),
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
    if data.get("agent") not in staff.WORKERS:
        raise Refused("Choose an employee")
    return {"id": staff.add_task(known_client(data), text(data, "title", 120), text(data, "brief", 4000), data["agent"], "admin")}


def admin_task_action(user, data):
    task_id, action = number(data, "id"), data.get("action")
    if action == "run":
        done = run("UPDATE tasks SET updated=? WHERE id=? AND status IN ('new','failed')", store.now(), task_id) and staff.start_task(task_id)
    elif action == "approve":
        done = run("UPDATE tasks SET status='done', check_note='', updated=? WHERE id=? AND status='review'", store.now(), task_id)
        if done:
            t = one("SELECT id, client_id, title FROM tasks WHERE id=?", task_id)
            staff.work_ready(t)
            store.say(t["client_id"], "client", "system", "Night Shift SEO", f"Finished: {t['title']}. You can read it in Work.")
    elif action == "return":
        done = run("UPDATE tasks SET check_status='Needs review', check_note=? WHERE id=? AND status='review'",
                   text(data, "note", 1000), task_id) and staff.start_task(task_id)
    elif action == "cancel":
        done = run("UPDATE tasks SET status='cancelled', updated=? WHERE id=? AND status IN ('new','failed')", store.now(), task_id)
    else:
        raise Refused("Unknown action")
    if not done:
        raise Refused("This task has already moved on")
    return {}


def admin_post(user, data):
    if not run("UPDATE posts SET status='published', updated=? WHERE id=? AND status='approved'", store.now(), number(data, "id")):
        raise Refused("Only an approved post can be marked as published")
    return {}


def admin_summary(user, data):
    """Asks the Performance Analyst for the summary of one month. The request waits for the answer."""
    client_id, month = known_client(data), data.get("month")
    if not isinstance(month, str) or not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise Refused("Choose a month")
    like = month + "%"
    numbers = {"today": str(date.today()), "plan": store.PLANS[staff.get_client(client_id)["plan"]]["name"],
               "finished_work": rows("SELECT title, agent, updated, rating FROM tasks WHERE client_id=? AND status='done' AND updated LIKE ?", client_id, like),
               "work_in_progress": rows("SELECT title, agent FROM tasks WHERE client_id=? AND status IN ('new','running','review')", client_id),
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
POST = {"/api/audit": (None, free_audit), "/api/login": (None, login), "/api/signup": (None, signup),
        "/api/send": ("client", send), "/api/post": ("client", decide_post), "/api/plan": ("client", change_plan),
        "/api/post-day": ("client", move_post), "/api/rate": ("client", rate), "/api/notify": ("client", set_notify),
        "/api/admin/send": ("admin", admin_send), "/api/admin/pause": ("admin", admin_pause), "/api/admin/task": ("admin", admin_task),
        "/api/admin/task-action": ("admin", admin_task_action), "/api/admin/post": ("admin", admin_post),
        "/api/admin/summary": ("admin", admin_summary)}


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
        for key, value in [("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                           ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Content-Security-Policy", CSP), *extra]:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def cookie(self, value, age):
        return [("Set-Cookie", f"session={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}{'; Secure' if PUBLIC else ''}")]

    def api(self, route, data):
        role, action = route
        user = store.session_user(self.token())
        if role and (not user or user["role"] != role):
            raise Refused("Please sign in", 401)
        result, extra = action(user, data), []
        if isinstance(result, dict) and "_session" in result:
            extra = self.cookie(result.pop("_session"), store.SESSION_DAYS * 86400)
        self.reply(200, json.dumps(result, ensure_ascii=False).encode(), "application/json", extra)

    def guarded(self, work):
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
            return self.api(GET[path], {})
        if path in ("/portal", "/admin"):
            user = store.session_user(self.token())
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
        self.api(POST[path], data)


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
    staff.recover()
    if not store.SANDBOX or PUBLIC:
        threading.Thread(target=staff.watch, daemon=True).start()
    print(f"Night Shift SEO is open at {staff.link('/')}\nStop it with Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Closed.")
