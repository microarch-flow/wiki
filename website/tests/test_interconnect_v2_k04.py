"""Recompute K04's four-rank collective and directed physical path examples.

All traffic counts model effective payload only. The assumed 50 GB/s per
direction is inherited from K02; serialization work does not equal a
collective's elapsed time or describe actual NCCL, RCCL or NVLS traffic.
"""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_k01 as k01
import test_interconnect_v2_k02 as k02
import test_interconnect_v2_k03 as k03


ROUTE = k01.ROUTE
TOPIC = k01.TOPIC
TOPIC_TITLE = k01.TOPIC_TITLE
SLUG = "k04-accelerator-collective-paths"
TITLE = "多卡集合通信的数据究竟经过哪些物理链路？"
SOURCE = TOPIC / (SLUG + ".md")

RANKS = ("A", "B", "C", "D")
N = len(RANKS)
KIB = 1024
VECTOR_BYTES = k01.BUFFER_BYTES
CHUNK_BYTES = VECTOR_BYTES // N
GROUPED_RING = RANKS
INTERLEAVED_RING = ("A", "C", "B", "D")
NONUNIFORM_EP = ((1, 2, 1, 0), (1, 1, 0, 2), (0, 2, 1, 1), (0, 3, 0, 1))
UNIFORM_EP = tuple(tuple(1 for _ in RANKS) for _ in RANKS)
LEAF = {"A": "SL", "B": "SL", "C": "SR", "D": "SR"}


def route(source, target, network):
    if source == target:
        return (source,)
    if network == "star":
        return (source, "S", target)
    if network == "two-leaf":
        left, right = LEAF[source], LEAF[target]
        return (source, left, target) if left == right else (source, left, right, target)
    if network == "direct":
        return (source, target)
    raise ValueError(network)


def wire_work(transfers, network):
    """Expand (source, target, bytes) transfers into directed link bytes."""
    traffic = Counter()
    for source, target, size in transfers:
        path = route(source, target, network)
        for a, b in zip(path, path[1:]):
            traffic[a, b] += size
    return traffic


def ring_transfers(order, rounds):
    edges = zip(order, order[1:] + order[:1])
    return [(a, b, rounds * CHUNK_BYTES) for a, b in edges]


def ep_transfers(matrix):
    return [(source, target, matrix[i][j] * KIB)
            for i, source in enumerate(RANKS)
            for j, target in enumerate(RANKS)
            if i != j and matrix[i][j]]


def occupancy_ns(bytes_):
    return Fraction(bytes_ * k01.NS_PER_SECOND, k01.DIRECTIONAL_RATE)


