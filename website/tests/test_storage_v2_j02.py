"""Verify the multichannel and NUMA article, teaching model and diagrams."""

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
SLUG = "j02-multichannel-and-numa"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "增加内存通道或者处理器后，为什么一个地址不能使用全部带宽？"
DIAGRAMS = {
    "j02-channel-striping.svg", "j02-local-remote-path.svg",
    "j02-page-placement.svg", "j02-traffic-distribution.svg",
}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2J02Tests(unittest.TestCase):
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
        from collections import Counter

        def locate(pa):
            node, offset = divmod(pa, 16 * 1024)
            block = offset // 64
            return node, block % 2

        self.assertEqual([locate(a) for a in (0, 64, 128, 192)],
                         [(0, 0), (0, 1), (0, 0), (0, 1)])
        self.assertEqual([locate(a) for a in (0, 128, 256, 384)], [(0, 0)] * 4)
        self.assertEqual(Counter(locate(a) for a in range(48, 80)),
                         {(0, 0): 16, (0, 1): 16})
        self.assertEqual(locate(0x1000), (0, 0))
        self.assertEqual(locate(0x5000), (1, 0))
        self.assertEqual(Counter(locate(a) for a in range(0x1000, 0x2000, 64)),
                         {(0, 0): 32, (0, 1): 32})
        self.assertEqual(1600 * 8 / 1000, 12.8)
        self.assertEqual(2 * 12.8, 25.6)
        self.assertEqual(4 * 12.8, 51.2)

        for page_starts, totals, remote in [((0x1000, 0x2000), [8192, 0], 4096),
                                            ((0x1000, 0x5000), [4096, 4096], 0)]:
            traffic = [0, 0]
            cross_node = 0
            for source, start in enumerate(page_starts):
                for pa in range(start, start + 4096, 64):
                    node, channel = locate(pa)
                    traffic[node] += 64
                    if source != node:
                        cross_node += 64
            self.assertEqual(traffic, totals)
            self.assertEqual(cross_node, remote)
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for phrase in ("0x00403000", "0x00404000", "0x1000", "0x2000", "0x5000", "51.2 GB/s"):
            self.assertIn(phrase, article)


if __name__ == "__main__":
    unittest.main()
