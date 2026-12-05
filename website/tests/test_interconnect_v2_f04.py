"""Verify the SoC bridge article, its diagrams, and conversion examples."""

import re
import unittest

import test_interconnect_v2_guides as guides


class F04ArticleTests(unittest.TestCase):
    def test_soc_bridge_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "06-soc-interconnect",
            "片上事务与 SoC 互连",
            "f04-soc-bridges-and-streaming",
            "接口、位宽与时钟不同的模块怎样连接？",
            ("ahb-apb-phases.svg", "axi-apb-bridge-trace.svg",
             "axi-width-downsize.svg", "axi-clock-domain-fifo.svg",
             "axi-stream-transfer.svg"),
            ("f03-axi-burst-outstanding-ordering",),
        )
        previous = (guides.SITE / "interconnect-v2/06-soc-interconnect/"
                    "f03-axi-burst-outstanding-ordering/index.html").read_text(encoding="utf-8")
        self.assertIn("../f04-soc-bridges-and-streaming/",
                      guides.GuideContent(previous).links)

    @staticmethod
    def table(header):
        text = (guides.SOURCE / "06-soc-interconnect/"
                "f04-soc-bridges-and-streaming.md").read_text(encoding="utf-8")
        segment = text.split(header, 1)[1].split("\n\n", 1)[0]
        return [[cell.strip() for cell in line.strip().strip("|").split("|")]
                for line in segment.splitlines()[2:] if line.startswith("|")]

    def test_ahb_pipeline(self):
        rows = self.table("| 采样沿 | 地址/控制相位 | 数据相位 | HREADY | 本沿事件 |")
        pending = None
        accepted, completed = [], []
        for _, address, data, ready, _ in rows:
            if pending is not None:
                self.assertTrue(data.startswith(pending))
            if ready == "1":
                if pending is not None:
                    completed.append(pending)
                pending = address if address in ("A0", "A1") else None
                if pending is not None:
                    accepted.append(pending)
        self.assertEqual(accepted, ["A0", "A1"])
        self.assertEqual(completed, accepted)
        self.assertIsNone(pending)

    def test_apb_write_trace(self):
        rows = self.table("| 采样沿 | H 侧 AXI 事件 | APB 相位 | PSEL / PENABLE / PREADY | 事件 |")
        address = data = False
        completed = False
        completion_edges = []
        response_edges = []
        previous_phase = "Idle"
        for edge, event, phase, pins, _ in rows:
            address |= event == "AW 握手"
            data |= event == "W 握手"
            psel, penable, pready = (x.strip() for x in pins.split("/"))
            if phase == "Setup":
                self.assertTrue(address and data)
                self.assertEqual((psel, penable), ("1", "0"))
            if phase == "Access":
                self.assertIn(previous_phase, ("Setup", "Access"))
                self.assertEqual((psel, penable), ("1", "1"))
            if (psel, penable, pready) == ("1", "1", "1"):
                self.assertFalse(completed)
                completed = True
                completion_edges.append(edge)
            if event == "B 握手":
                self.assertTrue(completed)
                response_edges.append(edge)
            previous_phase = phase
        self.assertEqual(completion_edges, ["E₅"])
        self.assertEqual(response_edges, ["E₆"])

    def test_width_conversion(self):
        rows = self.table("| M 侧起始地址 | M 侧 RDATA | M 侧 RLAST | 对应 C 侧数据拍（小端解释） |")
        words = [int(row[1]) for row in rows]
        addresses = [int(row[0].strip("`").replace("_", ""), 16) for row in rows]
        self.assertEqual(addresses, [0x40000120 + 4 * i for i in range(4)])
        self.assertEqual([int(row[2]) for row in rows], [0, 0, 0, 1])
        merged = [words[i] | words[i + 1] << 32 for i in (0, 2)]
        displayed = [int(re.search(r"0x([0-9A-F_]+)", rows[i][3])[1].replace("_", ""), 16)
                     for i in (0, 2)]
        self.assertEqual(merged, displayed)
        self.assertEqual(merged, [0x0000002B0000002A, 0x0000002D0000002C])
        strobe = 0b00000100
        self.assertEqual((strobe & 0xF, strobe >> 4), (0b0100, 0b0000))

    def test_cdc_trace(self):
        rows = self.table("| 时刻 | 观察点 | 发生的事件 |")
        push, sync1, sync2, pop = [int(row[0].split()[0]) for row in rows]
        read_edges = list(range(1, 42, 10))
        self.assertEqual(push % 6, 0)
        self.assertEqual(sync1, next(e for e in read_edges if e > push))
        self.assertEqual(sync2, sync1 + 10)
        self.assertEqual(pop, sync2 + 10)

    def test_stream_trace(self):
        rows = self.table("| 采样沿 | TVALID / TREADY | TDATA | TLAST | 交付情况 |")
        accepted = []
        blocked = None
        for _, vr, payload, last, _ in rows:
            valid, ready = map(int, vr.split("/"))
            beat = int(payload), int(last)
            if blocked is not None:
                self.assertEqual(beat, blocked)
            if valid and ready:
                accepted.append(beat)
                blocked = None
            elif valid:
                blocked = beat
        self.assertEqual(accepted, [(42, 0), (43, 0), (44, 0), (45, 1)])
        self.assertIsNone(blocked)


if __name__ == "__main__":
    unittest.main()
