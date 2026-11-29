"""Check register-file examples and their public reading path."""

from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[2]
ROUTE = "storage-v2/03-on-chip-storage/"
SOURCE = ROOT / "series" / ROUTE
DOCS = ROOT / ".site-build/docs"
SITE = ROOT / ".site-build/site"
SLUG = "c01-register-file"
TITLE = "一条指令需要多个操作数，Register File 怎样同时提供它们？"
RELATIVE = ROUTE + SLUG + "/"
HOST = "https://site.invalid/"
ARTICLE_URL = HOST + RELATIVE
GUIDE_URL = HOST + ROUTE
DIAGRAMS = {
    "c01-operand-access.svg", "c01-banked-rf.svg", "c01-vector-lanes.svg",
}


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


class StorageV2C01Tests(unittest.TestCase):
    def test_article_title_guide_navigation_and_search(self):
        source = SOURCE / f"{SLUG}.md"
        self.assertEqual(source.read_text(encoding="utf-8").splitlines()[0], "# " + TITLE)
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
        content = ArticleContent(page)
        self.assertIn(GUIDE_URL, [urljoin(ARTICLE_URL, href) for href in content.links])

        entries = json.loads((SITE / "search/search_index.json").read_text(encoding="utf-8"))["docs"]
        indexed = [entry for entry in entries if unquote(entry["location"]) == RELATIVE]
        self.assertEqual(len(indexed), 1)
        self.assertEqual(indexed[0]["title"].replace("\u200b", ""), TITLE)

        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        href = re.search(r'href="([^"]+)"', active[0])[1]
        self.assertEqual(urljoin(ARTICLE_URL, unescape(href)), ARTICLE_URL)

        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)[1]
        self.assertIn(f'<span aria-current="page">{TITLE}</span>', crumb)
        crumb_targets = [urljoin(ARTICLE_URL, unescape(href)) for href in re.findall(r'href="([^"]+)"', crumb)]
        self.assertIn(GUIDE_URL, crumb_targets)
        self.assertIn(HOST + "storage-v2/", crumb_targets)

    def test_static_figures_and_local_links(self):
        content = ArticleContent((SITE / RELATIVE / "index.html").read_text(encoding="utf-8"))
        discovered = {path.name for path in (SOURCE / "assets").glob("c01-*.svg")}
        self.assertTrue(DIAGRAMS.issubset(discovered), DIAGRAMS - discovered)
        for name in sorted(discovered):
            with self.subTest(diagram=name):
                original = SOURCE / "assets" / name
                published = SITE / ROUTE / "assets" / name
                self.assertEqual(original.read_bytes(), published.read_bytes())
                root = ElementTree.parse(published).getroot()
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertTrue(any(urljoin(ARTICLE_URL, src) == GUIDE_URL + "assets/" + name and alt.strip()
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

    def test_teaching_examples_are_consistent(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")

        # Read the register/table values, not only a duplicate hard-coded calculation.
        initial = {}
        for number, decimal, binary, value in re.findall(
                r"^\| x(\d+) \| (\d+) \| `([01]{5})` \| (\d+) \|$", article, re.M):
            self.assertEqual(int(number), int(decimal))
            self.assertEqual(int(number), int(binary, 2))
            initial[int(number)] = int(value)
        self.assertTrue({1, 2, 3, 6}.issubset(initial))
        self.assertEqual(initial[6], 0)
        self.assertEqual(initial[1] + initial[2], 5)

        mapping = {}
        for number, bank, local in re.findall(
                r"^\| x(\d+) \| (\d+) \| (\d+) \|$", article, re.M):
            number, bank, local = int(number), int(bank), int(local)
            self.assertEqual((bank, local), (number % 2, number // 2))
            mapping[number] = bank
        self.assertTrue({1, 2, 3, 6}.issubset(mapping))
        self.assertNotEqual(mapping[1], mapping[2])
        self.assertEqual(mapping[1], mapping[3])

        # Check operation counts and byte totals against the stated 32-bit entry width.
        width_bytes = 32 // 8
        demands = dict((kind, tuple(map(int, (demand, demand_bytes, ports, capacity))))
                       for kind, demand, demand_bytes, ports, capacity in re.findall(
                            r"^\| (一批源操作数|一批计算结果) \| (\d+) 次[读写]（(\d+) B） \| (\d+) 次[读写]（(\d+) B） \|$",
                            article, re.M))
        self.assertEqual(demands, {"一批源操作数": (4, 16, 2, 8), "一批计算结果": (2, 8, 1, 4)})
        for demand, demand_bytes, ports, capacity in demands.values():
            self.assertEqual(demand_bytes, demand * width_bytes)
            self.assertEqual(capacity, ports * width_bytes)
            self.assertEqual((demand + ports - 1) // ports, 2)

        vectors = {}
        for vector, a, b, c, d in re.findall(
                r"^\| (Vx|Vw|Vy(?:（计算后）)?) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", article, re.M):
            vectors[vector[:2]] = tuple(map(int, (a, b, c, d)))
        self.assertEqual(set(vectors), {"Vx", "Vw", "Vy"})
        self.assertEqual(vectors["Vy"], tuple(x + w for x, w in zip(vectors["Vx"], vectors["Vw"])))
        self.assertEqual(len(vectors["Vx"]) * width_bytes, 16)


if __name__ == "__main__":
    unittest.main()
