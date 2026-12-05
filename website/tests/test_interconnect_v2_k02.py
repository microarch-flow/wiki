"""Check K02's teaching topologies, directional traffic, and read window.

The links, packet sizes and full read round-trip are abstract assumptions
inherited from or added to K01. No result here predicts real fabric latency.
"""
from collections import Counter
from fractions import Fraction
from itertools import combinations
from math import ceil
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_k01 as k01


ROUTE = k01.ROUTE
TOPIC = k01.TOPIC
TOPIC_TITLE = k01.TOPIC_TITLE
SLUG = "k02-scale-up-fabric"
TITLE = "多颗加速器怎样共享高带宽通信网络？"
SOURCE = TOPIC / (SLUG + ".md")

ENDPOINTS = ("A", "B", "C", "D")
READ_BYTES = k01.READ_BYTES
HEADER_BYTES = k01.HEADER_BYTES
READ_COUNT = k01.BUFFER_BYTES // READ_BYTES
RESPONSE_BYTES = HEADER_BYTES + READ_BYTES
RATE = k01.DIRECTIONAL_RATE
NS_PER_SECOND = k01.NS_PER_SECOND


def directional_bytes(path, count):
    """Sum request bytes along path and response bytes along reverse path."""
    traffic = Counter()
    for source, target in zip(path, path[1:]):
        traffic[source, target] += HEADER_BYTES * count
        traffic[target, source] += RESPONSE_BYTES * count
    return traffic


def occupancy_ns(byte_count):
    return Fraction(byte_count * NS_PER_SECOND, RATE)


class K02Examples(unittest.TestCase):
    def test_topology_link_and_port_counts(self):
        mesh = tuple(combinations(ENDPOINTS, 2))
        ring = tuple(zip(ENDPOINTS, ENDPOINTS[1:] + ENDPOINTS[:1]))
        fabric = tuple((endpoint, "S") for endpoint in ENDPOINTS)

        def port_count(edges):
            # Each bidirectional link uses one teaching port at each end.
            return Counter(endpoint for edge in edges for endpoint in edge)

        self.assertEqual(len(mesh), 6)
        self.assertEqual(port_count(mesh), Counter(dict.fromkeys(ENDPOINTS, 3)))
        self.assertEqual(len(ring), 4)
        self.assertEqual(port_count(ring), Counter(dict.fromkeys(ENDPOINTS, 2)))
        self.assertEqual(len(fabric), 4)
        self.assertEqual(port_count(fabric), Counter({"A": 1, "B": 1, "C": 1, "D": 1, "S": 4}))

    def test_two_readers_share_destination_port(self):
        self.assertEqual((READ_COUNT, HEADER_BYTES, RESPONSE_BYTES), (16, 16, 272))
        shared = directional_bytes(("A", "S", "B"), READ_COUNT)
        shared.update(directional_bytes(("C", "S", "B"), READ_COUNT))
        self.assertEqual(shared, Counter({
            ("A", "S"): 256,
            ("C", "S"): 256,
            ("S", "B"): 512,
            ("B", "S"): 8704,
            ("S", "A"): 4352,
            ("S", "C"): 4352,
        }))
        self.assertEqual(occupancy_ns(shared["B", "S"]), Fraction(17408, 100))
        self.assertEqual(occupancy_ns(shared["S", "B"]), Fraction(1024, 100))
        self.assertEqual(occupancy_ns(shared["S", "A"]), Fraction(8704, 100))
        self.assertEqual(occupancy_ns(shared["S", "C"]), Fraction(8704, 100))
        # Separate directions have their own capacity; taking the max is
        # only a lower bound, not a schedule of requests or responses.
        self.assertEqual(max(map(occupancy_ns, shared.values())), Fraction(17408, 100))

    def test_distinct_read_destinations_do_not_share_external_links(self):
        traffic = directional_bytes(("A", "S", "B"), READ_COUNT)
        other = directional_bytes(("C", "S", "D"), READ_COUNT)
        self.assertTrue(set(traffic).isdisjoint(other))
        traffic.update(other)
        self.assertEqual(traffic, Counter({
            ("A", "S"): 256, ("S", "B"): 256,
            ("B", "S"): 4352, ("S", "A"): 4352,
            ("C", "S"): 256, ("S", "D"): 256,
            ("D", "S"): 4352, ("S", "C"): 4352,
        }))
        self.assertEqual(max(map(occupancy_ns, traffic.values())), Fraction(8704, 100))
        # This does not prove the switch core or the memory controllers
        # can execute all transfers at line rate at the same time.

    def test_ring_two_hop_read_work(self):
        for middle in ("B", "D"):
            path = ("A", middle, "C")
            with self.subTest(path=path):
                traffic = directional_bytes(path, 1)
                for source, target in zip(path, path[1:]):
                    self.assertEqual(traffic[source, target], 16)
                    self.assertEqual(traffic[target, source], 272)
                    self.assertEqual(traffic[source, target] + traffic[target, source], 288)
                self.assertEqual(sum(traffic.values()), 576)  # B·hop
                self.assertEqual(sum(traffic.values()), 2 * (HEADER_BYTES + RESPONSE_BYTES))

    def test_window_and_return_path_ceiling(self):
        round_trip_seconds = Fraction(200, NS_PER_SECOND)

        def window_rate(num_reads):
            return num_reads * READ_BYTES / round_trip_seconds

        self.assertEqual(window_rate(1), 1_280_000_000)
        self.assertEqual(window_rate(8), 10_240_000_000)
        self.assertEqual(window_rate(37), 47_360_000_000)

        # Each response carries only READ_BYTES of useful data.
        reply_ceiling = Fraction(RATE * READ_BYTES, RESPONSE_BYTES)
        self.assertEqual(reply_ceiling, Fraction(800_000_000_000, 17))
        self.assertAlmostEqual(reply_ceiling / 10**9, 47.06, places=2)
        self.assertEqual(ceil(reply_ceiling * round_trip_seconds / READ_BYTES), 37)
        self.assertLess(window_rate(36), reply_ceiling)
        self.assertGreater(window_rate(37), reply_ceiling)
        self.assertEqual(min(window_rate(37), reply_ceiling), reply_ceiling)


