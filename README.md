# Night Shift SEO

An SEO agency staffed by eight AI agents. Seven do the work, the Project Manager audits them, logs a Google Sheet and sends a daily email. The plan is in [AGENCY_PLAN.md](AGENCY_PLAN.md).

The demo client, Night Heron Coffee, is fictional. The inbox and leads in `data/` are sample data.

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
| `reports/` | One folder per day, plus the reports from before the fixes |

## Setup

You need Python 3.10 or newer. There is nothing to install with pip.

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

The email goes out every day after 19:00. To get one immediately, run `sendDailyReport` in Apps Script.

Other commands:

- `python site_audit.py` shows only the crawl
- `python run_agency.py --only technical-auditor` runs one agent
- `python run_agency.py --no-send` runs everything without Google
- `python -m unittest discover tests` checks the crawler on the original site and confirms that the fixed site is clean
