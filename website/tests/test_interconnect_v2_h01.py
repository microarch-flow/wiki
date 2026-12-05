"""Validate H01's published page and recompute its teaching examples."""

from fractions import Fraction
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides


ROUTE = "08-die-to-die"
TOPIC = guides.SOURCE / ROUTE
TOPIC_TITLE = "Chiplet 与封装内互连"
SLUG = "h01-chiplet-packaging-connections"
TITLE = "把两颗裸片放进同一个封装，为什么还需要专门的互连？"
FIGURES = (
    "h01-monolithic-versus-chiplet.svg",
    "h01-package-cross-sections.svg",
    "h01-layer-contracts.svg",
    "h01-read-completion.svg",
)
WINDOW_BASE = 0x4000_0000
WINDOW_END = 0x4000_FFFF
ADDRESS = 0x4000_0120
VALUE = 42
READ_BYTES = 4
DATA_WIRES_PER_DIRECTION = 16
WIRE_RATE_BPS = 8_000_000_000
NS_PER_SECOND = 1_000_000_000


class H01Examples(unittest.TestCase):
    def test_same_access_before_and_after_partitioning(self):
        """Partitioning changes the path, not the selected application data."""
        self.assertEqual(ADDRESS - WINDOW_BASE, 0x120)
        self.assertEqual(ADDRESS % READ_BYTES, 0)
        self.assertLessEqual(WINDOW_BASE, ADDRESS)
        self.assertLessEqual(ADDRESS + READ_BYTES - 1, WINDOW_END)
        data = VALUE.to_bytes(READ_BYTES, "little")
        self.assertEqual(len(data), 4)
        self.assertEqual(int.from_bytes(data, "little"), 42)

    def test_one_direction_capacity_and_serialization(self):
        """Ideal raw-data-line occupancy, not complete read latency."""
        rate = Fraction(DATA_WIRES_PER_DIRECTION * WIRE_RATE_BPS, 8)
        self.assertEqual(rate, 16_000_000_000)  # decimal B/s per direction
        # Reverse traffic has separate resources. Capacity is not pooled.
        capacities = {"A to B": rate, "B to A": rate}
        self.assertEqual(sum(capacities.values()), 32_000_000_000)
        self.assertEqual(capacities["B to A"], 16_000_000_000)
        self.assertEqual(Fraction(16 * NS_PER_SECOND, rate), 1)
        self.assertEqual(Fraction(64 * NS_PER_SECOND, rate), 4)

    def test_source_case_and_svg(self):
        source = (TOPIC / (SLUG + ".md")).read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        self.assertIn("0x4000_0120", source)
        self.assertRegex(source, r"(?<!\d)4\s*B\b")
        self.assertRegex(source, r"(?<!\d)42(?!\d)")
        for name in FIGURES:
            with self.subTest(figure=name):
                figure = TOPIC / "assets" / name
                root = ET.parse(figure).getroot()
                self.assertTrue(root.tag.endswith("svg"))
                self.assertIn(f"](assets/{name})", source)
        # Source paths must exist independently of the site's link rewriting.
        for link in re.findall(r"\]\(([^)]+)\)", source):
            target = urlsplit(link)
            if target.scheme or target.netloc or not target.path:
                continue
            with self.subTest(link=link):
                self.assertTrue((TOPIC / unquote(target.path)).exists(), link)


class H01PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, TOPIC_TITLE, SLUG, TITLE, FIGURES, (),
        )

    def test_topic_guide_links_article(self):
        page = (guides.SITE / guides.PREFIX / ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        body = guides.GuideContent(page)
        self.assertIn(f"{SLUG}/", body.links)
