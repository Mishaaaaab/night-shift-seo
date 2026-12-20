# Night Shift SEO

An SEO agency staffed by eight AI agents. Seven do the work, the Project Manager audits them, logs a Google Sheet and sends a daily email. The plan is in [AGENCY_PLAN.md](AGENCY_PLAN.md).

## The agency

```powershell
python agency/server.py
```

Then open http://localhost:8700. The sign-in page has two demo accounts: the agency owner and a client.

| Part | What it does |
|---|---|
| Website | Services, five plans from €19 to €990, the team, the latest shift, a free site check and a form to ask for an offer |
| Client portal | Chats with the Client Manager and the Social Media Manager, work in progress, finished results with a rating from 1 to 5, a calendar of posts to approve, a monthly report with the site score over time, proposals to accept or decline, plan, account |
| Admin panel: work | A task board with priorities, deadlines and filters, a card for each of the eight employees, a desk for each manager's chats, clients, posts. A person can take over any chat |
| Admin panel: team chat | The owner talks to the Project Manager and to every employee. They answer from the database and create tasks from the chat |
| Admin panel: sales | Leads with a score and a history, the pipeline, follow-ups, proposals from draft to accepted |
| Admin panel: office | Reports with charts, CSV and PDF, accounts, the ledger, emails |

A request travels like this: the client writes in the chat, a manager creates a task, a specialist does it, the Project Manager checks it, and a person approves it.

A task is Queued, In Progress, To Approve, Blocked or Completed. Two employees work at the same time, the most urgent task goes first. A task is blocked when a fact or a decision is missing, the note says which one, and the answer of the owner starts it again. Every task, post, lead score and proposal has one row in the ledger of nine columns. When its status changes, the same row changes in the Google Sheet. If Google is down, the rows wait and leave later. The sheet names clients and leads by number only.

A lead comes from the form on the website, from a web search by the Lead Researcher or from the owner. The Outbound Strategist scores it and writes a proposal, the price comes from the catalog. The owner edits, approves and sends it. It goes to the client's portal, and by email only if the person agreed to get emails. An accepted proposal changes the plan of the client.

A new client gets a first look at their website in the chat right away, and from the Lantern plan up a full audit. While the server runs, it checks every client's site once a day for the score chart.

Emails go out through `google/Code.gs`: to the client when work is approved, if they switched it on, and to you when a client signs up, a lead arrives or somebody needs a person. The online version also sends the daily report at 19:00: completed, in progress, blocked, and the numbers of every employee. On your computer, send it with the button in Reports. If you set up the Google Sheet before this version, paste the new `google/Code.gs` into Apps Script, run `setup` once more, then choose Deploy > Manage deployments > Edit > New version. The rows go to a new tab, "Task Ledger", the old tab stays as it is.

Started like this, the server runs on this computer only. No payment is taken. The employees answer through Claude Code and use your Claude plan, at most 80 calls a day (`AGENCY_MAX_AI_CALLS`). Posts are not published automatically. Everything is stored in `agency/data/`, the encryption key too; delete that folder to start the demo again.

The demo client, Night Heron Coffee, is fictional. The inbox and leads in `data/` are sample data.

### Put it online

The public version answers visitors through the Claude API, not through your Claude plan. You need:

