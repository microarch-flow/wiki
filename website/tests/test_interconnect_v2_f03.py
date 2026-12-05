"""Verify the published AXI4 burst article and recompute its teaching traces."""

from collections import deque
import re
import unittest

import test_interconnect_v2_guides as guides


class F03ArticleTests(unittest.TestCase):
    def test_axi_burst_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "06-soc-interconnect",
            "片上事务与 SoC 互连",
            "f03-axi-burst-outstanding-ordering",
            "多笔 AXI 事务怎样同时在途并正确完成？",
            ("axi-burst-addresses.svg", "axi-byte-lanes.svg",
             "axi-read-interleaving.svg", "axi-same-id-order.svg",
             "axi-write-order.svg"),
            ("f02-axi-five-channel-transactions",),
        )
        previous = (guides.SITE / "interconnect-v2/06-soc-interconnect/"
                    "f02-axi-five-channel-transactions/index.html").read_text(encoding="utf-8")
        self.assertIn("../f03-axi-burst-outstanding-ordering/",
                      guides.GuideContent(previous).links)

    @staticmethod
    def rows(section_prefix):
        text = (guides.SOURCE / "06-soc-interconnect/"
                "f03-axi-burst-outstanding-ordering.md").read_text(encoding="utf-8")
        section = text.split(section_prefix, 1)[1]
        return [line.strip().strip("|").split("|")
                for line in section.splitlines()
                if re.match(r"^\| E[₀₁₂₃₄₅₆₇₈₉] ", line)]

    def test_read_trace(self):
        rows = self.rows("| 采样沿 | AR 交付")[:9]
        self.assertEqual(len(rows), 9)
        expected = {0: [42, 43, 44, 45], 1: [99]}
        pending, result = {}, {0: [], 1: []}
        blocked = None
        states = []
        for row in rows:
            _, ar, vr, payload, count = (cell.strip() for cell in row)
            if ar != "—":
                ident = int(ar.rsplit("=", 1)[1])
                self.assertNotIn(ident, pending)
                pending[ident] = len(expected[ident])
            valid, ready = map(int, vr.split("/"))
            if valid:
                ident, data, last = map(int, payload.split("，"))
                if blocked is not None:
                    self.assertEqual((ident, data, last), blocked)
                self.assertIn(ident, pending)
                if ready:
                    self.assertEqual(last, int(pending[ident] == 1))
                    result[ident].append(data)
                    pending[ident] -= 1
                    if last:
                        del pending[ident]
                    blocked = None
                else:
                    blocked = (ident, data, last)
            else:
                self.assertIsNone(blocked)
            self.assertEqual(len(pending), int(count))
            states.append(len(pending))
        self.assertEqual(result, expected)
        self.assertEqual(states, [1, 2, 2, 2, 1, 1, 1, 1, 0])

    def test_write_trace(self):
        rows = self.rows("| 采样沿 | AW 交付")[:8]
        self.assertEqual(len(rows), 8)
        data_order = {0: [50, 51], 1: [77]}
        data_queue, accepted, finished = deque(), set(), set()
        data = {0: [], 1: []}
        response_order = []
        blocked = None
        for row in rows:
            _, aw, vr, payload, b = (cell.strip() for cell in row)
            if aw != "—":
                ident = int(aw.rsplit("=", 1)[1])
                self.assertNotIn(ident, accepted)
                data_queue.append(ident)
                accepted.add(ident)
            valid, ready = map(int, vr.split("/"))
            if valid:
                val, last = map(int, payload.split("，"))
                if blocked is not None:
                    self.assertEqual((val, last), blocked)
                self.assertTrue(data_queue)
                ident = data_queue[0]
                if ready:
                    data[ident].append(val)
                    self.assertEqual(last, int(len(data[ident]) == len(data_order[ident])))
                    if last:
                        finished.add(data_queue.popleft())
                    blocked = None
                else:
                    blocked = (val, last)
            else:
                self.assertIsNone(blocked)
            if b != "—":
                bid = int(b.split("，")[0].split("=")[1])
                self.assertIn(bid, accepted)
                self.assertIn(bid, finished)
                accepted.remove(bid)
                response_order.append(bid)
        self.assertEqual(data, data_order)
        self.assertEqual(response_order, [1, 0])
        self.assertFalse(accepted)
        self.assertFalse(data_queue)

    def test_burst_byte_lanes(self):
        self.assertEqual([0x40000120 + 4 * i for i in range(4)],
                         [0x40000120, 0x40000124, 0x40000128, 0x4000012C])
        self.assertNotEqual(0x40000FFC // 4096, (0x40000FFC + 8 - 1) // 4096)
        old, new, strobe = 0x0000002A, 0x00AB0000, 0b0100
        mask = sum(0xff << (8 * i) for i in range(4) if strobe & (1 << i))
        self.assertEqual((old & ~mask) | (new & mask), 0x00AB002A)


if __name__ == "__main__":
    unittest.main()
