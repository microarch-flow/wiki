"""Check HBF write and maintenance examples, source version, and published figures."""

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
SLUG = "i06-hbf-write-and-maintenance"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "HBF 更新一个 NAND Block 时，谁负责保护仍然有效的数据？"
DIAGRAMS = {"i06-hbf-block-erase.svg", "i06-hbf-block-rewrite.svg", "i06-hbf-write-path.svg"}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2I06Tests(unittest.TestCase):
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

    def test_article_plan_and_guide_agree(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        anchors = re.findall(r"^## .+? \{#([^}]+)\}", article, re.M)
        self.assertEqual(anchors, ["hbf-block-erase", "hbf-block-rewrite", "hbf-write-path",
                                   "hbf-write-recovery", "hbf-management-boundary", "hbf-refresh"])
        guide = (SOURCE / "README.md").read_text(encoding="utf-8")
        plan = (ROOT / "docs/storage-v2-plan.md").read_text(encoding="utf-8")
        guide_rows = re.findall(r"^\| I06 \| (.*?) \| (.*?) \| (.*?) \| (.*?) \|$", guide, re.M)
        plan_rows = re.findall(r"^\| I06 \| (.*?) \| (.*?) \| (.*?) \| `(.*?)` \| (.*?) \|$", plan, re.M)
        self.assertEqual(len(guide_rows), 1)
        self.assertEqual(len(plan_rows), 1)
        link, scope, prerequisites, status = guide_rows[0]
        self.assertEqual(link, f"[{TITLE}]({SLUG}.md)")
        self.assertTrue(status.startswith("初稿完成"))
        self.assertEqual(plan_rows[0], (TITLE, scope, prerequisites, f"{SLUG}.md", status))

    def test_block_erase_rewrite_and_address_mapping(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        erase = self.section(article, "hbf-block-erase")
        rows = re.findall(r"^\| ([AB]) \| ([^|]+?) \| ([^|]+?) \|$", erase, re.M)
        self.assertEqual([row[0] for row in rows], ["A", "B"])
        a, b = rows
        self.assertEqual([re.findall(r"Page (\d+)", " ".join(row[1:])) for row in rows],
                         [["0", "0"], ["1", "1"]])
        self.assertEqual(re.findall(r"0x([0-9A-Fa-f]{2})", " ".join(a[1:])), ["A5", "3C"])
        self.assertIn("内容不变", b[2])

        # In the previous teaching mapping, consecutive global 4 KiB
        # stripes go to consecutive channels, not consecutive physical pages.
        previous = (SOURCE / "i05-hbf-architecture-and-read.md").read_text(encoding="utf-8")
        previous_mapping = self.section(previous, "host-address-mapping")
        row = re.search(r"^\| `0x5000` \| (\d+) \| (\d+) \| `(0x[0-9A-Fa-f]+)` \|$",
                        previous_mapping, re.M)
        self.assertIsNotNone(row)
        self.assertEqual((int(row[1]), int(row[2]), int(row[3], 16)), (5, 0, 0))
        stripe = 4 * 1024
        self.assertEqual(divmod(0x5000 // stripe, 16), (0, 5))
        self.assertEqual(divmod(0x6000 // stripe, 16), (0, 6))
        self.assertIn("`0x5000`", erase)
        self.assertIn("`0x6000`", erase)
        self.assertIn("Channel 5", erase)
        self.assertIn("Channel 6", erase)
        rewrite = self.section(article, "hbf-block-rewrite")
        self.assertIn(f"{stripe} × s", rewrite)

        # Both drawings start from the same values. The unsafe path loses B;
        # the conservative rewrite saves B outside the block before erasing.
        unsafe = "\n".join(self.svg_text("i06-hbf-block-erase.svg"))
        safe = "\n".join(self.svg_text("i06-hbf-block-rewrite.svg"))
        self.assertRegex(unsafe, r"Page 0[^\n]*0xA5")
        self.assertRegex(unsafe, r"Page 1[^\n]*B（有效）")
        self.assertRegex(unsafe, r"Page 0：擦除态\nPage 1：擦除态")
        self.assertRegex(unsafe, r"Page 0[^\n]*0x3C[^\n]*\nPage 1[^\n]*B 已丢失")
        self.assertLess(safe.index("旧 B 的副本"), safe.index("写 Page 0"))
        self.assertRegex(safe, r"Page 0[^\n]*0x3C[^\n]*\nPage 1[^\n]*擦除态")
        self.assertRegex(safe, r"Page 0[^\n]*0x3C[^\n]*\nPage 1[^\n]*内容不变")

    def test_write_granularity_and_source_version(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertIn("v0.7.0（2026-08-03）", article)
        self.assertIn("https://www.opencompute.org/documents/ocp-hbf-architecture-specification-v0-7-0-final-pdf/", article)
        write = self.section(article, "hbf-write-path")
        labels = "\n".join(self.svg_text("i06-hbf-write-path.svg"))
        page_bytes, unit_bytes = 4096, 64
        count = page_bytes // unit_bytes
        self.assertIn(f"{page_bytes} ÷ {unit_bytes} = {count}", write)
        self.assertIn(f"{count}×{unit_bytes} B", labels)
        self.assertIn(f"第一笔 {unit_bytes} B", labels)
        self.assertIn(f"其余 {count - 1} 笔 {unit_bytes} B", labels)
        self.assertLess(labels.index("开始收集期限"), labels.index("收齐 4 KiB"))
        self.assertLess(labels.index("收齐 4 KiB"), labels.index("页编程"))
        self.assertLess(labels.index("页编程"), labels.index("返回各写命令响应"))
        self.assertIn("ECC", labels)
        self.assertIn("Core Die", labels)
        self.assertIn("ID + 状态", labels)
        self.assertIn("v0.7.0", labels)

    def test_write_amplification_observation_boundaries(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        boundary = self.section(article, "hbf-management-boundary")
        rows = re.findall(r"^\| (应用[^|]+|Host[^|]+|NAND[^|]+) \| (\d+) KiB \|$", boundary, re.M)
        self.assertEqual([row[0].split()[0] for row in rows], ["应用要求更新的新", "Host", "NAND"])
        app, host, nand = [int(row[1]) for row in rows]
        self.assertEqual((app, host, nand), (4, 8, 8))
        self.assertEqual(nand / host, 1)
        self.assertEqual(nand / app, 2)
        self.assertIn(f"{nand} KiB ÷ {host} KiB = {nand / host:g}", boundary)
        self.assertIn(f"{nand} KiB ÷ {app} KiB = {nand / app:g}", boundary)

    def test_reader_facing_terms(self):
        # The author-facing IDs are allowed in filenames/links, but not used
        # as names of articles in the reader-facing body.
        rendered = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        article_html = re.search(r"<article\b[^>]*>(.*?)</article>", rendered, re.S)[1]
        visible = unescape(re.sub(r"<[^>]*>", "", article_html))
        self.assertNotRegex(visible, r"(?<![A-Za-z0-9])[A-L]\d{2}(?![A-Za-z0-9])")


if __name__ == "__main__":
    unittest.main()
