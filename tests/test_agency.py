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
import server
import staff
import store


class Agency(unittest.TestCase):
    def test_whole_path_of_a_client(self):
        def ok(name, condition):
            with self.subTest(name):
                self.assertTrue(condition)
        mode={"m":"ok"}; sent=[]
        staff.send_to_google=lambda *a:(sent.append(a),(True,""))[1]
        def fake(agent,prompt,schema=None):
            time.sleep(.3)
            if mode["m"]=="crash": raise RuntimeError("stub is down")
            p=(schema or {}).get("properties",{})
            if "tasks" in p: return {"reply":"On it","needs_human":"invoice" in prompt.split("Chat so far")[1],"tasks":[{"title":f"Job {i}","brief":"Do it","agent":"content-writer"} for i in range(5)]}
            if "posts" in p: return {"reply":"Drafts","needs_human":False,"posts":[{"network":"Instagram","text":f"p{i}","image":"x","day":str(date.today())} for i in range(30)]}
            if "status" in p: return {"status":"Done","note":"fine"}
            return "# Result\n<script>alert(1)</script>"
        staff.ask_claude=fake; staff.audit=lambda *a,**k:{"pages":[],"site_score":70,"issue_count":4}
        store.seed(); staff.recover()
        s=server.ThreadingHTTPServer(("127.0.0.1",8791),server.Handler); threading.Thread(target=s.serve_forever,daemon=True).start()
        def call(path,data=None,cookie="",origin="http://localhost:8791",host=None):
            r=urllib.request.Request("http://127.0.0.1:8791"+path,data=None if data is None else json.dumps(data).encode(),headers={"Cookie":cookie,"Origin":origin,**({"Host":host} if host else {})})
            try:
                with urllib.request.urlopen(r) as a: return a.status,json.loads(a.read() or b"null") if "/api" in path else a.url,(a.headers.get("Set-Cookie") or "").split(";")[0]
            except urllib.error.HTTPError as e: return e.code,json.loads(e.read()),""
        def login(e,p): return call("/api/login",{"email":e,"password":p})[2]
        def settle():
            for _ in range(60):
                time.sleep(.1)
                if not staff.typing and not store.one("select 1 from tasks where status='running'"): return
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
        ok("nothing sent to Google",not sent); ok("ledger in sandbox",(store.DATA/"ledger.csv").exists())
        s.shutdown()
        s.server_close()


if __name__ == "__main__":
    unittest.main()
