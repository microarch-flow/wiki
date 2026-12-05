"""Check dynamic traces, resource release/feedback, and publication."""
import unittest
import xml.etree.ElementTree as ET
import test_interconnect_v2_guides as guides

ROUTE = "18-performance"
TOPIC = guides.SOURCE / ROUTE
SLUG = "r03-contention-and-dynamic-execution"
PREV = "r02-traffic-matrix-and-capacity-bounds"
TITLE = "为什么相同数据量和相同路径会产生不同的完成时间？"
FIGURES = (
    "r03-arbitration-timeline.svg",
    "r03-buffer-feedback.svg",
    "r03-local-dependency.svg",
)


def trace(order, slots=2, downstream_ready=0, credit_delay=1):
    """Teaching packet-level model; slot freed only on last send/local accept."""
    link_free=0
    available=[0]*slots
    completion={}
    phases={}
    onward_free=0
    for name in order:
        index=min(range(slots),key=lambda i:available[i])
        start=max(link_free,available[index])
        end=start+2
        arrival=end+1
        if name=="C":
            onward_start=max(arrival+1,downstream_ready,onward_free)
            onward_free=onward_start+2
            release=onward_free
            completion[name]=onward_free+1
        else:
            release=arrival
            completion[name]=arrival
        available[index]=release+credit_delay
        phases[name]=(start,end,arrival,release,available[index])
        link_free=end
    return completion,phases


class R03Examples(unittest.TestCase):
    def test_fixed_load_and_arbitration(self):
        self.assertEqual(2*(16+32)*3,288)
        self.assertEqual(2*32+32,96)
        cfirst,cp=trace("CD")
        dfirst,dp=trace("DC")
        self.assertEqual(cfirst,{"C":7,"D":5})
        self.assertEqual(dfirst,{"D":3,"C":9})
        self.assertEqual(sum(cfirst.values())/2,sum(dfirst.values())/2)
        self.assertEqual(max(cfirst.values()),7)
        self.assertEqual(max(dfirst.values()),9)
        self.assertEqual(cp["C"][:3],(0,2,3))
        self.assertEqual(cp["D"][:3],(2,4,5))
        self.assertEqual(dp["D"][:3],(0,2,3))
        self.assertEqual(dp["C"][:3],(2,4,5))
        self.assertAlmostEqual(4/7*100,57.1,places=1)
        self.assertAlmostEqual(4/9*100,44.4,places=1)
        self.assertAlmostEqual(8/7,1.143,places=3)
        self.assertAlmostEqual(8/9,.889,places=3)

    def test_slot_and_credit_feedback(self):
        normal,n=trace("CD",slots=1)
        blocked,b=trace("CD",slots=1,downstream_ready=8)
        self.assertEqual(normal,{"C":7,"D":10})
        self.assertEqual(blocked,{"C":11,"D":14})
        self.assertEqual(n["C"],(0,2,3,6,7))
        self.assertEqual(n["D"],(7,9,10,10,11))
        self.assertEqual(b["C"],(0,2,3,10,11))
        self.assertEqual(b["D"],(11,13,14,14,15))

    def test_burst_and_demand_feedback(self):
        sends=list(range(0,8,2))
        self.assertEqual(sum(sends)/4,3)
        self.assertEqual([s-a for s,a in zip(sends,sends)],[0]*4)
        self.assertEqual(4*32/8,16)
        self.assertEqual((2+1+1+2+1,6+2+1),(7,9))
        c,_=trace("CD")
        d,_=trace("DC")
        self.assertEqual((c["D"]+3,d["D"]+3),(8,6))
        self.assertEqual((max(c.values())+3,max(d.values())+3),(10,12))

    def test_independent_and_dependent_reads(self):
        def request_ready(t):
            return t+3*(1+1)+2+1
        ready=[request_ready(t) for t in (0,1)]
        self.assertEqual(ready,[9,10])
        response_start=[ready[0],max(ready[1],ready[0]+2)]
        # Three response links and two intermediate processing stages.
        independent=[t+3*(2+1)+2 for t in response_start]
        self.assertEqual(independent,[20,22])
        self.assertEqual(request_ready(20),29)
        self.assertEqual(request_ready(20)+3*(2+1)+2,40)


class R03SourceAndPage(unittest.TestCase):
    def test_source(self):
        source=(TOPIC/f"{SLUG}.md").read_text(encoding="utf-8")
        guide=(TOPIC/"README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# "+TITLE+"\n"))
        self.assertIn(f"]({SLUG}.md)",guide)
        self.assertRegex(guide,r"(?m)^\| R03 \|[^\n]*已发布 \|$")
        self.assertIn(f"]({SLUG}.md)",(TOPIC/f"{PREV}.md").read_text(encoding="utf-8"))
        self.assertIn(f"]({PREV}.md)",source)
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
