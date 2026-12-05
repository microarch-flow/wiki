"""Check Q04's bounded educational examples and public page."""
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROUTE = "17-optical-interconnect"
TOPIC = guides.SOURCE / ROUTE
SLUG = "q04-optical-io-and-packaging"
TITLE = "为什么要将光引擎移近交换芯片？"
FIGURES = (
    "q04-optical-engine-positions.svg", "q04-electrical-path-budget.svg",
    "q04-linear-and-retimed.svg", "q04-laser-placement.svg",
    "q04-energy-boundary.svg", "q04-repair-and-test-boundaries.svg",
)


class Q04Examples(unittest.TestCase):
    def test_separate_electrical_and_optical_budgets(self):
        self.assertEqual(10-13, -3)
        self.assertEqual(10-7, 3)
        long_amp, short_amp = (10**(-loss/20) for loss in (13,7))
        self.assertAlmostEqual(long_amp, .224, places=3)
        self.assertAlmostEqual(short_amp, .447, places=3)
        self.assertAlmostEqual(short_amp/long_amp, 2, delta=.01)
        # Changing the electrical path does not change the fixed optical numbers.
        self.assertAlmostEqual(-.46-3-(-4), .54)

    def test_energy_boundary_and_break_even(self):
        rate = 4*10e9
        common_mw = 200
        long, short = (common_mw+x for x in (180,60))
        self.assertEqual((long,short),(380,260))
        self.assertAlmostEqual(long*1e-3/rate*1e12, 9.5)
        self.assertAlmostEqual(short*1e-3/rate*1e12, 6.5)
        self.assertEqual(short+120, long)

    def test_cwdm_fiber_count_and_direction(self):
        modules, ports = 16,8
        self.assertAlmostEqual(modules*ports*.4, 51.2)
        self.assertEqual(modules*ports*4, 512)
        self.assertEqual(modules*ports, 128)
        self.assertEqual(2*modules*ports*4, 1024)
        self.assertEqual(2*modules*ports, 256)
        self.assertAlmostEqual(64*32/1000, 2.048)
        self.assertAlmostEqual(2*64*32/1000, 4.096)

    def test_conditional_thermal_and_assembly_examples(self):
        self.assertEqual(300*.05, 15)
        self.assertAlmostEqual(100*.98**16, 72.4, places=1)


class Q04SourceAndPage(unittest.TestCase):
    def test_source_guide_and_figures(self):
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        self.assertRegex(guide, r"(?m)^\| Q04 \|[^\n]*已发布 \|$")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})", source)
            svg = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        for token in ("0.54 dB", "13 dB", "7 dB", "0.224", "0.447",
                      "9.5 pJ/bit", "6.5 pJ/bit", "51.2 Tb/s", "512 对",
                      "128 对", "4.096 Tb/s", "15 K", "72.4%"):
            self.assertIn(token, source)
        self.assertNotRegex(source, r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")

    def test_public_page_navigation_search_and_links(self):
        neighbors = ["q03-optical-reception-and-link-budget"]
        neighbors.extend(p.stem for p in TOPIC.glob("q05-*.md"))
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "光互连与光电系统集成", SLUG, TITLE, FIGURES, neighbors
        )


if __name__ == "__main__":
    unittest.main()