class K04Examples(unittest.TestCase):
    def test_reduce_scatter_and_all_gather(self):
        self.assertEqual((VECTOR_BYTES, CHUNK_BYTES), (4 * KIB, KIB))
        # Kept per (rank, chunk), these sets track exact contribution identity,
        # not a hardware buffer representation. A copied partial remains
        # recorded so accidental double-counting can be detected.
        state = {(rank, chunk): frozenset((rank,))
                 for rank in RANKS for chunk in range(N)}
        all_contributors = frozenset(RANKS)
        values = {"A": 1000, "B": 1, "C": 10, "D": 100}
        trace_c0 = []
        rs_sent, rs_received = Counter(), Counter()
        ag_sent, ag_received = Counter(), Counter()
        rs_ids, ag_ids = [], []

        for step in range(N - 1):
            round_ids = tuple((i - 1 - step) % N for i in range(N))
            rs_ids.append(round_ids)
            outgoing = [(rank, RANKS[(i + 1) % N], chunk, state[rank, chunk])
                        for i, (rank, chunk) in enumerate(zip(RANKS, round_ids))]
            for source, target, chunk, contributions in outgoing:
                old = state[target, chunk]
                self.assertTrue(contributions.isdisjoint(old))
                state[target, chunk] = contributions | old
                rs_sent[source] += CHUNK_BYTES
                rs_received[target] += CHUNK_BYTES
                if chunk == 0:
                    trace_c0.append((source, target, sum(values[r] for r in state[target, chunk])))
        self.assertEqual(rs_ids, [(3, 0, 1, 2), (2, 3, 0, 1), (1, 2, 3, 0)])
        self.assertEqual(trace_c0, [("B", "C", 11), ("C", "D", 111), ("D", "A", 1111)])
        for i, rank in enumerate(RANKS):
            self.assertEqual(state[rank, i], all_contributors)

        for step in range(N - 1):
            round_ids = tuple((i - step) % N for i in range(N))
            ag_ids.append(round_ids)
            outgoing = [(rank, RANKS[(i + 1) % N], chunk, state[rank, chunk])
                        for i, (rank, chunk) in enumerate(zip(RANKS, round_ids))]
            for source, target, chunk, contributions in outgoing:
                self.assertEqual(contributions, all_contributors)
                # AllGather copies an already-complete result, not adds it.
                state[target, chunk] = contributions
                ag_sent[source] += CHUNK_BYTES
                ag_received[target] += CHUNK_BYTES
        self.assertEqual(ag_ids, [(0, 1, 2, 3), (3, 0, 1, 2), (2, 3, 0, 1)])
        self.assertTrue(all(value == all_contributors for value in state.values()))
        expected_phase = Counter(dict.fromkeys(RANKS, 3 * KIB))
        self.assertEqual(rs_sent, expected_phase)
        self.assertEqual(rs_received, expected_phase)
        self.assertEqual(ag_sent, expected_phase)
        self.assertEqual(ag_received, expected_phase)
        self.assertEqual(rs_sent + ag_sent, Counter(dict.fromkeys(RANKS, 6 * KIB)))
        self.assertEqual(sum((rs_sent + ag_sent).values()), 24 * KIB)

    def test_ring_placement_on_physical_networks(self):
        cases = (
            (GROUPED_RING, "direct", 24, 6),
            (GROUPED_RING, "star", 48, 6),
            (GROUPED_RING, "two-leaf", 60, 6),
            (INTERLEAVED_RING, "two-leaf", 72, 12),
        )
        for order, network, total_kib_hop, busiest_kib in cases:
            with self.subTest(order=order, network=network):
                logical = ring_transfers(order, 2 * (N - 1))
                self.assertEqual(sum(size for _, _, size in logical), 24 * KIB)
                traffic = wire_work(logical, network)
                self.assertEqual(sum(traffic.values()), total_kib_hop * KIB)
                self.assertEqual(max(traffic.values()), busiest_kib * KIB)
                self.assertEqual(occupancy_ns(max(traffic.values())),
                                 Fraction((12288 if busiest_kib == 6 else 24576), 100))
                if network == "two-leaf":
                    self.assertEqual(traffic["SL", "SR"], busiest_kib * KIB)
                    self.assertEqual(traffic["SR", "SL"], busiest_kib * KIB)
                    self.assertTrue(all(traffic[rank, LEAF[rank]] == 6 * KIB
                                        for rank in RANKS))
                    self.assertTrue(all(traffic[LEAF[rank], rank] == 6 * KIB
                                        for rank in RANKS))

    def test_tree_and_switch_reduction(self):
        # Ordinary switch S only forwards. Endpoint A and C are parents.
        upward = (("B", "A"), ("D", "C"), ("C", "A"))
        downward = tuple((b, a) for a, b in reversed(upward))
        contributions = {rank: frozenset((rank,)) for rank in RANKS}
        for source, target in upward:
            self.assertTrue(contributions[source].isdisjoint(contributions[target]))
            contributions[target] |= contributions[source]
        self.assertEqual(contributions["A"], frozenset(RANKS))
        for source, target in downward:
            self.assertEqual(contributions[source], frozenset(RANKS))
            contributions[target] = contributions[source]
        self.assertTrue(all(value == frozenset(RANKS) for value in contributions.values()))
        transfers = [(a, b, VECTOR_BYTES) for a, b in upward + downward]
        ordinary = wire_work(transfers, "star")
        self.assertEqual(sum(ordinary.values()), 48 * KIB)
        for rank in RANKS:
            expected = (8 if rank in ("A", "C") else 4) * KIB
            self.assertEqual(ordinary[rank, "S"], expected)
            self.assertEqual(ordinary["S", rank], expected)
        self.assertEqual(occupancy_ns(max(ordinary.values())), Fraction(16384, 100))

        # Idealized S performs reduction and independent output copies.
        # This is not a claim of a specific product's actual algorithm.
        offloaded = Counter({edge: VECTOR_BYTES for rank in RANKS
                             for edge in ((rank, "S"), ("S", rank))})
        self.assertEqual(sum(offloaded.values()), 32 * KIB)
        self.assertEqual(set(offloaded.values()), {4 * KIB})
        self.assertEqual(occupancy_ns(max(offloaded.values())), Fraction(8192, 100))

    def test_nonuniform_ep_matrix_and_hotspot(self):
        results = {}
        for name, matrix, rx_kib in (
            ("uniform", UNIFORM_EP, (3, 3, 3, 3)),
            ("nonuniform", NONUNIFORM_EP, (1, 7, 1, 3)),
        ):
            with self.subTest(case=name):
                self.assertEqual(tuple(sum(row) for row in matrix), (4, 4, 4, 4))
                self.assertEqual(sum(matrix[i][i] for i in range(N)), 4)
                tx = tuple(sum(row) - row[i] for i, row in enumerate(matrix))
                rx = tuple(sum(row[j] for i, row in enumerate(matrix) if i != j)
                           for j in range(N))
                self.assertEqual(tx, (3, 3, 3, 3))
                self.assertEqual(rx, rx_kib)
                self.assertEqual((sum(tx), sum(rx)), (12, 12))
                transfers = ep_transfers(matrix)
                self.assertEqual(sum(size for _, _, size in transfers), 12 * KIB)
                star = wire_work(transfers, "star")
                two_leaf = wire_work(transfers, "two-leaf")
                self.assertEqual(sum(star.values()), 24 * KIB)
                self.assertEqual(sum(two_leaf.values()), 32 * KIB)
                for i, rank in enumerate(RANKS):
                    self.assertEqual(star[rank, "S"], tx[i] * KIB)
                    self.assertEqual(star["S", rank], rx[i] * KIB)
                    self.assertEqual(two_leaf[rank, LEAF[rank]], tx[i] * KIB)
                    self.assertEqual(two_leaf[LEAF[rank], rank], rx[i] * KIB)
                results[name] = (star, two_leaf)

        uniform, uniform_leaf = results["uniform"]
        uneven, uneven_leaf = results["nonuniform"]
        self.assertEqual(occupancy_ns(max(uniform.values())), Fraction(6144, 100))
        self.assertEqual(uneven["S", "B"], max(uneven.values()))
        self.assertEqual(occupancy_ns(uneven["S", "B"]), Fraction(14336, 100))
        self.assertEqual((uniform_leaf["SL", "SR"], uniform_leaf["SR", "SL"]),
                         (4 * KIB, 4 * KIB))
        self.assertEqual((uneven_leaf["SL", "SR"], uneven_leaf["SR", "SL"]),
                         (3 * KIB, 5 * KIB))


