"""Check the SSD garbage collection, write amplification, and published figures."""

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
SLUG = "i03-garbage-collection-and-write-amplification"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "主机只写入了 4 KiB，为什么 SSD 实际写入的数据可能更多？"
DIAGRAMS = {"i03-garbage-collection.svg", "i03-write-amplification.svg"}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2I03Tests(unittest.TestCase):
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

    @staticmethod
    def section(article: str, anchor: str) -> str:
        return article.split("{#" + anchor + "}", 1)[1].split("\n## ", 1)[0]

    @staticmethod
    def svg_text(name: str) -> list[str]:
        root = ElementTree.parse(SOURCE / "assets" / name).getroot()
        return ["".join(node.itertext()).strip() for node in root.iter(SVG + "text")]

    def test_gc_preserves_the_inherited_mapping_and_reclaims_space(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        previous = (SOURCE / "i02-ftl-and-out-of-place-write.md").read_text(encoding="utf-8")
        # The starting point is exactly the final mapping in I02.
        previous_mappings = re.findall(
            r"^\| [^|]+ \| Block (\d+) / Page (\d+)[，,][^|]+ \| Block (\d+) / Page (\d+)[，,][^|]+ \|$",
            self.section(previous, "mapping-update"), re.M,
        )
        self.assertEqual(tuple(map(int, previous_mappings[-1])), (13, 0, 12, 1))

        start = self.section(article, "free-space")
        pages = re.findall(r"^\| Page (\d+) \| ([^|]+?) \| ([^|]+?) \|$", start, re.M)
        self.assertEqual([int(row[0]) for row in pages], list(range(4)))
        # Count the page states, including the two previously invalidated pages.
        initial_free = sum("空闲" in cell for row in pages for cell in row[1:])
        initial_invalid = sum("无效" in cell for row in pages for cell in row[1:])
        initial_valid = len(pages) * 2 - initial_free - initial_invalid
        self.assertEqual((initial_free, initial_invalid, initial_valid), (3, 3, 2))
        self.assertIn("LBA 100", pages[0][2])
        self.assertIn("LBA 101", pages[1][1])

        gc = self.section(article, "garbage-collection")
        counts = [tuple(map(int, row)) for row in re.findall(
            r"^\| [^|\n]+ \| (\d+) \| (\d+) \|$", gc, re.M
        )]
        valid_in_victim = sum("LBA " in row[1] for row in pages)
        after_copy = initial_free - valid_in_victim
        after_erase = after_copy + len(pages)
        self.assertEqual(counts, [(initial_valid, initial_free), (initial_valid, after_copy),
                                  (initial_valid, after_copy), (initial_valid, after_erase)])
        self.assertEqual(after_erase - initial_free, initial_invalid)
        self.assertIn("4 − 1 = 3", gc)

        # The GC illustration must follow the same four stages, not just show
        # the final state. Only B moves; the logical-to-physical mapping of A stays.
        labels = self.svg_text("i03-garbage-collection.svg")
        free_counts = [int(value) for label in labels
                       for value in re.findall(r"两块空闲：\s*(\d+)", label)]
        self.assertEqual(free_counts, [free for _, free in counts])
        mappings = {lba: [tuple(map(int, (block, page))) for label in labels
                          for block, page in re.findall(rf"LBA {lba} → (\d+)/(\d+)", label)]
                    for lba in (100, 101)}
        self.assertEqual(mappings[100], [(13, 0)] * 4)
        self.assertEqual(mappings[101], [(12, 1)] * 2 + [(13, 1)] * 2)

    def test_write_amplification_and_reclamation_cost(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        waf = self.section(article, "write-amplification")

        def kbytes(cell: str) -> int:
            return int(cell.strip().removesuffix(" KiB"))

        rows = re.findall(
            r"^\| ([^|\n]+) \| (\d+(?: KiB)?) \| (\d+(?: KiB)?) \| (\d+(?: KiB)?) \|$",
            waf, re.M,
        )
        self.assertEqual(len(rows), 4)
        operations = [tuple(kbytes(cell) for cell in row[1:]) for row in rows[:-1]]
        self.assertEqual(operations, [(4, 0, 4), (0, 4, 4), (0, 0, 0)])
        total = tuple(map(sum, zip(*operations)))
        self.assertEqual(total, tuple(kbytes(cell) for cell in rows[-1][1:]))
        host, read, programmed = total
        self.assertEqual((host, read, programmed), (4, 4, 8))
        self.assertEqual(programmed / host, 2)
        self.assertIn("8 KiB ÷ 4 KiB = 2", waf)
        self.assertTrue(any("8 KiB ÷ 4 KiB = 2" in label
                            for label in self.svg_text("i03-write-amplification.svg")))

        victim = self.section(article, "victim-selection")
        costs = [tuple(map(int, row)) for row in re.findall(
            r"^\| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", victim, re.M
        )]
        self.assertEqual([row[0] for row in costs], [0, 1, 3, 4])
        for valid, invalid, moves, erased_pages, net_gain in costs:
            with self.subTest(valid_pages=valid):
                self.assertEqual(valid + invalid, erased_pages)
                self.assertEqual(erased_pages, 4)
                self.assertEqual(moves, valid)
                self.assertEqual(net_gain, erased_pages - moves)
                self.assertEqual(net_gain, invalid)
        self.assertIn("回收净增加的空闲页数 = N − V", victim)
        self.assertIn("WAF = N ÷ (N − V)", victim)
        # The full-block case gains no space, so the cycle formula requires N > V.
        self.assertEqual(costs[-1][-1], 0)

    def test_overprovisioning_denominators(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        op = self.section(article, "overprovisioning")
        sizes = re.search(r"(\d+) GiB 可管理.*?(\d+) GiB 的逻辑数据容量", op)
        self.assertIsNotNone(sizes)
        physical, user = map(int, sizes.groups())
        spare = physical - user
        self.assertEqual((physical, user, spare), (100, 80, 20))
        self.assertIn(f"容量差为 {spare} GiB", op)
        self.assertIn(f"{100 * spare / user:g}%", op)
        self.assertIn(f"{100 * spare / physical:g}%", op)

    def test_reader_facing_terms(self):
        # The author-facing IDs are allowed in filenames/links, but not used
        # as names of articles in the reader-facing body.
        rendered = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        article_html = re.search(r"<article\b[^>]*>(.*?)</article>", rendered, re.S)[1]
        visible = unescape(re.sub(r"<[^>]*>", "", article_html))
        self.assertNotRegex(visible, r"(?<![A-Za-z0-9])[A-L]\d{2}(?![A-Za-z0-9])")


if __name__ == "__main__":
    unittest.main()