- an API key with credit from the [Claude Console](https://platform.claude.com). Set a spend limit there
- a demo password of at least 10 characters. It opens both demo accounts, the admin panel included, so give it only to people you trust

**Oracle Cloud, free server that keeps the data**

1. Create a server: Ubuntu 24.04, a shape marked "Always Free", a public IP address. Save the SSH key.
2. In Networking > your network > Security Lists add ingress rules for TCP ports 80 and 443 from `0.0.0.0/0`.
3. Connect with `ssh -i your-key ubuntu@ADDRESS` and run:

```bash
git clone https://github.com/Mishaaaaab/night-shift-seo.git
bash night-shift-seo/deploy/oracle.sh
```

The script asks for the key and the password, makes the key for the encrypted data, sets up https and prints the address of the site. Run it again to update the site. `bash night-shift-seo/deploy/set-key.sh` replaces the API key, `bash night-shift-seo/deploy/set-google.sh` connects the Google Sheet and the emails.

**Render, simpler, for a short demo**

On [render.com](https://render.com) choose New > Blueprint, pick this repository and enter the key and the password. The free plan sleeps after 15 minutes without visitors, then needs about a minute to wake up, and forgets new clients and chats.

| Setting | Meaning |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key |
| `AGENCY_DEMO_PASSWORD` | Password of the two demo accounts |
| `AGENCY_DATA_KEY` | Key for the encrypted data, made by the script. Keep a copy in a password manager: without it the database and the backups cannot be read |
| `AGENCY_HOST` | Public address without `https://`. Render sets its own |
| `AGENCY_MAX_AI_CALLS` | AI calls a day for everyone together. One client gets at most half |
| `AGENCY_MODEL` | Claude model, `claude-opus-5-5` if not set. `claude-sonnet-5-5` costs half as much |

## Security

| Part | How it works | Where |
|---|---|---|
| Passwords | scrypt with a salt for every account. 10 wrong passwords for one account, or 30 from one address, close the door for 15 minutes | `store.py`, `server.py` |
| Second sign-in step | A code from an authenticator app (TOTP, RFC 6238) and eight recovery codes. Every account switches it on by itself, on the Security or Account page | `guard.py` |
| Sessions | Random token, only its SHA-256 hash is stored. Cookie: HttpOnly, Secure, SameSite=Strict. Ends after 60 minutes without activity, or 7 days | `store.py` |
| Data at rest | AES-256-GCM for chat messages, lead contacts, notes, proposals, email addresses in the mail log and the keys of the second step | `vault.py` |
| Data on the way | https with a Let's Encrypt certificate, HSTS | `deploy/oracle.sh`, `server.py` |
| Roles | Every request is checked on the server. A client gets only rows with their own number | `server.py` |
| Audit log | Sign-ins, tasks, chats, decisions, exports, AI calls. Every entry is signed with HMAC-SHA256 together with the one before it, so a changed entry shows | `guard.py` |
| Backups | One encrypted copy a night, 14 are kept | `guard.py`, `deploy/guard.sh` |
| Privacy | Notice at `/privacy`, a copy of own data, deletion of the account, old data deleted by itself | `server.py`, `guard.py` |
| AI employees | Only the Lead Researcher has tools, and only web search and page reading. Nothing reaches a client or a lead before a person approves it, except the chat | `.installed.json`, `staff.py` |

What stays readable in the database file: account emails (needed to find the account at sign-in), company names, task texts and posts. The backups are encrypted as a whole.

To change the data key on the server, put a new one in front of the old one in `/etc/night-shift.env`, with a comma between them, and restart. Everything is encrypted again with the first key. Remove the old key after the backups made with it are gone.

```bash
bash night-shift-seo/deploy/guard.sh list            # encrypted copies
bash night-shift-seo/deploy/guard.sh restore NAME    # puts one back, the present state is saved first
bash night-shift-seo/deploy/guard.sh mfa-off EMAIL   # for an owner who lost the phone and the recovery codes
```

GitHub runs the tests, a scan of the code (bandit), of the packages (pip-audit) and of the whole history for secrets (gitleaks) after every push.

On your own computer encryption and the QR code need two packages: `pip install cryptography segno`. Without them the site works, and the Security page says that the data is not encrypted.

## Why we use our own employees

We compared our agency with the open source [ai-employees](https://github.com/markfulton/ai-employees) kits. The idea is the same: one AI employee per business role, and one of them watches the others. The kits are free to download, but expensive to run through the Claude API, which a public website needs. So we decided to use our own eight lighter employees.

| | ai-employees, figures from [their cost page](https://github.com/markfulton/ai-employees/blob/main/docs/COST.md) | Night Shift SEO, our measurement |
|---|---|---|
| One job | $3.35 to $7.50 for an average run of the GTM Engineer | about $0.03 for a chat reply, $0.08 for a task checked by the Project Manager |
| A day | about $19 to $27 for one employee | about $2 for the whole agency at its limit of 60 AI calls |

Their runs do more: they work through long instructions and a browser. Their figures are for Claude Opus 5. Ours come from four calls to Claude Opus 5.5 on 19 December 2026 at list price, and research with web search costs more. On a Claude subscription neither costs extra, but both use up the plan's limits.

`.installed.json` lists our own eight employees. It was not made by the ai-employees installer, and none of its kits are included.

## Before and after

The cafe's first website had deliberate SEO mistakes. The agents found them and wrote fixes. A person asked for the fixes, and Claude Code applied them.

| | Before | After |
|---|---|---|
| Score from our own crawler | 61 / 100 | 100 / 100 |
| Issues | 27 | 0 |
| Pages | 5 | 7 |
| Files | `tests/original-site/` | `docs/` ([live](https://mishaaaaab.github.io/night-shift-seo/)) |

The score counts the 14 page checks in `site_audit.py`. It is not a Google score and does not predict rankings.

## How it works

```
site_audit.py ──> 7 agents ──> Project Manager ──> ledger.csv ──> Google Sheet ──> daily email
  (crawler)      (reports/)      (audits them)                     (google/Code.gs)
```

| File | Purpose |
|---|---|
| `.installed.json` | Registry of the installed agents: order, inputs, tools, output file |
| `.claude/agents/` | Instructions for each agent |
| `site_audit.py` | Crawls the site and scores every page |
| `run_agency.py` | Runs the agents and logs the results |
| `google/Code.gs` | Receives the rows and sends the email |
| `agency/` | Website, client portal and admin panel: `server.py`, `staff.py` (AI employees), `office.py` (team chat, reports), `sales.py` (leads and proposals), `store.py` (database), `vault.py` (cryptography), `guard.py` (audit log, sign-in codes, backups), `catalog.json` (plans and services) |
| `reports/` | One folder per day, plus the reports from before the fixes |

## Setup

You need Python 3.10 or newer. The version on your computer runs without pip packages, only encryption needs two (see Security).

**1. Claude Code.** Install it in PowerShell, open a new window, run `claude` and sign in.

```powershell
irm https://claude.ai/install.ps1 | iex
```

**2. Website.** Push this repository to GitHub. In Settings > Pages choose "Deploy from a branch", branch `main`, folder `/docs`.

**3. Google Sheet and email.**

1. Create an empty Google Sheet and open Extensions > Apps Script.
2. Replace the code with `google/Code.gs` and save. Check the time zone in Project Settings.
3. Choose `setup`, press Run and allow access. The log shows a line starting with `GOOGLE_WEBHOOK_TOKEN=`.
4. Deploy > New deployment > Web app. Execute as: Me. Who has access: Anyone. Copy the web app address.

"Anyone" lets the script on your computer reach the web app. Requests without the token are rejected, so keep the token secret.

**4. Settings.** Copy `.env.example` to `.env` and fill in the site address and the web app address. Then copy the token from the log and run `python set_token.py`, which saves it and checks that it works.

## Run

```powershell
python run_agency.py
```

The daily report comes from the agency website. If it did not send one by 21:00, the Google script sends a short one from the sheet.

Other commands:

- `python site_audit.py` shows only the crawl
- `python run_agency.py --only technical-auditor` runs one agent
- `python run_agency.py --no-send` runs everything without Google
- `python -m unittest discover tests` checks the crawler and the agency: the path of a client, tasks, team chat, sales, accounts, the Google Sheet and the security, without using Claude or Google
