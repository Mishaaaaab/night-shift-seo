"""Security of the agency: encryption, sign-in codes, roles, audit log, backups, privacy. Runs on its own port and data folder."""
import base64
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

os.environ.setdefault("AGENCY_DATA", tempfile.mkdtemp(prefix="agency-test-"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "agency"))
import guard
import office
import server
import staff
import store
import vault

BASE = "http://127.0.0.1:8792"


def call(path, data=None, cookie="", **headers):
    """Returns status, body and headers. The session cookie is under "cookie"."""
    r = urllib.request.Request(BASE + path, data=None if data is None else json.dumps(data).encode(),
                               headers={"Cookie": cookie, "Origin": "http://localhost:8792", "Host": "localhost:8792", **headers})
    try:
        a = urllib.request.urlopen(r)
    except urllib.error.HTTPError as e:
        a = e
    with a:
        raw, kind = a.read(), a.headers.get("Content-Type", "")
        return a.status, json.loads(raw) if "json" in kind else raw, {**{k.lower(): v for k, v in a.headers.items()}, "cookie": (a.headers.get("Set-Cookie") or "").split(";")[0]}


def login(email, password):
    return call("/api/login", {"email": email, "password": password})


def code(user_id, shift=0):
    return guard.totp(store.one("SELECT mfa_secret FROM users WHERE id=?", user_id)["mfa_secret"], int(time.time()) // 30 + shift)


class Security(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = server.HOSTS, server.ORIGINS, staff.welcome, staff.answer
        server.HOSTS, server.ORIGINS = {"localhost:8792"}, {"http://localhost:8792"}
        staff.welcome = staff.answer = lambda *a: None
        store.seed()
        cls.server = server.ThreadingHTTPServer(("127.0.0.1", 8792), server.Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        for name in ("eva", "leo"):
            if not store.one("SELECT id FROM users WHERE email=?", name + "@s.test"):
                store.add_client(name + " Ltd", "", "", "midnight", name, name + "@s.test", name + "-password")
        store.insert("users", name="Second Boss", email="boss2@s.test", password=store.hash_password("boss2-password"), role="admin")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        server.HOSTS, server.ORIGINS, staff.welcome, staff.answer = cls.before

    def setUp(self):
        server.tries.clear()

    def user(self, name):
        return store.one("SELECT * FROM users WHERE email=?", name + "@s.test")

    def enter(self, name):
        return login(name + "@s.test", name + "-password")[2]["cookie"]

    def test_totp_matches_the_standard(self):
        secret = base64.b32encode(b"12345678901234567890").decode()  # test values from RFC 6238
        self.assertEqual([guard.totp(secret, t // 30) for t in (59, 1111111109, 1234567890, 20000000000)], ["287082", "081804", "005924", "353130"])

    @unittest.skipUnless(vault.ready, "needs the cryptography package")
    def test_personal_data_is_encrypted_in_the_file(self):
        eva = self.enter("eva")
        self.assertEqual(call("/api/send", {"desk": "client", "text": "Secret launch on Friday"}, eva)[0], 200)
        raw = sqlite3.connect(store.DATA / "agency.db")
        stored = raw.execute("SELECT text FROM messages ORDER BY id DESC LIMIT 1").fetchone()[0]
        raw.close()
        self.assertTrue(stored.startswith(vault.MARK))
        self.assertNotIn(b"Secret launch on Friday", (store.DATA / "agency.db").read_bytes())
        self.assertEqual(call("/api/portal", cookie=eva)[1]["chats"]["client"][-1]["text"], "Secret launch on Friday")
        self.assertNotEqual(vault.seal("same"), vault.seal("same"))
        damaged = stored[:-6] + ("AAAAAA" if stored[-6:] != "AAAAAA" else "BBBBBB")
        self.assertEqual(vault.unseal(damaged), "[cannot be decrypted]")

    @unittest.skipUnless(vault.ready, "needs the cryptography package")
    def test_key_rotation_and_wrong_key(self):
        old = dict(vault.keys)
        sealed, fresh = vault.seal("text"), base64.b64decode(vault.new_key())
        try:
            vault.keys.clear()
            vault.keys["newnewne"] = fresh
            self.assertRaises(ValueError, vault.unseal, sealed, True)
            before = store.DATA.joinpath("agency.db").read_bytes()
            self.assertRaises(SystemExit, store.protect, store.db)
            self.assertEqual(before, store.DATA.joinpath("agency.db").read_bytes())
            vault.keys.update(old)
            store.protect(store.db)
            names = {r[0].split(":")[1] for r in store.db.execute("SELECT text FROM messages")}
            self.assertEqual(names, {"newnewne"})
        finally:
            vault.keys.clear()
            vault.keys.update({**old, "newnewne": fresh})
            store.protect(store.db)
            vault.keys.pop("newnewne")

    def test_second_step(self):
        leo, me = self.enter("leo"), self.user("leo")["id"]
        self.assertEqual(call("/api/mfa", {"action": "start", "password": "wrong"}, leo)[0], 400)
        setup = call("/api/mfa", {"action": "start", "password": "leo-password"}, leo)[1]
        self.assertEqual(setup["key"].replace(" ", ""), store.one("SELECT mfa_secret FROM users WHERE id=?", me)["mfa_secret"])
        self.assertTrue(login("leo@s.test", "leo-password")[2]["cookie"], "before the first right code the password is enough")
        self.assertEqual(call("/api/mfa", {"action": "on", "code": "000000"}, leo)[0], 400)
        on = call("/api/mfa", {"action": "on", "code": code(me, -1)}, leo)
        self.assertEqual(len(on[1]["codes"]), 8)
        self.assertEqual(call("/api/portal", cookie=leo)[0], 401)

        first = login("leo@s.test", "leo-password")
        self.assertEqual((first[0], list(first[1]), first[2]["cookie"]), (200, ["mfa"], ""))
        ticket, good = first[1]["mfa"], code(me)
        self.assertEqual(call("/api/login-code", {"ticket": ticket[:-1] + ("0" if ticket[-1] != "0" else "1"), "code": good})[0], 410)
        done = call("/api/login-code", {"ticket": ticket, "code": good})
        self.assertEqual((done[0], call("/api/portal", cookie=done[2]["cookie"])[0]), (200, 200))
        self.assertEqual(call("/api/login-code", {"ticket": ticket, "code": good})[0], 400, "a code works once")
        spare = on[1]["codes"][0]
        self.assertEqual([call("/api/login-code", {"ticket": ticket, "code": spare})[0] for _ in range(2)], [200, 400])
        self.assertEqual([call("/api/login-code", {"ticket": ticket, "code": "111111"})[0] for _ in range(4)], [400, 400, 429, 429])
        self.assertEqual(call("/api/login-code", {"ticket": ticket, "code": on[1]["codes"][1]})[0], 429)
        self.assertIsNone(vault.open_ticket("sign-in", vault.ticket("sign-in", [me], -1)))
        self.assertIsNone(vault.open_ticket("sign-in", vault.ticket("other", [me], 60)))
        server.tries.clear()
        boss = self.enter("boss2")
        self.assertEqual(call("/api/admin/user", {"action": "mfa-off", "id": me}, boss)[0], 200)
        self.assertTrue(login("leo@s.test", "leo-password")[2]["cookie"])

    def test_wrong_passwords_are_blocked(self):
        self.assertEqual([login("eva@s.test", "no")[0] for _ in range(11)], [401] * 10 + [429])
        self.assertEqual(login("eva@s.test", "eva-password")[0], 429)
        last = store.one("SELECT * FROM audit WHERE action='Sign-in blocked' ORDER BY id DESC")
        self.assertEqual(last["level"], "alert")
        self.assertNotIn("eva@s.test", json.dumps(last))

    def test_one_address_cannot_try_many_accounts(self):
        self.assertEqual([login(f"person{i}@s.test", "no")[0] for i in range(31)], [401] * 30 + [429])

    def test_daily_report_is_completed_only_when_the_email_left(self):
        def send(answer):
            staff.send_to_google = lambda *a: answer
            before = len(store.rows("SELECT id FROM mails WHERE status!='Sending'"))
            office.send_report()
            for _ in range(100):
                if len(store.rows("SELECT id FROM mails WHERE status!='Sending'")) > before: break
                time.sleep(0.05)
            time.sleep(0.1)
            return store.one("SELECT status, finished FROM ledger WHERE task='Daily report by email'")
        old = staff.send_to_google, store.SANDBOX, office.REPORT_HOUR
        store.SANDBOX, office.REPORT_HOUR = "", 0
        store.run("DELETE FROM mails WHERE subject LIKE 'Agency report%'")  # another test may have sent one today
        try:
            self.assertTrue(office.report_due())
            self.assertEqual(dict(send((False, "FAILED: no connection"))), {"status": "Blocked", "finished": ""})
            self.assertFalse(office.report_due())  # not again at once
            store.run("UPDATE mails SET created=? WHERE subject LIKE 'Agency report%'", store.now()[:10] + " 00:00:01")
            self.assertTrue(office.report_due())
            self.assertEqual(send((True, "ok"))["status"], "Completed")
            self.assertFalse(office.report_due())
        finally:
            staff.send_to_google, store.SANDBOX, office.REPORT_HOUR = old

    def test_roles(self):
        eva, leo, boss = self.enter("eva"), self.enter("leo"), self.enter("boss2")
        for path, (role, _) in {**server.GET, **server.POST}.items():
            data = {} if path in server.POST else None
            if role:
                self.assertEqual(call(path, data)[0], 401, path + " without signing in")
            if role == "admin":
                self.assertEqual(call(path, data, eva)[0], 401, path + " as a client")
            if role == "client":
                self.assertEqual(call(path, data, boss)[0], 401, path + " as the Boss")
        for name in ("tasks", "leads", "proposals", "team"):
            self.assertEqual(call(f"/api/admin/export/{name}.csv", cookie=eva)[0], 401)
        self.assertIn("Access denied", [e["action"] for e in store.rows("SELECT action FROM audit")])
        his = self.user("leo")["client_id"]
        post = store.insert("posts", client_id=his, network="LinkedIn", text="x", image="", status="draft", day="", created=store.now(), updated=store.now())
        offer = store.insert("proposals", client_id=his, lead_id=0, plan="candle", title="For Leo only", price=1, content="x", status="Sent", created=store.now(), updated=store.now())
        self.assertEqual(call("/api/post", {"id": post, "decision": "approve"}, eva)[0], 400)
        self.assertEqual(call("/api/proposal", {"id": offer, "accept": True}, eva)[0], 400)
        self.assertNotIn("For Leo only", json.dumps(call("/api/portal", cookie=eva)[1]))
        self.assertIn("For Leo only", json.dumps(call("/api/portal", cookie=leo)[1]))
        self.assertNotIn("For Leo only", json.dumps(call("/api/my-data", cookie=eva)[1]))

    def test_client_without_an_account_is_in_the_panel(self):
        boss, new = self.enter("boss2"), store.insert("clients", company="No Account Ltd", website="", about="", plan="candle", notify=1, created=store.now())
        seen = lambda: [c["contact"] for c in call("/api/admin", cookie=boss)[1]["clients"] if c["id"] == new]
        self.assertEqual(seen(), [None])
        staff.work_ready({"id": 0, "client_id": new, "title": "x"})  # nobody to write to, and no error
        for name in ("First", "Second"):
            self.assertEqual(call("/api/admin/user", {"action": "add", "name": name, "email": name.lower() + "@n.test", "password": "long-enough", "role": "client", "client": new}, boss)[0], 200)
        self.assertEqual(seen(), ["First"])  # two accounts, still one client

    def test_forged_and_broken_requests(self):
        eva = self.enter("eva")
        self.assertEqual(call("/api/send", {"desk": "client", "text": "x"}, eva, Origin="https://evil.example")[0], 403)
        self.assertEqual(call("/", Host="evil.example")[0], 403)
        for bad in ("' OR 1=1 --", "eva@s.test' --", '" OR ""="'):
            self.assertEqual(login(bad, bad)[0], 401)
        for path in ("/../store.py", "/..%2fstore.py", "/data/agency.db", "/.env", "/seed.json"):
            self.assertEqual(call(path)[0], 404, path)
        wrong = call("/api/send", {"desk": ["client"], "text": {"a": 1}}, eva)
        self.assertNotIn("Traceback", json.dumps(wrong[1]))

    def test_headers_and_cookie(self):
        _, _, found = call("/")
        for name in ("content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy", "permissions-policy", "cross-origin-opener-policy"):
            self.assertIn(name, found)
        self.assertNotIn("unsafe", found["content-security-policy"])
        cookie = login("eva@s.test", "eva-password")[2]["set-cookie"]
        self.assertTrue("HttpOnly" in cookie and "SameSite=Strict" in cookie)

    def test_session_ends_without_activity(self):
        eva = self.enter("eva")
        store.run("UPDATE sessions SET seen=? WHERE token=?", "2020-01-01 00:00:00", store.digest(eva.split("=")[1]))
        self.assertEqual(call("/api/portal", cookie=eva)[0], 401)
        eva = self.enter("eva")
        key, early = store.digest(eva.split("=")[1]), time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 600))
        seen = lambda: store.one("SELECT seen FROM sessions WHERE token=?", key)["seen"]
        store.run("UPDATE sessions SET seen=? WHERE token=?", early, key)
        call("/api/portal", cookie=eva)
        self.assertEqual(seen(), early, "an open page alone does not keep the session")
        call("/api/portal", cookie=eva, **{"X-Active": "1"})
        self.assertGreater(seen(), early)

    def test_audit_log_shows_changes(self):
        boss = self.enter("boss2")
        call("/api/admin/chat", {"agent": "nobody", "text": "x"}, boss)
        call("/api/admin/user", {"action": "add", "name": "N", "email": "n@s.test", "password": "never-in-the-log", "role": "admin"}, boss)
        last = store.one("SELECT * FROM audit ORDER BY id DESC")
        self.assertEqual((last["action"], last["role"], last["detail"]), ("Account changed by the Boss", "admin", "action: add, role: admin"))
        self.assertNotIn("never-in-the-log", json.dumps(store.rows("SELECT * FROM audit")))
        self.assertIsNone(guard.broken())
        for i in range(5):
            guard.note("Test", str(i))
        row = store.one("SELECT * FROM audit ORDER BY id DESC LIMIT 1 OFFSET 2")
        store.run("UPDATE audit SET detail='changed' WHERE id=?", row["id"])
        self.assertEqual(guard.broken(), row["id"])
        store.run("UPDATE audit SET detail=? WHERE id=?", row["detail"], row["id"])
        self.assertIsNone(guard.broken())
        store.run("DELETE FROM audit WHERE id=?", row["id"])
        self.assertIsNotNone(guard.broken())
        store.insert("audit", **row)
        self.assertIsNone(guard.broken())

    @unittest.skipUnless(vault.ready, "needs the cryptography package")
    def test_backup_and_restore(self):
        client = self.user("leo")["client_id"]
        path = guard.backup()
        self.assertNotIn(b"SQLite format", path.read_bytes())
        self.assertNotIn(b"leo@s.test", path.read_bytes())
        store.run("UPDATE clients SET company='Lost' WHERE id=?", client)
        guard.restore(path)
        self.assertEqual(store.one("SELECT company FROM clients WHERE id=?", client)["company"], "leo Ltd")
        data = bytearray(path.read_bytes())
        data[100] ^= 1
        path.write_bytes(data)
        self.assertRaises(ValueError, guard.open_backup, path)
        path.unlink()

    def test_right_to_a_copy_and_to_be_forgotten(self):
        store.add_client("Gone Ltd", "", "", "midnight", "Gia", "gone@s.test", "gone-password")
        gia, client = self.enter("gone"), self.user("gone")["client_id"]
        lead = store.insert("leads", name="Gia", company="Gone Ltd", email="gone@s.test", client_id=client, created=store.now(), updated=store.now())
        status, copy, found = call("/api/my-data", cookie=gia)
        self.assertEqual((status, copy["account"]["email"], copy["requests"][0]["name"]), (200, "gone@s.test", "Gia"))
        self.assertNotIn("scrypt", json.dumps(copy))
        self.assertEqual(call("/api/forget-me", {"password": "no"}, gia)[0], 400)
        self.assertEqual(call("/api/forget-me", {"password": "gone-password"}, gia)[0], 200)
        self.assertIsNone(store.one("SELECT id FROM leads WHERE id=?", lead))
        for table in ("users", "messages", "tasks", "posts", "proposals"):
            self.assertEqual(store.rows(f"SELECT * FROM {table} WHERE client_id=?", client), [])

    def test_old_leads_go(self):
        old = store.insert("leads", name="Old", company="Old", created="2020-01-01 00:00:00", updated="2020-01-01 00:00:00")
        new = store.insert("leads", name="New", company="New", created=store.now(), updated=store.now())
        guard.clean()
        self.assertIsNone(store.one("SELECT id FROM leads WHERE id=?", old))
        self.assertIsNotNone(store.one("SELECT id FROM leads WHERE id=?", new))
        self.assertIsNone(guard.broken())


if __name__ == "__main__":
    unittest.main()
