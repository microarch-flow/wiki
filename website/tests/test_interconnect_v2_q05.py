"""Check advanced photonics examples and full Q-topic publication coverage."""
import math
import re
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROUTE = "17-optical-interconnect"
TOPIC = guides.SOURCE / ROUTE
SLUG = "q05-advanced-photonics-and-optical-switching"
TITLE = "光子器件与光路组织怎样进一步扩大传输能力？（深化）"
FIGURES = (
    "q05-mzm-interference.svg", "q05-ring-resonance.svg",
    "q05-coherent-iq.svg", "q05-constellation-capacity.svg",
    "q05-optical-switch-states.svg", "q05-wavelength-switch.svg",
    "q05-reconfiguration-cost.svg",
)
SLUGS = (
    "q01-electrical-to-optical-transmission", "q02-optical-channel-and-multiplexing",
    "q03-optical-reception-and-link-budget", "q04-optical-io-and-packaging", SLUG,
)


class Q05Examples(unittest.TestCase):
    def test_ideal_mzm_power_conservation_and_phase(self):
        wavelength, length = 1311e-9, 1e-3
        dn = wavelength/(2*length)
        self.assertAlmostEqual(dn, 6.555e-4)
        self.assertAlmostEqual(2*math.pi*dn*length/wavelength, math.pi)
        phase = 2*math.acos(math.sqrt(.1))
        self.assertAlmostEqual(phase, 2.498, places=3)
        self.assertAlmostEqual(math.degrees(phase), 143.13, places=2)
        for dphi, expected in [(0,1),(phase,.1),(math.pi,0)]:
            out = math.cos(dphi/2)**2
            other = math.sin(dphi/2)**2
            self.assertAlmostEqual(out, expected)
            self.assertAlmostEqual(out+other, 1)

    def test_ring_fsr_and_linewidth(self):
        wavelength = 1311e-9
        length = 2*math.pi*10e-6
        ng, q, c = 4, 10000, 3e8
        self.assertAlmostEqual(length*1e6, 62.83, places=2)
        self.assertAlmostEqual(c/(ng*length)/1e12, 1.19, places=2)
        self.assertAlmostEqual(wavelength**2/(ng*length)*1e9, 6.84, places=2)
        self.assertAlmostEqual(c/wavelength/q/1e9, 22.9, places=1)
        self.assertAlmostEqual(wavelength/q*1e9, .1311, places=4)

    def test_coherent_iq_and_constellation(self):
        qpsk = [complex(i,q) for i in (-1,1) for q in (-1,1)]
        qam = [complex(i,q) for i in (-3,-1,1,3) for q in (-3,-1,1,3)]
        self.assertTrue(all(abs(abs(s)**2-2)<1e-10 for s in qpsk))
        for signal in qpsk:
            lo = 2+1j
            self.assertAlmostEqual(abs(signal+lo)**2-abs(signal-lo)**2,4*(signal*lo.conjugate()).real)
            jlo = 1j*lo
            self.assertAlmostEqual(abs(signal+jlo)**2-abs(signal-jlo)**2,4*(signal*lo.conjugate()).imag)
        avg_qpsk = sum(abs(s)**2 for s in qpsk)/len(qpsk)
        avg_qam = sum(abs(s)**2 for s in qam)/len(qam)
        self.assertAlmostEqual(avg_qpsk,2)
        self.assertAlmostEqual(avg_qam,10)
        self.assertAlmostEqual((2/math.sqrt(avg_qam))/(2/math.sqrt(avg_qpsk)),1/math.sqrt(5))

    def test_line_rate_and_reference_standard(self):
        modes = [(1,1),(1,2),(1,2),(2,2),(2,4)]
        self.assertEqual([4*10*p*b for p,b in modes],[40,80,80,160,320])
        self.assertEqual(59.84375*2*4,478.75)

    def test_optical_switch_resource_and_time_boundary(self):
        straight = {"A":"B","D":"C"}
        cross = {"A":"C","D":"B"}
        for config in (straight,cross):
            self.assertEqual(len(set(config.values())),2)
        rate, service, outage = 40e9,100e-6,10e-6
        self.assertAlmostEqual(rate*service,4e6)
        busy = rate*service/(service+outage)/1e9
        self.assertAlmostEqual(busy,36.36,places=2)
        self.assertAlmostEqual(busy/2,18.18,places=2)
        self.assertAlmostEqual(.54-1,-.46)


class Q05SourceAndPage(unittest.TestCase):
    def test_topic_coverage_and_source_guide(self):
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertIn("专题首轮重构完成",guide)
        self.assertEqual({p.stem for p in TOPIC.glob("q[0-9][0-9]-*.md")},set(SLUGS))
        for i,slug in enumerate(SLUGS):
            source = (TOPIC / f"{slug}.md").read_text(encoding="utf-8")
            self.assertIn(f"]({slug}.md)",guide)
            self.assertRegex(guide, rf"(?m)^\| Q{i+1:02} \|[^\n]*已发布 \|$")
            if i > 0:
                self.assertIn(f"]({SLUGS[i-1]}.md)",source)
            if i+1 < len(SLUGS):
                self.assertIn(f"]({SLUGS[i+1]}.md)",source)
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        for name in FIGURES:
            self.assertIn(f"(assets/{name})", source)
            svg = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        for token in ("2.498 rad","143.13°","1.19 THz","6.84 nm","0.1311 nm","22.9 GHz",
                      "320 Gb/s","478.75 Gb/s","59.84375 GBd","36.36 Gb/s","18.18 Gb/s","−0.46 dB"):
            self.assertIn(token,source)
        self.assertNotRegex(source,r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")

    def test_public_page_navigation_search_and_links(self):
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "光互连与光电系统集成", SLUG, TITLE, FIGURES, [SLUGS[-2]]
        )


if __name__ == "__main__":
    unittest.main()
