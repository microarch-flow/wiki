"""Validate the Type 3 address example, interleave arithmetic and page."""
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
TOPIC = "interconnect-v2/10-memory-fabric"
SLUG = "j02-cxl-memory-access-and-hdm-decoder"
PREVIOUS = "j01-cxl-io-cache-mem-semantics"
TITLE = "一次 CPU Load 怎样访问 CXL 内存扩展设备？"
FIGURES = ("j02-address-spaces.svg", "j02-decoder-topology.svg",
           "j02-read-transaction.svg", "j02-two-way-interleave.svg")
SOURCE = ROOT / "series" / TOPIC
SITE = ROOT / ".site-build/site"
BASE = 0x20_0000_0000
CAPACITY = 64 * 2**30
LINE = 64
GRANULARITY = 256


def decode(hpa, ways):
    """Selected balanced modulo example only, with DPA bases zero."""
    offset = hpa - BASE
    if not 0 <= offset < CAPACITY * ways:
        raise ValueError("outside configured region")
    q, r = divmod(offset, GRANULARITY)
    return q % ways, (q // ways) * GRANULARITY + r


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


class CXLMemoryAccessTests(unittest.TestCase):
    def test_single_endpoint(self):
        page = 0x0040_4000
        va = 0x0040_4008
        hpa = BASE + 0x1000 + (va - page)
        self.assertEqual(hpa, 0x20_0000_1008)
        self.assertEqual(decode(hpa, 1), (0, 0x1008))
        self.assertEqual(decode(hpa // LINE * LINE, 1), (0, 0x1000))
        self.assertEqual(decode(BASE + CAPACITY - 1, 1), (0, CAPACITY - 1))
        self.assertEqual(BASE + CAPACITY - 1, 0x2F_FFFF_FFFF)
        self.assertEqual(BASE % (256 * 2**20), 0)

    def test_balanced_two_way_mapping(self):
        self.assertEqual(BASE + 2 * CAPACITY - 1, 0x3F_FFFF_FFFF)
        self.assertLess(BASE + 2 * CAPACITY - 1, 0x40_0000_0000)
        examples = {
            0x0000: (0, 0x0000), 0x00C0: (0, 0x00C0),
            0x0100: (1, 0x0000), 0x0200: (0, 0x0100),
            0x0340: (1, 0x0140), 0x1008: (0, 0x0808),
            0x1108: (1, 0x0808),
        }
        for offset, expected in examples.items():
            self.assertEqual(decode(BASE + offset, 2), expected)
        self.assertEqual(decode(BASE + 2 * CAPACITY - GRANULARITY - 1, 2),
                         (0, CAPACITY - 1))
        self.assertEqual(decode(BASE + 2 * CAPACITY - 1, 2),
                         (1, CAPACITY - 1))
        for invalid in (BASE - 1, BASE + 2 * CAPACITY):
            with self.assertRaises(ValueError):
                decode(invalid, 2)
        # Each aligned cache line belongs to exactly one device; the tuple
        # (device, DPA) reversibly identifies each byte in this example.
        for i in range(0, 4 * GRANULARITY, LINE):
            node, dpa = decode(BASE + i, 2)
            self.assertEqual(decode(BASE + i + LINE - 1, 2),
                             (node, dpa + LINE - 1))
        locations = [decode(BASE + i, 2) for i in range(4 * GRANULARITY)]
        self.assertEqual(len(set(locations)), len(locations))
        self.assertEqual({decode(BASE + i * 512, 2)[0] for i in range(8)}, {0})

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
        self.assertIn("../" + PREVIOUS + "/", body.links)
        guide = ArticleLinks((SITE / TOPIC / "index.html").read_text())
        self.assertIn(SLUG + "/", guide.links)
        previous = ArticleLinks((SITE / TOPIC / PREVIOUS / "index.html").read_text())
        self.assertIn("../" + SLUG + "/", previous.links)
        records = json.loads((SITE / "search/search_index.json").read_text())["docs"]
        self.assertEqual(sum(r["location"] == relative for r in records), 1)


if __name__ == "__main__":
    unittest.main()
