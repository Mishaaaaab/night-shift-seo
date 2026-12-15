# Night Heron Coffee: Technical SEO Audit

## Verdict

The site scores **61/100** with 27 issues (26 on pages, 1 site-wide). The most serious problem is that **contacts.html is set to noindex**, so the address, hours and phone number can't appear in search. That page matters most for the goal of more evening visitors from local search. Most other problems are quick metadata fixes: duplicate titles, missing descriptions, missing alt text, a broken link and no structured data. The scores add up correctly (average of 69, 69, 74, 59 and 34 is 61), and the sitemap is not part of the score. One oddity: about.html loads in 1061 ms while the other pages take 48–98 ms. The crawl doesn't flag it and the cause is unknown.

## Issues

| Priority | Page | Issue | Why it matters |
|---|---|---|---|
| P1 | contacts.html | noindex robots tag | The page is kept out of search results. |
| P2 | contacts.html | Missing viewport | Phone users get a desktop-sized layout. |
| P2 | cold-brew-at-home.html | Broken link: grinder-guide.html returns 404 | Visitors and crawlers hit a dead end. |
| P2 | index.html, menu.html | Duplicate title "Night Heron Coffee" | Search can't tell the pages apart. |
| P2 | index.html, cold-brew-at-home.html | Missing meta description | Google writes its own snippet. |
| P2 | about.html | Missing H1 | The page has no clear main topic. |
| P2 | about.html | Thin content (17 words) | There is little for search to rank. |
| P2 | index.html (1), menu.html (3) | Images without alt text | Search can't read the images, and screen-reader users get nothing. |
| P3 | All five pages | Missing structured data | No machine-readable address or hours for local search. |
| P3 | All five pages | Missing canonical | Duplicate-URL risk. |
| P3 | cold-brew-at-home.html | Title 91 characters | It will be cut off in results. |
| P3 | cold-brew-at-home.html | Two H1 headings | The main topic is unclear. |
| P3 | contacts.html | Missing lang | Language is not declared. |
| P3 | Site-wide | sitemap.xml not found | Crawlers have no page list. |

## Fixes

**1. contacts.html: noindex.** Delete the robots meta tag in `<head>`, or replace it with:
```html
<meta name="robots" content="index,follow">
```

**2. contacts.html: viewport.**
```html
<meta name="viewport" content="width=device-width, initial-scale=1">
```

**3. Broken link.** Either create grinder-guide.html or remove the link and keep "Our grinder guide" as plain text.

**4. Duplicate titles.**
```html
<!-- index.html -->
<title>Night Heron Coffee | Late-Night Cafe, Open 5 pm to 2 am</title>
<!-- menu.html -->
<title>Menu | Night Heron Coffee</title>
```

**5. Missing descriptions.**
```html
<!-- index.html -->
<meta name="description" content="Night Heron Coffee is a quiet late-night cafe on Lantern Street, open 5 pm to 2 am, with long tables and a socket at every second seat.">
<!-- cold-brew-at-home.html -->
<meta name="description" content="Make sixteen-hour cold brew at home with a jar, a spoon and 100 g of coarse coffee. Full method and serving tips.">
```

**6. about.html: H1.**
```html
<h1>About Night Heron Coffee</h1>
```

**7. about.html: thin content.** Expand it using facts already on the site: thirty seats, sockets, no time limit, low music, lamps after midnight, and who the cafe is for. Aim for 150+ words.

**8. Alt text.** Describe what each image actually shows. Examples:
```html
<img src="img/hero.svg" alt="Night Heron Coffee, a late-night cafe">
<img src="img/cold-brew.svg" alt="Glass of sixteen-hour cold brew over ice">
```
Do the same for img/filter.svg and img/decaf.svg on menu.html.

**9. Structured data.** The example below goes in `<head>` on index, menu, about and contacts. The city is unknown, so add `addressLocality` once confirmed. On cold-brew-at-home.html, use an `Article` block instead.
```html
<script type="application/ld+json">
{
 "@context": "https://schema.org",
 "@type": "CafeOrCoffeeShop",
 "name": "Night Heron Coffee",
 "url": "https://mishaaaaab.github.io/night-shift-seo/",
 "telephone": "555-0142",
 "address": {
  "@type": "PostalAddress",
  "streetAddress": "14 Lantern Street, Harbour Quarter"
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

**10. Canonical.** Add one tag per page, with that page's own address. Pages: index, menu, about, cold-brew-at-home, contacts.
```html
<link rel="canonical" href="https://mishaaaaab.github.io/night-shift-seo/menu.html">
```

**11. Long title (cold-brew-at-home.html).**
```html
<title>Cold Brew at Home: Jar, Spoon, 16 Hours | Night Heron Coffee</title>
```

**12. Two H1s (cold-brew-at-home.html).** Keep "Cold brew at home" as the only `<h1>`. Change the other to `<h2>`.

**13. contacts.html: lang.**
```html
<html lang="en">
```

**14. Sitemap.** Create sitemap.xml in the site folder, add the other three pages the same way, and submit it in Search Console:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
 <url><loc>https://mishaaaaab.github.io/night-shift-seo/</loc></url>
 <url><loc>https://mishaaaaab.github.io/night-shift-seo/contacts.html</loc></url>
</urlset>
```

After publishing, re-crawl and confirm contacts.html is indexable.
