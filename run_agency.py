"""Runs the eight agents listed in .installed.json and logs their work.

  python run_agency.py                         full daily run
  python run_agency.py --only client-manager   one agent, without logging
  python run_agency.py --no-send               full run, nothing sent to Google
"""
import argparse
import csv
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime

from site_audit import audit

ROOT = pathlib.Path(__file__).resolve().parent
COLUMNS = ["Task ID", "Timestamp", "Assigned By", "Agent Name", "Task Description", "Priority", "Status", "Output / Result Link", "Completion Time"]
STATUSES = ["Done", "Needs review", "Failed"]
LEDGER_STATUS = {"Done": "Completed", "Needs review": "To Approve", "Failed": "Blocked"}
REPORTS = "https://github.com/Mishaaaaab/night-shift-seo/blob/main/reports"
TIMEOUT = 900


def load_env():
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ask_claude(agent, prompt, schema=None):
    """Runs one agent in Claude Code. It gets only the tools named in .installed.json."""
    program = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    if not program:
        raise RuntimeError("Claude Code is not installed. See README.md, step 1.")
    who = ["--system-prompt", agent["system"], "--model", "sonnet"] if "system" in agent else ["--agent", agent["name"]]
    command = [program, "-p", *who, "--output-format", "json",
               "--no-session-persistence", "--strict-mcp-config", "--tools", ",".join(agent["tools"])]
    if agent["tools"]:
        command += ["--allowedTools", ",".join(agent["tools"])]
    if schema:
        command += ["--json-schema", json.dumps(schema)]
    done = subprocess.run(command, input=prompt, cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)
    try:
        answer = json.loads(done.stdout)
    except json.JSONDecodeError:
        raise RuntimeError((done.stderr or done.stdout or "no output").strip()[:300])
    if done.returncode or answer.get("is_error"):
        raise RuntimeError(str(answer.get("result") or done.stderr or "unknown error").strip()[:300])
    output = answer.get("structured_output") if schema else (answer.get("result") or "").strip()
    if not output:
        raise RuntimeError("The agent returned an empty answer")
    return output


def build_prompt(agent, client, material):
    parts = [f"Date: {now()[:10]}", f"Client brief: {json.dumps(client)}", f"Your task: {agent['task']}."]
    for name in agent["inputs"]:
        parts.append(f'<material name="{name}">\n{material.get(name, "Not available today.")}\n</material>')
    return "\n\n".join(parts)


def review(manager, agents, client, material, failed):
    """The Project Manager audits the others. Returns statuses, notes and the bulletin."""
    names = [a["name"] for a in agents]
    schema = {
        "type": "object", "required": ["reviews", "bulletin"],
        "properties": {
            "bulletin": {"type": "string"},
            "reviews": {"type": "array", "items": {
                "type": "object", "required": ["agent", "status", "note"],
                "properties": {"agent": {"type": "string", "enum": names},
                               "status": {"type": "string", "enum": STATUSES},
                               "note": {"type": "string"}}}}}}
    tasks = "\n\n".join(
        f"<instructions agent=\"{a['name']}\" inputs=\"{', '.join(a['inputs'])}\" "
        f"report_words=\"{len(material.get(a['name'], '').split())}\">\n"
        f"{(ROOT / a['file']).read_text(encoding='utf-8')}\n</instructions>" for a in agents)
    errors = "\n".join(f"- {n}: {e}" for n, e in failed.items()) or "none"
    prompt = (build_prompt({**manager, "inputs": ["site_audit", "inbox", "leads", *names]}, client, material)
              + f"\n\nInstructions of the seven agents:\n{tasks}\n\nAgents that crashed:\n{errors}")
    answer = ask_claude(manager, prompt, schema)
    found = {r["agent"]: (r["status"], r["note"]) for r in answer["reviews"]}
    reviews = {n: found.get(n, ("Needs review", "The Project Manager did not review this report")) for n in names}
    reviews.update({n: ("Failed", e) for n, e in failed.items()})  # a crash is never "Done"
    return reviews, answer["bulletin"].strip()


def next_number(day, path=ROOT / "ledger.csv"):
    """Several runs on one day continue the numbers."""
    if not path.exists():
        return 1
    with path.open(encoding="utf-8") as f:
        return 1 + sum(r[0].startswith(f"D{day.replace('-', '')}-") for r in csv.reader(f) if r)


def write_ledger(rows, path=ROOT / "ledger.csv"):
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(COLUMNS)
        writer.writerows(rows)


