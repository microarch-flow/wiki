"""Recompute fault-domain, degraded-capacity and state-recovery examples, and check topic coverage."""
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
TOPIC = ROOT / "series/interconnect-v2/14-scale-out"
SVG_NS = "{http://www.w3.org/2000/svg}"


def service_us(mib, gib_per_s):
    return Fraction(mib * 10**6, 1024 * gib_per_s)


def reachable(links, start):
    adj = defaultdict(set)
    for a, b in links:
        adj[a].add(b)
        adj[b].add(a)
    seen, work = {start}, [start]
    while work:
        for neighbor in adj[work.pop()] - seen:
            seen.add(neighbor)
            work.append(neighbor)
    return seen


class ScaleOutFaultTests(unittest.TestCase):
    def test_shared_failure_domains(self):
        rack0 = ("A", "C", "D", "E")
        rack1 = ("B", "F", "G", "H")
        links = {(host, "L0") for host in rack0} | {(host, "L1") for host in rack1}
        links |= {(l, s) for l in ("L0", "L1") for s in ("S0", "S1")}
        failed_link = links - {("L0", "S0")}
        self.assertIn("B", reachable(failed_link, "A"))
        rack0_side = set(rack0) | {"L0"}
        healthy_cut = sum((a in rack0_side) != (b in rack0_side) for a, b in links)
        degraded_cut = sum((a in rack0_side) != (b in rack0_side) for a, b in failed_link)
        self.assertEqual((healthy_cut * 25, degraded_cut * 25), (50, 25))
        failed_leaf = {(a, b) for a, b in links if "L0" not in (a, b)}
        self.assertTrue(all(reachable(failed_leaf, node) == {node} for node in rack0))
        failed_nic = links - {("A", "L0")}
        self.assertEqual(reachable(failed_nic, "A"), {"A"})
        self.assertIn("B", reachable(failed_nic, "C"))

    def test_degraded_capacity_and_interrupted_transfer(self):
        self.assertEqual(service_us(16, 50), Fraction("312.5"))
        self.assertEqual(service_us(16, 25), Fraction(625))
        self.assertEqual(service_us(6, 25), Fraction("234.375"))
        self.assertEqual(service_us(12, 25), Fraction("468.75"))
        self.assertEqual(service_us(8, 50), Fraction("156.25"))
        self.assertEqual(service_us(8, 50) + service_us(8, 25), Fraction("468.75"))
        # The unknown outage interval is additive only under the stated
        # no-progress, confirmed-retained-eight-MiB teaching assumption.

    def test_missing_rank_and_kv_state(self):
        contributions = [1, 2, 4, 8]
        self.assertEqual(sum(contributions), 15)
        self.assertEqual(sum(contributions) - contributions[2], 11)
        self.assertEqual(5 * 125, 625)
        self.assertEqual(3 * 125, 375)
        self.assertEqual((5 - 3) * 125, 250)
        self.assertEqual(round(float(service_us(250, 25) / 1000), 3), 9.766)
        self.assertEqual(round(float(service_us(625, 25) / 1000), 3), 24.414)

    def test_topic_article_links_and_svg_coverage(self):
        names = (
            "n01-node-communication-path.md",
            "n02-cluster-fabric-topology.md",
            "n03-cluster-traffic-bottlenecks.md",
            "n04-cluster-fault-domains.md",
        )
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        figures = set()
        for name in names:
            self.assertIn(f"]({name})", guide)
            article = (TOPIC / name).read_text(encoding="utf-8")
            self.assertTrue(article.startswith("# "))
            for match in re.findall(r"\]\(([^)]+)\)", article):
                if "://" not in match:
                    path = TOPIC / match.split("#")[0]
                    self.assertTrue(path.exists(), match)
                    if path.suffix == ".svg" and path.name.startswith("n0"):
                        figures.add(path)
            if name != names[-1]:
                self.assertIn(names[names.index(name) + 1], article)
        self.assertEqual(len(figures), 19)
        self.assertEqual(figures, set(TOPIC.glob("assets/n0*.svg")))
        for f in figures:
            svg = ET.parse(f).getroot()
            self.assertEqual(svg.tag, SVG_NS + "svg")
            self.assertTrue(svg.get("viewBox"), f)


