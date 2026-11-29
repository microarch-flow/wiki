"""Verify the published SRAM macro interface article and its static figures."""

from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[2]
ROUTE = "storage-v2/02-sram/"
SOURCE = ROOT / "series" / ROUTE
DOCS = ROOT / ".site-build/docs"
SITE = ROOT / ".site-build/site"
SLUG = "b03-sram-macro-interface"
PREVIOUS = "b02-sram-array"
TITLE = "SRAM 在哪一拍接纳请求，数据又在哪一拍可用？"
DIAGRAMS = (
    "b03-interface.svg", "b03-read-timing.svg", "b03-latency-interval.svg",
    "b03-write-mask.svg", "b03-read-modify-write.svg",
)
RELATIVE = ROUTE + SLUG + "/"
GUIDE_URL = "https://site.invalid/" + ROUTE
ARTICLE_URL = "https://site.invalid/" + RELATIVE


class ArticleContent(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.in_article = False
        self.links = []
        self.images = []
        self.ids = set()
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "article":
            self.in_article = True
        elif self.in_article and tag == "a":
            self.links.append(attrs.get("href", ""))
        elif self.in_article and tag == "img":
            self.images.append((attrs.get("src", ""), attrs.get("alt", "")))

    def handle_endtag(self, tag):
        if tag == "article":
            self.in_article = False


class StorageV2B03Tests(unittest.TestCase):
    def test_article_title_guide_navigation_and_search(self):
        source = SOURCE / f"{SLUG}.md"
        self.assertRegex(source.read_text(encoding="utf-8"), rf"(?m)^# {re.escape(TITLE)}$")
        self.assertTrue((DOCS / ROUTE / source.name).is_file())

        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        body = re.search(r"<article\b[^>]*>(.*?)</article>", page, re.S)[1]
        headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", body, re.S)
        self.assertEqual(len(headings), 1)
        heading = re.sub(r'<a\b[^>]*class="headerlink"[^>]*>.*?</a>', "", headings[0], flags=re.S)
        self.assertEqual(unescape(re.sub(r"<[^>]+>", "", heading)).strip(), TITLE)
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{RELATIVE}">', page)

        guide = ArticleContent((SITE / ROUTE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(ARTICLE_URL, [urljoin(GUIDE_URL, href) for href in guide.links])
        entries = json.loads((SITE / "search/search_index.json").read_text(encoding="utf-8"))["docs"]
        indexed = [entry for entry in entries if unquote(entry["location"]) == RELATIVE]
        self.assertEqual(len(indexed), 1)
        self.assertEqual(indexed[0]["title"].replace("\u200b", ""), TITLE)

        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        active_href = re.search(r'href="([^"]+)"', active[0])[1]
        self.assertEqual(urljoin(ARTICLE_URL, unescape(active_href)), ARTICLE_URL)

        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)[1]
        self.assertIn(f'<span aria-current="page">{TITLE}</span>', crumb)
        crumb_targets = [urljoin(ARTICLE_URL, unescape(href)) for href in re.findall(r'href="([^"]+)"', crumb)]
        self.assertIn(GUIDE_URL, crumb_targets)
        self.assertIn("https://site.invalid/storage-v2/", crumb_targets)

    def test_adjacent_articles_link_to_each_other(self):
        previous_relative = ROUTE + PREVIOUS + "/"
        previous_url = "https://site.invalid/" + previous_relative
        previous = ArticleContent((SITE / previous_relative / "index.html").read_text(encoding="utf-8"))
        current = ArticleContent((SITE / RELATIVE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(ARTICLE_URL, [urljoin(previous_url, href) for href in previous.links])
        self.assertIn(previous_url, [urljoin(ARTICLE_URL, href) for href in current.links])

    def test_masked_write_and_read_modify_write_examples(self):
        def merge_bytes(old, new, mask):
            for byte in range(4):
                if mask & (1 << byte):
                    field = 0xFF << (8 * byte)
                    old = (old & ~field) | (new & field)
            return old

        before = 0x00000002
        after = merge_bytes(before, 0xAABBCCDD, 0b0101)
        self.assertEqual(after, 0x00BB00DD)
        stale_a = merge_bytes(after, 0xAA, 0b0001)
        write_b = merge_bytes(after, 0xCC00, 0b0010)
        correct = merge_bytes(write_b, 0xAA, 0b0001)
        self.assertEqual(stale_a, 0x00BB00AA)
        self.assertEqual(write_b, 0x00BBCCDD)
        self.assertEqual(correct, 0x00BBCCAA)
        source = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8").upper()
        for value in (after, stale_a, write_b, correct):
            self.assertIn(f"0X{value:08X}", source)

    def test_static_figures_and_local_links(self):
        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        content = ArticleContent(page)
        discovered = {path.name for path in (SOURCE / "assets").glob("b03-*.svg")}
        self.assertTrue(set(DIAGRAMS).issubset(discovered), set(DIAGRAMS) - discovered)
        for filename in sorted(discovered):
            with self.subTest(diagram=filename):
                original = SOURCE / "assets" / filename
                published = SITE / ROUTE / "assets" / filename
                self.assertTrue(original.is_file())
                self.assertTrue(published.is_file())
                self.assertEqual(original.read_bytes(), published.read_bytes())
                self.assertEqual(ElementTree.parse(published).getroot().tag,
                                 "{http://www.w3.org/2000/svg}svg")
                self.assertTrue(any(urljoin(ARTICLE_URL, src) == GUIDE_URL + "assets/" + filename and alt.strip()
                                    for src, alt in content.images))

        for ref in [*content.links, *(src for src, _ in content.images)]:
            target = urlsplit(urljoin(ARTICLE_URL, ref))
            if target.netloc != "site.invalid":
                continue
            path = SITE / unquote(target.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            self.assertTrue(path.is_file(), (RELATIVE, ref))
            if path.suffix == ".svg":
                self.assertEqual(ElementTree.parse(path).getroot().tag, "{http://www.w3.org/2000/svg}svg")
            if path.suffix == ".html" and target.fragment:
                self.assertIn(unquote(target.fragment), ArticleContent(path.read_text(encoding="utf-8")).ids,
                              (RELATIVE, ref))


if __name__ == "__main__":
    unittest.main()
