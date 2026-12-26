"""Check the examples and routes readers meet before choosing a series."""

from html import unescape
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit


ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / ".site-build/site"


def article(path):
    html = (SITE / path / "index.html").read_text(encoding="utf-8")
    return re.search(r"<article\b[^>]*>(.*?)</article>", html, re.S)[1]


class ReadingPaths(unittest.TestCase):
    def test_homepage_destinations_and_anchors(self):
        home = article("")
        self.assertIn('class="token-trace"', home)
        for ref in re.findall(r'(?:href|src)="([^"]+)"', home):
            url = urlsplit(urljoin("https://wiki.invalid/", unescape(ref)))
            if url.netloc != "wiki.invalid":
                continue
            with self.subTest(ref=ref):
                target = SITE / unquote(url.path[1:])
                if target.is_dir():
                    target /= "index.html"
                self.assertTrue(target.is_file())
                if url.fragment:
                    self.assertIn(f'id="{unquote(url.fragment)}"', target.read_text(encoding="utf-8"))

    def test_topic_reading_order_and_links(self):
        for series in ("storage-v2", "interconnect-v2", "series/compiler-runtime"):
            docs = SITE.parent / "docs" / series
            for guide in docs.glob("*/README.md"):
                with self.subTest(guide=guide.parent.name, series=series):
                    rows = re.findall(r"^\| ([A-R]\d{2}) \| \[[^\]]+\]\(([^)]+)\.md\)",
                                      guide.read_text(encoding="utf-8"), re.M)
                    body = article(Path(series) / guide.parent.name)
                    section = re.search(r'<div class="guide-reading">(.*?)</div>', body, re.S)
                    self.assertTrue(rows)
                    self.assertIsNotNone(section)
                    self.assertIn('href="#计划阅读顺序"', unquote(body))
                    self.assertIn('id="计划阅读顺序"', body)
                    codes = re.findall(r'class="guide-code">([^<]+)</span>', section[1])
                    links = re.findall(r'<strong><a href="([^"]+)/">', section[1])
                    self.assertEqual(codes, [code for code, _ in rows])
                    self.assertEqual(links, [slug for _, slug in rows])

    def test_interconnect_equations(self):
        root = SITE.parent / "docs" / "interconnect-v2"
        for source in root.glob("*/*.md"):
            text = source.read_text(encoding="utf-8")
            if "$$" not in text:
                continue
            with self.subTest(source=source.name):
                body = article(source.relative_to(SITE.parent / "docs").with_suffix(""))
                self.assertNotIn("$$", body)
                self.assertEqual(body.count('<div class="arithmatex">'), text.count("$$") // 2)

    def test_two_column_schedule(self):
        body = article("series/compiler-runtime/03-mapping-and-planning/c03-static-execution-planning")
        self.assertEqual(body.count('id="schedule-lab"'), 1)
        self.assertEqual(re.findall(r'name="schedule" value="(\w+)"', body),
                         ["store", "load", "dual", "port"])
        # Independent resource constraints: load and store share a DMA. Only
        # the two independent banks can accept a fill during column 0 compute.
        table = body.split('id="schedule-lab"', 1)[1].split("</table>", 1)[0]
        times = re.findall(r"<td[^>]*>(\d+)</td>\s*<td[^>]*>(\d+)</td>", table)
        for row, (load, store) in enumerate([(8, 6), (6, 8), (2, 6), (6, 8)]):
            self.assertGreaterEqual(abs(load - store), 2)
            start = max(6, load + 2)
            finish = max(start + 4, store + 2) + 2
            self.assertEqual(times[row], (str(start), str(finish)))

    def test_generation_and_transfer_examples(self):
        home = article("")
        for first, gap in [(100, 20), (60, 40)]:
            self.assertEqual(first + 2 * gap, 140)
            self.assertIn(f"{first} + 4 × {gap} = {first + 4 * gap} ms", home)
        params = 2 * 64 * (64 + 32 + 128)
        kv_per_position = 2 * 2 * 16 * 2
        self.assertEqual([params * 2 // (b * kv_per_position) for b in [1, 4]], [448, 112])
        p2p = article("interconnect-v2/09-pcie/i07-pcie-device-dma-and-p2p")
        upstream_per_block = 4 * (128 + 12) + 12
        self.assertIn(f"{upstream_per_block * 25e6 / 1e9:.1f} GB/s", p2p)
        upstream_x4 = 4 * 16 / 8 * 128 / 130
        self.assertIn(f"{upstream_x4 * 512 / upstream_per_block:.2f} GB/s", p2p)
