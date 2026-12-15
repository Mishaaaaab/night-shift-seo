# Night Heron Coffee: Metrics and Bottlenecks Report

## 1. Page metrics

Site score: **61/100**, with 27 issues (26 page issues plus the missing sitemap, which does not change the score). Page size is HTML only.

| Page | Score | Issues | Words | Page size | Load time |
|---|---|---|---|---|---|
| index.html | 69 | 5 | 141 | 1,864 B | 127 ms |
| menu.html | 69 | 6 | 71 | 1,774 B | 5 ms |
| about.html | 74 | 4 | 17 | 1,077 B | 2 ms |
| cold-brew-at-home.html | 59 | 6 | 214 | 2,091 B | 2 ms |
| contacts.html | 34 | 5 | 69 | 1,399 B | 2 ms |

**Load times come from a local test server (127.0.0.1). They do not represent real visitors.** Every page is under 2.1 KB, so file size is not a problem.

## 2. Three biggest bottlenecks

1. **contacts.html is set to noindex.** This one issue costs 40 points, and the page scores 34 against a site average of 61. It holds the address and hours that evening visitors need.
2. **Weak titles and descriptions.** Two pages share the title "Night Heron Coffee" (10 points each), and two pages have no description (10 points each). That is 40 points across four pages.
3. **about.html is nearly empty.** It has 17 words and no H1, which costs 20 points. It is the only page that tells the cafe's story.

## 3. Three fixes that raise the site score most

Each page-level point is worth 0.2 site points, because the site score is the average of five pages.

| Fix | Points removed | Site gain |
|---|---|---|
| Remove noindex on contacts.html | 40 | +8 |
| Give index and menu unique titles | 20 | +4 |
| Add descriptions to index and cold-brew | 20 | +4 |

These three fixes would lift the site from 61 to about **77**. Alt text on four images (20 points, +4) ties with the second and third fixes. After those come the broken link, the missing viewport, and structured data, at +3 each.

## 4. What cannot be measured yet

| Unknown | Tool that would measure it |
|---|---|
| Traffic and visitor behaviour | Google Analytics 4 |
| Search rankings, impressions, clicks, indexing status | Google Search Console |
| Local search visibility (map views, calls, direction requests) | Google Business Profile |
| Real load speed and Core Web Vitals | PageSpeed Insights, once the site is live on a public domain |
| Conversions (calls, visits) | GA4 events for phone and direction clicks. In-store visits are unknown without a way to ask customers how they found the cafe. |

No baseline exists for any of these, so any improvement in visitors is unknown until tracking is in place.
