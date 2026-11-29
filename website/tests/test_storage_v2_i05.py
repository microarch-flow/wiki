"""Check HBF read-path teaching examples, source version, and published figures."""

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
SLUG = "i05-hbf-architecture-and-read"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "NAND 的单次读取较慢，HBF 怎样向计算芯片提供高带宽？"
DIAGRAMS = {"i05-hbf-organization.svg", "i05-hbf-address-mapping.svg", "i05-hbf-read-path.svg"}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2I05Tests(unittest.TestCase):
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
        self.assertEqual(anchors, ["hbf-organization", "host-address-mapping",
                                   "hbf-read-path", "parallel-bandwidth"])
        guide = (SOURCE / "README.md").read_text(encoding="utf-8")
        plan = (ROOT / "docs/storage-v2-plan.md").read_text(encoding="utf-8")
        guide_rows = re.findall(r"^\| I05 \| (.*?) \| (.*?) \| (.*?) \| (.*?) \|$", guide, re.M)
        plan_rows = re.findall(r"^\| I05 \| (.*?) \| (.*?) \| (.*?) \| `(.*?)` \| (.*?) \|$", plan, re.M)
        self.assertEqual(len(guide_rows), 1)
        self.assertEqual(len(plan_rows), 1)
        link, scope, prerequisites, status = guide_rows[0]
        self.assertEqual(link, f"[{TITLE}]({SLUG}.md)")
        self.assertTrue(status.startswith("初稿完成"))
        self.assertEqual(plan_rows[0], (TITLE, scope, prerequisites, f"{SLUG}.md", status))

    def test_teaching_address_mapping(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        mapping = self.section(article, "host-address-mapping")
        rows = re.findall(
            r"^\| `(0x[0-9A-Fa-f]+)` \| (\d+) \| (\d+) \| `(0x[0-9A-Fa-f]+)` \|$",
            mapping, re.M,
        )
        self.assertEqual([int(row[0], 16) for row in rows], [0, 0x5000, 0xF000, 0x10000])
        stripe, channels = 4 * 1024, 16
        for address, channel, local_page, local_address in rows:
            with self.subTest(address=address):
                p, offset = divmod(int(address, 16), stripe)
                page, target = divmod(p, channels)
                self.assertEqual((int(channel), int(local_page), int(local_address, 16)),
                                 (target, page, page * stripe + offset))

        # The first full round-robin stripe cycle and the wrapped examples
        # depicted by the SVG must agree with the worked address table.
        labels = "\n".join(self.svg_text("i05-hbf-address-mapping.svg"))
        stripes = re.findall(r"^(0x[0-9A-Fa-f]+)\nChannel (\d+)$", labels, re.M)
        self.assertEqual([(int(address, 16), int(channel)) for address, channel in stripes],
                         [(channel * stripe, channel) for channel in range(channels)])
        for address, channel, local_page, local_address in rows[1::2]:
            row = rf"全局地址 {address}\nChannel {channel}[^\n]*\n局部 page {local_page}\n局部字节地址：{local_address}"
            self.assertRegex(labels, row)

    def test_read_granularity_and_source_version(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        organization = self.section(article, "hbf-organization")
        self.assertIn("16", organization)
        self.assertIn("AXI", organization)
        self.assertIn("UCIe", organization)
        organization_labels = "\n".join(self.svg_text("i05-hbf-organization.svg"))
        self.assertIn("AXI over UCIe", organization_labels)
        self.assertIn("TSV", organization_labels)
        self.assertIn("ECC", organization_labels)

        self.assertIn("v0.7.0（2026-08-03）", article)
        self.assertIn("https://www.opencompute.org/documents/ocp-hbf-architecture-specification-v0-7-0-final-pdf/", article)
        read = self.section(article, "hbf-read-path")
        labels = "\n".join(self.svg_text("i05-hbf-read-path.svg"))
        page_bytes, unit_bytes = 4096, 64
        count = page_bytes // unit_bytes
        self.assertIn(f"{page_bytes} ÷ {unit_bytes} = {count}", read)
        self.assertIn("`0xFC0`", read)
        self.assertEqual((count - 1) * unit_bytes, 0xFC0)
        self.assertIn(f"全部 {count} 个 {unit_bytes} B 事务完成", labels)
        self.assertIn("4 KiB 数据页", labels)
        self.assertIn("Page buffer", labels)
        self.assertIn("Cache miss", labels)
        self.assertIn("Cache hit", labels)
        self.assertIn("ECC", labels)
        self.assertRegex(labels, r"读 64 B\n局部字节地址 0x0，ID 0")
        self.assertRegex(labels, r"后续读 64 B\n局部字节地址 0x40，ID 1")

        bandwidth = self.section(article, "parallel-bandwidth")
        calculation = re.search(
            r"(\d+) × (\d+) × (\d+) × 10⁹ / (\d+) × (\d+)% = ([\d.]+) TB/s",
            bandwidth,
        )
        self.assertIsNotNone(calculation)
        count, lanes, speed, bits_per_byte, efficiency = map(int, calculation.groups()[:5])
        self.assertEqual((count, lanes, speed, bits_per_byte, efficiency), (16, 64, 32, 8, 75))
        self.assertAlmostEqual(count * lanes * speed * 1e9 / bits_per_byte * (efficiency / 100) / 1e12,
                               float(calculation.group(6)))

    def test_reader_facing_terms(self):
        # The author-facing IDs are allowed in filenames/links, but not used
        # as names of articles in the reader-facing body.
        rendered = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        article_html = re.search(r"<article\b[^>]*>(.*?)</article>", rendered, re.S)[1]
        visible = unescape(re.sub(r"<[^>]*>", "", article_html))
        self.assertNotRegex(visible, r"(?<![A-Za-z0-9])[A-L]\d{2}(?![A-Za-z0-9])")


if __name__ == "__main__":
    unittest.main()
