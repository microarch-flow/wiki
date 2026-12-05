"""Run the finite-slot teaching event model; verify its article and assets."""
import sys
import unittest
import xml.etree.ElementTree as ET
import test_interconnect_v2_guides as guides

ROUTE = "18-performance"
TOPIC = guides.SOURCE / ROUTE
SLUG = "r04-event-and-cycle-network-models"
PREV = "r03-contention-and-dynamic-execution"
TITLE = "怎样将互连的执行机制变成可执行模型？"
FIGURES = (
    "r04-resource-lifecycle.svg",
    "r04-event-phase.svg",
    "r04-multicast-branch-state.svg",
)
sys.path.insert(0,str(TOPIC/"examples"))
from r04_event_model import Fabric, Packet, residual, multicast, reads


class R04Examples(unittest.TestCase):
    def assert_drained(self, net):
        for l in net.links.values():
            self.assertEqual((l.credit,l.in_flight,l.occupied,l.returning),
                             (l.capacity,0,0,0))
            self.assertFalse(l.busy)
        self.assertFalse(net.copies)
        self.assertFalse(any(net.source_used.values()))

    def test_residual_matches_previous_hand_trace(self):
        for order,slots,permit,c,d,finish in [
            ("CD",2,0,7,5,8),("DC",2,0,9,3,10),
            ("CD",1,0,7,10,11),("CD",1,8,11,14,15),
        ]:
            net=residual(order,slots,permit)
            self.assertEqual(net.delivered,{("C","R0"):c,("D","R1"):d})
            self.assertEqual(net.t,finish)
            self.assert_drained(net)

    def test_feedback_and_same_timestamp(self):
        net=residual("CD",1,8)
        trace=net.trace
        e=("R2","R1")
        following=("R1","R0")
        for event in [
            (0,"START","C",e),(2,"TX_END","C",e),(3,"ARRIVE","C",e),
            (7,"INITIAL_RELEASE","<initial>",following),
            (8,"CREDIT","<initial>",following),(8,"START","C",following),
            (10,"SLOT_FREE","C",e),(11,"CREDIT","C",e),
            (11,"LOCAL_ACCEPT","C","R0"),(11,"START","D",e),
            (13,"TX_END","D",e),(14,"ARRIVE","D",e),
            (14,"LOCAL_ACCEPT","D","R1"),(15,"CREDIT","D",e),
        ]:
            self.assertIn(event,trace)
        self.assertLess(trace.index((11,"CREDIT","C",e)),
                        trace.index((11,"START","D",e)))
        self.assertLess(trace.index((11,"LOCAL_ACCEPT","C","R0")),
                        trace.index((11,"START","D",e)))
        self.assertEqual([t for t,k,p,r in trace if k=="START" and p=="D"],[11])

    def test_arbitration_not_calendar_insertion_order(self):
        for order in ("AB","BA"):
            net=Fabric([("s","d")],source_slots=1)
            for name in order:
                net.release_at(0,Packet.paths(name,16,[("s","d")],
                                             priority=0 if name=="A" else 1))
            net.run()
            self.assertEqual([p for t,k,p,r in net.trace if k=="START"],["A","B"])
            self.assert_drained(net)

    def test_multicast_branch_and_consumer(self):
        net=multicast()
        self.assertEqual(net.delivered,{("X","R2"):13,("X","R7"):27,("X","R6"):36})
        self.assertEqual(net.consumer_start,net.delivered)
        self.assertEqual({r:t for t,k,p,r in net.trace if k=="COMPUTE_END"},
                         {"R2":16,"R7":30,"R6":39})
        self.assertIn((35,"SLOT_FREE","X",("R1","R2")),net.trace)
        self.assertIn((36,"CREDIT","X",("R1","R2")),net.trace)
        self.assertEqual(max(t for t,k,p,r in net.trace if k=="CREDIT"),37)
        self.assertEqual(net.t,39)
        self.assertEqual(sum(k=="START" for t,k,p,r in net.trace),5)
        self.assert_drained(net)

    def test_endpoint_service_and_causal_release(self):
        one=reads(count_reads=1)
        self.assertEqual(one.delivered[("resp0","R0")],20)
        self.assertIn((8,"SERVICE_START","req0","R6"),one.trace)
        self.assertIn((9,"SERVICE_END","req0","R6"),one.trace)
        independent=reads()
        self.assertEqual([independent.delivered[(f"resp{i}","R0")]
                          for i in range(2)],[20,22])
        self.assertIn((10,"SERVICE_START","req1","R6"),independent.trace)
        self.assertIn((11,"SERVICE_END","req1","R6"),independent.trace)
        for delay,finish in [(0,40),(3,43)]:
            net=reads(True,compute=delay)
            self.assertIn((20+delay,"RELEASE","req1","R0"),net.trace)
            self.assertEqual(net.delivered[("resp1","R0")],finish)
            self.assert_drained(net)

    def test_unfinished_blocked_is_not_success(self):
        net=Fabric([("s","d")],source_slots=1,slot_bytes=16)
        net.release_at(0,Packet.paths("waiting",16,[("s","d")],
                                     can_accept=lambda *args:False))
        with self.assertRaisesRegex(RuntimeError,"unfinished"):
            net.run()


class R04SourceAndPage(unittest.TestCase):
    def test_source(self):
        source=(TOPIC/f"{SLUG}.md").read_text(encoding="utf-8")
        guide=(TOPIC/"README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# "+TITLE+"\n"))
        self.assertIn(f"]({SLUG}.md)",guide)
        self.assertRegex(guide,r"(?m)^\| R04 \|[^\n]*已发布 \|$")
        self.assertIn(f"]({SLUG}.md)",(TOPIC/f"{PREV}.md").read_text(encoding="utf-8"))
        self.assertIn(f"]({PREV}.md)",source)
        self.assertTrue((TOPIC/"examples/r04_event_model.py").is_file())
        for name in FIGURES:
            self.assertIn(f"(assets/{name})",source)
            svg=ET.parse(TOPIC/"assets"/name).getroot()
            self.assertEqual(svg.tag,"{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        # The code's filename is lowercase; the source chapter IDs needn't
        # appear in reader prose.
        self.assertNotRegex(source,r"\b[A-R]0[1-9]\b")

    def test_public_page_navigation_search_and_links(self):
        guides.InterconnectV2GuideTests().check_article(
            ROUTE,"互连性能分析、建模与设计权衡",SLUG,TITLE,FIGURES,[PREV]
        )
