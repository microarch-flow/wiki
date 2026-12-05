"""Validate the K01 peer-memory teaching model and its published page.

The 16 B headers, 256 B read blocks and 50 GB/s per direction are
teaching assumptions, not encodings or link rates of a real protocol.
"""
from fractions import Fraction
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides


ROUTE = "11-scale-up"
TOPIC = guides.SOURCE / ROUTE
TOPIC_TITLE = "加速器 Scale-up 互连"
SLUG = "k01-peer-memory-access"
TITLE = "加速器怎样读取另一颗加速器的内存？"
SOURCE = TOPIC / (SLUG + ".md")
PEER_VA_BASE = 0x8000_0000
B_LOCAL_BASE = 0x2000
BUFFER_BYTES = 4 * 1024
ELEMENT_BYTES = 4
READ_BYTES = 256
HEADER_BYTES = 16
DIRECTIONAL_RATE = 50 * 10**9
NS_PER_SECOND = 10**9


def peer_target(address, size):
    """Example mapping for an already-authorized read from A to B."""
    offset = address - PEER_VA_BASE
    if size <= 0 or offset < 0 or offset + size > BUFFER_BYTES:
        raise ValueError("Read outside the mapped byte range")
    return "B", B_LOCAL_BASE + offset


def source_figures(source):
    """Read the article's image references instead of freezing filenames."""
    return re.findall(r"!\[([^\]]*)\]\((assets/[^)\s]+\.svg)\)", source)


class K01Examples(unittest.TestCase):
    def test_peer_mapping_preserves_offset_and_range(self):
        self.assertEqual(peer_target(PEER_VA_BASE, 4), ("B", 0x2000))
        address = PEER_VA_BASE + 3 * ELEMENT_BYTES
        self.assertEqual(address, 0x8000_000C)
        self.assertEqual(peer_target(address, ELEMENT_BYTES), ("B", 0x200C))
        self.assertEqual(
            peer_target(PEER_VA_BASE + BUFFER_BYTES - 4, 4), ("B", 0x2FFC)
        )
        for outside, size in (
            (PEER_VA_BASE - 1, 1),
            (PEER_VA_BASE + BUFFER_BYTES, 1),
            (PEER_VA_BASE + BUFFER_BYTES - 1, 2),
        ):
            with self.subTest(address=outside, size=size):
                with self.assertRaises(ValueError):
                    peer_target(outside, size)

    def test_read_blocks_cover_mapped_buffer(self):
        blocks = [
            peer_target(PEER_VA_BASE + offset, READ_BYTES)
            for offset in range(0, BUFFER_BYTES, READ_BYTES)
        ]
        self.assertEqual(len(blocks), 16)
        self.assertEqual(blocks[0], ("B", 0x2000))
        self.assertEqual(blocks[-1], ("B", 0x2F00))
        self.assertEqual(blocks[-1][1] + READ_BYTES - 1, 0x2FFF)
        self.assertEqual(
            [address for _, address in blocks],
            list(range(B_LOCAL_BASE, B_LOCAL_BASE + BUFFER_BYTES, READ_BYTES)),
        )
        self.assertEqual(len(blocks) * READ_BYTES, 4096)

    def test_directional_link_occupancy(self):
        count = BUFFER_BYTES // READ_BYTES
        request_bytes = count * HEADER_BYTES
        reply_bytes = count * (HEADER_BYTES + READ_BYTES)
        useful_bytes = count * READ_BYTES
        self.assertEqual((request_bytes, reply_bytes, useful_bytes), (256, 4352, 4096))
        self.assertEqual(reply_bytes - useful_bytes, count * HEADER_BYTES)
        self.assertEqual(
            Fraction(request_bytes * NS_PER_SECOND, DIRECTIONAL_RATE),
            Fraction(512, 100),
        )
        self.assertEqual(
            Fraction(reply_bytes * NS_PER_SECOND, DIRECTIONAL_RATE),
            Fraction(8704, 100),
        )
        # Independent full-duplex directions cannot be pooled into a
        # 100 GB/s reverse channel. These are serialization work quantities,
        # not a read's elapsed time (which includes causality and other delays).
        self.assertEqual(Fraction(useful_bytes, reply_bytes), Fraction(16, 17))


class K01SourcePage(unittest.TestCase):
    def test_source_example_and_guide(self):
        source = SOURCE.read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        row = re.search(r"^\|\s*K01\s*\|[^\n]+$", guide, re.M)
        self.assertIsNotNone(row)
        self.assertIn("已发布", row.group())
        for address in ("0x8000_0000", "0x8000_000c", "0x2000", "0x200c"):
            with self.subTest(address=address):
                self.assertIn(address, source.lower())
        for token in (r"4\s*KiB\b", r"256\s*B\b", r"4,?352", r"4,?096",
                      r"5\.12\s*ns\b", r"87\.04\s*ns\b"):
            with self.subTest(token=token):
                self.assertRegex(source, token)

    def test_source_figures_and_local_links(self):
        source = SOURCE.read_text(encoding="utf-8")
        figures = source_figures(source)
        self.assertTrue(figures)
        namespace = "{http://www.w3.org/2000/svg}"
        for alt, path in figures:
            with self.subTest(path=path):
                self.assertTrue(alt.strip(), path)
                root = ET.parse(TOPIC / path).getroot()
                self.assertEqual(root.tag, namespace + "svg")
                self.assertIsNotNone(root.find(namespace + "title"), path)
                self.assertIsNotNone(root.find(namespace + "desc"), path)
        for link in re.findall(r"\]\(([^)]+)\)", source):
            target = urlsplit(link)
            if target.scheme or target.netloc or not target.path:
                continue
            with self.subTest(link=link):
                self.assertTrue((TOPIC / unquote(target.path)).exists(), link)


class K01PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        source = SOURCE.read_text(encoding="utf-8")
        figures = tuple(Path(path).name for _, path in source_figures(source))
        self.assertTrue(figures)
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, TOPIC_TITLE, SLUG, TITLE, figures, (),
        )

    def test_topic_guide_links_article(self):
        page = (guides.SITE / guides.PREFIX / ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        self.assertIn(f"{SLUG}/", guides.GuideContent(page).links)


if __name__ == "__main__":
    unittest.main()