class K04SourcePage(unittest.TestCase):
    def test_source_examples_and_guide(self):
        source = SOURCE.read_text(encoding="utf-8")
        previous = k03.SOURCE.read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({k03.SLUG}.md)", source)
        self.assertIn(f"]({SLUG}.md)", previous)
        articles = (k01.SLUG, k02.SLUG, k03.SLUG, SLUG)
        positions = [guide.index(f"]({slug}.md)") for slug in articles]
        self.assertEqual(positions, sorted(positions))
        for i in range(1, N + 1):
            row = re.search(rf"^\|\s*K{i:02}\s*\|[^\n]+$", guide, re.M)
            self.assertIsNotNone(row)
            self.assertIn("已发布", row.group())
        for token in (r"4\s*KiB", r"1\s*KiB", r"122\.88", r"245\.76", r"143\.36"):
            with self.subTest(token=token):
                self.assertRegex(source, token)

    def test_source_figures_and_local_links(self):
        source = SOURCE.read_text(encoding="utf-8")
        figures = k01.source_figures(source)
        self.assertTrue(figures)
        namespace = "{http://www.w3.org/2000/svg}"
        for alt, path in figures:
            with self.subTest(path=path):
                self.assertTrue(alt.strip(), path)
                root = ET.parse(TOPIC / path).getroot()
                self.assertEqual(root.tag, namespace + "svg")
                self.assertIsNotNone(root.find(namespace + "title"), path)
                self.assertIsNotNone(root.find(namespace + "desc"), path)
        for link in re.findall(r"\]\(([^)]+)\)", source):
            target = urlsplit(link)
            if target.scheme or target.netloc or not target.path:
                continue
            with self.subTest(link=link):
                self.assertTrue((TOPIC / unquote(target.path)).exists(), link)


class K04PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        source = SOURCE.read_text(encoding="utf-8")
        figures = tuple(Path(path).name for _, path in k01.source_figures(source))
        self.assertTrue(figures)
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, TOPIC_TITLE, SLUG, TITLE, figures, (k03.SLUG,),
        )
        previous = k03.SOURCE.read_text(encoding="utf-8")
        previous_figures = tuple(Path(path).name for _, path in k01.source_figures(previous))
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, TOPIC_TITLE, k03.SLUG, k03.TITLE, previous_figures, (k02.SLUG, SLUG),
        )

    def test_topic_guide_links_articles_in_order(self):
        page = (guides.SITE / guides.PREFIX / ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        body = guides.GuideContent(page)
        positions = [body.links.index(f"{slug}/") for slug in
                     (k01.SLUG, k02.SLUG, k03.SLUG, SLUG)]
        self.assertEqual(positions, sorted(positions))


if __name__ == "__main__":
    unittest.main()
