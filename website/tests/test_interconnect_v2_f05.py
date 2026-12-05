"""Verify the final SoC article, its diagrams, and the teaching NoC traces."""

import re
import unittest

import test_interconnect_v2_guides as guides


class F05ArticleTests(unittest.TestCase):
    def test_axi_noc_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "06-soc-interconnect",
            "片上事务与 SoC 互连",
            "f05-axi-noc-network-interface",
            "一笔 AXI 事务怎样穿过片上 NoC？",
            ("axi-noc-round-trip.svg", "axi-noc-transaction-timeline.svg",
             "axi-noc-id-mapping.svg", "axi-noc-response-reassembly.svg",
             "axi-noc-write-path.svg"),
            ("f04-soc-bridges-and-streaming",),
        )
        previous = (guides.SITE / "interconnect-v2/06-soc-interconnect/"
                    "f04-soc-bridges-and-streaming/index.html").read_text(encoding="utf-8")
        self.assertIn("../f05-axi-noc-network-interface/",
                      guides.GuideContent(previous).links)

    @staticmethod
    def article():
        return (guides.SOURCE / "06-soc-interconnect/"
                "f05-axi-noc-network-interface.md").read_text(encoding="utf-8")

    @staticmethod
    def xy(src, dst):
        x, y = src % 4, src // 4
        tx, ty = dst % 4, dst // 4
        path = [src]
        while x != tx:
            x += 1 if tx > x else -1
            path.append(4 * y + x)
        while y != ty:
            y += 1 if ty > y else -1
            path.append(4 * y + x)
        return [f"R{node}" for node in path]

    def test_noc_round_trip_trace(self):
        text = self.article()
        table = text.split("| 采样沿 | 实际交付或状态变化 |", 1)[1].split("\n\n", 1)[0]
        rows = [line.strip("|").split("|") for line in table.splitlines()
                if re.match(r"^\| E[₀₁₂₃₄₅₆₇₈₉]+ ", line)]
        self.assertEqual(len(rows), 18)
        location = {"req": "S", "hdr": "T", "data": "T"}
        trace = {name: [start] for name, start in location.items()}
        movement = re.compile(r"(?<![A-Za-z0-9])(S|T|R\d+) → (S|T|R\d+)：([^；]+)")
        seen_edges = []
        for edge, event in rows:
            updates = {}
            links = set()
            for src, dst, payload in movement.findall(event):
                if "请求" in payload:
                    kind = "req"
                elif "返回头" in payload:
                    kind = "hdr"
                else:
                    self.assertIn("数据", payload)
                    kind = "data"
                self.assertEqual(location[kind], src)
                self.assertNotIn(kind, updates)
                self.assertNotIn((src, dst), links)
                updates[kind] = dst
                links.add((src, dst))
                if src.startswith("R") and dst.startswith("R"):
                    a, b = int(src[1:]), int(dst[1:])
                    self.assertEqual(abs(a % 4 - b % 4) + abs(a // 4 - b // 4), 1)
                    seen_edges.append((src, dst))
            for kind, dst in updates.items():
                location[kind] = dst
                trace[kind].append(dst)
        self.assertEqual(trace["req"], ["S", *self.xy(0, 6), "T"])
        self.assertEqual(trace["hdr"], ["T", *self.xy(6, 0), "S"])
        self.assertEqual(trace["data"], trace["hdr"])
        self.assertEqual(len(seen_edges), 9)
        self.assertEqual(16 * len(seen_edges), 144)
        self.assertIn("RREADY=0", rows[15][1])
        self.assertIn("RID=0、42、OKAY、RLAST=1", rows[16][1])
        self.assertIn("结果 X 可用", rows[17][1])
        self.assertEqual(16 - 1, 15)

    def test_id_mapping(self):
        source_map = {
            ("S", 7): (0, "M", 0x40000120, 42),
            ("S", 8): (1, "N", 0x50000120, 99),
            ("U", 7): (0, "M", 0x40000124, 43),
        }
        local_m = {2: ("S", 7), 3: ("U", 7)}
        replies = [(local_m[local_id], source_map[local_m[local_id]][0], data)
                   for local_id, data in [(3, 43), (2, 42)]]
        self.assertEqual(replies, [(("U", 7), 0, 43), (("S", 7), 0, 42)])
        # With distinct original read IDs, tag8 is free to complete first.
        self.assertEqual([source_map[("S", tag)][0] for tag in (8, 7)], [1, 0])
        # With the same original ID, the earlier record must be drained first.
        queue, available, out = [7, 8], set(), []
        for tag in (8, 7):
            available.add(tag)
            while queue and queue[0] in available:
                out.append(queue.pop(0))
        self.assertEqual(out, [7, 8])

    def test_response_reassembly(self):
        data = list(range(64))
        restored = [None] * 64
        fragments = [(32, data[32:]), (0, data[:32])]
        delivered = []
        for offset, fragment in fragments:
            self.assertEqual(len(fragment), 32)
            restored[offset:offset + len(fragment)] = fragment
            while len(delivered) < 16:
                index = 4 * len(delivered)
                beat = restored[index:index + 4]
                if None in beat:
                    break
                delivered.append((beat, int(index == 60)))
        self.assertEqual([b for beat, _ in delivered for b in beat], data)
        self.assertEqual([last for _, last in delivered], [0] * 15 + [1])
        self.assertEqual(sum(1 + len(fragment) // 16 for _, fragment in fragments), 6)

    def test_teaching_packet_sizes(self):
        # Header occupies one flit; only payload is counted in the data flits.
        def flits(payload):
            return 1 + (payload + 15) // 16
        self.assertEqual((flits(0), flits(4), flits(16), flits(32)), (1, 2, 2, 3))
        self.assertEqual((flits(8), flits(0)), (2, 1))
        self.assertEqual([0x40000140 + 4 * i for i in range(2)],
                         [0x40000140, 0x40000144])


if __name__ == "__main__":
    unittest.main()