def send_to_google(rows, bulletin, mail=None):
    """Sends ledger rows for the Sheet, or one email: {"to": address or "owner", "subject": ..., "text": ..., "html": ...}."""
    url, token = os.environ.get("GOOGLE_WEBHOOK_URL"), os.environ.get("GOOGLE_WEBHOOK_TOKEN")
    if not url or not token:
        return False, "not sent, because .env has no Google settings (README.md, step 3)"
    body = json.dumps({"token": token, "tasks": rows, "bulletin": bulletin, **({"mail": mail} if mail else {})}).encode()
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:  # nosec B310 - the address comes from the owner's own settings
            answer = json.loads(r.read())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        return False, f"FAILED: {type(e).__name__}. Check the web app address and its access setting"
    if "4 columns" in str(answer.get("error")):
        return False, "FAILED: the Google script is old. Paste the new google/Code.gs (README.md, step 3)"
    return (True, "email sent" if mail else f"{answer['saved']} rows saved") if answer.get("ok") else (False, f"FAILED: {answer.get('error')}")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    load_env()
    registry = json.loads((ROOT / ".installed.json").read_text(encoding="utf-8"))
    agents, manager = registry["agents"][:-1], registry["agents"][-1]
    parser = argparse.ArgumentParser(description=f"{registry['agency']}: daily run")
    parser.add_argument("--only", choices=[a["name"] for a in agents], help="run one agent, without logging")
    parser.add_argument("--no-send", action="store_true", help="do not send anything to Google")
    args = parser.parse_args()

    folder = ROOT / "reports" / now()[:10]
    folder.mkdir(parents=True, exist_ok=True)
    print(f"{registry['agency']} | client: {registry['client']['name']}\n")

    crawl = audit(os.environ.get("SITE_URL", ""))
    (folder / "site_audit.json").write_text(json.dumps(crawl, indent=2), encoding="utf-8")
    print(f"Crawl: {len(crawl['pages'])} pages, {crawl['issue_count']} issues, score {crawl['site_score']}/100\n")
    material = {"site_audit": json.dumps(crawl, indent=1),
                "inbox": (ROOT / "data/inbox.json").read_text(encoding="utf-8"),
                "leads": (ROOT / "data/leads.csv").read_text(encoding="utf-8")}
    if args.only:  # reuse today's reports of the other agents
        for a in agents:
            if (folder / a["output"]).exists():
                material[a["name"]] = (folder / a["output"]).read_text(encoding="utf-8")
        agents = [a for a in agents if a["name"] == args.only]

    failed, started, finished = {}, {}, {}
    for number, agent in enumerate(agents, 1):
        print(f"[{number}/{len(registry['agents'])}] {agent['title']}: {agent['task']} ...")
        started[agent["name"]] = now()
        try:
            report = ask_claude(agent, build_prompt(agent, registry["client"], material))
            (folder / agent["output"]).write_text(report + "\n", encoding="utf-8")
            material[agent["name"]] = report
            print(f"      saved reports/{folder.name}/{agent['output']}")
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            failed[agent["name"]] = f"{type(e).__name__}: {e}" if not isinstance(e, RuntimeError) else str(e)
            print(f"      FAILED: {failed[agent['name']]}")
        finished[agent["name"]] = now()
    if args.only:
        return 1 if failed else 0

    print(f"[8/8] {manager['title']}: {manager['task']} ...")
    started[manager["name"]] = now()
    try:
        reviews, bulletin = review(manager, agents, registry["client"], material, failed)
        manager_status = "Done"
    except (RuntimeError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as e:
        print(f"      FAILED: {e}")
        reviews = {a["name"]: ("Failed", failed[a["name"]]) if a["name"] in failed
                   else ("Needs review", "Not audited") for a in agents}
        bulletin = "The Project Manager could not finish the audit today. Please check the reports by hand."
        manager_status = "Failed"

    finished[manager["name"]] = now()
    results = {**{a["name"]: reviews[a["name"]][0] for a in agents}, manager["name"]: manager_status}
    number = next_number(folder.name)
    rows = []
    for i, a in enumerate([*agents, manager]):
        status = LEDGER_STATUS[results[a["name"]]]
        rows.append([f"D{folder.name.replace('-', '')}-{number + i:02}", started[a["name"]], "Daily run", a["title"], a["task"], "Normal", status,
                     f"{REPORTS}/{folder.name}/{a['output']}", finished[a["name"]] if status == "Completed" else ""])
    lines = [f"# Daily report, {folder.name}", "", bulletin, "", "| Agent | Status | Note |", "|---|---|---|"]
    lines += [f"| {a['title']} | {reviews[a['name']][0]} | {reviews[a['name']][1].replace('|', '/')} |" for a in agents]
    (folder / manager["output"]).write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_ledger(rows)

    print("\n" + "\n".join(f"  {r[0]}  {r[6]:<13}{r[3]}" for r in rows))
    print(f"\nLedger: {len(rows)} rows added to ledger.csv")
    sent, message = (False, "skipped (--no-send)") if args.no_send else send_to_google(rows, bulletin)
    print(f"Google Sheet: {message}")
    return 1 if failed or manager_status == "Failed" or message.startswith("FAILED") else 0


if __name__ == "__main__":
    sys.exit(main())
