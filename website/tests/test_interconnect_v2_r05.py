"""Independent event verification, mutation detection and publication tests."""
import contextlib
import io
import math
import sys
import unittest
import xml.etree.ElementTree as ET
import test_interconnect_v2_guides as guides

ROUTE = "18-performance"
TOPIC = guides.SOURCE / ROUTE
SLUG = "r05-model-verification-and-calibration"
PREV = "r04-event-and-cycle-network-models"
TITLE = "怎样检验互连模型是否忠实地执行了硬件机制？"
FIGURES = (
    "r05-same-time-wrong-trace.svg",
    "r05-verification-ladder.svg",
    "r05-calibration-and-holdout.svg",
)
sys.path.insert(0,str(TOPIC/"examples"))
import r04_event_model as dut
from r05_verify_event_model import demonstrate, one_link_burst, blocked_ring, consumer_pause


class R05Examples(unittest.TestCase):
    def test_independent_reference_and_mutations(self):
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            demonstrate()
        report=output.getvalue()
        self.assertIn("PASS: 52 residual cases",report)
        self.assertIn("PASS: multicast branches/consumers",report)
        for label in ("duplicate final credit","early credit","early arrival",
                      "missing multicast local acceptance"):
            self.assertIn("REJECTED "+label,report)
        self.assertIn("PASS: finite bursts, consumer recovery and one-slot closed ring / two-slot drain",report)

    def test_same_aggregate_wrong_identity(self):
        edge=("R2","R1")
        def run(order):
            net=dut.Fabric([edge],slot_bytes=32)
            for i,p in enumerate(order):
                net.release_at(0,dut.Packet.paths(p,32,[edge],priority=i))
            return {p:t for (p,node),t in net.run().delivered.items()}
        ref,wrong=run("AB"),run("BA")
        self.assertEqual(ref,{"A":3,"B":5})
        self.assertEqual(wrong,{"B":3,"A":5})
        self.assertEqual(sorted(ref.values()),sorted(wrong.values()))
        errors=[wrong[p]-ref[p] for p in ("A","B")]
        self.assertEqual(errors,[2,-2])
        self.assertEqual(sum(errors)/2,0)
        self.assertEqual(sum(abs(e) for e in errors)/2,2)

    def test_boundary_bursts_and_blocked_ring(self):
        idle=dut.Fabric([]).run()
        self.assertFalse(idle.trace)
        for cap,last,drain in [(1,31,32),(2,17,18)]:
            net=one_link_burst(cap)
            self.assertEqual(max(net.delivered.values()),last)
            self.assertEqual(net.t,drain)
        pause=consumer_pause()
        self.assertEqual(pause.delivered,{("P","R1"):8,("Q","R1"):12})
        self.assertEqual(pause.t,13)
        net=blocked_ring(1)
        self.assertEqual(net.t,3)
        self.assertFalse(net.delivered)
        self.assertFalse(net.events)
        self.assertEqual(len(net.copies),4)
        self.assertEqual(len(blocked_ring(2).delivered),4)

    def test_parameter_identification_and_holdout(self):
        b=(32-16)/(3-2)
        p=2-16/b
        s=7-2*(32/b+p)
        self.assertEqual((b,p,s),(16,1,1))
        def T(h,L,b=b,p=p,s=s):
            return h*(L/b+p)+(h-1)*s
        self.assertEqual(T(3,32),11)
        self.assertEqual(3*p+2*s,5)
        ref=[8,14]
        predicted=[T(3,16),T(2,80)]
        self.assertEqual(predicted,[8,13])
        errors=[a-b for a,b in zip(predicted,ref)]
        self.assertEqual(sum(errors)/2,-.5)
        self.assertEqual(sum(abs(e) for e in errors)/2,.5)
        self.assertAlmostEqual(math.sqrt(sum(e*e for e in errors)/2),.707107,places=6)
        self.assertEqual(max(abs(e) for e in errors),1)
        self.assertEqual([T(2,80,b=8),T(2,80,p=2),T(2,80,s=2)],[23,15,14])


class R05SourceAndPage(unittest.TestCase):
    def test_source(self):
        source=(TOPIC/f"{SLUG}.md").read_text(encoding="utf-8")
        guide=(TOPIC/"README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# "+TITLE+"\n"))
        self.assertIn(f"]({SLUG}.md)",guide)
        self.assertRegex(guide,r"(?m)^\| R05 \|[^\n]*已发布 \|$")
        self.assertIn(f"]({SLUG}.md)",(TOPIC/f"{PREV}.md").read_text(encoding="utf-8"))
        self.assertIn(f"]({PREV}.md)",source)
        self.assertTrue((TOPIC/"examples/r05_verify_event_model.py").is_file())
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
