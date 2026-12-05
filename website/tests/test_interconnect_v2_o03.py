"""Check the O03 boot-sequence and telemetry examples, figures and navigation."""
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROUTE = "15-platform-management"
TOPIC = guides.SOURCE / ROUTE
SLUG = "o03-board-bring-up"
TITLE = "主业务链路还没有建立，系统怎样启动和控制设备？"
FIGURES = (
    "o03-management-paths.svg", "o03-startup-dependencies.svg",
    "o03-startup-timeline.svg", "o03-management-reachability.svg",
    "o03-observation-points.svg", "o03-fault-recovery.svg",
)


def signed(value, n):
    return value - (1 << n) if value & (1 << (n - 1)) else value


class O03Examples(unittest.TestCase):
    def test_dependency_and_release_timing(self):
        rail_valid = 4
        clock_valid = 7
        guard = 2
        reset_release = max(rail_valid, clock_valid) + guard
        self.assertEqual(reset_release, 9)
        self.assertEqual(rail_valid + guard, 6)
        self.assertEqual(clock_valid - (rail_valid + guard), 1)
        timeline = [0, rail_valid, clock_valid, reset_release, 14, 16, 22]
        self.assertEqual(timeline, sorted(timeline))
        self.assertEqual(timeline[-1] - reset_release, 13)

    def test_telemetry_scope(self):
        self.assertEqual(12 * 4, 48)
        self.assertEqual(.8 * 45, 36)
        self.assertEqual(0x0C80 / 128, 25)
        self.assertEqual(signed(0x8000, 16), -32768)
        # The reset-value code is an invalid pre-conversion observation,
        # not an actual temperature measurement.

    def test_pmbus_linear11(self):
        exponent, coefficient = -6, 768
        word = ((exponent & 0x1F) << 11) | (coefficient & 0x7FF)
        self.assertEqual(word, 0xD300)
        n = signed(word >> 11, 5)
        y = signed(word & 0x7FF, 11)
        self.assertEqual((n,y), (-6,768))
        self.assertEqual(y * 2**n, 12)
        self.assertEqual(word.to_bytes(2, "little"), bytes([0x00,0xD3]))

    def test_source_guide_and_figures(self):
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        self.assertRegex(guide, r"(?m)^\| O03 \|[^\n]*已发布 \|$")
        self.assertNotRegex(source, r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})", source)
            svg = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        for token in ("4 ms", "7 ms", "9 ms", "14 ms", "16 ms", "22 ms", "48 W",
                      "36 W", "0xD300", "768", "0x8000", "CLEAR_FAULTS"):
            self.assertIn(token, source)

    def test_public_page_navigation_search_and_links(self):
        neighbors = ["o02-board-shared-control-bus"]
        neighbors.extend(p.stem for p in TOPIC.glob("o04-*.md"))
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "板级外围与系统管理互连", SLUG, TITLE, FIGURES, neighbors
        )


if __name__ == "__main__":
    unittest.main()
