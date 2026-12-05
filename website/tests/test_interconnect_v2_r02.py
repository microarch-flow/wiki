"""Check directed traffic accounting, capacity bounds and publication."""
import collections
import unittest
import xml.etree.ElementTree as ET
import test_interconnect_v2_guides as guides

ROUTE = "18-performance"
TOPIC = guides.SOURCE / ROUTE
SLUG = "r02-traffic-matrix-and-capacity-bounds"
PREV = "r01-bandwidth-latency-and-efficiency"
TITLE = "一次通信任务的流量究竟压在哪些链路上？"
FIGURES = (
    "r02-directed-link-load.svg",
    "r02-route-and-cut.svg",
    "r02-replication-and-reduction.svg",
)


def accumulate(paths):
    loads = collections.Counter()
    for path, size in paths:
        for edge in zip(path, path[1:]):
            loads[edge] += size
    return loads


class R02Examples(unittest.TestCase):
    def test_read_matrix_and_routes(self):
        req, resp = 16*16,32*16
        self.assertEqual(2*(req+resp),1536)
        self.assertEqual(2*16*4,128)
        def loads(c):
            d=(1,2,3,7)
            return accumulate(((c,req),(d,req),(c[::-1],resp),(d[::-1],resp)))
        initial=loads((0,1,2,6))
        alternative=loads((0,4,5,6))
        self.assertEqual(initial[1,2],512)
        self.assertEqual(initial[2,1],1024)
        self.assertEqual(sum(initial.values()),4608)
        self.assertEqual(sum(alternative.values()),4608)
        self.assertEqual(max(initial.values())/16,64)
        self.assertEqual(max(alternative.values())/16,32)
        self.assertEqual((initial[1,2]+initial[2,1])/16,96)

    def test_center_cut_and_finite_resources(self):
        left={r for r in range(16) if r%4<2}
        cut=[(r,r+1) for r in left if r%4==1]
        self.assertEqual(set(cut),{(1,2),(5,6),(9,10),(13,14)})
        self.assertEqual(sum(16 for _ in cut),64)
        self.assertEqual(512/64,8)
        self.assertEqual(1024/64,16)
        self.assertEqual(16*20/4,80)
        self.assertEqual(16*8,128)
        self.assertAlmostEqual(1024/100,10.24)

    def test_multicast_and_reduction(self):
        paths=((0,1,2),(0,1,2,6),(0,1,2,3,7))
        unicasts=accumulate((p,80) for p in paths)
        tree=collections.Counter({e:80 for e in unicasts})
        self.assertEqual(unicasts[1,2],240)
        self.assertEqual(tree[1,2],80)
        self.assertEqual(sum(unicasts.values()),720)
        self.assertEqual(sum(tree.values()),400)
        self.assertEqual(max(unicasts.values())/16,15)
        self.assertEqual(max(tree.values())/16,5)
        reduced=collections.Counter({(v,u):s for (u,v),s in tree.items()})
        self.assertEqual(reduced[2,1],80)
        self.assertEqual(sum(reduced.values()),400)

    def test_control_and_scaleout(self):
        self.assertEqual(512+32*16,1024)
        self.assertEqual(4*6,24)
        self.assertEqual(12*4,48)
        self.assertEqual(24*4,96)
        self.assertAlmostEqual(6/1024/25*1e6,234.375)
        self.assertAlmostEqual(12/1024/25*1e6,468.75)
        self.assertEqual(2*(4-1)/4,1.5)


class R02SourceAndPage(unittest.TestCase):
    def test_source(self):
        source=(TOPIC/f"{SLUG}.md").read_text(encoding="utf-8")
        guide=(TOPIC/"README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# "+TITLE+"\n"))
        self.assertIn(f"]({SLUG}.md)",guide)
        self.assertRegex(guide,r"(?m)^\| R02 \|[^\n]*已发布 \|$")
        self.assertIn(f"]({SLUG}.md)",(TOPIC/f"{PREV}.md").read_text(encoding="utf-8"))
        self.assertIn(f"]({PREV}.md)",source)
        for name in FIGURES:
            self.assertIn(f"(assets/{name})",source)
            svg=ET.parse(TOPIC/"assets"/name).getroot()
            self.assertEqual(svg.tag,"{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        self.assertNotRegex(source,r"\b(?:[A-Q]\d{2}|R0[1-7])\b")

    def test_public_page_navigation_search_and_links(self):
        guides.InterconnectV2GuideTests().check_article(
            ROUTE,"互连性能分析、建模与设计权衡",SLUG,TITLE,FIGURES,[PREV]
        )
