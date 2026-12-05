"""Check the teaching topology and capacity accounting used in N02."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
TOPIC = ROOT / "series/interconnect-v2/14-scale-out"
ARTICLE = TOPIC / "n02-cluster-fabric-topology.md"
SVG_NS = "{http://www.w3.org/2000/svg}"


class ScaleOutTopologyTests(unittest.TestCase):
    def test_two_rack_capacity_and_path_work(self):
        rate = 25  # GiB/s of payload in one direction
        racks = (("A", "C", "D", "E"), ("B", "F", "G", "H"))
        links = [(host, f"L{i}") for i, rack in enumerate(racks) for host in rack]
        links.extend((f"L{i}", f"S{j}") for i in range(2) for j in range(2))
        degree = Counter(endpoint for link in links for endpoint in link)
        self.assertEqual((degree["L0"], degree["L1"], degree["S0"], degree["S1"]), (6, 6, 2, 2))
        ingress = len(racks[0]) * rate
        rack0 = set(racks[0]) | {"L0"}
        cut = sum(rate for a, b in links if (a in rack0) != (b in rack0))
        self.assertEqual((ingress, cut), (100, 50))
        self.assertEqual(Fraction(ingress, cut), 2)
        self.assertEqual(Fraction(16 * 10**6, cut * 1024), Fraction(625, 2))
        self.assertEqual((4 * 2, 4 * 4), (8, 16))  # external MiB·hop

    def test_equal_rate_four_port_fat_tree(self):
        k = 4
        half = k // 2
        edges = []
        for p in range(k):
            for e in range(half):
                edge = ("edge", p, e)
                edges.extend((edge, ("host", p, e, h)) for h in range(half))
                edges.extend((edge, ("agg", p, a)) for a in range(half))
            for a in range(half):
                edges.extend((("agg", p, a), ("core", a, c)) for c in range(half))
        degree = Counter(endpoint for link in edges for endpoint in link)
        counts = Counter(node[0] for node in degree)
        self.assertEqual(counts, {"host": 16, "edge": 8, "agg": 8, "core": 4})
        self.assertTrue(all(count == (1 if node[0] == "host" else k) for node, count in degree.items()))
        self.assertEqual(len(edges), 48)
        pod0 = {node for node in degree if node[0] != "core" and node[1] == 0}
        pod_cut = sum((a in pod0) != (b in pod0) for a, b in edges)
        self.assertEqual(pod_cut * 25, 100)

    def test_published_reference_design_arithmetic(self):
        self.assertEqual(8 * 32, 4 * 64)
        self.assertEqual(32 * 32, 16 * 64)
        self.assertEqual(31 * 8, 248)
        self.assertEqual(127 * 8, 1016)
        self.assertEqual(Fraction(256 * 400, 1000), Fraction(512, 5))  # Tb/s
        self.assertEqual(Fraction(31 * 8 * 400, 1000), Fraction(496, 5))
        self.assertEqual(4 * 2 * 400 // 8, 400)  # GB/s, one direction

    def test_article_links_and_diagrams(self):
        article = ARTICLE.read_text(encoding="utf-8")
        self.assertIn("16 MiB ÷ 50 GiB/s = 312.5 µs", article)
        self.assertIn("256 × 400 Gb/s = 102.4 Tb/s", article)
        for target in re.findall(r"\]\(([^)]+)\)", article):
            if "://" not in target:
                self.assertTrue((TOPIC / target.split("#")[0]).exists(), target)
        for name in ("rack-leaf", "leaf-spine", "fat-tree", "rails-and-planes"):
            path = TOPIC / "assets" / f"n02-{name}.svg"
            self.assertIn(f"assets/n02-{name}.svg", article)
            svg = ET.parse(path).getroot()
            self.assertEqual(svg.tag, SVG_NS + "svg")
            self.assertIsNotNone(svg.find(SVG_NS + "title"))
            self.assertIsNotNone(svg.find(SVG_NS + "desc"))
