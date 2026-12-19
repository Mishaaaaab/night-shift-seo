"""Small SEO crawler. Standard library only.

  python site_audit.py                 audits the local copy in docs/
  python site_audit.py https://...     audits a published site
"""
import functools
import http.client
import http.server
import ipaddress
import json
import pathlib
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin

ROOT = pathlib.Path(__file__).resolve().parent
MAX_PAGES = 50
MAX_BYTES = 3_000_000  # of one page
WEIGHTS = {
    "noindex": 40, "broken_link": 15, "missing_title": 20, "duplicate_title": 10,
    "long_title": 5, "missing_description": 10, "missing_h1": 10, "multiple_h1": 5,
    "image_without_alt": 5, "missing_viewport": 15, "missing_lang": 5,
    "missing_canonical": 3, "missing_structured_data": 3, "thin_content": 10,
}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.h1, self.text, self.links, self.no_alt = "", 0, [], [], []
        self.meta, self.lang, self.canonical, self.ld = {}, "", "", False
        self._inside = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "meta" and a.get("name"):
            self.meta[a["name"].lower()] = a.get("content", "")
        elif tag == "link" and "canonical" in a.get("rel", "").lower():
            self.canonical = a.get("href", "")
        elif tag == "h1":
            self.h1 += 1
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "img" and "alt" not in a:  # alt="" is valid for decoration
            self.no_alt.append(a.get("src", ""))
        elif tag == "script" and a.get("type") == "application/ld+json":
            self.ld = True
        if tag in ("title", "script", "style", "header", "footer"):
            self._inside.append(tag)

    def handle_endtag(self, tag):
        if tag in self._inside:
            self._inside.remove(tag)

    def handle_data(self, data):
        if "title" in self._inside:
            self.title += data
        elif not self._inside and data.strip():
            self.text.append(data.strip())


def public(connection):
    """A connection that refuses private networks. It looks at the real address, so a redirect cannot get around it."""
    class Public(connection):
        def connect(self):
            super().connect()
            if not ipaddress.ip_address(self.sock.getpeername()[0].split("%")[0]).is_global:
                self.close()
                raise OSError("Only public websites can be checked")
    return Public


class PublicHTTP(urllib.request.HTTPHandler):
    def http_open(self, request):
        return self.do_open(public(http.client.HTTPConnection), request)


class PublicHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, request):
        return self.do_open(public(http.client.HTTPSConnection), request)


public_web = urllib.request.build_opener(urllib.request.ProxyHandler({}), PublicHTTP, PublicHTTPS).open


def fetch(url, get=urllib.request.urlopen):
    """Returns status (0 when the server cannot be reached), type, body, milliseconds."""
    start = time.perf_counter()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "seo-agency-audit/1.0"})
        with get(request, timeout=20) as r:
            status, kind, body = r.status, r.headers.get_content_type(), r.read(MAX_BYTES)
    except urllib.error.HTTPError as e:
        status, kind, body = e.code, "", b""
    except (urllib.error.URLError, http.client.HTTPException, ValueError, OSError):
        status, kind, body = 0, "", b""
    return status, kind, body, round((time.perf_counter() - start) * 1000)


def crawl(base, max_pages=MAX_PAGES, get=urllib.request.urlopen):
    base = base if base.endswith("/") else base + "/"
    short = lambda u: u[len(base):] or "index.html"
    queue, seen, pages, broken, linked_from = [base], {base}, {}, {}, {}
    while queue and len(pages) < max_pages:
        url = queue.pop(0)
        status, kind, body, ms = fetch(url, get)
        if status != 200:
            broken[url] = status
            continue
        if kind != "text/html":
            continue
        p = Page()
        p.feed(body.decode("utf-8", "replace"))
        pages[url] = (p, len(body), ms)
        for href in p.links:
            target = urldefrag(urljoin(url, href))[0]
            if target == base + "index.html":
                target = base
            if not target.startswith(base):
                continue
            linked_from.setdefault(target, set()).add(url)
            if target not in seen:
                seen.add(target)
                queue.append(target)
    if not pages:
        raise RuntimeError(f"Could not read {base} (status {broken.get(base)})")

    titles = Counter(p.title.strip() for p, _, _ in pages.values() if p.title.strip())
    result = []
    for url, (p, size, ms) in pages.items():
        issues = []
        add = lambda code, detail="": issues.append({"code": code, "detail": detail, "weight": WEIGHTS[code]})
        title, words = p.title.strip(), len(re.findall(r"\w+", " ".join(p.text)))
        if "noindex" in p.meta.get("robots", "").lower():
            add("noindex", "The robots meta tag in the HTML tells search engines not to show this page")
        if not title:
            add("missing_title")
        else:
            if titles[title] > 1:
                add("duplicate_title", title)
            if len(title) > 60:
                add("long_title", f"{len(title)} characters")
        if not p.meta.get("description", "").strip():
            add("missing_description")
        if p.h1 == 0:
            add("missing_h1")
        elif p.h1 > 1:
            add("multiple_h1", f"{p.h1} h1 headings")
        for src in p.no_alt:
            add("image_without_alt", src)
        if "viewport" not in p.meta:
            add("missing_viewport")
        if not p.lang:
            add("missing_lang")
        if not p.canonical:
            add("missing_canonical")
        if not p.ld:
            add("missing_structured_data")
        if words < 50:
            add("thin_content", f"{words} words")
        for target, status in broken.items():
            if url in linked_from.get(target, ()):
                add("broken_link", f"{short(target)} returns {status or 'no answer'}")
        result.append({
            "page": short(url), "score": max(0, 100 - sum(i["weight"] for i in issues)),
            "title": title, "description": p.meta.get("description", ""), "words": words,
            "html_bytes": size, "load_ms": ms, "issues": issues, "text": " ".join(p.text),
        })
    has_sitemap = fetch(base + "sitemap.xml", get)[0] == 200
    return {
        "site": base, "site_score": round(sum(r["score"] for r in result) / len(result)),
        "issue_count": sum(len(r["issues"]) for r in result) + (not has_sitemap),
        "site_issues": [] if has_sitemap else [{"code": "missing_sitemap", "detail": "sitemap.xml not found"}],
        "scoring": "Page score is 100 minus the weights of its issues. Site score is the average. "
                   "The sitemap is reported but does not change the score.",
        "pages": result,
    }


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def audit(url="", folder="docs", max_pages=MAX_PAGES, get=urllib.request.urlopen):
    """Audits url, or serves a project folder on this computer and audits that."""
    if url:
        return {**crawl(url, max_pages, get), "measured_on": "published site"}
    handler = functools.partial(Quiet, directory=str(ROOT / folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        return {**crawl(f"http://127.0.0.1:{server.server_port}/"), "measured_on": "local test server"}
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    data = audit(sys.argv[1] if len(sys.argv) > 1 else "")
    print(f"{data['site']}  score {data['site_score']}/100, {data['issue_count']} issues")
    for page in data["pages"]:
        print(f"\n{page['page']}  {page['score']}/100")
        for issue in page["issues"]:
            print(f"  -{issue['weight']:<3} {issue['code']}  {issue['detail']}")
    for issue in data["site_issues"]:
        print(f"\nwhole site: {issue['code']}")
