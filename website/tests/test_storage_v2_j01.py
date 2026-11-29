"""Verify published system-memory hierarchy article and its diagrams."""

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
SLUG = "j01-system-memory-hierarchies"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "为什么 MCU、CPU、GPU 和 NPU 需要不同的存储层次？"
DIAGRAMS = {
    "j01-mcu-control-path.svg", "j01-cpu-cache-path.svg",
    "j01-gpu-thread-storage.svg", "j01-npu-explicit-path.svg",
}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2J01Tests(unittest.TestCase):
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
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertEqual(1024 * 16 * 4, 64 * 1024)
        self.assertIn("1,024 × 16 × 4 B = 64 KiB", article)
        windows = [set(range(i, i + 3)) for i in range(3)]
        self.assertEqual(sum(map(len, windows)), 9)
        self.assertEqual(len(set.union(*windows)), 5)


if __name__ == "__main__":
    unittest.main()
