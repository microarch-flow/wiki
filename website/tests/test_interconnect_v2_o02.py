"""Recompute the O02 teaching examples and check its figures/navigation."""
import unittest
import xml.etree.ElementTree as ET
from math import log

import test_interconnect_v2_guides as guides

ROUTE = "15-platform-management"
TOPIC = guides.SOURCE / ROUTE
SLUG = "o02-board-shared-control-bus"
TITLE = "多个设备怎样共享两根控制信号线？"
FIGURES = (
    "o02-shared-bus.svg", "o02-open-drain.svg",
    "o02-start-stop-ack.svg", "o02-tmp117-read.svg",
    "o02-arbitration-stretch.svg", "o02-pullup-rise.svg",
)


class O02Examples(unittest.TestCase):
    def test_open_drain_resolution(self):
        for a, b, bus in [(1, 1, 1), (1, 0, 0), (0, 1, 0), (0, 0, 0)]:
            self.assertEqual(a & b, bus)

    def test_combined_read(self):
        address = 0x48
        high, low = 0x0C, 0x80
        wire_bytes = (address << 1, 0x00, (address << 1) | 1, high, low)
        self.assertEqual(wire_bytes, (0x90, 0x00, 0x91, 0x0C, 0x80))
        acks = (0, 0, 0, 0, 1)
        clocks = [bit for byte, ack in zip(wire_bytes, acks)
                  for bit in [*(int(b) for b in f"{byte:08b}"), ack]]
        self.assertEqual(len(clocks), 45)
        self.assertEqual(clocks[:9], [1,0,0,1,0,0,0,0,0])
        self.assertEqual(clocks[-9:], [1,0,0,0,0,0,0,0,1])
        self.assertEqual(((high << 8) | low) / 128, 25)
        self.assertAlmostEqual(45 * 1e6 / 400_000, 112.5)
        self.assertAlmostEqual(45 * 1e6 / 100_000, 450)
        self.assertAlmostEqual(16 / 112.5 * 1000, 142.2, places=1)

    def test_pullup_and_capacity(self):
        c = 100e-12
        scale = -log(.3) + log(.7)
        self.assertAlmostEqual(scale, .8473, places=4)
        self.assertAlmostEqual(scale * 2200 * c * 1e9, 186.4, places=1)
        self.assertAlmostEqual(scale * 4700 * c * 1e9, 398.2, places=1)
        self.assertAlmostEqual(scale * 2200 * 2*c * 1e9, 372.8, places=1)
        self.assertAlmostEqual(300e-9 / (c * scale) / 1000, 3.54, places=2)
        self.assertAlmostEqual((3.3-.4)/.003 / 1000, .97, places=2)

    def test_non_destructive_arbitration(self):
        a, b = f"{0x90:08b}", f"{0x80:08b}"
        mismatch = next(i for i,(x,y) in enumerate(zip(a,b), 1) if x != y)
        self.assertEqual(mismatch, 4)
        self.assertEqual(a[mismatch-1], "1")
        self.assertEqual(b[mismatch-1], "0")
        self.assertEqual(int(a[mismatch-1]) & int(b[mismatch-1]), 0)
        bus = a[:mismatch-1] + b[mismatch-1:]
        self.assertEqual(int(bus,2), 0x80)

    def test_source_guide_and_figures(self):
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        self.assertRegex(guide, r"(?m)^\| O02 \|[^\n]*已发布 \|$")
        self.assertNotRegex(source, r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})", source)
            svg = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        for token in ("0x90", "0x91", "0x0C80", "25 °C", "45", "112.5 µs",
                      "186 ns", "398 ns", "373 ns", "3.54 kΩ", "0.97 kΩ", "142.2 kbit/s"):
            self.assertIn(token, source)

    def test_public_page_navigation_search_and_links(self):
        neighbors = ["o01-board-point-to-point-control"]
        neighbors.extend(p.stem for p in TOPIC.glob("o03-*.md"))
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "板级外围与系统管理互连", SLUG, TITLE, FIGURES, neighbors
        )


if __name__ == "__main__":
    unittest.main()
