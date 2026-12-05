"""Recompute Q03's receive path and per-wavelength budgets."""
from math import log10
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROUTE = "17-optical-interconnect"
TOPIC = guides.SOURCE / ROUTE
SLUG = "q03-optical-reception-and-link-budget"
TITLE = "接收端怎样恢复数据，并判断光链路能否正常工作？"
FIGURES = (
    "q03-reception-planes.svg", "q03-photodetection.svg",
    "q03-tia-and-decision.svg", "q03-reception-distortion-eye.svg",
    "q03-teaching-budget.svg", "q03-cwdm4-budget.svg",
)


class Q03Examples(unittest.TestCase):
    def test_receiver_reference_planes_and_responsivity(self):
        tx_mw = (.1, 1)
        rx_mw = tuple(p * 10**(-3/10) for p in tx_mw)
        pd_uw = tuple(p * .5 * 1000 for p in rx_mw)
        current_ua = tuple(p * .8 for p in pd_uw)
        self.assertAlmostEqual(rx_mw[0], .0501, places=4)
        self.assertAlmostEqual(rx_mw[1], .501, places=3)
        self.assertAlmostEqual(pd_uw[0], 25.06, places=2)
        self.assertAlmostEqual(pd_uw[1], 250.59, places=2)
        self.assertAlmostEqual(pd_uw[1]-pd_uw[0], 225.53, places=2)
        self.assertAlmostEqual(current_ua[0], 20.05, places=2)
        self.assertAlmostEqual(current_ua[1], 200.47, places=2)
        self.assertAlmostEqual(current_ua[1]-current_ua[0], 180.43, places=2)
        self.assertAlmostEqual(-10*log10(.5), 3.01, places=2)

    def test_tia_polarity_and_decision(self):
        i = [.8 * p * 10**(-3/10) * .5 / 1000 for p in (.1, 1)]
        voltage = [.8 - 1000*x for x in i]
        threshold = sum(voltage)/2
        self.assertAlmostEqual(voltage[0], .780, places=3)
        self.assertAlmostEqual(voltage[1], .600, places=3)
        self.assertAlmostEqual(threshold, .690, places=3)
        self.assertEqual([int(voltage[b] < threshold) for b in (0,1,0)], [0,1,0])
        ui = 100
        self.assertEqual([(k+.5)*ui for k in range(3)], [50,150,250])

    def test_teaching_link_budget_same_metric_and_planes(self):
        tx_oma = 10*log10(.9)
        sensitivity = -4.0
        allowed = tx_oma-sensitivity
        self.assertAlmostEqual(allowed, 3.54, places=2)
        for loss, expected_rx, expected_margin in [(2,-2.46,1.54),(3,-3.46,.54),(4,-4.46,-.46)]:
            self.assertAlmostEqual(tx_oma-loss, expected_rx, places=2)
            self.assertAlmostEqual(allowed-loss, expected_margin, places=2)
        self.assertAlmostEqual(allowed-3-.8, -.26, places=2)
        # The receiver's internal optical loss isn't debited again.

    def test_cwdm4_constrained_transmitter_and_budget(self):
        min_oma, min_corrected_oma, max_tdp = -4., -5., 3.
        self.assertLess(min_oma-max_tdp, min_corrected_oma)
        oma_at_max_tdp = max(min_oma, min_corrected_oma+max_tdp)
        self.assertEqual(oma_at_max_tdp, -2.)
        sensitivity = -10.
        self.assertEqual(oma_at_max_tdp-sensitivity, 8.)
        self.assertEqual(oma_at_max_tdp-5-max_tdp-sensitivity, 0.)
        self.assertEqual(oma_at_max_tdp-6-max_tdp-sensitivity, -1.)

    def test_fec_rate_and_symbol_bound(self):
        self.assertEqual(528-514, 14)
        self.assertEqual((528-514)//2, 7)
        self.assertAlmostEqual(100*514/528, 97.35, places=2)
        self.assertAlmostEqual(103.125*514/528, 100.390625)
        self.assertAlmostEqual(10/200000, 5e-5)


class Q03SourceAndPage(unittest.TestCase):
    def test_source_guide_and_figures(self):
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        self.assertRegex(guide, r"(?m)^\| Q03 \|[^\n]*已发布 \|$")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})", source)
            svg = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        for token in ("25.06 µW", "250.59 µW", "20.05 µA", "200.47 µA",
                      "0.780 V", "0.600 V", "0.690 V", "3.54 dB", "+0.54 dB",
                      "−0.46 dB", "8 dB", "RS(528,514)"):
            self.assertIn(token, source)
        self.assertNotRegex(source, r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")

    def test_public_page_navigation_search_and_links(self):
        neighbors = ["q02-optical-channel-and-multiplexing"]
        neighbors.extend(p.stem for p in TOPIC.glob("q04-*.md"))
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "光互连与光电系统集成", SLUG, TITLE, FIGURES, neighbors
        )


if __name__ == "__main__":
    unittest.main()
