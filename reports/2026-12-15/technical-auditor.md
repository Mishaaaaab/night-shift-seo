# Technical SEO Audit: Night Heron Coffee

## Verdict

The site scores **61/100** (average of five pages: 69, 69, 74, 59, 34). The score matches the page scores, and the 27 issues reconcile (26 page issues plus the missing sitemap). The most serious problem is that **contacts.html is set to `noindex`**. It is the page that carries the address, hours and phone number, so it is the page evening visitors from local search most need to find. Beyond that, the site has weak titles and descriptions, a broken link, a nearly empty About page, and no structured data. Load times (2 to 127 ms) come from a local test server and say nothing about live speed, so live speed is unknown.

## Issues

| Priority | Page | Issue | Why it matters |
|---|---|---|---|
| P1 | contacts.html | `noindex` robots meta tag | Search engines are told not to show the page. |
| P2 | contacts.html | Missing viewport | Mobile display may break. |
| P2 | index.html, menu.html | Duplicate title "Night Heron Coffee" | The pages are indistinguishable in results. |
| P2 | index.html, cold-brew-at-home.html | Missing meta description | Google writes its own snippet. |
| P2 | about.html | Missing H1 | The page has no clear main topic. |
| P2 | about.html | Thin content (17 words) | Little for search engines to rank. |
| P2 | cold-brew-at-home.html | Broken link: grinder-guide.html returns 404 | Dead end for users and crawlers. |
| P2 | All 5 pages | Missing structured data | No machine-readable address or hours for local search. |
| P3 | cold-brew-at-home.html | Title is 91 characters | Likely to be cut off in results. |
| P3 | cold-brew-at-home.html | 2 H1 headings | Muddled page hierarchy. |
| P3 | contacts.html | Missing `lang` | Language is not declared. |
| P3 | index.html (hero.svg); menu.html (filter.svg, cold-brew.svg, decaf.svg) | Images without alt text | Accessibility and image search lose context. |
| P3 | All 5 pages | Missing canonical | Duplicate-URL risk. |
| P3 | Site | sitemap.xml not found | Slower discovery. It does not affect the score. |

## Fixes

**1. contacts.html: remove noindex (P1).** Delete the tag below and re-submit the page in Search Console.
```html
<meta name="robots" content="noindex">
```
Replace it with `<meta name="robots" content="index, follow">` or leave it out.

**2. contacts.html: viewport and lang.**
```html
<html lang="en">
<meta name="viewport" content="width=device-width, initial-scale=1">
```

**3. Unique titles (index.html, menu.html).**
```html
<title>Night Heron Coffee | Late-Night Cafe, Open 5 pm to 2 am</title>
```
For menu.html, use `<title>Menu | Night Heron Coffee</title>`.

**4. Descriptions (index.html, cold-brew-at-home.html).**
```html
<meta name="description" content="Night Heron Coffee is a quiet late-night cafe open 5 pm to 2 am, with long tables, sockets at every second seat and no time limit.">
```
For cold-brew-at-home.html: `Make sixteen-hour cold brew at home with a jar, a spoon and a paper filter. Full method from Night Heron Coffee.`

**5. about.html: H1 and content.** Add the H1 below and turn "About us" into it if it is currently another tag.
```html
<h1>About Night Heron Coffee</h1>
```
Then expand the page to a few real paragraphs. Facts already on the site you can reuse: open 5 pm to 2 am, thirty seats, a socket at every second seat, no time limit, low music, lamps on after midnight, built for night-shift nurses and students. Add any further facts only from the client.

**6. cold-brew-at-home.html: broken link.** Either publish grinder-guide.html or remove the link. Without the page, change the sentence to: "Coarse means the grounds look like sea salt." Delete "Our grinder guide shows the right setting."

**7. Structured data (all pages).** Example for contacts.html. Add it to index.html too, and give the other three pages at least the same block or a simpler `WebSite` type.
```html
<script type="application/ld+json">
{
 "@context": "https://schema.org",
 "@type": "CafeOrCoffeeShop",
 "name": "Night Heron Coffee",
 "url": "https://[DOMAIN]/",
 "telephone": "555-0142",
 "email": "hello@nightheron.example",
 "address": {
  "@type": "PostalAddress",
  "streetAddress": "14 Lantern Street, Harbour Quarter",
  "addressLocality": "[CITY]"
 },
 "openingHoursSpecification": {
  "@type": "OpeningHoursSpecification",
  "dayOfWeek": ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"],
  "opens": "17:00",
  "closes": "02:00"
 }
}
</script>
```
The city is not in the crawl, so fill in `[CITY]`.

**8. cold-brew-at-home.html: title.**
```html
<title>Cold Brew at Home: Jar, Spoon, Patience | Night Heron Coffee</title>
```
That is about 62 characters.

**9. cold-brew-at-home.html: second H1.** Change one of the two `<h1>` tags to `<h2>`. The crawl text does not show which one, so the choice is unknown. Keep the one matching "Cold brew at home".

**10. Alt text.** I have not seen the images, so check each description against the file:
```html
<img src="img/cold-brew.svg" alt="Glass of cold brew over ice">
```
Same pattern for hero.svg (index.html) and filter.svg and decaf.svg (menu.html). If an image is purely decorative, use `alt=""`.

**11. Canonical (all 5 pages).** Example for each page, changing the filename:
```html
<link rel="canonical" href="https://[DOMAIN]/contacts.html">
```

**12. Sitemap.** Create sitemap.xml listing the five pages, then submit it in Search Console.
```xml
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
 <url><loc>https://[DOMAIN]/index.html</loc></url>
 <url><loc>https://[DOMAIN]/menu.html</loc></url>
 <url><loc>https://[DOMAIN]/about.html</loc></url>
 <url><loc>https://[DOMAIN]/cold-brew-at-home.html</loc></url>
 <url><loc>https://[DOMAIN]/contacts.html</loc></url>
</urlset>
```
Make sure contacts.html is indexable before you submit it.
