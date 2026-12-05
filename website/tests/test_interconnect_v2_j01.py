"""Verify the published CXL introduction and its teaching address model."""
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
TOPIC = "interconnect-v2/10-memory-fabric"
SLUG = "j01-cxl-io-cache-mem-semantics"
TITLE = "从 PCIe 到 CXL，为什么需要新的内存访问语义？"
FIGURES = ("j01-mmio-vs-memory.svg", "j01-cache-fill.svg",
           "j01-protocol-directions.svg")
SOURCE = ROOT / "series" / TOPIC
SITE = ROOT / ".site-build/site"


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


class CXLIntroductionTests(unittest.TestCase):
    def test_address_model(self):
        local = (0x00_0000_0000, 0x0F_FFFF_FFFF)
        expansion = (0x20_0000_0000, 0x2F_FFFF_FFFF)
        mmio = (0x40_0000_0000, 0x40_0000_FFFF)
        self.assertEqual(local[1] - local[0] + 1, 64 * 2**30)
        self.assertEqual(expansion[1] - expansion[0] + 1, 64 * 2**30)
        self.assertEqual(mmio[1] - mmio[0] + 1, 64 * 2**10)
        self.assertLess(local[1], expansion[0])
        self.assertLess(expansion[1], mmio[0])
        x, y = 0x20_0000_1008, 0x1008
        self.assertTrue(expansion[0] <= x <= expansion[1] - 3)
        self.assertTrue(local[0] <= y <= local[1] - 3)
        line_base = x // 64 * 64
        self.assertEqual(line_base, 0x20_0000_1000)
        self.assertEqual(x - line_base, 8)
        self.assertEqual(line_base + 63, 0x20_0000_103F)

    def test_svg_and_published_article(self):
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
        self.assertIn("系统级内存互连", primary)
        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)
        self.assertIsNotNone(crumb)
        self.assertIn("系统级内存互连", crumb.group(1))

        images = {Path(src).name: alt for src, alt in body.images}
        for figure in FIGURES:
            with self.subTest(figure=figure):
                self.assertTrue(images[figure])
                xml = ET.parse(SOURCE / "assets" / figure).getroot()
                ns = "{http://www.w3.org/2000/svg}"
                self.assertIsNotNone(xml.find(ns + "title"))
                self.assertIsNotNone(xml.find(ns + "desc"))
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
        records = json.loads((SITE / "search/search_index.json").read_text())["docs"]
        self.assertEqual(sum(r["location"] == relative for r in records), 1)


if __name__ == "__main__":
    unittest.main()
