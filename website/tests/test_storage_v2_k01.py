"""Validate the error-correction walkthrough and its published article."""

from html import unescape
from itertools import combinations, product
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from test_storage_v2_guides import GuideContent


ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / ".site-build/site"
ROUTE = "storage-v2/11-reliability/"
SLUG = "k01-error-detection-and-correction"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "一个 bit 发生了变化，硬件怎样发现并恢复原来的数据？"
DIAGRAMS = {
    "k01-unprotected-read.svg", "k01-parity-check.svg",
    "k01-check-groups.svg", "k01-single-and-double-error.svg",
}
SVG = "{http://www.w3.org/2000/svg}"

GROUPS = ((1, 3, 5, 7), (2, 3, 6, 7), (4, 5, 6, 7))
DATA_POSITIONS = (3, 5, 6, 7)


def bits(word):
    return "".join(map(str, word))


def parity(word):
    return sum(word) % 2


def flip(word, *positions):
    return tuple(value ^ (index in positions) for index, value in enumerate(word, 1))


def encode(data):
    word = [0] * 8
    for position, value in zip(DATA_POSITIONS, data):
        word[position - 1] = value
    for position, group in zip((1, 2, 4), GROUPS):
        word[position - 1] = parity(word[i - 1] for i in group)
    word[7] = parity(word[:7])
    return tuple(word)


def syndrome(word):
    return sum(weight * parity(word[i - 1] for i in group)
               for weight, group in zip((1, 2, 4), GROUPS))


def decode(word):
    s, total = syndrome(word), parity(word)
    if s and not total:
        return "double-error", None
    if total:
        return "corrected", flip(word, s or 8)
    return "no-error", word


class StorageV2K01Tests(unittest.TestCase):
    def test_all_codes_and_one_and_two_bit_errors(self):
        codewords = [encode(data) for data in product((0, 1), repeat=4)]
        self.assertEqual(len(set(codewords)), 16)
        for word in codewords:
            self.assertEqual(decode(word), ("no-error", word))
            for i in range(1, 9):
                self.assertEqual(decode(flip(word, i)), ("corrected", word))
            for i, j in combinations(range(1, 9), 2):
                self.assertEqual(decode(flip(word, i, j)), ("double-error", None))
        self.assertEqual(min(sum(x != y for x, y in zip(a, b))
                             for a, b in combinations(codewords, 2)), 4)
        self.assertEqual(min(sum(x != y for x, y in zip(a[:7], b[:7]))
                             for a, b in combinations(codewords, 2)), 3)

    def test_teaching_example(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        word = encode((1, 0, 1, 1))
        single = flip(word, 6)
        double = flip(word, 3, 5)
        self.assertEqual(bits(word), "01100110")
        self.assertEqual(bits(single), "01100010")
        self.assertEqual(bits(double), "01001110")
        self.assertEqual((syndrome(single), parity(single)), (6, 1))
        self.assertEqual((syndrome(double), parity(double)), (6, 0))
        wrong = flip(double, 6)
        self.assertEqual(bits(wrong[:7]), "0100101")
        self.assertEqual(syndrome(wrong), 0)
        self.assertEqual(bits(wrong[i - 1] for i in DATA_POSITIONS), "0101")
        self.assertEqual(decode(flip(word, 3, 5, 6))[0], "corrected")
        self.assertNotEqual(decode(flip(word, 3, 5, 6))[1], word)
        self.assertEqual(decode(flip(word, 3, 5, 6, 8))[0], "no-error")

        for raw, expected in (("10111", 0), ("10011", 1), ("00011", 0),
                              ("11011", 0), ("10010", 0)):
            self.assertEqual(parity(map(int, raw)), expected)
            self.assertIn(raw, article)

        for raw in (bits(word), bits(single), bits(double), bits(wrong[:7])):
            self.assertIn(raw, article)

        for label, n, r in (("偶校验", 4, 1), ("汉明码", 4, 3),
                            ("SECDED", 4, 4), ("SECDED 配置", 64, 8)):
            self.assertRegex(article, rf"\| [^|]*{label} \| {n} bit \| {r} bit \| {n+r} bit \| {r/n*100:g}% \|")

    def test_article_navigation_and_search(self):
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
