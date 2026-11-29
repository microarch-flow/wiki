"""Verify memory packaging and integration article and its teaching models."""

from html import unescape
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from test_storage_v2_guides import GuideContent


ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / ".site-build/site"
ROUTE = "storage-v2/10-system-integration/"
SLUG = "j05-memory-packaging-and-integration"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "为什么采用 HBM、DIMM 或 PoP，会改变整颗芯片的设计约束？"
DIAGRAMS = {
    "j05-physical-read-paths.svg", "j05-floorplan-and-package.svg",
    "j05-capacity-versus-paths.svg", "j05-integration-test-boundaries.svg",
}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2J05Tests(unittest.TestCase):
    def test_navigation_search_and_article(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertEqual(article.splitlines()[0], "# " + TITLE)
        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{RELATIVE}">', page)
        guide = GuideContent((SITE / ROUTE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(HOST + RELATIVE, [urljoin(HOST + ROUTE, href) for href in guide.links])
        entries = json.loads((SITE / "search/search_index.json").read_text(encoding="utf-8"))["docs"]
        indexed = [item for item in entries if unquote(item["location"]) == RELATIVE]
        self.assertEqual(len(indexed), 1)
        self.assertEqual(indexed[0]["title"].replace("\u200b", ""), TITLE)
        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        self.assertEqual(urljoin(HOST + RELATIVE, unescape(re.search(r'href="([^"]+)"', active[0])[1])),
                         HOST + RELATIVE)
        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)[1]
        self.assertIn(f'<span aria-current="page">{TITLE}</span>', crumb)
        self.assertIn(HOST + ROUTE, [urljoin(HOST + RELATIVE, unescape(href))
                                    for href in re.findall(r'href="([^"]+)"', crumb)])
        body = re.search(r"<article\b[^>]*>(.*?)</article>", page, re.S)[1]
        self.assertNotRegex(unescape(re.sub(r"<[^>]*>", "", body)), r"(?<![A-Za-z0-9])[A-L]\d{2}(?![A-Za-z0-9])")
        for paragraph in re.findall(r"<p(?:\s[^>]*)?>(.*?)</p>", body, re.S):
            if "<img" not in paragraph:
                visible = unescape(re.sub(r"<[^>]*>", "", paragraph)).strip()
                self.assertLessEqual(len(visible), 150, visible)

    def test_diagrams_and_links(self):
        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        content = GuideContent(page)
        self.assertEqual({Path(urlsplit(src).path).name for src, alt in content.images if alt.strip()}, DIAGRAMS)
        for name in DIAGRAMS:
            original = SOURCE / "assets" / name
            published = SITE / ROUTE / "assets" / name
            self.assertEqual(original.read_bytes(), published.read_bytes())
            svg = ElementTree.parse(published).getroot()
            self.assertEqual(svg.tag, SVG + "svg")
            self.assertEqual(svg.get("role"), "img")
            for tag in ("title", "desc"):
                element = svg.find(SVG + tag)
                self.assertTrue(element.text.strip())
                self.assertIn(element.get("id"), svg.get("aria-labelledby").split())
            figures = re.findall(r"<figure\b[^>]*>(.*?)</figure>", page, re.S)
            matches = [fig for fig in figures if re.search(r'<img\b[^>]*src="[^"]*' + re.escape(name) + r'"', fig)]
            self.assertEqual(len(matches), 1)
            self.assertRegex(matches[0], r"(?s)<figcaption[^>]*>\s*\S.*?</figcaption>")
        for ref in [*content.links, *(src for src, _ in content.images)]:
            target = urlsplit(urljoin(HOST + RELATIVE, ref))
            if target.netloc != "site.invalid":
                continue
            path = SITE / unquote(target.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            self.assertTrue(path.is_file(), (RELATIVE, ref))
            if target.fragment and path.suffix == ".html":
                self.assertIn(f'id="{unquote(target.fragment)}"', path.read_text(encoding="utf-8"), (RELATIVE, ref))

    def test_teaching_examples(self):
        from fractions import Fraction
        from math import ceil

        target = 512
        examples = [
            (64, Fraction("4.8"), Fraction("38.4"), 14, 896, Fraction("537.6")),
            (32, Fraction("6.4"), Fraction("25.6"), 20, 640, 512),
            (32, 16, 64, 8, 256, 512),
            (1024, Fraction("6.4"), Fraction("819.2"), 1, 1024, Fraction("819.2")),
        ]
        for width, rate, peak, interfaces, aggregate_width, aggregate_peak in examples:
            with self.subTest(width=width, rate=rate):
                self.assertEqual(Fraction(width) * rate / 8, peak)
                self.assertEqual(ceil(Fraction(target) / peak), interfaces)
                self.assertEqual(width * interfaces, aggregate_width)
                self.assertEqual(peak * interfaces, aggregate_peak)
                self.assertLess((interfaces - 1) * peak, target)
        self.assertEqual(2 * 16, 32)
        self.assertEqual(2 * Fraction("38.4"), Fraction("76.8"))
        self.assertEqual((4 * 2, 8 * 2), (8, 16))
        self.assertEqual(1024 * Fraction("6.4") / 8, Fraction("819.2"))
        self.assertEqual(100 * 20 / 80, 25)
        self.assertAlmostEqual(0.99 ** 10, 0.904, places=3)
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for phrase in ("W[0,0] = 3", "0x1000", "512 GB/s", "537.6", "38.4 GB/s",
                       "76.8 GB/s", "819.2 GB/s", "25 个成本单位", "90.4%"):
            self.assertIn(phrase, article)

    def test_topic_complete(self):
        guide = (SOURCE / "README.md").read_text(encoding="utf-8")
        rows = [line for line in guide.splitlines() if re.match(r"\| J0[1-5] \|", line)]
        self.assertEqual(len(rows), 5)
        self.assertTrue(all("初稿完成" in row and "未发布" not in row for row in rows))
        for idx, row in enumerate(rows, 1):
            self.assertRegex(row, rf"\(j0{idx}-[^)]+\.md\)")
        prev = GuideContent((SITE / ROUTE / "j04-heterogeneous-memory-and-expansion/index.html").read_text(encoding="utf-8"))
        self.assertIn(HOST + RELATIVE, [urljoin(HOST + ROUTE + "j04-heterogeneous-memory-and-expansion/", href)
                                        for href in prev.links])


if __name__ == "__main__":
    unittest.main()
