"""Check Q01's idealized single-wavelength IM/DD example and publication."""
from math import log10
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROUTE = "17-optical-interconnect"
TOPIC = guides.SOURCE / ROUTE
SLUG = "q01-electrical-to-optical-transmission"
TITLE = "电数据怎样被转换成可以传输的光信号？"
FIGURES = (
    "q01-imdd-path.svg",
    "q01-optical-carrier-envelope.svg",
    "q01-direct-external-modulation.svg",
    "q01-optical-levels.svg",
    "q01-power-reference-plane.svg",
)


class Q01Examples(unittest.TestCase):
    def test_symbol_timing_and_carrier(self):
        bits = f"{0xB2:08b}"
        self.assertEqual(bits, "10110010")
        self.assertEqual(bits[-3:], "010")
        baud = 10e9
        ui = 1 / baud
        self.assertAlmostEqual(ui * 1e12, 100)
        self.assertAlmostEqual(3 * ui * 1e12, 300)
        f = 3e8 / (1311e-9)
        self.assertAlmostEqual(f / 1e12, 229, delta=0.3)
        self.assertAlmostEqual(1e15 / f, 4.37, places=2)
        self.assertAlmostEqual(f * ui / 1e4, 2.29, places=2)
        self.assertEqual(baud * 1, 10e9)
        self.assertEqual(baud * 2, 20e9)
        self.assertEqual(53.125e9 * 2, 106.25e9)

    def test_power_metrics_same_reference_plane(self):
        low, high = 0.1, 1.0  # mW; ideal flat optical symbols
        p = [high if b == "1" else low for b in "010"]
        avg = sum(p) / len(p)
        oma = high - low
        er = high / low
        self.assertAlmostEqual(avg, 0.4)
        self.assertAlmostEqual(oma, 0.9)
        self.assertEqual(er, 10)
        self.assertAlmostEqual(10 * log10(er), 10)
        self.assertAlmostEqual(10 * log10(avg), -3.98, places=2)
        self.assertAlmostEqual(10 * log10(oma), -0.46, places=2)
        self.assertAlmostEqual((low + high) / 2, 0.55)
        self.assertAlmostEqual((high + .2) - (low + .2), oma)
        loss = 10 * log10(2)
        attenuated = [x / 2 for x in (low, high, oma)]
        for measured, expected in zip(attenuated, (.05, .5, .45)):
            self.assertAlmostEqual(measured, expected)
        self.assertAlmostEqual(loss, 3.01, places=2)
        self.assertAlmostEqual(10 * log10(attenuated[-1]), 10 * log10(oma) - loss)

    def test_pam4_power_spacing(self):
        levels = (0.1, 0.4, 0.7, 1.0)
        for a, b in zip(levels, levels[1:]):
            self.assertAlmostEqual(b - a, 0.3)
        self.assertAlmostEqual(levels[-1] - levels[0], 0.9)


class Q01SourceAndPage(unittest.TestCase):
    def test_source_guide_and_figures(self):
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        self.assertRegex(guide, rf"(?m)^\| Q01 \|[^\n]*已发布 \|$")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})", source)
            root = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(root.attrib.get("viewBox"))
        for token in ("1311 nm", "229 THz", "100 ps", "0.4 mW", "0.9 mW",
                      "10 dB", "−3.98 dBm", "−0.46 dBm", "106.25 Gb/s"):
            self.assertIn(token, source)
        self.assertNotRegex(source, r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")

    def test_public_page_navigation_search_and_links(self):
        # Include the next article as a neighbor once it actually exists.
        next_articles = [p.stem for p in TOPIC.glob("q02-*.md")]
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "光互连与光电系统集成", SLUG, TITLE, FIGURES, next_articles
        )


if __name__ == "__main__":
    unittest.main()
