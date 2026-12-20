# Night Shift SEO: agency plan

**Agency type:** SEO agency. We crawl a client's website, find what keeps it out of search, write the fixes and the missing content, and report every day.

**Demo client:** Night Heron Coffee, a fictional late-night cafe with a five-page website. Its first version contained deliberate SEO mistakes so that the results could be checked.

| # | Employee | Task in this agency | Input | Output |
|---|---|---|---|---|
| 1 | Project Manager | Audits the other seven, logs the Google Sheet, writes the daily email bulletin | All seven reports | `project-manager.md`, ledger rows, email |
| 2 | Lead Researcher | Studies audience, search intent and competing pages | Client brief, crawl, web search | `lead-researcher.md` |
| 3 | Content Writer | Writes titles, descriptions and one new article | Page texts, market report | `content-writer.md` |
| 4 | Performance Analyst | Turns crawl numbers into metrics and bottlenecks | Crawl, technical audit | `performance-analyst.md` |
| 5 | Social Media Manager | Talks to clients about social media, writes posts, plans four weeks ahead | Research, audit, content | `social-media-manager.md` |
| 6 | Technical Auditor | Ranks crawl errors and writes ready-to-paste fixes | Crawl | `technical-auditor.md` |
| 7 | Client Manager | Answers clients in the chat, turns requests into tasks, sorts the inbox | `data/inbox.json`, technical audit | `client-manager.md` |
| 8 | Outbound Strategist | Scores lead forms and profiles target accounts | `data/leads.csv`, market report | `outbound-strategist.md` |

**Daily flow:** crawl the site → Lead Researcher → Technical Auditor → Performance Analyst → Content Writer → Social Media Manager → Client Manager → Outbound Strategist → Project Manager → Google Sheet → email.

**Ledger columns:** Task ID, Timestamp, Assigned By, Agent Name, Task Description, Priority, Status (Queued, In Progress, To Approve, Blocked, Completed or Cancelled), Output / Result Link, Completion Time.

**Why our own employees:** we compared them with the open source [ai-employees](https://github.com/markfulton/ai-employees) kits. Through the Claude API one of those costs about $19 to $27 a day by its author's figures, so we decided to use our own eight lighter employees. A task checked by the Project Manager costs about $0.08, and the whole agency about $2 a day at its limit of 60 AI calls. The comparison is in [README.md](README.md#why-we-use-our-own-employees).

**Human control:** agents only write reports. They do not change the website, send replies or contact leads. A person approves those steps.

**Limits:** the client, its inbox and its leads are sample data. The site has no real visitors, so traffic and rankings are not measured.
