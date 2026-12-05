"""Recompute H04's explicitly scoped physical and protocol examples.

Rates and efficiencies from different reference planes are deliberately
kept separate. This is not a benchmark of actual interoperable chiplets.
"""

from fractions import Fraction
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_h01 as h01
import test_interconnect_v2_h02 as h02
import test_interconnect_v2_h03 as h03


SLUG = "h04-ucie-bow-aib-comparison"
TITLE = "为什么 UCIe、BoW 和 AIB 不能只按照带宽比较？"
FIGURES = (
    "h04-standard-scope.svg",
    "h04-physical-lanes-and-timing.svg",
    "h04-equal-bandwidth-different-wires.svg",
    "h04-bow-flexi-read.svg",
    "h04-compatibility-check.svg",
)
TOPIC = h01.TOPIC
BITS_PER_BYTE = 8


def raw_capacity_gbs(paths, gbps_per_path):
    return Fraction(paths * gbps_per_path, BITS_PER_BYTE)


def padded_bits(bits, width):
    return ((bits + width - 1) // width) * width


class H04Arithmetic(unittest.TestCase):
    def test_source_synchronous_capacity(self):
        # UCIe 1.1 x16, 8 GT/s/line (NRZ: one bit per transfer).
        self.assertEqual(raw_capacity_gbs(16, 8), 16)
        # BoW-128 PHY example: one ordinary directional 16-data-wire
        # slice, 4 GHz forwarded clock and two transfers per period.
        clock_ghz = 4
        transfers_per_clock = 2
        wire_rate = clock_ghz * transfers_per_clock
        self.assertEqual(wire_rate, 8)
        self.assertEqual(raw_capacity_gbs(16, wire_rate), 16)
        transfers = Fraction(128, 16)
        periods = transfers / transfers_per_clock
        self.assertEqual((transfers, periods), (8, 4))
        self.assertEqual(periods / clock_ghz, 1)  # ideal line occupancy ns

    def test_aib_implementation_and_dbi(self):
        # One AIB 2.0 directional channel in the Arvon research example.
        # The data-wire rate already counts both clock edges.
        clock_ghz = 2
        transfers_per_clock = 2
        wire_rate = clock_ghz * transfers_per_clock  # Gb/s
        raw = raw_capacity_gbs(40, wire_rate)
        self.assertEqual(raw, 20)
        self.assertEqual(40 * transfers_per_clock, 80)
        self.assertEqual(Fraction(1, clock_ghz), Fraction(1, 2))  # ns
        self.assertEqual(Fraction(80, 8) / raw, Fraction(1, 2))
        # Optional DBI encoding consumes a position in every group of 20.
        dbi_information_fraction = Fraction(19, 20)
        self.assertEqual(40 * dbi_information_fraction, 38)
        self.assertEqual(raw * dbi_information_fraction, 19)

    def test_equal_raw_capacity_different_data_conductors(self):
        parallel_width, parallel_rate = 16, 8
        serial_lanes, serial_rate = 4, 32
        self.assertEqual(parallel_width * parallel_rate, 128)
        self.assertEqual(serial_lanes * serial_rate, 128)
        self.assertEqual(raw_capacity_gbs(parallel_width, parallel_rate), 16)
        self.assertEqual(raw_capacity_gbs(serial_lanes, serial_rate), 16)
        # Single-ended data uses one signal conductor; differential data
        # two. This explicitly does not count the entire interface.
        self.assertEqual((parallel_width, 2 * serial_lanes), (16, 8))

    def test_distinct_content_and_useful_payload_rates(self):
        # Format 2 example: ratio of protocol contents to 68 B flit,
        # without assuming a whole PCIe operation occupies one flit.
        self.assertEqual(64 + 2 + 2, 68)
        format2_fraction = Fraction(64, 68)
        self.assertAlmostEqual(float(100 * format2_fraction), 94.1176, places=4)
        self.assertAlmostEqual(float(16 * format2_fraction), 15.0588, places=4)
        # Independent teaching format from H02, not Format 2.
        self.assertEqual((h02.READ_BYTES, h02.RESPONSE_BYTES), (4, 32))
        read_fraction = Fraction(h02.READ_BYTES, h02.RESPONSE_BYTES)
        self.assertEqual(read_fraction, Fraction(1, 8))
        self.assertEqual(16 * read_fraction, 2)
        self.assertEqual(20 * read_fraction, Fraction(5, 2))
        self.assertEqual(19 * read_fraction, Fraction(19, 8))

    def test_flexi_x8_sdr_example(self):
        # Logical field widths only. Not a specified on-wire bit ordering.
        # 32-bit address, no optional fields or ECC.
        address = h02.READS[0].address
        value = h02.READS[0].value
        self.assertEqual(address, 0x4000_0120)
        self.assertEqual(value, 42)
        self.assertLess(address, 2**32)
        self.assertLess(value, 2**32)
        size_code = 0b010
        self.assertEqual(2**size_code, 4)
        request_bits = 3 + 3 + 32  # command, size, address
        response_bits = 3 + 32  # command, data
        self.assertEqual((request_bits, response_bits), (38, 35))
        request_line_bits = padded_bits(request_bits, 8)
        response_line_bits = padded_bits(response_bits, 8)
        self.assertEqual((request_line_bits, response_line_bits), (40, 40))
        self.assertEqual((request_line_bits - request_bits,
                          response_line_bits - response_bits), (2, 5))
        self.assertEqual((request_line_bits // 8, response_line_bits // 8), (5, 5))

    def test_chi_c2c_container_and_3d_geometry(self):
        # Issue A Format X. Message positions include more than data and
        # may be unused; this is not the application payload efficiency.
        message_positions = 12 * 20
        self.assertEqual(6 + 10 + message_positions, 256)
        self.assertEqual(Fraction(message_positions, 256), Fraction(15, 16))
        self.assertEqual(Fraction(100 * message_positions, 256), Fraction(375, 4))
        # Pure ideal grid geometry, ignoring boundaries, yield and keepout.
        area = 100 * 100  # square micrometres
        counts = [area // pitch**2 for pitch in (10, 5)]
        self.assertEqual(counts, [100, 400])
        self.assertEqual(Fraction(counts[1], counts[0]), 4)


class H04SourcePage(unittest.TestCase):
    def test_source_figures_and_local_links(self):
        source = (TOPIC / (SLUG + ".md")).read_text(encoding="utf-8")
        previous = (TOPIC / (h03.SLUG + ".md")).read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({h03.SLUG}.md)", source)
        self.assertIn(f"]({SLUG}.md)", previous)
        self.assertIn("](README.md)", source)
        self.assertLess(guide.index(f"]({h03.SLUG}.md)"), guide.index(f"]({SLUG}.md)"))
        for name in FIGURES:
            with self.subTest(figure=name):
                root = ET.parse(TOPIC / "assets" / name).getroot()
                self.assertTrue(root.tag.endswith("svg"))
                self.assertIn(f"](assets/{name})", source)
        for link in re.findall(r"\]\(([^)]+)\)", source):
            target = urlsplit(link)
            if target.scheme or target.netloc or not target.path:
                continue
            with self.subTest(link=link):
                self.assertTrue((TOPIC / unquote(target.path)).exists(), link)


class H04PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        guides.InterconnectV2GuideTests.check_article(
            self, h01.ROUTE, h01.TOPIC_TITLE, SLUG, TITLE, FIGURES, (h03.SLUG,),
        )
        guides.InterconnectV2GuideTests.check_article(
            self, h01.ROUTE, h01.TOPIC_TITLE, h03.SLUG, h03.TITLE,
            h03.FIGURES, (h02.SLUG, SLUG),
        )

    def test_topic_guide_links_articles_in_order(self):
        page = (guides.SITE / guides.PREFIX / h01.ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        body = guides.GuideContent(page)
        self.assertLess(body.links.index(f"{h03.SLUG}/"), body.links.index(f"{SLUG}/"))