class K02SourcePage(unittest.TestCase):
    def test_source_examples_and_guide(self):
        source = SOURCE.read_text(encoding="utf-8")
        previous = k01.SOURCE.read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({k01.SLUG}.md)", source)
        self.assertIn(f"]({SLUG}.md)", previous)
        self.assertLess(guide.index(f"]({k01.SLUG}.md)"), guide.index(f"]({SLUG}.md)"))
        row = re.search(r"^\|\s*K02\s*\|[^\n]+$", guide, re.M)
        self.assertIsNotNone(row)
        self.assertIn("已发布", row.group())
        for token in (
            r"8,?704\s*B\b", r"4,?352\s*B\b", r"512\s*B\b",
            r"576\s*B[·⋅∙.]hop\b",
            r"174\.08", r"87\.04", r"10\.24", r"200\s*ns\b",
            r"1\.28", r"47\.36", r"47\.06",
        ):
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


class K02PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        source = SOURCE.read_text(encoding="utf-8")
        figures = tuple(Path(path).name for _, path in k01.source_figures(source))
        self.assertTrue(figures)
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, TOPIC_TITLE, SLUG, TITLE, figures, (k01.SLUG,),
        )
        previous = k01.SOURCE.read_text(encoding="utf-8")
        previous_figures = tuple(Path(path).name for _, path in k01.source_figures(previous))
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, TOPIC_TITLE, k01.SLUG, k01.TITLE, previous_figures, (SLUG,),
        )

    def test_topic_guide_links_articles_in_order(self):
        page = (guides.SITE / guides.PREFIX / ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        body = guides.GuideContent(page)
        self.assertLess(body.links.index(f"{k01.SLUG}/"), body.links.index(f"{SLUG}/"))


if __name__ == "__main__":
    unittest.main()
