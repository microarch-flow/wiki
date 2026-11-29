"""Verify accelerator memory organization article, matrix examples and diagrams."""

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
SLUG = "j03-accelerator-memory-organization"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "一份权重在计算芯片的多层存储中，应该放在哪里？"
DIAGRAMS = {
    "j03-weight-path.svg", "j03-shared-vs-private.svg",
    "j03-residency-lifetime.svg", "j03-partial-sum-path.svg",
}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2J03Tests(unittest.TestCase):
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
        import itertools
        x = [(2, 1, 3, 4), (1, 2, 1, 2)]
        w_cols = [(3, 5, 2, 1), (1, 2, 3, 4)]
        states = [[list(itertools.accumulate(a * b for a, b in zip(row, col)))
                   for col in w_cols] for row in x]
        self.assertEqual(states, [[[6, 11, 17, 21], [2, 4, 13, 29]],
                                  [[3, 13, 15, 17], [1, 5, 8, 16]]])
        self.assertEqual([[v[-1] for v in row] for row in states], [[21, 29], [17, 16]])
        self.assertEqual([row[0][1] for row in states], [11, 13])
        self.assertEqual(sum(len(col) for col in w_cols), 8)
        # A single column slot is replaced in each round of each batch.
        slot = None
        bytes_moved = 0
        for j in (0, 1, 0, 1):
            if slot != j:
                bytes_moved += len(w_cols[j])
                slot = j
        self.assertEqual(bytes_moved, 16)
        self.assertEqual(sum(len(col) for col in w_cols), 8)
        self.assertEqual(2 * 4, 8)  # two private column copies
        self.assertEqual(4 * 2, 8)  # four output values, each 2 B
        self.assertEqual(2 * 2, 4)  # two partial sums, each 16 bit
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for phrase in ("W[0,0] = 3", "0x1000", "0x2004", "Y[0,0] = 21",
                       "Y[0,1] = 29", "Y[1,0] = 17", "Y[1,1] = 16", "16 B 降为 8 B"):
            self.assertIn(phrase, article)


if __name__ == "__main__":
    unittest.main()
