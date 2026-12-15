# Night Heron Coffee: Metrics and Bottlenecks Report

Site score: **61/100**, with 27 issues (26 on pages, 1 site-wide).

## Page metrics

| Page | Score | Issues | Words | Page size | Load time |
|---|---|---|---|---|---|
| index.html | 69 | 5 | 141 | 1,864 B | 98 ms |
| menu.html | 69 | 6 | 71 | 1,774 B | 48 ms |
| about.html | 74 | 4 | 17 | 1,077 B | 1,061 ms |
| cold-brew-at-home.html | 59 | 6 | 214 | 2,091 B | 49 ms |
| contacts.html | 34 | 5 | 69 | 1,399 B | 48 ms |

Load times come from the published site, not a local test server. They are still a single crawl measurement from an unknown location, so treat them as indicative only.

## Three biggest bottlenecks

1. **contacts.html is noindex.** This single issue has a weight of 40, and the page scores 34, the lowest on the site. The page holds the address, hours and phone number, which local search needs.
2. **about.html loads in 1,061 ms**, against 48–98 ms on the other pages. That is roughly 11–22 times slower. It is also the smallest file (1,077 B), so size is not the cause. The cause is unknown. The page has only 17 words as well.
3. **The broken link on cold-brew-at-home.html.** grinder-guide.html returns 404, with a weight of 15. It is the heaviest issue on a page that scores 59.

## Three fixes that raise the site score most

Site score is the average of the page scores, so each fix adds (total weight removed ÷ 5) points.

| Fix | Weight removed | Site score gain |
|---|---|---|
| Remove noindex on contacts.html | 40 | +8.0 |
| Fix duplicate titles (index, menu) | 20 | +4.0 |
| Add meta descriptions (index, cold-brew) | 20 | +4.0 |
| Add alt text (4 images) | 20 | +4.0 |

The last three tie. Noindex plus any two of them lifts the score from 61 to **77**. The broken link, viewport, canonical and structured-data fixes are worth +3.0 each. The sitemap does not change the score, but it is still worth adding.

## What cannot be measured yet

- **Traffic and visitors: unknown.** Google Analytics 4 would measure these. Google Search Console would show clicks and impressions from search.
- **Rankings: unknown.** Search Console reports average position. A rank tracker would follow local queries over time.
- **Conversions: unknown.** The goal is more evening visitors, so this would need GA4 events on phone clicks and directions links. Google Business Profile would show calls and direction requests.
- **Real-visitor speed: unknown.** PageSpeed Insights or Search Console's Core Web Vitals report would show it. Neither is available from the crawl data.
- **Why about.html is slow: unknown.** A repeat crawl would show whether the 1,061 ms is a one-off.
