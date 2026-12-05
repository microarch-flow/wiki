"""Verify the network-reduction page and the article's bounded teaching example."""

from collections import Counter, deque
from itertools import pairwise
import struct
import unittest

import test_interconnect_v2_guides as guides


PARTICIPANTS = {"T2": 1, "T6": 10, "T7": 100}
INSTANCE = ("group", 7, "SUM", "INT32")


class ReductionBlock:
    def __init__(self, chunk):
        self.chunk = chunk
        self.seen = set()
        self.value = None

    @property
    def complete(self):
        return self.seen == set(PARTICIPANTS)

    def commit(self, instance, chunk, source, vector):
        if (instance != INSTANCE or chunk != self.chunk or source not in PARTICIPANTS
                or source in self.seen or len(vector) != 4):
            return False
        if self.value is None:
            self.value = list(vector)
        else:
            self.value = [a + b for a, b in zip(self.value, vector)]
        self.seen.add(source)
        return True


class E03ArticleTests(unittest.TestCase):
    def test_in_network_reduction_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "05-multi-endpoint-communication",
            "多端通信与网内计算",
            "e03-in-network-reduction",
            "为什么可以在互连中直接合并多个端点的数据？",
            ("reduction-path-comparison.svg", "reduction-chunk-state.svg",
             "reduction-completion-timeline.svg"),
            ("e02-multicast-progress",),
        )

    def test_reversed_tree_traffic(self):
        paths = [[2, 1, 0], [6, 2, 1, 0], [7, 3, 2, 1, 0]]
        unicast = Counter(edge for path in paths for edge in pairwise(path))
        self.assertEqual(unicast, {(2, 1): 3, (1, 0): 3, (6, 2): 1,
                                   (7, 3): 1, (3, 2): 1})
        self.assertEqual(sum(unicast.values()) * 80, 720)
        self.assertEqual(len(unicast) * 80, 400)
        self.assertEqual(3 * 80, 240)  # Source injection remains unchanged.

    def test_chunk_match_and_commit(self):
        block = ReductionBlock(0)
        self.assertTrue(block.commit(INSTANCE, 0, "T7", (100, 200, 300, 400)))
        self.assertEqual(block.value, [100, 200, 300, 400])
        self.assertFalse(block.commit(INSTANCE, 0, "T7", (100, 200, 300, 400)))
        self.assertFalse(block.commit(INSTANCE, 1, "T2", (5, 6, 7, 8)))
        self.assertFalse(block.commit(("group", 6, "SUM", "INT32"), 0, "T2",
                                      (1, 2, 3, 4)))
        self.assertTrue(block.commit(INSTANCE, 0, "T2", (1, 2, 3, 4)))
        self.assertEqual(block.value, [101, 202, 303, 404])
        self.assertFalse(block.complete)
        self.assertTrue(block.commit(INSTANCE, 0, "T6", (10, 20, 30, 40)))
        self.assertEqual(block.value, [111, 222, 333, 444])
        self.assertTrue(block.complete)

    def test_bounded_trace_and_packet_delivery(self):
        blocks = [ReductionBlock(k) for k in range(4)]
        ingress = {p: None for p in PARTICIPANTS}
        arrivals = {
            1 + 6 * k + offset: (p, k)
            for k in range(4)
            for p, offset in (("T7", 0), ("T2", 2), ("T6", 4))
        }
        completion = {}
        # At most one pre-edge input is served; no same-edge use of a refill.
        for edge in range(1, 25):
            occupied = [p for p, value in ingress.items() if value is not None]
            self.assertLessEqual(len(occupied), 1)
            if occupied:
                p = occupied[0]
                k, vector = ingress[p]
                self.assertTrue(blocks[k].commit(INSTANCE, k, p, vector))
                ingress[p] = None
                if blocks[k].complete:
                    completion[k] = edge
            if edge in arrivals:
                p, k = arrivals[edge]
                self.assertIsNone(ingress[p])
                ingress[p] = (k, [PARTICIPANTS[p] * (i + 1)
                                  for i in range(4 * k, 4 * k + 4)])
        self.assertEqual(completion, {0: 6, 1: 12, 2: 18, 3: 24})
        self.assertEqual([n for b in blocks for n in b.value],
                         [111 * i for i in range(1, 17)])

        # Output packetizer starts after E24; the two routers have separate
        # receive slots, so a new Flit may enter while an older one leaves.
        flits = ["H", "B0", "B1", "B2", "T"]
        queues = [deque(flits), deque(), deque()]
        delivered = [[], [], []]
        for edge in range(25, 32):
            transfers = [q.popleft() if q else None for q in queues]
            for hop, f in enumerate(transfers):
                if f is not None:
                    delivered[hop].append((f, edge))
                    if hop < 2:
                        self.assertLess(len(queues[hop + 1]), 2)
                        queues[hop + 1].append(f)
        self.assertEqual(delivered, [list(zip(flits, range(25 + h, 30 + h)))
                                     for h in range(3)])

    def test_arithmetic_bounds_and_rounding(self):
        lo, hi = -3 * (2**31), 3 * (2**31 - 1)
        self.assertEqual((lo, hi), (-6442450944, 6442450941))
        self.assertLess(lo, -(2**32))
        self.assertGreater(hi, 2**32 - 1)
        self.assertGreaterEqual(lo, -(2**33))
        self.assertLessEqual(hi, 2**33 - 1)

        def f32(x):
            return struct.unpack("f", struct.pack("f", x))[0]

        a, b, c = map(f32, (100000000, -100000000, 1))
        self.assertEqual(f32(f32(a + b) + c), 1)
        self.assertEqual(f32(a + f32(b + c)), 0)


if __name__ == "__main__":
    unittest.main()
