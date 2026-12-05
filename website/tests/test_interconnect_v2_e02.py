"""Check the multicast branch article and replay its finite-buffer example."""

from collections import deque
import unittest

import test_interconnect_v2_guides as guides


def multicast_trace(south_capacity, split):
    """R2 direct-handshake model: sample decisions before each rising edge."""
    flits = ("H", "B1", "B2", "B3", "T")
    ports = ("L", "S", "E")
    capacity = {"L": 1, "S": south_capacity, "E": 1}
    output = {port: deque() for port in ports}
    delivered = {port: [] for port in ports}
    waiting = deque(flits[1:])
    current = flits[0]       # H already occupies W after E0.
    pending = set(ports)
    south_occupancy = {0: 0}
    after = {}
    for edge in range(1, 32):
        # No reuse of an occupied slot on the same edge that frees it.
        refill = current is None and bool(waiting)
        eligible = {p for p in pending if len(output[p]) < capacity[p]}
        replicate = eligible if split or eligible == pending else set()
        drains = {p for p in ports if output[p] and (p != "S" or edge >= 13)}
        for p in drains:
            delivered[p].append((output[p].popleft(), edge))
        for p in replicate:
            output[p].append(current)
        pending -= replicate
        if not pending:
            current = None
        if refill:
            current = waiting.popleft()
            pending = set(ports)
        south_occupancy[edge] = len(output["S"])
        after[edge] = (current, frozenset(pending))
        if all(len(delivered[p]) == len(flits) for p in ports):
            break
    return delivered, south_occupancy, after


class E02ArticleTests(unittest.TestCase):
    def test_multicast_progress_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "05-multi-endpoint-communication",
            "多端通信与网内计算",
            "e02-multicast-progress",
            "一个多播分支被阻塞，其他分支还能继续吗？",
            ("multicast-branch-blocking.svg", "multicast-branch-timeline.svg",
             "multicast-local-completion.svg"),
            ("e01-multicast-distribution",),
        )

    def test_multicast_branch_trace(self):
        cases = (
            (1, False, [2, 15, 17, 19, 21], [13, 15, 17, 19, 21]),
            (1, True, [2, 4, 17, 19, 21], [13, 15, 17, 19, 21]),
            (5, False, [2, 4, 6, 8, 10], [13, 14, 15, 16, 17]),
        )
        for capacity, split, fast, slow in cases:
            with self.subTest(capacity=capacity, split=split):
                delivered, occupation, after = multicast_trace(capacity, split)
                for p in ("L", "E", "S"):
                    self.assertEqual([flit for flit, _ in delivered[p]],
                                     ["H", "B1", "B2", "B3", "T"])
                    self.assertEqual([edge for _, edge in delivered[p]],
                                     slow if p == "S" else fast)
                self.assertLessEqual(max(occupation.values()), capacity)
                if capacity == 1:
                    self.assertEqual(after[3], ("B1", frozenset(
                        ("S",) if split else ("L", "S", "E"))))
                    self.assertEqual(after[14], (None, frozenset()))
                else:
                    self.assertEqual([occupation[i] for i in (1, 3, 5, 7, 9, 12)],
                                     [1, 2, 3, 4, 5, 5])
                    self.assertEqual([occupation[i] for i in range(13, 18)],
                                     [4, 3, 2, 1, 0])
                    self.assertEqual(after[9], (None, frozenset()))
                    # Additional direct hops: R3→R7→T7, R6→T6.
                    ready = [fast[-1], fast[-1] + 2, slow[-1] + 1]
                    self.assertEqual(ready, [10, 12, 18])
                    self.assertEqual([edge + 3 for edge in ready], [13, 15, 21])
                    self.assertEqual(max(ready) + 3, 21)


if __name__ == "__main__":
    unittest.main()
