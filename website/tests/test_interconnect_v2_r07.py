"""Verify the queue/service examples and first-round series coverage."""
import math
import re
import sys
import unittest
import xml.etree.ElementTree as ET
import test_interconnect_v2_guides as guides

ROUTE="18-performance"
TOPIC=guides.SOURCE/ROUTE
SLUG="r07-advanced-traffic-and-queue-models"
PREV="r06-interconnect-design-space-exploration"
TITLE="在什么条件下可以预测时延分布或者保证时延上限？（深化）"
FIGURES=(
    "r07-queueing-load.svg",
    "r07-statistical-evidence.svg",
    "r07-arrival-service-curves.svg",
    "r07-scheduled-service.svg",
)
SLUGS=(
    "r01-bandwidth-latency-and-efficiency",
    "r02-traffic-matrix-and-capacity-bounds",
    "r03-contention-and-dynamic-execution",
    "r04-event-and-cycle-network-models",
    "r05-model-verification-and-calibration",
    PREV, SLUG,
)
sys.path.insert(0,str(TOPIC/"examples"))
from r07_queue_and_service import (
    md1_experiment, md1_run, mm1_formula, nearest_rank, rate_latency_bounds,
    concatenate_rate_latency, conformant_burst_example, multi_path_example,
)


class R07Examples(unittest.TestCase):
    def test_queueing_formulas(self):
        for rate,wait in [(0.1,.25),(.25,1),(.4,4),(.45,9),(.49,49)]:
            self.assertAlmostEqual(rate*4/(2*(1-2*rate)),wait)
        with self.assertRaisesRegex(ValueError,"steady-state"):
            md1_run(1,rate=.5,measured=2)
        mm=mm1_formula()
        self.assertAlmostEqual(mm["mean_sojourn_ns"],10)
        self.assertAlmostEqual(mm["p99_sojourn_ns"],46.051702,places=5)
        self.assertEqual(nearest_rank(list(range(1,101)),.99),99)

    def test_actual_seeded_experiment(self):
        m=md1_experiment()
        self.assertEqual(m["measured_packets"],400000)
        self.assertEqual(len(m["run_means_ns"]),20)
        for key,ref in [("replicate_mean_wait_ns",3.972693),
                        ("replicate_sd_ns",.222189),
                        ("mean_sojourn_ns",5.972693),
                        ("descriptive_p95_sojourn_ns",15.238640),
                        ("descriptive_p99_sojourn_ns",22.878577)]:
            self.assertAlmostEqual(m[key],ref,places=5)
        lo,hi=m["mean_wait_ci95_ns"]
        self.assertAlmostEqual(lo,3.868707,places=5)
        self.assertAlmostEqual(hi,4.076679,places=5)
        self.assertAlmostEqual(m["pk_mean_wait_ns"],4)
        self.assertAlmostEqual(1-.05**(1/1000),.0029912495,places=9)

    def test_conditional_service_bounds(self):
        self.assertEqual(rate_latency_bounds(128,8,16,3),(11,152))
        self.assertEqual(concatenate_rate_latency((16,3),(8,2)),(8,5))
        self.assertEqual(rate_latency_bounds(128,8,8,5),(21,168))
        self.assertEqual(rate_latency_bounds(128,9,8,5),(math.inf,math.inf))
        sample,delay,backlog=conformant_burst_example()
        self.assertEqual((delay,backlog),(15,92))
        self.assertEqual([r[1] for r in sample],[4,8,12,20,28])
        self.assertEqual([r[2] for r in sample],[7,11,15,23,31])

    def test_static_flow_and_fault_cut(self):
        result=multi_path_example()
        self.assertEqual(result["entering_edges"],{(4,0),(5,1),(2,1)})
        self.assertEqual(result["entering_loads"],{(4,0):11,(5,1):10,(2,1):11})
        self.assertEqual(result["max_packets_per_edge"],11)
        self.assertEqual(result["byte_hops"],3712)
        self.assertEqual(result["discrete_cut_bound_ns"],22)
        self.assertEqual(result["degraded_cut_bound_ns"],32)
        self.assertAlmostEqual(1024/48,21.333333,places=6)


class R07SourceAndPage(unittest.TestCase):
    def test_topic_and_series_source_coverage(self):
        article=(TOPIC/f"{SLUG}.md").read_text(encoding="utf-8")
        guide=(TOPIC/"README.md").read_text(encoding="utf-8")
        self.assertTrue(article.startswith("# "+TITLE+"\n"))
        self.assertIn("本专题首轮重构完成",guide)
        self.assertEqual({p.stem for p in TOPIC.glob("r[0-9][0-9]-*.md")},set(SLUGS))
        for i,slug in enumerate(SLUGS,1):
            self.assertRegex(guide,rf"(?m)^\| R{i:02} \|[^\n]*已发布 \|$")
            self.assertIn(f"]({slug}.md)",guide)
            s=(TOPIC/f"{slug}.md").read_text(encoding="utf-8")
            if i>1:
                self.assertIn(f"]({SLUGS[i-2]}.md)",s)
            if i<len(SLUGS):
                self.assertIn(f"]({SLUGS[i]}.md)",s)
        for name in FIGURES:
            self.assertIn(f"(assets/{name})",article)
            svg=ET.parse(TOPIC/"assets"/name).getroot()
            self.assertEqual(svg.tag,"{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        self.assertTrue((TOPIC/"examples/r07_queue_and_service.py").is_file())
        self.assertNotRegex(article,r"\b[A-R]0[1-9]\b")
        plan=(guides.ROOT/"docs/interconnect-v2-plan.md").read_text(encoding="utf-8")
        rows=re.findall(r"^\| ([A-R]\d{2}) \|.*\| ([^|\n]+) \|$",plan,re.M)
        self.assertEqual(len(rows),97)
        self.assertEqual(len(set(r[0] for r in rows)),97)
        self.assertTrue(all(status=="已发布" for _,status in rows))
        self.assertIn("97/97",plan)
        seen=set()
        for directory in guides.SOURCE.iterdir():
            readme=directory/"README.md"
            if not readme.is_file():
                continue
            s=readme.read_text(encoding="utf-8")
            for m in re.finditer(r"^\| ([A-R]\d{2}) \| \[[^\]]+\]\(([^)]+\.md)\).*\| 已发布 \|$",s,re.M):
                ident,path=m.groups()
                self.assertNotIn(ident,seen)
                seen.add(ident)
                self.assertTrue((directory/path).is_file(),(ident,path))
        self.assertEqual(seen,{r[0] for r in rows})

    def test_public_page_navigation_search_and_links(self):
        guides.InterconnectV2GuideTests().check_article(
            ROUTE,"互连性能分析、建模与设计权衡",SLUG,TITLE,FIGURES,[PREV]
        )
