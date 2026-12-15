# Night Heron Coffee: Site Metrics Report

Load times were measured on the published site (`measured_on`: "published site"), not a local test server. They come from a single crawl, so treat them as one sample, not an average of real visitors.

## Page metrics

| Page | Score | Issues | Words | Page size | Load time |
|---|---|---|---|---|---|
| index.html | 100 | 0 | 145 | 2,919 B | 111 ms |
| menu.html | 100 | 0 | 71 | 2,677 B | 45 ms |
| about.html | 100 | 0 | 115 | 2,329 B | 47 ms |
| cold-brew-at-home.html | 100 | 0 | 214 | 2,671 B | 48 ms |
| contacts.html | 100 | 0 | 69 | 2,228 B | 47 ms |
| late-night-study-cafe.html | 100 | 0 | 280 | 3,043 B | 88 ms |
| grinder-guide.html | 100 | 0 | 154 | 2,343 B | 47 ms |

Site score: 100, with 0 issues.

## Three biggest bottlenecks

Nothing is a real bottleneck. These are only the weakest points in the data:

1. **Home page load time:** 111 ms, more than double the 45–48 ms of most pages.
2. **Study page load time:** 88 ms, also well above the typical 45–48 ms. It is the largest page at 3,043 B and 280 words.
3. **Thin content on key pages:** menu.html (71 words) and contacts.html (69 words) are the shortest pages. Contacts matters for local search. The crawl sets no word-count threshold, so this is an observation, not a flagged issue.

## Fixes that raise the score most

None. Every page scores 100 and no issue weights apply, so no fix can raise the site score. The weights themselves are not listed in the crawl data, but with 0 issues that does not matter.

## What cannot be measured yet

- **Traffic and evening visits:** unknown. Google Analytics 4 or similar would measure them.
- **Rankings for local search:** unknown. Google Search Console (queries, positions) would measure them. A rank tracker would cover specific local terms.
- **Indexing status:** unknown. Search Console's page indexing report would show it.
- **Local visibility (map listing, calls, direction requests):** unknown. Google Business Profile insights would measure it.
- **Conversions (visits to the cafe, calls):** unknown. They need GA4 events on the phone number and contact page, plus Business Profile data.
- **Sitemap, robots rules, canonical tags and structured data:** not in the crawl, so unknown. The scoring note says the sitemap is reported, but the data has no sitemap field.
- **Page count:** the brief says five pages but the crawl found seven. Confirm with the client.
