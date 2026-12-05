"""Check K03's selected real-protocol and platform computations.

The local-address arithmetic is K01's teaching model; it is not an
implementation of the UALink address translation or wire encoder. The
packing calculation concerns one specification example, not PHY efficiency
or arbitrary application traffic.
"""
from fractions import Fraction
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_k01 as k01
import test_interconnect_v2_k02 as k02


ROUTE = k01.ROUTE
TOPIC = k01.TOPIC
TOPIC_TITLE = k01.TOPIC_TITLE
SLUG = "k03-scale-up-protocols"
TITLE = "NVLink、UALink 等互连怎样实现多卡通信？"
SOURCE = TOPIC / (SLUG + ".md")
READ_LIMIT = 256
WORD_BYTES = 4
LOGICAL_TAG_BITS = 11
REQ_ADDR_BITS = 57


def split_within_read_boundary(address, size):
    """Partition positive size at 256-byte boundaries in this example."""
    if size <= 0:
        raise ValueError("Read needs a positive size")
    pieces = []
    while size:
        take = min(size, READ_LIMIT - address % READ_LIMIT)
        pieces.append((address, take))
        address += take
        size -= take
    return pieces


class K03Examples(unittest.TestCase):
    def test_aligned_read_lengths(self):
        # Local addresses are the example buffer locations, not UALink
        # ReqAddr values. Translation to a destination's storage is separate.
        pieces = split_within_read_boundary(k01.B_LOCAL_BASE, k01.BUFFER_BYTES)
        self.assertEqual(len(pieces), 16)
        self.assertEqual(pieces[0], (0x2000, 256))
        self.assertEqual(pieces[1], (0x2100, 256))
        self.assertEqual(pieces[-1], (0x2F00, 256))
        self.assertEqual(sum(size for _, size in pieces), 4096)
        for address, size in pieces:
            self.assertEqual(address % READ_LIMIT, 0)
            self.assertEqual(size // WORD_BYTES - 1, 63)
            self.assertEqual(address // READ_LIMIT, (address + size - 1) // READ_LIMIT)

    def test_eight_bytes_crossing_read_boundary(self):
        start = k01.B_LOCAL_BASE + 0xFC
        self.assertEqual(start, 0x20FC)
        self.assertNotEqual(start // READ_LIMIT, (start + 8 - 1) // READ_LIMIT)
        pieces = split_within_read_boundary(start, 8)
        self.assertEqual(pieces, [(0x20FC, 4), (0x2100, 4)])
        for address, size in pieces:
            self.assertEqual(size // WORD_BYTES - 1, 0)
            self.assertEqual(address // READ_LIMIT, (address + size - 1) // READ_LIMIT)

    def test_out_of_order_response_matching(self):
        # Keep source/destination context in the selected example; a Tag is
        # not globally unique, nor does its width guarantee physical entries.
        source, target = "A", "B"
        requests = {(source, target, 7): 0, (source, target, 8): 256}
        for _, _, tag in requests:
            self.assertLess(tag, 1 << LOGICAL_TAG_BITS)
        self.assertEqual(1 << LOGICAL_TAG_BITS, 2048)
        # Test matching independently of the actual message wire encoding.
        for tag, expected_offset in ((8, 256), (7, 0)):
            self.assertEqual(requests.pop((source, target, tag)), expected_offset)
        self.assertFalse(requests)
        # 57-bit field capacity is not a device's local-address-space size;
        # no local-address translation is inferred merely from the width.
        self.assertEqual((1 << REQ_ADDR_BITS) - 1, 0x1FF_FFFF_FFFF_FFFF)

    def test_link_rate_and_selected_packing_example(self):
        # Decimal units. 200 Gb/s is a single-direction bit-rate quantity.
        self.assertEqual(Fraction(200 * 10**9, 8), 25 * 10**9)
        ratio = Fraction(1280, 1344)
        self.assertEqual(ratio, Fraction(20, 21))
        self.assertAlmostEqual(float(ratio * 100), 95.24, places=2)

    def test_product_directional_and_aggregate_capacity(self):
        # MI300X: 128 GB/s is bidirectional for a GPU pair. Assuming the
        # documented symmetric budget, pure-payload serialization at 64
        # GB/s in one direction is an ideal lower bound, not a read latency.
        directional_rate = Fraction(128 * 10**9, 2)
        self.assertEqual(directional_rate, 64 * 10**9)
        self.assertEqual(
            Fraction(k01.BUFFER_BYTES * k01.NS_PER_SECOND, directional_rate), 64
        )
        # NVL72: one GPU's 18 links, at 100 GB/s bidirectional per link.
        aggregate_bytes_per_second = 18 * 100 * 10**9
        self.assertEqual(Fraction(aggregate_bytes_per_second, 10**12), Fraction(18, 10))


class K03SourcePage(unittest.TestCase):
    def test_source_examples_and_guide(self):
        source = SOURCE.read_text(encoding="utf-8")
        previous = k02.SOURCE.read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({k02.SLUG}.md)", source)
        self.assertIn(f"]({SLUG}.md)", previous)
        self.assertLess(guide.index(f"]({k02.SLUG}.md)"), guide.index(f"]({SLUG}.md)"))
        row = re.search(r"^\|\s*K03\s*\|[^\n]+$", guide, re.M)
        self.assertIsNotNone(row)
        self.assertIn("已发布", row.group())
        # Verify the important case numbers remain in the prose without
        # prescribing wire-field names, punctuation, or all claims.
        for token in (
            r"256\s*B\b", r"0x20fc", r"95\.24", r"64\s*ns\b", r"1\.8\s*TB/s",
        ):
            with self.subTest(token=token):
                self.assertRegex(source, re.compile(token, re.I))

    def test_source_figures_and_local_links(self):
        source = SOURCE.read_text(encoding="utf-8")
        figures = k01.source_figures(source)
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


class K03PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        source = SOURCE.read_text(encoding="utf-8")
        figures = tuple(Path(path).name for _, path in k01.source_figures(source))
        self.assertTrue(figures)
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, TOPIC_TITLE, SLUG, TITLE, figures, (k02.SLUG,),
        )
        previous = k02.SOURCE.read_text(encoding="utf-8")
        previous_figures = tuple(Path(path).name for _, path in k01.source_figures(previous))
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, TOPIC_TITLE, k02.SLUG, k02.TITLE, previous_figures, (k01.SLUG, SLUG),
        )

    def test_topic_guide_links_articles_in_order(self):
        page = (guides.SITE / guides.PREFIX / ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        body = guides.GuideContent(page)
        self.assertLess(body.links.index(f"{k01.SLUG}/"), body.links.index(f"{k02.SLUG}/"))
        self.assertLess(body.links.index(f"{k02.SLUG}/"), body.links.index(f"{SLUG}/"))


if __name__ == "__main__":
    unittest.main()
