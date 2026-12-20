"""The agency website, portal and admin panel, checked through the real API. The AI is replaced by a stub, nothing goes to Google."""
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta

os.environ.update(AGENCY_DATA=tempfile.mkdtemp(prefix="agency-test-"), AGENCY_MAX_AI_CALLS="12", AGENCY_PORT="8791")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "agency"))
import office
import sales
import server
import staff
import store


mode = {"m": "ok"}
sent = []
prompts = []


def fake(agent, prompt, schema=None):
    """Stands in for the AI. Looks at the answer format to see which employee is asked."""
    prompts.append(prompt)
    time.sleep(.3)
    if mode["m"] == "crash":
        raise RuntimeError("stub is down")
    p = (schema or {}).get("properties", {})
    if "needs_human" in p and "tasks" in p:
        return {"reply": "On it", "needs_human": "invoice" in prompt.split("Chat so far")[1],
                "tasks": [{"title": f"Job {i}", "brief": "Do it", "agent": "content-writer"} for i in range(5)]}
    if "tasks" in p:  # the Boss talks to an employee, or the Project Manager plans
        names = p["tasks"]["items"]["properties"]["agent"]["enum"]
        wanted = "Assign" in prompt.split("Chat so far")[-1] or "Task from the Boss" in prompt
        tomorrow = str(date.today() + timedelta(1))
        return {"reply": "Assigned" if wanted else "Nothing is blocked", "tasks": [
            {"title": "LinkedIn posts", "brief": "Three posts", "agent": "content-writer" if "content-writer" in names else names[0],
             "priority": "High", "deadline": tomorrow, "client": 999, "after": 0},
            *([{"title": "Use the posts", "brief": "x", "agent": "performance-analyst", "priority": "High", "deadline": "", "client": 0,
                "after": 1}] if "Task from the Boss" in prompt else [])] if wanted else []}
    if "posts" in p:
        return {"reply": "Drafts", "needs_human": False, "posts": [
            {"network": "Instagram", "text": f"p{i}", "image": "x", "day": str(date.today())} for i in range(30)]}
    if "next_step" in p:
        return {"score": 180, "reason": "Clear need", "qualified": True, "next_step": "Send a proposal", "days": 2}
    if "plan" in p:
        return {"title": "More visitors", "plan": "evening", "content": "## What we do\n\nAn audit"}
    if "leads" in p:
        return {"leads": [{"company": c, "website": w, "email": m, "score": 70, "reason": "Old website"} for c, w, m in (
            ("Real Books", "https://realbooks.example", "info@realbooks.example"), ("Invented", "https://invented.example", ""),
            ("Guess", "guess.example", "boss@guess.example"))]}
    if "status" in p:
        return {"status": "Blocked", "note": "The price list is missing"} if mode["m"] == "blocked" else {"status": "Done", "note": "fine"}
    if "Find up to 5" in prompt:
        return "Real Books, https://realbooks.example, info@realbooks.example. Guess, https://guess.example, no email on the page."
    return "# Result\n<script>alert(1)</script>"


def call(path, data=None, cookie="", origin="http://localhost:8791", host=None):
    r = urllib.request.Request("http://127.0.0.1:8791" + path, data=None if data is None else json.dumps(data).encode(),
                               headers={"Cookie": cookie, "Origin": origin, **({"Host": host} if host else {})})
    try:
        with urllib.request.urlopen(r) as a:
            raw = a.read()
            body = raw.decode("utf-8-sig") if path.endswith(".csv") else json.loads(raw or b"null") if "/api" in path else a.url
            return a.status, body, (a.headers.get("Set-Cookie") or "").split(";")[0]
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()), ""


def login(e, p):
    return call("/api/login", {"email": e, "password": p})[2]


def settle():
    for _ in range(100):
        time.sleep(.1)
        if not (staff.typing or office.thinking or sales.busy or store.one("SELECT 1 FROM tasks WHERE status='running' OR (status='new' AND go=1)")):
            return


