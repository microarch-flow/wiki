"""RDMA operation and completion teaching examples, not hardware benchmarks."""
import unittest
from xml.etree import ElementTree

import test_interconnect_v2_guides as guides


class RDMAOperationTests(unittest.TestCase):
    def test_four_payload_units(self):
        start, length, step = 0x20000800, 4096, 1024
        intervals = [(start + i, start + i + step) for i in range(0, length, step)]
        self.assertEqual(len(intervals), 4)
        self.assertEqual(intervals[-1][1], 0x20001800)
        self.assertEqual(sum(end - begin for begin, end in intervals), length)
        pages = [begin // 4096 for begin, _ in intervals]
        self.assertEqual(pages, [0x20000, 0x20000, 0x20001, 0x20001])

    def test_receive_and_slot_are_independent(self):
        operations = ("write", "send", "write_imm", "read", "atomic")
        observed = {operation: 1 - int(operation in ("send", "write_imm"))
                    for operation in operations}
        self.assertEqual(observed, {"write": 1, "send": 0, "write_imm": 0,
                                    "read": 1, "atomic": 1})
        # Reserve slot for W0, receive operation consumes R0; local send
        # completion/reposting R0 does not return the application's slot.
        slot, rq = 1, 1
        slot -= 1
        rq -= 1
        self.assertEqual((slot, rq), (0, 0))
        rq += 1
        self.assertEqual((slot, rq), (0, 1))
        slot += 1
        self.assertEqual((slot, rq), (1, 1))

    def test_read_window_and_atomic_old_value(self):
        self.assertEqual(min(2, 1), 1)
        value, addend = 10, 1
        returned = value
        value += addend
        self.assertEqual((returned, value), (10, 11))
        compare, swap = 10, 20
        returned = value
        if returned == compare:
            value = swap
        self.assertEqual((returned, value), (11, 11))

    def test_operations_page_and_figures(self):
        figures = ("m02-write-completion.svg", "m02-send-vs-write-imm.svg",
                   "m02-rdma-read.svg", "m02-atomic.svg", "m02-buffer-lifecycle.svg")
        for name in figures:
            root = ElementTree.parse(
                guides.SOURCE / "13-rdma" / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        guides.InterconnectV2GuideTests().check_article(
            "13-rdma", "RDMA 与高性能网络传输",
            "m02-rdma-operations-completion", "一次 RDMA 读、写或消息发送什么时候真正完成？",
            figures, ("m01-rdma-resources",))
