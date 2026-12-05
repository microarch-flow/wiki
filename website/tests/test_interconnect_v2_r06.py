"""Verify the architecture sweep, explicit costs, Pareto and publication."""
import sys
import unittest
import xml.etree.ElementTree as ET
import test_interconnect_v2_guides as guides

ROUTE="18-performance"
TOPIC=guides.SOURCE/ROUTE
SLUG="r06-interconnect-design-space-exploration"
PREV="r05-model-verification-and-calibration"
TITLE="性能相近的两套互连架构怎样比较设计代价？"
FIGURES=(
    "r06-candidate-topologies.svg",
    "r06-energy-budget.svg",
    "r06-pareto-candidates.svg",
    "r06-design-loop.svg",
)
sys.path.insert(0,str(TOPIC/"examples"))
from r06_exploration import CANDIDATES, Candidate, sweep, pareto, validate_candidate


class R06Examples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.large=sweep(16)
        cls.small=sweep(1)

    def test_candidate_legality_and_counts(self):
        for candidate in CANDIDATES:
            validate_candidate(candidate)
        with self.assertRaisesRegex(ValueError,"non-adjacent"):
            validate_candidate(Candidate("invalid",{"C":("R6","R0"),
                                                 "D":("R7","R3","R2","R1")},1))
        with self.assertRaisesRegex(ValueError,"positive"):
            validate_candidate(Candidate("invalid",CANDIDATES[0].routes,0))
        self.assertEqual([(r["installed_nodes"],r["installed_links"],r["receiver_slots"])
                          for r in self.large],[(6,5,5),(6,5,6),(6,5,10),(8,6,6),(8,6,12)])
        self.assertTrue(all(r["source_slots"]==4 for r in self.large))

    def test_complete_traces_and_per_flow_times(self):
        self.assertEqual([r["batch_finish_ns"] for r in self.large],[224,116,114,116,62])
        self.assertEqual([r["network_drain_ns"] for r in self.large],[225,117,115,117,63])
        self.assertEqual([r["last_by_flow_ns"]["C"] for r in self.large],[116,116,62,116,62])
        self.assertEqual([r["last_by_flow_ns"]["D"] for r in self.large],[224,116,114,116,62])
        self.assertEqual([r["peak_capacity_lower_bound_ns"] for r in self.large],[64,64,64,32,32])
        self.assertTrue(all(r["byte_hops"]==3072 and r["ordinary_credit_returns"]==96
                            for r in self.large))
        self.assertEqual([r["batch_finish_ns"] for r in self.small],[14,11,11,11,11])
        self.assertTrue(all(r["byte_hops"]==192 and r["ordinary_credit_returns"]==6
                            for r in self.small))

    def test_cost_proxy_and_window(self):
        self.assertEqual([r["area_proxy"] for r in self.large],[18.25,18.5,19.5,23.5,25])
        self.assertEqual([r["background_power_mw"] for r in self.large],[4.25,4.3,4.5,5.5,5.8])
        self.assertEqual([r["dynamic_energy_pj"] for r in self.large],[2649.6]*5)
        self.assertEqual([r["background_energy_pj"] for r in self.large],[956.25,503.1,517.5,643.5,365.4])
        self.assertEqual([r["energy_pj"] for r in self.large],[3605.85,3152.70,3167.10,3293.10,3015])
        self.assertEqual([round(r["average_power_mw"],2) for r in self.large],
                         [16.03,26.95,27.54,28.15,47.86])
        self.assertEqual([r["energy_pj"] for r in self.small],[229.35,217.20,219.60,231.60,235.20])
        e=self.large[1]["energy_pj"]
        self.assertAlmostEqual(e/(128*8),3.079,places=3)
        self.assertAlmostEqual(e/(3072*8),.128,places=3)
        self.assertAlmostEqual(-8+448*.05,14.4)
        self.assertAlmostEqual(-8+448*.01,-3.52)

    def test_pareto_and_hard_constraints(self):
        self.assertEqual(pareto(self.large),["shared-1","shared-selective","shared-2","separate-2"])
        self.assertEqual(pareto(self.small),["shared-1","shared-selective"])
        feasible=[r for r in self.large if r["area_proxy"]<=20 and r["batch_finish_ns"]<=120]
        self.assertEqual([r["candidate"] for r in feasible],["shared-selective","shared-2"])
        self.assertEqual(min(feasible,key=lambda r:r["energy_pj"])["candidate"],"shared-selective")
        self.assertEqual(min(feasible,key=lambda r:r["batch_finish_ns"])["candidate"],"shared-2")


class R06SourceAndPage(unittest.TestCase):
    def test_source(self):
        source=(TOPIC/f"{SLUG}.md").read_text(encoding="utf-8")
        guide=(TOPIC/"README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# "+TITLE+"\n"))
        self.assertIn(f"]({SLUG}.md)",guide)
        self.assertRegex(guide,r"(?m)^\| R06 \|[^\n]*已发布 \|$")
        self.assertIn(f"]({SLUG}.md)",(TOPIC/f"{PREV}.md").read_text(encoding="utf-8"))
        self.assertIn(f"]({PREV}.md)",source)
        self.assertTrue((TOPIC/"examples/r06_exploration.py").is_file())
        for name in FIGURES:
            self.assertIn(f"(assets/{name})",source)
            svg=ET.parse(TOPIC/"assets"/name).getroot()
            self.assertEqual(svg.tag,"{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        self.assertNotRegex(source,r"\b[A-R]0[1-9]\b")

    def test_public_page_navigation_search_and_links(self):
        guides.InterconnectV2GuideTests().check_article(
            ROUTE,"互连性能分析、建模与设计权衡",SLUG,TITLE,FIGURES,[PREV]
        )