class Agency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        staff.send_to_google = lambda *a: (sent.append(a), (True, ""))[1]
        staff.ask_claude = fake
        staff.audit = lambda *a, **k: {"pages": [], "site_score": 70, "issue_count": 4}
        store.seed()
        staff.recover()
        cls.server = server.ThreadingHTTPServer(("127.0.0.1", 8791), server.Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_1_whole_path_of_a_client(self):
        def ok(name, condition):
            with self.subTest(name):
                self.assertTrue(condition)
        A=login("admin@nightshift.test","demo-admin"); C=login("NORA@nightheron.test","demo-client")
        ok("logins",A and C); ok("wrong password",call("/api/login",{"email":"admin@nightshift.test","password":"x"})[0]==401)
        ok("portal needs login",call("/api/portal")[0]==401); ok("client cannot open admin",call("/api/admin",cookie=C)[0]==401)
        ok("client cannot approve",call("/api/admin/task-action",{"id":1,"action":"approve"},C)[0]==401)
        ok("foreign origin",call("/api/send",{"desk":"client","text":"x"},C,"http://evil.test")[0]==403); ok("foreign host",call("/api/catalog",host="evil.test")[0]==403)
        ok("no traversal",call("/..%2fserver.py")[0]==404 and call("/data/agency.db")[0]==404)
        ok("page redirect",call("/admin",cookie=C)[1].endswith("/login"))
        c=call("/api/catalog")[1]; ok("eight on the shift",len(c["shift"])==8 and len(c["team"])==8)
        ok("send",call("/api/send",{"desk":"client","text":"Please write an article"},C)[0]==200); settle()
        p=call("/api/portal",cookie=C)[1]; ok("at most 2 tasks per reply",p["usage"]["tasks_used"]==5 and p["chats"]["client"][-1]["text"]=="On it")
        call("/api/send",{"desk":"client","text":"invoice is wrong"},C); settle()
        a=call("/api/admin",cookie=A)[1]; ok("needs human flagged",a["clients"][0]["needs_human"]==1)
        call("/api/send",{"desk":"social","text":"posts"},C); settle(); p=call("/api/portal",cookie=C)[1]
        ok("posts capped by plan",len(p["posts"])==8 and p["usage"]["posts_left"]==0)
        i=p["posts"][0]["id"]; ok("approve post",call("/api/post",{"id":i,"decision":"approve"},C)[0]==200 and call("/api/post",{"id":i,"decision":"reject"},C)[0]==400)
        ok("publish",call("/api/admin/post",{"id":i},A)[0]==200 and call("/api/admin/post",{"id":i+0},A)[0]==400)
        t=[x for x in a["tasks"] if x["status"]=="new"][0]["id"]
        r=[call("/api/admin/task-action",{"id":t,"action":"run"},A)[0] for _ in range(2)]; ok("no double start",r==[200,400]); settle()
        x=[x for x in call("/api/portal",cookie=C)[1]["tasks"] if x["id"]==t][0]; ok("result hidden before approval",x["status"]=="review" and x["result"]=="" and x["check_note"]=="")
        ok("return",call("/api/admin/task-action",{"id":t,"action":"return","note":"shorter"},A)[0]==200); settle()
        ok("approve",call("/api/admin/task-action",{"id":t,"action":"approve"},A)[0]==200); p=call("/api/portal",cookie=C)[1]
        ok("result visible",[x for x in p["tasks"] if x["id"]==t][0]["result"].startswith("# Result") and "Finished" in p["chats"]["client"][-1]["text"])
        call("/api/admin/send",{"client":1,"desk":"client","text":"Hi, a person here"},A); call("/api/send",{"desk":"client","text":"hello?"},C); time.sleep(.6)
        p=call("/api/portal",cookie=C)[1]; ok("AI silent after takeover",p["chats"]["client"][-1]["text"]=="hello?" and p["person"])
        call("/api/admin/pause",{"client":1,"paused":False},A); settle(); ok("AI answers after give back",call("/api/portal",cookie=C)[1]["chats"]["client"][-1]["text"]=="On it")
        mode["m"]="crash"; call("/api/send",{"desk":"client","text":"again"},C); settle(); p=call("/api/portal",cookie=C)[1]
        ok("AI crash gives a message",p["chats"]["client"][-1]["sender"]=="system"); mode["m"]="ok"
        S1=call("/api/signup",{"company":"B","email":"b@b.test","password":"12345678","plan":"evening","name":"B","website":"","about":""}); B=S1[2]
        ok("signup",S1[0]==200 and call("/api/signup",{"company":"B","email":"B@b.test","password":"12345678","plan":"evening","name":"B"})[0]==400)
        p=call("/api/portal",cookie=B)[1]; ok("new client sees only own data",not p["tasks"] and not p["posts"] and len(p["chats"]["client"])==1)
        ok("no social on Evening",call("/api/send",{"desk":"social","text":"x"},B)[0]==400); ok("cannot decide another client's post",call("/api/post",{"id":i-1,"decision":"approve"},B)[0]==400)
        call("/api/plan",{"plan":"midnight"},B); ok("upgrade opens social",len(call("/api/portal",cookie=B)[1]["chats"]["social"])==1)
        for u in("http://127.0.0.1/","http://localhost/","http://192.168.1.1/","file:///c:/x","http://[::1]/","http://example.com:8080/"): ok("audit refuses "+u,call("/api/audit",{"website":u})[0]==400)
        for _ in range(8): call("/api/send",{"desk":"client","text":"y"},B); settle()
        ok("daily AI limit",call("/api/admin",cookie=A)[1]["ai_calls"]==12)
        # Ratings, calendar, report, emails
        ok("rate finished work",call("/api/rate",{"id":t,"rating":4,"feedback":"good"},C)[0]==200)
        ok("bad ratings refused",all(call("/api/rate",{"id":t,"rating":n},C)[0]==400 for n in (0,6,"5",4.5,None)))
        ok("cannot rate another client's work",call("/api/rate",{"id":t,"rating":1},B)[0]==400)
        left=[y["id"] for y in call("/api/portal",cookie=C)[1]["tasks"] if y["status"]=="new"][0]; ok("cannot rate unfinished work",call("/api/rate",{"id":left,"rating":5},C)[0]==400)
        team=[y for y in call("/api/admin",cookie=A)[1]["team"] if y["rating"]["count"]]; ok("average for the employee",[y["rating"] for y in team]==[{"average":4.0,"count":1}])
        draft=[y["id"] for y in call("/api/portal",cookie=C)[1]["posts"] if y["status"]=="draft"][0]; day=lambda n:str(date.today()+timedelta(n))
        ok("move a post",call("/api/post-day",{"id":draft,"day":day(3)},C)[0]==200 and [y["day"] for y in call("/api/portal",cookie=C)[1]["posts"] if y["id"]==draft]==[day(3)])
        ok("bad days refused",all(call("/api/post-day",{"id":draft,"day":d},C)[0]==400 for d in (day(-1),day(400),"soon","",5)))
        ok("cannot move another client's or a published post",call("/api/post-day",{"id":draft,"day":day(4)},B)[0]==400 and call("/api/post-day",{"id":i,"day":day(4)},C)[0]==400)
        p=call("/api/portal",cookie=C)[1]; ok("score history",[y["score"] for y in p["scores"]][:3]==[61,100,100])
        ok("email about the new client",[m["subject"] for m in call("/api/admin",cookie=A)[1]["mails"]].count("New client: B")==1)
        ok("notify switch",call("/api/notify",{"on":True},C)[0]==200 and call("/api/portal",cookie=C)[1]["client"]["notify"]==1)
        ok("summary is for admins",call("/api/admin/summary",{"client":1,"month":day(0)[:7]},C)[0]==401 and call("/api/admin/summary",{"client":1,"month":"x"},A)[0]==400)
        for _ in range(10): call("/api/login",{"email":"nobody@x.test","password":"x"})
        ok("password guessing blocked",call("/api/login",{"email":"nobody@x.test","password":"x"})[0]==429)
        call("/api/logout",{},C); ok("logout",call("/api/portal",cookie=C)[0]==401); ok("bad json",call("/api/login",[1])[0]==400)
        ok("nothing sent to Google",not sent); l={r["ref"]:r for r in call("/api/admin",cookie=A)[1]["ledger"]}
        ok("one ledger row for a task, with the last status",l[f"{store.PREFIX}-{t}"]["status"]=="Completed" and l[f"{store.PREFIX}-{t}"]["finished"] and l[f"{store.PREFIX}-P{i}"]["status"]=="Completed")

    def test_2_office_and_sales(self):
        def ok(name, condition):
            with self.subTest(name):
                self.assertTrue(condition)
        staff.MAX_CALLS = staff.CLIENT_CALLS = 500
        A, C = login("admin@nightshift.test", "demo-admin"), login("nora@nightheron.test", "demo-client")
        admin = lambda: call("/api/admin", cookie=A)[1]
        do = lambda path, **data: call("/api/admin/" + path, data, A)
        day = lambda n: str(date.today() + timedelta(n))
        task = lambda i: next(t for t in admin()["tasks"] if t["id"] == i)

        # Tasks: priority, deadline, queue, blocked work
        new = dict(title="Landing page", brief="Write it", agent="content-writer", client=0)
        ok("bad priority and deadline refused", do("task", **new, priority="Now")[0] == 400 and do("task", **new, deadline=day(-1))[0] == 400)
        first = do("task", **new, priority="High", deadline=day(2))[1]["id"]
        ok("it starts at once", task(first)["status"] in ("new", "running") and task(first)["company"] == "Our agency")
        settle()
        t = task(first)
        ok("then it waits for the Boss", t["status"] == "review" and t["started"] and t["priority"] == "High" and t["deadline"] == day(2))
        ok("edit and approve", do("task-action", id=first, action="edit", result="# Better")[0] == 200 and do("task-action", id=first, action="approve")[0] == 200)
        ok("finished", task(first)["result"] == "# Better" and task(first)["finished"])
        waiting = do("task", **new, later=True)[1]["id"]
        ok("a later task stays in the queue", task(waiting)["status"] == "new" and not task(waiting)["go"])
        mode["m"] = "blocked"
        do("task-action", id=waiting, action="run")
        settle()
        ok("blocked with a reason", task(waiting)["status"] == "blocked" and "price list" in task(waiting)["check_note"])
        mode["m"] = "ok"
        ok("the answer starts it again", do("task-action", id=waiting, action="unblock", note="Prices start at 5 euros")[0] == 200)
        settle()
        ok("and the employee reads it", task(waiting)["status"] == "review" and any("Prices start at 5 euros" in p for p in prompts))
        plan = do("task", **{**new, "agent": "project-manager"})[1]["id"]
        settle()
        ok("the Project Manager hands work out", task(plan)["status"] == "done" and any(t["assigned_by"] == "Project Manager" for t in admin()["tasks"]))
        second, earlier = sorted((t for t in admin()["tasks"] if t["assigned_by"] == "Project Manager" and t["id"] > plan), key=lambda t: -t["id"])
        ok("a task waits for the result it needs", second["after"] == earlier["id"] and second["started"] >= earlier["started"]
           and any("work of the Content Writer" in p and "Use the posts" in p for p in prompts))

        # Chats of the Boss
        before = len(admin()["tasks"])
        do("chat", agent="project-manager", text="Which tasks are blocked, and why?")
        settle()
        a = admin()
        ok("an answer without a task", a["boss"]["project-manager"][-1]["text"] == "Nothing is blocked" and len(a["tasks"]) == before)
        facts = json.loads(prompts[-1].split("Facts:\n")[1].split("\n\nEmployees you can")[0])
        ok("the numbers come from the database", facts["tasks_by_status"]["Completed"] == sum(t["status"] == "done" for t in a["tasks"]))
        do("chat", agent="project-manager", text="Assign a new task to the Content Writer")
        settle()
        made = admin()["tasks"]
        newest = max(made, key=lambda t: t["id"])
        ok("a task from the chat", len(made) == before + 1 and newest["deadline"] == day(1) and newest["client_id"] == 0 and f"{store.PREFIX}-{newest['id']}" in admin()["boss"]["project-manager"][-1]["text"])
        do("chat", agent="lead-researcher", text="Assign this to yourself")
        settle()
        ok("an employee takes work only for itself", max(admin()["tasks"], key=lambda t: t["id"])["agent"] == "lead-researcher")
        ok("an employee does not see the leads", '"sales"' not in prompts[-1] and do("chat", agent="nobody", text="x")[0] == 400)
        ok("clients do not see these chats", "boss" not in call("/api/portal", cookie=C)[1] and call("/api/admin/chat", {"agent": "project-manager", "text": "x"}, C)[0] == 401)

        # Sales: from the form on the website to a new client
        form = dict(name="Ann", company="=Ann & Co", email="Ann@ann.example", website="ann.example", message="We need visitors", consent="on")
        ok("no lead without consent or email", call("/api/lead", {**form, "consent": ""})[0] == 400 and call("/api/lead", {**form, "email": "x"})[0] == 400)
        ok("lead from the website", call("/api/lead", form)[0] == 200)
        settle()
        lead = admin()["sales"]["leads"][0]
        ok("scored", lead["score"] == 100 and lead["status"] == "Qualified" and lead["followups"][0]["day"] == day(2))
        do("lead-action", lead=lead["id"], action="propose", wish="")
        settle()
        p = admin()["sales"]["proposals"][0]
        ok("price from the catalog", p["status"] == "Draft" and p["price"] == store.PLANS["evening"]["price"])
        ok("only an approved proposal can be sent", do("proposal", id=p["id"], action="send")[0] == 400)
        ok("edit, approve", do("proposal", id=p["id"], action="save", title="Offer", price=99, content="Text")[0] == 200 and do("proposal", id=p["id"], action="approve")[0] == 200)
        letters = []
        real, staff.email = staff.email, lambda *a, **k: (letters.append(a), "Sending")[1]
        ok("send", do("proposal", id=p["id"], action="send")[0] == 200 and do("proposal", id=p["id"], action="send")[0] == 400)
        token = letters[0][3].split("#offer=")[1].split()[0]
        ok("to the right address", letters[0][1] == "ann@ann.example" and "99 a month" in letters[0][3])
        ok("the link shows the offer", call("/api/offer", {"token": token})[1]["price"] == 99 and call("/api/offer", {"token": "x"})[0] == 404)
        N = call("/api/signup", {"company": "Ann", "email": "ann@ann.example", "password": "12345678", "plan": "midnight", "name": "Ann", "website": "", "about": "", "offer": token})[2]
        mine = call("/api/portal", cookie=N)[1]
        ok("the offer is in the portal", [x["status"] for x in mine["proposals"]] == ["Sent"] and call("/api/offer", {"token": token})[0] == 404)
        ok("others cannot decide", call("/api/proposal", {"id": p["id"], "accept": True}, C)[0] == 400 and not call("/api/portal", cookie=C)[1]["proposals"])
        ok("accept", call("/api/proposal", {"id": p["id"], "accept": True}, N)[0] == 200 and call("/api/proposal", {"id": p["id"], "accept": False}, N)[0] == 400)
        staff.email = real
        s = admin()["sales"]
        ok("won", s["leads"][0]["status"] == "Won" and s["proposals"][0]["status"] == "Accepted" and call("/api/portal", cookie=N)[1]["client"]["plan"] == "evening")
        do("find", what="Bookshops")
        settle()
        found = [x for x in admin()["sales"]["leads"] if x["source"] == "Web research"]
        ok("invented companies and emails are dropped", {(x["company"], x["email"]) for x in found} == {("Real Books", "info@realbooks.example"), ("Guess", "")})
        cold = found[0]["id"]
        do("lead-action", lead=cold, action="propose", wish="")
        settle()
        p = admin()["sales"]["proposals"][0]["id"]
        do("proposal", id=p, action="approve")
        ok("no email to people who did not agree", do("proposal", id=p, action="send")[0] == 400 and "agreed" in do("proposal", id=p, action="send")[1]["error"])
        ok("delete a lead", do("lead-action", lead=cold, action="delete")[0] == 200 and all(x["id"] != cold for x in admin()["sales"]["leads"]))

        # Reports, export, accounts
        ok("daily report", do("report")[1]["status"] == "Not sent: test mode" and "Landing page" in admin()["reports"][0]["text"])
        rows = call("/api/admin/export/tasks.csv", cookie=A)[1].splitlines()
        ok("nine columns", rows[0] == "Task ID,Timestamp,Assigned By,Agent Name,Task Description,Priority,Status,Output / Result Link,Completion Time")
        ok("no names of leads in the sheet", "Ann" not in "".join(rows) and "Real Books" not in "".join(rows))
        ok("no formulas in the export", ",'=Ann" in call("/api/admin/export/leads.csv", cookie=A)[1])
        ok("export is for the Boss", call("/api/admin/export/leads.csv", cookie=C)[0] == 401 and call("/api/admin/export/users.csv", cookie=A)[0] == 404)
        ok("add an account", do("user", action="add", name="Second", email="second@x.example", password="12345678", role="client", client=1)[0] == 200)
        S = login("second@x.example", "12345678")
        who = next(u["id"] for u in admin()["users"] if u["email"] == "second@x.example")
        ok("switch it off", S and do("user", id=who, action="switch")[0] == 200 and call("/api/portal", cookie=S)[0] == 401 and not login("second@x.example", "12345678"))
        me = admin()["user"]["id"]
        ok("the Boss cannot lock themselves out", do("user", id=me, action="switch")[0] == 400)
        ok("wrong old password", call("/api/password", {"old": "x", "new": "new-password"}, N)[0] == 400)
        changed = call("/api/password", {"old": "12345678", "new": "new-password"}, N)
        ok("new password, other devices signed out", changed[2] and call("/api/portal", cookie=N)[0] == 401 and call("/api/portal", cookie=changed[2])[0] == 200)
        ok("profile", call("/api/account", {"company": "Ann Ltd", "name": "Ann", "website": "ann.example", "about": ""}, changed[2])[0] == 200)
        ok("no password hashes in the answers", "scrypt" not in json.dumps(admin()) and "password" not in json.dumps(admin()["users"]))
        ok("nothing sent to Google", not sent)

    def test_3_outbox(self):
        """Rows wait while Google is down and leave later, each task once with its last status."""
        store.record("T1", "Content Writer", "Test", "Queued")
        answers, naps = [], []
        class Stop(Exception):
            pass
        def google(rows, report, mail=None):
            answers.append(rows)
            return (len(answers) > 1, "FAILED: down")
        def nap(seconds):
            if len(answers) == 1:
                self.assertEqual((seconds, "waiting" in staff.sheet["state"]), (60, True))
                store.record("T1", "Content Writer", "Test", "Completed", finished=store.now())
            naps.append(seconds)
            if len(answers) == 2 or len(naps) > 5:
                raise Stop
        staff.send_to_google, staff.time = google, type("Clock", (), {"sleep": staticmethod(nap), "time": staticmethod(time.time)})
        store.run("UPDATE ledger SET synced=1 WHERE ref!=?", store.PREFIX + "-T1")
        try:
            staff.sync_sheet()
        except Stop:
            pass
        staff.time = time
        self.assertEqual([(len(a), a[0][6], len(a[0])) for a in answers], [(1, "Queued", 9), (1, "Completed", 9)])


if __name__ == "__main__":
    unittest.main()
