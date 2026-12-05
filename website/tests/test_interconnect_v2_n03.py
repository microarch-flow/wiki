"""Recompute directed link, workload, and queue numbers in the N03 teaching examples."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
TOPIC = ROOT / "series/interconnect-v2/14-scale-out"
ARTICLE = TOPIC / "n03-cluster-traffic-bottlenecks.md"
SVG_NS = "{http://www.w3.org/2000/svg}"


def service_us(volume_mib, rate_gib_s):
    return Fraction(volume_mib * 10**6, 1024 * rate_gib_s)


def ring_links(ring, split):
    """Record payload MiB on directed physical links, not bidirectional sums."""
    traffic = Counter()
    for src, dst in zip(ring, ring[1:] + ring[:1]):
        a, b = src[0], dst[0]
        if a == b:
            path = [src, dst]
        else:
            leaf_a, leaf_b = ("L0", "L1") if a == "A" else ("L1", "L0")
            spine = ("S0" if src[1] == "0" else "S1") if split else "S0"
            path = [src, f"P{a}", f"N{a}", leaf_a, spine, leaf_b, f"N{b}", f"P{b}", dst]
        traffic.update({edge: 6 for edge in zip(path, path[1:])})
    return traffic


class ScaleOutTrafficTests(unittest.TestCase):
    def test_ring_order_and_physical_path_loads(self):
        adjacent = ("A0", "A1", "B0", "B1")
        alternating = ("A0", "B0", "A1", "B1")
        a = ring_links(adjacent, False)
        b = ring_links(alternating, False)
        c = ring_links(alternating, True)
        self.assertEqual(4 * (2 * (4 - 1)) * 1, 24)  # four logical edges, six one-MiB rounds
        self.assertEqual((a["NA", "L0"], a["L0", "NA"]), (6, 6))
        self.assertEqual((b["NA", "L0"], b["L0", "NA"]), (12, 12))
        self.assertEqual((b["PA", "NA"], b["NA", "PA"]), (12, 12))
        self.assertEqual(sum(a.values()), 108)
        self.assertEqual(sum(b.values()), 192)
        self.assertEqual(sum(c.values()), 192)
        self.assertEqual((b["L0", "S0"], b["L0", "S1"]), (12, 0))
        self.assertEqual((c["L0", "S0"], c["L0", "S1"]), (6, 6))
        self.assertEqual(c["NA", "L0"], 12)
        self.assertEqual(service_us(a["NA", "L0"], 25), Fraction("234.375"))
        self.assertEqual(service_us(b["NA", "L0"], 25), Fraction("468.75"))
        self.assertEqual(service_us(b["PA", "NA"], 50), Fraction("234.375"))

    def test_expert_dispatch_and_incast(self):
        vector_bytes = 4096 * 2
        distributed = [[128] * 4 for _ in range(4)]
        concentrated = [[512, 0, 0, 0] for _ in range(4)]
        for matrix in (distributed, concentrated):
            self.assertTrue(all(sum(row) == 512 for row in matrix))
            self.assertEqual(sum(map(sum, matrix)) * vector_bytes, 16 * 2**20)
        balanced_mib = [sum(col) * vector_bytes // 2**20 for col in zip(*distributed)]
        skewed_mib = [sum(col) * vector_bytes // 2**20 for col in zip(*concentrated)]
        self.assertEqual(balanced_mib, [4] * 4)
        self.assertEqual(skewed_mib, [16, 0, 0, 0])
        t_in = service_us(16, 50)
        t_out = service_us(16, 25)
        self.assertEqual((t_in, t_out), (Fraction("312.5"), Fraction(625)))
        self.assertEqual((50 - 25) * 1024 * t_in / 10**6, 8)  # queue at end of input, MiB

    def test_serial_pipeline_and_split_kv(self):
        local, remote = service_us(4, 100), service_us(4, 25)
        self.assertEqual(2 * local + remote, Fraction("234.375"))
        self.assertEqual(3 * remote, Fraction("468.75"))
        position = 80 * 8 * 128 * 2 * 2
        self.assertEqual(position, 320 * 1024)
        missing = position * 2000 // 2**20
        self.assertEqual(missing, 625)
        self.assertEqual(round(float(service_us(missing, 25) / 1000), 3), 24.414)
        self.assertEqual(round(float(service_us(missing * 4, 50) / 1000), 3), 48.828)
        self.assertEqual(round(float(service_us(missing * 4, 25) / 1000), 3), 97.656)

    def test_article_links_and_diagrams(self):
        article = ARTICLE.read_text(encoding="utf-8")
        for token in ("234.375 µs", "468.750 µs", "625 µs", "24.414 ms", "48.828 ms", "97.656 ms"):
            self.assertIn(token, article)
        for target in re.findall(r"\]\(([^)]+)\)", article):
            if "://" not in target:
                self.assertTrue((TOPIC / target.split("#")[0]).exists(), target)
        for name in ("ring-mapping", "spine-paths", "expert-traffic", "incast-queue", "pipeline-kv"):
            path = TOPIC / "assets" / f"n03-{name}.svg"
            self.assertIn(f"assets/n03-{name}.svg", article)
            svg = ET.parse(path).getroot()
            self.assertEqual(svg.tag, SVG_NS + "svg")
            self.assertIsNotNone(svg.find(SVG_NS + "title"))
            self.assertIsNotNone(svg.find(SVG_NS + "desc"))
