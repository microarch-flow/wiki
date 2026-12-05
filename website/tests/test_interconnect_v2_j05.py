"""Check the selected CXL DCD and error-address examples and topic links.

The release gate is a teaching abstraction, not a device implementation,
Linux hotplug procedure, or error injection utility.
"""
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
TOPIC = "interconnect-v2/10-memory-fabric"
SLUG = "j05-cxl-ras-and-resource-lifecycle"
TITLE = "内存发生错误或者容量被回收时，系统怎样保持正确？"
FIGURES = ("j05-error-domains.svg", "j05-poison-address-map.svg",
           "j05-release-lifecycle.svg", "j05-extent-reallocation.svg",
           "j05-visibility-persistence.svg")
SOURCE = ROOT / "series" / TOPIC
SITE = ROOT / ".site-build/site"
GIB = 2**30
BLOCK = 256 * 2**20
BASE = 0x20_0000_0000
LINE = 64
PAGE = 4096


class ArticleLinks(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.article = False
        self.links = []
        self.images = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.article = True
        elif self.article and tag == "a":
            self.links.append(attrs.get("href", ""))
        elif self.article and tag == "img":
            self.images.append((attrs.get("src", ""), attrs.get("alt", "")))

    def handle_endtag(self, tag):
        if tag == "article":
            self.article = False


class CXLResourceLifecycleTests(unittest.TestCase):
    def test_error_address_and_granularity(self):
        regions = (
            (0, 0x7_FFFF_FFFF, 0x20_0000_0000, 0x27_FFFF_FFFF, 32),
            (0x8_0000_0000, 0xB_FFFF_FFFF, 0x28_0000_0000, 0x2B_FFFF_FFFF, 16),
            (0xC_0000_0000, 0xF_FFFF_FFFF, 0x2C_0000_0000, 0x2F_FFFF_FFFF, 16),
        )
        for start, end, hpa_start, hpa_end, capacity in regions:
            self.assertEqual(end - start + 1, capacity * GIB)
            self.assertEqual(BASE + start, hpa_start)
            self.assertEqual(BASE + end, hpa_end)
            self.assertEqual(start % BLOCK, 0)
        dpa = 0x8_0000_1008
        hpa = BASE + dpa
        self.assertEqual(hpa, 0x28_0000_1008)
        line = dpa // LINE * LINE
        self.assertEqual(line, 0x8_0000_1000)
        self.assertEqual(dpa - line, 8)
        self.assertEqual(BASE + line + LINE - 1, 0x28_0000_103F)
        page = hpa // PAGE * PAGE
        self.assertEqual(page, 0x28_0000_1000)
        self.assertEqual(page + PAGE - 1, 0x28_0000_1FFF)
        self.assertEqual(PAGE // LINE, 64)
        self.assertEqual(BLOCK // PAGE, 65536)

    def test_graceful_release_gate_of_selected_example(self):
        # Exclusive block counts, not all capacity provisioned by a real DCD.
        granted_h0 = set(range(192))
        never_granted = set(range(192, 256))
        extent_to_release = set(range(128, 192))
        self.assertEqual(len(granted_h0) * BLOCK, 48 * GIB)
        self.assertEqual(len(extent_to_release) * BLOCK, 16 * GIB)

        # Stop new business access is insufficient by itself. Outstanding
        # users/requests and cache responsibility must also be resolved in
        # the chosen normal release path, plus data isolation as required.
        def may_report(closed, users, in_flight, pending_cache, offline):
            return closed and not (users or in_flight or pending_cache) and offline

        admission_closed = True
        for users, in_flight, pending_cache, offline in (
            (1, 0, False, False), (0, 1, False, False),
            (0, 0, True, False), (0, 0, False, False),
        ):
            safe_to_report = may_report(admission_closed, users, in_flight, pending_cache, offline)
            self.assertFalse(safe_to_report)
            self.assertTrue(extent_to_release <= granted_h0)
        safe_to_report = may_report(admission_closed, 0, 0, False, True)
        self.assertTrue(safe_to_report)
        granted_h0 -= extent_to_release
        self.assertEqual(len(granted_h0) * BLOCK, 32 * GIB)
        self.assertEqual(len(never_granted | extent_to_release) * BLOCK, 32 * GIB)

        cleanup_complete = False
        granted_h1 = set()
        self.assertFalse(cleanup_complete)
        cleanup_complete = True
        if cleanup_complete:
            granted_h1 |= extent_to_release
        self.assertEqual(len(granted_h1) * BLOCK, 16 * GIB)
        self.assertTrue(granted_h0.isdisjoint(granted_h1))
        self.assertEqual(len(granted_h0 | granted_h1 | never_granted), 256)

    def test_site_navigation_figures_and_complete_topic(self):
        relative = f"{TOPIC}/{SLUG}/"
        page = (SITE / relative / "index.html").read_text()
        body = ArticleLinks(page)
        self.assertIn(TITLE, page)
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{relative}">', page)
        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)
        self.assertIsNotNone(crumb)
        self.assertIn("系统级内存互连", crumb.group(1))
        images = {Path(src).name: alt for src, alt in body.images}
        for figure in FIGURES:
            self.assertTrue(images[figure], figure)
            xml = ET.parse(SOURCE / "assets" / figure).getroot()
            ns = "{http://www.w3.org/2000/svg}"
            self.assertIsNotNone(xml.find(ns + "title"), figure)
            self.assertIsNotNone(xml.find(ns + "desc"), figure)
            self.assertTrue((SITE / TOPIC / "assets" / figure).is_file())
        for href in [*body.links, *(src for src, _ in body.images)]:
            target = urlsplit(urljoin("https://site.invalid/" + relative, href))
            if target.netloc != "site.invalid":
                continue
            path = SITE / unquote(target.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            self.assertTrue(path.is_file(), href)

        guide = ArticleLinks((SITE / TOPIC / "index.html").read_text())
        pages = sorted(p.stem for p in SOURCE.glob("j0[1-5]-*.md"))
        self.assertEqual(len(pages), 5)
        for article in pages:
            self.assertIn(article + "/", guide.links)
            self.assertTrue((SITE / TOPIC / article / "index.html").is_file())
        guide_source = (SOURCE / "README.md").read_text()
        self.assertEqual(len(re.findall(r"^\| J0[1-5] \|[^\n]+已发布 \|$", guide_source, re.M)), 5)
        previous = ArticleLinks((SITE / TOPIC / "j04-cxl-memory-pooling-and-fabric/index.html").read_text())
        self.assertIn("../" + SLUG + "/", previous.links)
        records = json.loads((SITE / "search/search_index.json").read_text())["docs"]
        self.assertEqual(sum(r["location"] == relative for r in records), 1)


if __name__ == "__main__":
    unittest.main()
