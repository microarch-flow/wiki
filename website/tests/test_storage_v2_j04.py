"""Verify heterogeneous memory and expansion article and its teaching model."""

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
SLUG = "j04-heterogeneous-memory-and-expansion"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "内存容量不足时，为什么不能直接把新增容量当成同一种内存？"
DIAGRAMS = {
    "j04-address-and-path.svg", "j04-cpu-gpu-memory.svg",
    "j04-tier-page-migration.svg", "j04-pool-expansion-sharing.svg",
}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2J04Tests(unittest.TestCase):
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
        page_size = 4096
        virtual = {"A": 0x00403000, "B": 0x00404000}
        mapping = {"A": 0x1000, "B": 0x8000}
        free = {0x9000}
        local_frames = set(range(0, 0x4000, page_size))
        cxl_frames = set(range(0x8000, 0xA000, page_size))
        self.assertEqual(len(local_frames) * page_size, 16 * 1024)
        self.assertEqual(len(cxl_frames) * page_size, 8 * 1024)
        self.assertEqual(virtual["B"] - virtual["A"], page_size)
        self.assertEqual(mapping["A"] + 4, 0x1004)
        self.assertEqual(mapping["B"] + 4, 0x8004)
        self.assertEqual(mapping["B"] + 4 - 0x8000, 4)
        self.assertEqual(0x9000 - 0x8000, 0x1000)
        requests = {"A": 1, "B": 100}
        def lower_tier_count():
            return sum(requests[p] for p, frame in mapping.items() if frame in cxl_frames)
        self.assertEqual(lower_tier_count(), 100)
        moved = 0
        for name, destination in [("A", 0x9000), ("B", 0x1000)]:
            self.assertIn(destination, free)
            source = mapping[name]
            free.remove(destination)
            moved += page_size
            mapping[name] = destination
            free.add(source)
        self.assertEqual(mapping, {"A": 0x9000, "B": 0x1000})
        self.assertEqual(free, {0x8000})
        self.assertEqual(moved, 8 * 1024)
        self.assertEqual(lower_tier_count(), 1)
        self.assertEqual(128 + 128, 256)
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for phrase in ("0x00403004", "0x00404004", "0x1004", "0x8004", "0x9000",
                       "256 GiB", "8 KiB 的逻辑复制数据量"):
            self.assertIn(phrase, article)


if __name__ == "__main__":
    unittest.main()
