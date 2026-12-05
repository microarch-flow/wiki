"""Recompute Q02's teaching examples and verify its public page."""
import unittest
import xml.etree.ElementTree as ET
from math import log10

import test_interconnect_v2_guides as guides

ROUTE = "17-optical-interconnect"
TOPIC = guides.SOURCE / ROUTE
SLUG = "q02-optical-channel-and-multiplexing"
TITLE = "光信号经过波导和光纤后会发生什么？"
FIGURES = (
    "q02-guided-light.svg", "q02-fiber-modes.svg", "q02-channel-loss.svg",
    "q02-dispersion-waveforms.svg", "q02-wdm-path.svg", "q02-wdm-lane-loss.svg",
)


def attenuate(power_mw, loss_db):
    return power_mw * 10 ** (-loss_db / 10)


class Q02Examples(unittest.TestCase):
    def test_propagation_and_symbol_timing(self):
        t = 2000 / 2e8
        ui = 1 / 10e9
        self.assertAlmostEqual(t * 1e6, 10)
        self.assertAlmostEqual(t / ui, 100000)

    def test_channel_power_ratio_and_metrics(self):
        loss = .6 + .4 * 2 + .6
        self.assertAlmostEqual(loss, 2)
        low, high = .1, 1.0
        p0, p1 = (attenuate(x, loss) for x in (low, high))
        self.assertAlmostEqual(p0, .0631, places=4)
        self.assertAlmostEqual(p1, .631, places=3)
        self.assertAlmostEqual((2 * p0 + p1) / 3, .252, places=3)
        self.assertAlmostEqual(p1 - p0, .568, places=3)
        self.assertAlmostEqual(10 * log10(p1 / p0), 10)
        self.assertAlmostEqual(10 * log10(p1-p0), -2.46, places=2)

    def test_independent_dispersion_example(self):
        delay_span_ps = abs(17) * 2 * 1
        self.assertEqual(delay_span_ps, 34)
        self.assertAlmostEqual(delay_span_ps / 100, .34)

    def test_wdm_unresolved_power_is_ambiguous(self):
        def total(bits):
            return sum(1.0 if b == 1 else .1 for b in bits)
        self.assertAlmostEqual(total((1, 0, 0, 1)), 2.2)
        self.assertAlmostEqual(total((0, 1, 1, 0)), 2.2)
        self.assertAlmostEqual(10 * log10(total((1,)*4)), 6.02, places=2)

    def test_per_wavelength_loss(self):
        losses = [2, 2, 3, 2]
        levels = [(attenuate(.1, x), attenuate(1.0, x)) for x in losses]
        self.assertEqual(levels[0], levels[1])
        self.assertEqual(levels[1], levels[3])
        p0, p1 = levels[2]
        self.assertAlmostEqual(p0, .0501, places=4)
        self.assertAlmostEqual(p1, .501, places=3)
        self.assertAlmostEqual(p1 - p0, .451, places=3)
        self.assertAlmostEqual(10 * log10(p1-p0), -3.46, places=2)
        self.assertAlmostEqual(10 * log10((levels[0][1]-levels[0][0])/(p1-p0)), 1)

    def test_line_rate_by_wavelength_and_symbol(self):
        wavelengths = (1271, 1291, 1311, 1331)
        self.assertEqual([b-a for a,b in zip(wavelengths, wavelengths[1:])], [20]*3)
        self.assertEqual(4 * 10 * 1, 40)
        self.assertEqual(4 * 25.78125 * 1, 103.125)
        self.assertEqual(4 * 53.125 * 2, 425)


class Q02SourceAndPage(unittest.TestCase):
    def test_source_guide_and_figures(self):
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        self.assertRegex(guide, r"(?m)^\| Q02 \|[^\n]*已发布 \|$")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})", source)
            svg = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        for token in ("10 µs", "100,000", "0.0631 mW", "0.568 mW", "34 ps",
                      "2.2 mW", "0.0501 mW", "0.451 mW", "103.125 Gb/s", "425 Gb/s"):
            self.assertIn(token, source)
        self.assertNotRegex(source, r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")

    def test_public_page_navigation_search_and_links(self):
        neighbors = ["q01-electrical-to-optical-transmission"]
        neighbors.extend(p.stem for p in TOPIC.glob("q03-*.md"))
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "光互连与光电系统集成", SLUG, TITLE, FIGURES, neighbors
        )


if __name__ == "__main__":
    unittest.main()
