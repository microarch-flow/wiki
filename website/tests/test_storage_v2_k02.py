"""Check ECC maintenance examples, rendered navigation, and figure assets."""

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
SLUG = "k02-scrubbing-testing-and-repair"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "ECC 已经纠正了读出的数据，为什么还需要检查和修复存储器？"
DIAGRAMS = {
    "k02-read-vs-writeback.svg", "k02-partial-write.svg",
    "k02-scrub-schedule.svg", "k02-spare-row.svg",
}
SVG = "{http://www.w3.org/2000/svg}"


def data_bits(word):
    return tuple(word[i - 1] for i in DATA_POSITIONS)


class StorageV2K02Tests(unittest.TestCase):
    def test_codeword_read_correction_and_accumulation(self):
        original = encode((1, 0, 1, 1))
        stored = flip(original, 6)
        self.assertEqual(bits(original), "01100110")
        self.assertEqual(bits(stored), "01100010")
        status, corrected = decode(stored)
        self.assertEqual((status, corrected), ("corrected", original))
        self.assertEqual(bits(data_bits(corrected)), "1011")
        self.assertEqual(bits(stored), "01100010")  # decode does not mutate the array
        without_writeback = flip(stored, 3)
        with_writeback = flip(corrected, 3)
        self.assertEqual(bits(without_writeback), "01000010")
        self.assertEqual((syndrome(without_writeback), parity(without_writeback)), (5, 0))
        self.assertEqual(decode(without_writeback), ("double-error", None))
        self.assertEqual(bits(with_writeback), "01000110")
        self.assertEqual(decode(with_writeback), ("corrected", original))

    def test_partial_write_and_stale_scrub(self):
        old = encode((1, 0, 1, 1))
        stored = flip(old, 6)
        corrected_data = list(data_bits(decode(stored)[1]))
        corrected_data[1] = 1
        latest = encode(corrected_data)
        self.assertEqual(bits(latest), "11111111")
        raw_data = list(data_bits(stored))
        raw_data[1] = 1
        wrong = encode(raw_data)
        self.assertEqual(bits(raw_data), "1101")
        self.assertEqual(bits(wrong), "10101010")
        self.assertEqual(decode(wrong), ("no-error", wrong))
        self.assertNotEqual(wrong, latest)
        # A stale writeback is also a legal codeword, but loses the newer value.
        self.assertEqual(decode(old), ("no-error", old))
        self.assertNotEqual(old, latest)

    def test_known_test_patterns_and_port_budget(self):
        zero = encode((0, 0, 0, 0))
        one = encode((1, 1, 1, 1))
        self.assertEqual(bits(zero), "00000000")
        self.assertEqual(bits(one), "11111111")
        stuck_zero = tuple(value if i != 6 else 0 for i, value in enumerate(one, 1))
        self.assertEqual(bits(stuck_zero), "11111011")
        self.assertEqual(decode(stuck_zero), ("corrected", one))
        self.assertNotEqual(stuck_zero, one)
        reads, writes, slots = 1024, 4, 10000
        self.assertEqual(reads + writes, 1028)
        self.assertAlmostEqual(100 * (reads + writes) / slots, 10.28)
        self.assertEqual(slots - reads - writes, 8972)
        text = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for token in ("01100110", "01100010", "01000010", "01000110",
                      "11111111", "10101010", "00000000", "11111011",
                      "1028", "10.28%", "8972"):
            self.assertIn(token, text)

    def test_article_navigation_and_search(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertEqual(article.splitlines()[0], "# " + TITLE)
        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{RELATIVE}">', page)
        guide = GuideContent((SITE / ROUTE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(HOST + RELATIVE, [urljoin(HOST + ROUTE, href) for href in guide.links])
        prev_route = ROUTE + "k01-error-detection-and-correction/"
        prev = GuideContent((SITE / prev_route / "index.html").read_text(encoding="utf-8"))
        self.assertIn(HOST + RELATIVE, [urljoin(HOST + prev_route, href) for href in prev.links])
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
