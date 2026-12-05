"""Verify RDMA transport teaching models and topic coverage."""
import re
import unittest
from xml.etree import ElementTree

import test_interconnect_v2_guides as guides


class RDMATransportAlternativesTests(unittest.TestCase):
    def test_middle_paths_and_shared_egress(self):
        total = 2 * 4096
        rate = 100e9
        service_us = lambda n: n * 8 / rate * 1e6
        self.assertAlmostEqual(service_us(total), 0.65536)
        self.assertAlmostEqual(service_us(total // 2), 0.32768)
        self.assertEqual(max(total // 2, total // 2), 4096)
        # Even with balanced middle paths, B's shared egress serves all bytes.
        self.assertAlmostEqual(service_us(total), 0.65536)

    def test_unordered_placement(self):
        delays = (2, 4, 2, 4)
        arrivals = sorted((send + delay, send) for send, delay in enumerate(delays))
        self.assertEqual(arrivals, [(2, 0), (4, 2), (5, 1), (7, 3)])
        received = [0] * 4
        snapshots, prefixes = [], []
        for _, packet in arrivals:
            received[packet] = 1
            snapshots.append("".join(map(str, received)))
            prefixes.append(next((p for p, bit in enumerate(received) if not bit), 4))
        self.assertEqual(snapshots, ["1000", "1010", "1110", "1111"])
        self.assertEqual(prefixes, [1, 1, 3, 4])

    def test_selective_recovery(self):
        original = 4 * 1024
        ordered_retry = len(range(1, 4)) * 1024
        selective_retry = 1024
        self.assertEqual((original + ordered_retry, original + selective_retry),
                         (7 * 1024, 5 * 1024))

    def test_article_and_figures(self):
        figures = ("m06-multipath.svg", "m06-unordered-placement.svg",
                   "m06-selective-recovery.svg", "m06-uet-sublayers.svg",
                   "m06-uet-congestion.svg")
        for name in figures:
            root = ElementTree.parse(guides.SOURCE / "13-rdma" / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        guides.InterconnectV2GuideTests().check_article(
            "13-rdma", "RDMA 与高性能网络传输", "m06-rdma-transport-alternatives",
            "高性能网络为什么还在探索新的传输协议？（深化）",
            figures, ("m05-gpu-direct-rdma",))

    def test_complete_topic_and_navigation(self):
        topic = guides.SOURCE / "13-rdma"
        names = sorted(p.name for p in topic.glob("m[0-9][0-9]-*.md"))
        self.assertEqual(len(names), 6)
        guide = (topic / "README.md").read_text(encoding="utf-8")
        plan = (guides.ROOT / "docs/interconnect-v2-plan.md").read_text(encoding="utf-8")
        for i, name in enumerate(names):
            code = f"M{i + 1:02}"
            for content in (guide, plan):
                row = re.search(rf"^\| {code} \|.*$", content, re.M)
                self.assertIsNotNone(row, code)
                self.assertIn(name, row.group())
                self.assertTrue(row.group().endswith("| 已发布 |"))
            article = (topic / name).read_text(encoding="utf-8")
            if i:
                self.assertIn(f"]({names[i - 1]})", article)
            if i < len(names) - 1:
                self.assertIn(f"]({names[i + 1]})", article)
