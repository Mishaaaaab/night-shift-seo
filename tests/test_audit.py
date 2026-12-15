"""Checks that the crawler finds every mistake planted in the demo site.

Run: python -m unittest discover tests
It describes the original site, so it stops passing once the site is fixed.
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from site_audit import audit

EVERYWHERE = ["missing_canonical", "missing_structured_data"]
PLANTED = {
    "index.html": ["duplicate_title", "missing_description", "image_without_alt"],
    "menu.html": ["duplicate_title"] + ["image_without_alt"] * 3,
    "about.html": ["missing_h1", "thin_content"],
    "cold-brew-at-home.html": ["long_title", "missing_description", "multiple_h1", "broken_link"],
    "contacts.html": ["noindex", "missing_viewport", "missing_lang"],
}


class PlantedMistakes(unittest.TestCase):
    def test_crawler_finds_exactly_the_planted_mistakes(self):
        data = audit()
        found = {p["page"]: sorted(i["code"] for i in p["issues"]) for p in data["pages"]}
        self.assertEqual(found, {k: sorted(v + EVERYWHERE) for k, v in PLANTED.items()})
        self.assertEqual([i["code"] for i in data["site_issues"]], ["missing_sitemap"])


if __name__ == "__main__":
    unittest.main()
