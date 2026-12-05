"""Check performance measurement boundaries, teaching examples and publication."""
import math
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROUTE = "18-performance"
TOPIC = guides.SOURCE / ROUTE
SLUG = "r01-bandwidth-latency-and-efficiency"
TITLE = "为什么链路速率不等于一次任务能够获得的吞吐？"
FIGURES = (
    "r01-observation-boundaries.svg",
    "r01-transaction-timeline.svg",
    "r01-credit-window.svg",
)


class R01Examples(unittest.TestCase):
    def test_direction_and_observation_window(self):
        capacity, request, response, payload = 16, 16, 32, 4  # B/ns, B
        self.assertEqual(capacity/request, 1)
        self.assertEqual(capacity/response*payload, 2)
        duration, flits, accepted, completed = 100, 18, 10, 8
        self.assertEqual(1+accepted-completed, 3)
        self.assertAlmostEqual(flits/duration, .18)
        self.assertAlmostEqual(flits*capacity/duration, 2.88)
        self.assertAlmostEqual(flits/2*payload/duration, .36)
        self.assertAlmostEqual(completed*payload/duration, .32)
        self.assertAlmostEqual(16*8/8*128/130, 15.753846, places=5)

    def test_store_forward_transaction_and_window(self):
        t = 0
        arrive = []
        for size in (16,32):
            for hop in range(3):
                t += size//16+1
                arrive.append(t)
                if hop < 2:
                    t += 1
            if size == 16:
                t += 1
        self.assertEqual(arrive, [2,5,8,12,16,20])
        self.assertEqual(t, 20)
        self.assertAlmostEqual(4/t, .2)
        self.assertAlmostEqual(4*4/t, .8)
        self.assertEqual(math.ceil(2*t/4), 10)
        self.assertEqual(16*t, 320)

    def test_credit_reuse_and_batch_bound(self):
        def sends(slots):
            ready = [0]*slots
            result = []
            for cycle in range(12):
                possible = next((i for i,x in enumerate(ready) if x <= cycle),None)
                if possible is not None:
                    ready[possible] = cycle + 4
                    result.append(cycle)
            return result
        self.assertEqual(sends(2), [0,1,4,5,8,9])
        self.assertEqual(sends(4), list(range(12)))
        self.assertEqual(2*16/4, 8)
        self.assertEqual(8*4/32, 1)
        self.assertEqual(min(4,2,.8,1,.5), .5)
        self.assertEqual(2*16*32/16, 64)


class R01SourceAndPage(unittest.TestCase):
    def test_source(self):
        source = (TOPIC/f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC/"README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# "+TITLE+"\n"))
        self.assertIn(f"]({SLUG}.md)",guide)
        self.assertRegex(guide,r"(?m)^\| R01 \|[^\n]*已发布 \|$")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})",source)
            svg = ET.parse(TOPIC/"assets"/name).getroot()
            self.assertEqual(svg.tag,"{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        self.assertNotRegex(source,r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")

    def test_public_page_navigation_search_and_links(self):
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "互连性能分析、建模与设计权衡", SLUG, TITLE, FIGURES, []
        )
