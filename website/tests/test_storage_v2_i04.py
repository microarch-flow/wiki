"""Check SSD persistence, power-loss recovery, and published figures."""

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
SLUG = "i04-persistence-and-recovery"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "SSD 已经报告写入完成，突然断电后一定能读到新数据吗？"
DIAGRAMS = {"i04-volatile-write-cache.svg", "i04-mapping-recovery.svg"}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2I04Tests(unittest.TestCase):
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

    def test_recovery_mapping_and_versions(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        initial = self.section(article, "volatile-write-cache")
        initial_mappings = re.findall(
            r"^\| LBA (\d+) \| Block (\d+) / Page (\d+) \|", initial, re.M
        )
        self.assertEqual([tuple(map(int, row)) for row in initial_mappings],
                         [(100, 13, 0), (101, 13, 1)])
        self.assertRegex(initial, r"\| 无 \| Block 12 / Page 0 \| 空闲可编程页 \|")

        # Inherit both live mappings from the final stage of I03's GC diagram.
        previous = self.svg_text("i03-garbage-collection.svg")
        for logical, block, page in map(lambda row: tuple(map(int, row)), initial_mappings):
            positions = re.findall(rf"LBA {logical} → (\d+)/(\d+)", "\n".join(previous))
            self.assertEqual(tuple(map(int, positions[-1])), (block, page))

        recovery = self.section(article, "mapping-recovery")
        outcomes = re.findall(
            r"^\| [^|\n]+ \| Block (\d+) / Page (\d+)[，,]版本 (\d+) \| ([^|\n]+?) \|$",
            recovery, re.M,
        )
        self.assertEqual([tuple(map(int, row[:3])) for row in outcomes],
                         [(13, 0, 2), (13, 0, 2), (12, 0, 3)])
        self.assertEqual([row[3].startswith("需要") for row in outcomes], [True, True, False])
        self.assertIn("不再需要", outcomes[-1][3])

        # Persisted version records and recovery results in the SVG must
        # agree with the table; B must remain at the post-GC physical page.
        labels = "\n".join(self.svg_text("i04-mapping-recovery.svg"))
        committed = re.findall(r"LBA 100 v(\d+) → (\d+)/(\d+)", labels)
        self.assertEqual([tuple(map(int, row)) for row in committed],
                         [(int(version), int(block), int(page)) for block, page, version, _ in outcomes])
        self.assertEqual(re.findall(r"恢复[旧新] A（v(\d+)[，,]0x([0-9A-Fa-f]+)）", labels),
                         [("2", "3C"), ("2", "3C"), ("3", "5A")])
        self.assertIn("LBA 101 → 13/1", labels)

    def test_volatile_cache_and_flush_fua_boundaries(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        cache = self.section(article, "volatile-write-cache")
        self.assertIn("VWC", cache)
        labels = "\n".join(self.svg_text("i04-volatile-write-cache.svg"))
        self.assertIn("FUA = 0", labels)
        self.assertRegex(labels, r"LBA 100：新版 A[，,]版本 3[，,]0x5A")
        self.assertIn("CQ：成功", labels)
        self.assertEqual(re.findall(r"LBA 100 → (\d+/\d+)", labels), ["13/0", "13/0"])
        self.assertEqual(re.findall(r"LBA 101 → (\d+/\d+)", labels), ["13/1", "13/1"])
        self.assertEqual(re.findall(r"旧 A[，,]版本 2[，,]0x([0-9A-Fa-f]+)", labels), ["3C", "3C"])

        # Test the two protocol guarantees from the article's comparison
        # table: Flush covers earlier completed commands; FUA covers itself.
        semantics = self.section(article, "flush-and-fua")
        methods = re.findall(
            r"^\| ([^|\n]*(?:Write 再 Flush|FUA = 1)) \| ([^|\n]+?) \| ([^|\n]+?) \|$",
            semantics, re.M,
        )
        self.assertEqual(len(methods), 2)
        flush, fua = methods
        self.assertIn("Flush 成功", flush[1])
        self.assertIn("Write 已完成", flush[1])
        self.assertIn("已完成命令", flush[2])
        self.assertIn("Write 成功", fua[1])
        self.assertIn("该 Write", fua[2])
        self.assertIn("元数据", fua[2])

    def test_reader_facing_terms(self):
        # The author-facing IDs are allowed in filenames/links, but not used
        # as names of articles in the reader-facing body.
        rendered = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        article_html = re.search(r"<article\b[^>]*>(.*?)</article>", rendered, re.S)[1]
        visible = unescape(re.sub(r"<[^>]*>", "", article_html))
        self.assertNotRegex(visible, r"(?<![A-Za-z0-9])[A-L]\d{2}(?![A-Za-z0-9])")


if __name__ == "__main__":
    unittest.main()
