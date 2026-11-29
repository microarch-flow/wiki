"""Check the SSD read walkthrough, example mapping, and published figures."""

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
ROUTE = "storage-v2/09-nonvolatile-storage/"
SLUG = "i01-ssd-read-path"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "向 SSD 请求一段数据，设备怎样找到并返回它？"
DIAGRAMS = {"i01-lba-mapping.svg", "i01-read-path.svg"}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2I01Tests(unittest.TestCase):
    def test_article_is_linked_and_indexed(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertEqual(article.splitlines()[0], "# " + TITLE)

        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{RELATIVE}">', page)
        guide = GuideContent((SITE / ROUTE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(HOST + RELATIVE, [urljoin(HOST + ROUTE, href) for href in guide.links])

        index = json.loads((SITE / "search/search_index.json").read_text(encoding="utf-8"))["docs"]
        matches = [item for item in index if unquote(item["location"]) == RELATIVE]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["title"].replace("\u200b", ""), TITLE)

        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        href = re.search(r'href="([^"]+)"', active[0])[1]
        self.assertEqual(urljoin(HOST + RELATIVE, unescape(href)), HOST + RELATIVE)

        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)[1]
        self.assertIn(f'<span aria-current="page">{TITLE}</span>', crumb)
        self.assertIn(HOST + ROUTE, [
            urljoin(HOST + RELATIVE, unescape(href)) for href in re.findall(r'href="([^"]+)"', crumb)
        ])

    def test_figures_and_local_links(self):
        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        content = GuideContent(page)
        image_names = {Path(urlsplit(src).path).name for src, alt in content.images if alt.strip()}
        self.assertEqual(image_names, DIAGRAMS)

        figures = re.findall(r'<figure\b[^>]*>(.*?)</figure>', page, re.S)
        for name in DIAGRAMS:
            with self.subTest(diagram=name):
                original = SOURCE / "assets" / name
                published = SITE / ROUTE / "assets" / name
                self.assertEqual(original.read_bytes(), published.read_bytes())
                svg = ElementTree.parse(published).getroot()
                self.assertEqual(svg.tag, SVG + "svg")
                title, desc = svg.find(SVG + "title"), svg.find(SVG + "desc")
                self.assertIsNotNone(title)
                self.assertIsNotNone(desc)
                self.assertTrue(title.text.strip())
                self.assertTrue(desc.text.strip())
                self.assertEqual(svg.get("role"), "img")
                labelled = svg.get("aria-labelledby", "").split()
                self.assertIn(title.get("id"), labelled)
                self.assertIn(desc.get("id"), labelled)
                captioned = [figure for figure in figures
                             if re.search(r'<img\b[^>]*src="[^"]*' + re.escape(name) + r'"', figure)]
                self.assertEqual(len(captioned), 1)
                self.assertRegex(captioned[0], r'(?s)<figcaption[^>]*>\s*\S.*?</figcaption>')

        for ref in [*content.links, *(src for src, _ in content.images)]:
            target = urlsplit(urljoin(HOST + RELATIVE, ref))
            if target.netloc != "site.invalid":
                continue
            path = SITE / unquote(target.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            self.assertTrue(path.is_file(), (RELATIVE, ref))
            if target.fragment and path.suffix == ".html":
                self.assertIn(f'id="{unquote(target.fragment)}"', path.read_text(encoding="utf-8"),
                              (RELATIVE, ref))

    def test_teaching_example_and_reader_facing_terms(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        rows = re.findall(
            r"^\| LBA (\d+) \| Channel (\d+) / Die (\d+) / Plane (\d+) / Block (\d+) / Page (\d+)"
            r" \| ([AB])，(\d+) KiB \|$", article, re.M
        )
        self.assertEqual(len(rows), 2)
        mapped = {
            label: (int(lba), tuple(map(int, (channel, die, plane, block, page))), int(size))
            for lba, channel, die, plane, block, page, label, size in rows
        }
        self.assertEqual(mapped, {"A": (100, (1, 0, 0, 12, 0), 4),
                                  "B": (101, (1, 0, 0, 12, 1), 4)})
        # The tutorial carries forward the previous NAND example: two pages
        # in the same erase block, not two unrelated physical locations.
        previous = ROOT / "series/storage-v2/08-nonvolatile-media/h03-nand-program-and-erase.md"
        self.assertIn("每页保存 4 KiB 数据", previous.read_text(encoding="utf-8"))

        # The author-facing IDs are allowed in filenames/links, but not used
        # as names of articles in the reader-facing body.
        rendered = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        article_html = re.search(r"<article\b[^>]*>(.*?)</article>", rendered, re.S)[1]
        visible = unescape(re.sub(r"<[^>]*>", "", article_html))
        self.assertNotRegex(visible, r"(?<![A-Za-z0-9])[A-L]\d{2}(?![A-Za-z0-9])")


if __name__ == "__main__":
    unittest.main()
