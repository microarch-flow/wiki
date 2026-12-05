"""Check J04's capacity accounting, address domains and publication."""
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
TOPIC = "interconnect-v2/10-memory-fabric"
SLUG = "j04-cxl-memory-pooling-and-fabric"
TITLE = "内存扩展设备怎样从专属容量变成共享资源池？"
FIGURES = ("j04-capacity-pooling.svg", "j04-vcs-and-mld.svg",
           "j04-address-domains.svg", "j04-dynamic-capacity.svg",
           "j04-gfam-sharing.svg")
SOURCE = ROOT / "series" / TOPIC
SITE = ROOT / ".site-build/site"
GIB = 2**30
BLOCK = 256 * 2**20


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


class CXLPoolArticleTests(unittest.TestCase):
    def test_pooled_capacity_and_addresses(self):
        demand = (96, 32)
        static = (64, 64)
        self.assertEqual(tuple(d - a for d, a in zip(demand, static)), (32, -32))
        allocated = (64 + 32, 32)
        self.assertEqual(allocated, demand)
        self.assertEqual(sum(allocated), 2 * 64)
        entries = (
            ("H0", 0x20_0000_0000, 0x2F_FFFF_FFFF, "M0", 64),
            ("H0", 0x30_0000_0000, 0x37_FFFF_FFFF, "M1.LD0", 32),
            ("H1", 0x20_0000_0000, 0x27_FFFF_FFFF, "M1.LD1", 32),
        )
        for _host, base, end, _target, capacity in entries:
            self.assertEqual(end - base + 1, capacity * GIB)

        def translate(host, hpa):
            matches = [(target, hpa - base)
                       for h, base, end, target, _ in entries
                       if host == h and base <= hpa <= end]
            self.assertEqual(len(matches), 1)
            return matches[0]

        self.assertEqual(translate("H0", 0x20_0000_1008), ("M0", 0x1008))
        self.assertEqual(translate("H1", 0x20_0000_1008), ("M1.LD1", 0x1008))
        self.assertEqual(translate("H0", 0x30_0000_1008), ("M1.LD0", 0x1008))
        self.assertNotEqual(translate("H0", 0x30_0000_1008),
                            translate("H1", 0x20_0000_1008))
        memory = {("M0", 0x1008): 42, ("M1.LD1", 0x1008): 77}
        self.assertEqual(memory[translate("H0", 0x20_0000_1008)], 42)
        self.assertEqual(memory[translate("H1", 0x20_0000_1008)], 77)

    def test_dynamic_capacity_and_shared_gfd(self):
        window = 64 * GIB
        initial = 32 * GIB
        added = 16 * GIB
        self.assertEqual(window // BLOCK, 256)
        self.assertEqual(initial // BLOCK, 128)
        self.assertEqual(added // BLOCK, 64)
        self.assertEqual(initial, 0x8_0000_0000)
        self.assertEqual((initial + added) // BLOCK, 192)
        self.assertEqual(window - (initial + added), 16 * GIB)
        self.assertEqual((initial + added) % BLOCK, 0)

        # A separate G-FAM example has a common DPA namespace, as opposed
        # to the separate LD address spaces in the previous example.
        bases = {0x10: 0x30_0000_0000, 0x11: 0x20_0000_0000}
        size = 32 * GIB

        def gfd_translate(spid, hpa):
            offset = hpa - bases[spid]
            self.assertTrue(0 <= offset < size)
            return 0x30, offset  # DPID, common DPA

        first = gfd_translate(0x10, 0x30_0000_1008)
        second = gfd_translate(0x11, 0x20_0000_1008)
        self.assertEqual(first, (0x30, 0x1008))
        self.assertEqual(first, second)
        self.assertEqual(bases[0x10] + first[1], 0x30_0000_1008)
        self.assertEqual(bases[0x11] + second[1], 0x20_0000_1008)

    def test_published_page_and_figures(self):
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
        self.assertIn(SLUG + "/", guide.links)
        for predecessor in ("j02-cxl-memory-access-and-hdm-decoder",
                            "j03-cxl-cache-and-coherence"):
            previous = ArticleLinks((SITE / TOPIC / predecessor / "index.html").read_text())
            self.assertIn("../" + SLUG + "/", previous.links)
        records = json.loads((SITE / "search/search_index.json").read_text())["docs"]
        self.assertEqual(sum(r["location"] == relative for r in records), 1)


if __name__ == "__main__":
    unittest.main()
