"""Check the SSD update walkthrough, mapping transitions, and published figures."""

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
SLUG = "i02-ftl-and-out-of-place-write"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "SSD 更新 A 页，为什么同一个 Block 中的 B 页不会丢失？"
DIAGRAMS = {"i02-mapping-transition.svg", "i02-write-path.svg"}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2I02Tests(unittest.TestCase):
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
        image_names = [Path(urlsplit(src).path).name for src, alt in content.images if alt.strip()]
        self.assertEqual(len(content.images), len(DIAGRAMS))
        self.assertCountEqual(image_names, DIAGRAMS)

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

    def test_teaching_example(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        # The same LBA-to-physical-page mapping must be inherited from I01.
        previous = (SOURCE / "i01-ssd-read-path.md").read_text(encoding="utf-8")
        previous_rows = re.findall(
            r"^\| LBA (\d+) \| Channel (\d+) / Die (\d+) / Plane (\d+) / Block (\d+) / Page (\d+) \|",
            previous, re.M,
        )
        self.assertEqual([tuple(map(int, row)) for row in previous_rows],
                         [(100, 1, 0, 0, 12, 0), (101, 1, 0, 0, 12, 1)])
        initial_rows = re.findall(r"^\| LBA (\d+) \| Block (\d+) / Page (\d+) \|", article, re.M)
        self.assertEqual([tuple(map(int, row)) for row in initial_rows],
                         [(100, 12, 0), (101, 12, 1)])

        # Programming a new page does not yet change the read mapping;
        # publishing it changes only A, never B.
        transitions = re.findall(
            r"^\| [^|]+ \| Block (\d+) / Page (\d+)[，,][^|]+ \| Block (\d+) / Page (\d+)[，,][^|]+ \|$",
            article, re.M,
        )
        self.assertEqual([tuple(map(int, row)) for row in transitions],
                         [(12, 0, 12, 1), (12, 0, 12, 1), (13, 0, 12, 1)])

        # Recompute the bit-change example rather than comparing only labels.
        bit_rows = re.findall(r"^\| [^|]*0x([0-9A-Fa-f]{2}) \| ((?:[01] \| ?){8})$", article, re.M)
        self.assertEqual([int(label, 16) for label, _ in bit_rows], [0xA5, 0x3C])
        bits = [[int(bit) for bit in re.findall(r"[01]", row)] for _, row in bit_rows]
        self.assertEqual([int("".join(map(str, row)), 2) for row in bits], [0xA5, 0x3C])
        self.assertEqual([7 - i for i, (old, new) in enumerate(zip(*bits)) if old == 0 and new == 1], [4, 3])

        # In the alternative full-page rewrite example the retained payload
        # must be 12 KiB, making the new page 16 KiB with the supplied 4 KiB.
        partial = article.split("{#partial-page-write}", 1)[1].split("\n## ", 1)[0]
        sizes = re.search(r"^\| [^|]*各 (\d+) KiB \| [^|]*?(\d+) KiB \| [^|]*?共 (\d+) KiB \|$", partial, re.M)
        self.assertIsNotNone(sizes)
        logical, supplied, page_size = map(int, sizes.groups())
        self.assertEqual((logical, supplied, page_size), (4, 4, 16))
        self.assertEqual(page_size, 4 * logical)
        self.assertIn(f"{page_size - supplied} KiB", partial)

    def test_reader_facing_terms(self):
        # The author-facing IDs are allowed in filenames/links, but not used
        # as names of articles in the reader-facing body.
        rendered = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        article_html = re.search(r"<article\b[^>]*>(.*?)</article>", rendered, re.S)[1]
        visible = unescape(re.sub(r"<[^>]*>", "", article_html))
        self.assertNotRegex(visible, r"(?<![A-Za-z0-9])[A-L]\d{2}(?![A-Za-z0-9])")


if __name__ == "__main__":
    unittest.main()
