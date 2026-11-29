"""Check multi-layer memory-reliability examples and published reading path."""

from html import unescape
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from test_storage_v2_guides import GuideContent
from test_storage_v2_k01 import DATA_POSITIONS, bits, decode, encode, flip, parity, syndrome

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / ".site-build/site"
ROUTE = "storage-v2/11-reliability/"
SLUG = "k03-end-to-end-memory-reliability"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "存储系统报告了错误，怎样确定哪些数据仍然可以使用？"
DIAGRAMS = {
    "k03-protection-path.svg", "k03-error-granularities.svg",
    "k03-chip-fault-domain.svg", "k03-recovery-versions.svg",
}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2K03Tests(unittest.TestCase):
    def test_protection_boundaries_and_report(self):
        original = encode((1, 0, 1, 1))
        after_link = flip(original, 6)
        self.assertEqual(bits(original), "01100110")
        self.assertEqual(bits(after_link), "01100010")
        self.assertEqual(decode(after_link), ("corrected", original))
        double = flip(original, 3, 6)
        self.assertEqual(bits(double), "01000010")
        self.assertEqual((syndrome(double), parity(double)), (5, 0))
        self.assertEqual(decode(double), ("double-error", None))
        # Correctly encoded data from a different address does not violate ECC.
        other = encode((1, 1, 1, 1))
        self.assertEqual(bits(other), "11111111")
        self.assertEqual(decode(other), ("no-error", other))
        self.assertNotEqual(other, original)

    def test_protection_request_page_and_device_granularity(self):
        protected_payload_bytes = 64 // 8
        block_bytes = 64
        page_bytes = 4 * 1024
        self.assertEqual(protected_payload_bytes, 8)
        self.assertEqual(block_bytes // protected_payload_bytes, 8)
        self.assertEqual(page_bytes // block_bytes, 64)
        self.assertEqual(page_bytes // protected_payload_bytes, 512)
        self.assertEqual(9 * 8, 72)
        self.assertEqual(8 * 8, 64)
        text = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for token in ("8 B", "64 B", "4 KiB", "512 个码字", "72 bit", "九颗 x8"):
            self.assertIn(token, text)

    def test_valid_codeword_is_not_proof_of_latest_version(self):
        old = encode((1, 0, 1, 1))
        current = encode((1, 1, 1, 1))
        self.assertEqual(bits(old), "01100110")
        self.assertEqual(bits(current), "11111111")
        self.assertEqual(decode(old), ("no-error", old))
        self.assertEqual(decode(current), ("no-error", current))
        self.assertNotEqual(tuple(old[i-1] for i in DATA_POSITIONS),
                            tuple(current[i-1] for i in DATA_POSITIONS))
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for token in ("01100110", "01100010", "01000010", "11111111",
                      "1011", "1111"):
            self.assertIn(token, article)

    def test_article_navigation_and_search(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertEqual(article.splitlines()[0], "# " + TITLE)
        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{RELATIVE}">', page)
        for route in (ROUTE, ROUTE + "k02-scrubbing-testing-and-repair/"):
            guide = GuideContent((SITE / route / "index.html").read_text(encoding="utf-8"))
            self.assertIn(HOST + RELATIVE, [urljoin(HOST + route, href) for href in guide.links])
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

    def test_figures_and_local_links(self):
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
            matches = [figure for figure in figures if re.search(r'<img\b[^>]*src="[^"]*' + re.escape(name) + r'"', figure)]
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


if __name__ == "__main__":
    unittest.main()
