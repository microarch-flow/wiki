"""Verify E04's collective semantics, physical routes and link accounting."""

from collections import Counter
from itertools import pairwise
import unittest

import test_interconnect_v2_guides as guides


RANKS = (0, 2, 6, 7)
RING_A = (0, 2, 6, 7)
RING_B = (0, 6, 2, 7)
WEIGHT = {0: 1000, 2: 1, 6: 10, 7: 100}


def xy_path(src, dst):
    x, y = src % 4, src // 4
    xd, yd = dst % 4, dst // 4
    path = [src]
    while x != xd:
        x += 1 if xd > x else -1
        path.append(4 * y + x)
    while y != yd:
        y += 1 if yd > y else -1
        path.append(4 * y + x)
    return path


def ring_neighbors(order):
    return list(pairwise((*order, order[0])))


def count_paths(flows, route):
    """flows gives (source, destination, number of packets)."""
    counts = Counter()
    for source, destination, amount in flows:
        for edge in pairwise(route(source, destination)):
            counts[edge] += amount
    return counts


def simulate_ring(order):
    """Discrete logical steps, not a timing or link-arbitration model."""
    slots = {
        rank: {
            c: ({rank}, [WEIGHT[rank] * (i + 1) for i in range(4*c, 4*c+4)])
            for c in range(4)
        } for rank in RANKS
    }
    sends = []
    first_chunk = []
    for step in range(6):
        phase_offset = step + 1 if step < 3 else step - 3
        transfers = []
        # Keep the block owner in fixed rank order, even if the ring changes.
        for i, (src, dst) in enumerate(ring_neighbors(order)):
            owner = order[(i - phase_offset) % 4]
            c = RANKS.index(owner)
            seen, vals = slots[src][c]
            transfers.append((src, dst, c, set(seen), list(vals)))
        sends.append({src: c for src, _, c, _, _ in transfers})
        for src, dst, c, seen, vals in transfers:
            if step < 3:
                own_seen, own_vals = slots[dst][c]
                assert own_seen == {dst} and dst not in seen
                slots[dst][c] = (seen | own_seen,
                                 [a + b for a, b in zip(vals, own_vals)])
            else:
                assert seen == set(RANKS)
                slots[dst][c] = (seen, vals)
            if c == 0:
                first_chunk.append((src, dst, slots[dst][c][1][0]))
        if step == 2:
            for c, rank in enumerate(RANKS):
                assert slots[rank][c][0] == set(RANKS)
    return slots, sends, first_chunk


class E04ArticleTests(unittest.TestCase):
    def test_collective_traffic_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "05-multi-endpoint-communication",
            "多端通信与网内计算",
            "e04-collective-traffic",
            "AllReduce 和 All-to-All 的数据究竟经过哪些链路？",
            ("collective-ring-chunk-trace.svg", "collective-ring-mesh-mapping.svg",
             "collective-tree-allreduce.svg", "collective-ring-leaf-spine.svg",
             "collective-alltoall-mesh.svg"),
            ("e03-in-network-reduction",),
        )

    def test_ring_block_ownership_and_trace(self):
        for order in (RING_A, RING_B):
            slots, sends, trace = simulate_ring(order)
            for rank in RANKS:
                self.assertEqual([v for c in range(4) for v in slots[rank][c][1]],
                                 [1111 * i for i in range(1, 17)])
                self.assertTrue(all(slots[rank][c][0] == set(RANKS)
                                    for c in range(4)))
            if order == RING_A:
                self.assertEqual([tuple(step[r] for r in RANKS) for step in sends],
                                 [(3,0,1,2), (2,3,0,1), (1,2,3,0),
                                  (0,1,2,3), (3,0,1,2), (2,3,0,1)])
                self.assertEqual(trace, [(2,6,11), (6,7,111), (7,0,1111),
                                         (0,2,1111), (2,6,1111), (6,7,1111)])

    def test_ring_mesh_link_counts(self):
        for order, expected_hops in ((RING_A, 8), (RING_B, 10)):
            counts = count_paths([(a,b,6) for a,b in ring_neighbors(order)], xy_path)
            self.assertEqual(sum(counts.values()), 6 * expected_hops)
            self.assertEqual(max(counts.values()), 6)
            self.assertEqual(sum(counts.values()) * 32, expected_hops * 192)
            self.assertEqual(sum(counts.values()) * 16, expected_hops * 96)
        self.assertEqual(4 * 6 * 32, 768)  # Mapping to a direct physical ring.

    def test_tree_allreduce_traffic(self):
        paths = [[2,1,0],[6,2,1,0],[7,3,2,1,0]]
        reduce_edges = {edge for path in paths for edge in pairwise(path)}
        broadcast_edges = {(b,a) for a,b in reduce_edges}
        self.assertEqual(len(reduce_edges), 5)
        self.assertTrue(reduce_edges.isdisjoint(broadcast_edges))
        self.assertEqual((len(reduce_edges) + len(broadcast_edges)) * 80, 800)
        self.assertEqual((len(reduce_edges) + len(broadcast_edges)) * 64, 640)

    def test_ring_leaf_spine_counts(self):
        leaf = {0:"A",2:"A",6:"B",7:"B"}

        def route(src, dst, split=False):
            a, b = leaf[src], leaf[dst]
            if a == b:
                return [a]
            spine = "S1" if split and (src,dst) in ((2,7),(7,0)) else "S0"
            return [a, spine, b]

        for order, split, total, peak in (
            (RING_A,False,768,192), (RING_B,False,1536,384),
            (RING_B,True,1536,192)
        ):
            counts = count_paths([(a,b,6) for a,b in ring_neighbors(order)],
                                 lambda a,b: route(a,b,split))
            self.assertEqual(sum(counts.values()) * 32, total)
            self.assertEqual(max(counts.values()) * 32, peak)

    def test_alltoall_mesh_counts(self):
        uniform = [(a,b,1) for a in RANKS for b in RANKS if a != b]
        counts = count_paths(uniform, xy_path)
        self.assertEqual(counts, {
            (0,1):3, (1,2):3, (7,6):3,
            (2,6):2, (2,3):2, (3,7):2, (6,5):2, (5,4):2, (4,0):2, (6,2):2,
            (2,1):1, (1,0):1, (6,7):1,
        })
        self.assertEqual(sum(counts.values()) * 32, 832)
        self.assertEqual(max(counts.values()) * 32, 96)
        self.assertEqual(12 * 16, 192)
        skew = [(0,2,3),(2,0,3),(6,0,3),(7,0,3)]
        counts = count_paths(skew, xy_path)
        self.assertEqual([counts[e] for e in [(6,5),(5,4),(4,0)]], [6,6,6])
        self.assertEqual(max(counts.values()) * 32, 192)
        self.assertEqual(sum(counts.values()) * 32, 1056)
        self.assertEqual(sum(n for _,dst,n in skew if dst==0)*32, 288)
        self.assertEqual(288 // 16, 18)


if __name__ == "__main__":
    unittest.main()
