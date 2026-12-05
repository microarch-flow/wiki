"""Recompute H05's three-die topology, finite resources and design trade-offs.

The directional loads and energy count H02 teaching objects, not actual
UCIe wire frames. Window rates are conditional steady-state bounds, not
predictions or fixed cycle timing.
"""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_h01 as h01
import test_interconnect_v2_h02 as h02
import test_interconnect_v2_h03 as h03
import test_interconnect_v2_h04 as h04


SLUG = "h05-multi-chiplet-fabric"
TITLE = "多颗芯粒怎样组成一颗完整的计算系统？"
FIGURES = (
    "h05-topology-and-identity.svg",
    "h05-shared-gateway-state.svg",
    "h05-directional-traffic.svg",
    "h05-window-and-service.svg",
    "h05-shoreline-and-energy.svg",
)
TOPIC = h01.TOPIC
READ_BYTES = h02.READ_BYTES
REQUEST_BYTES = h02.REQUEST_BYTES
RESPONSE_BYTES = h02.RESPONSE_BYTES
FLIT_HEADER_BYTES = h02.FLIT_BYTES
# Decimal GB/s numerical values are also B/ns.
WIRE_RATE = Fraction(h02.DIRECTIONAL_RATE, h01.NS_PER_SECOND)


@dataclass(frozen=True)
class Read:
    source: str
    address: int
    value: int
    original_id: int
    tag: int

    @property
    def identity(self):
        return self.source, self.tag


READ_A = Read("A", 0x4000_0120, 42, 0, 7)
READ_D = Read("D", 0x4000_0124, 43, 0, 7)
READS = (READ_A, READ_D)
DIRECT = {"A": ("A", "B"), "D": ("D", "B")}
CHAIN = {"A": ("A", "B"), "D": ("D", "A", "B")}
LOCAL_D = {"A": ("A", "B"), "D": ("D",)}


def directed_byte_hops(paths):
    traffic = Counter()
    for path in paths.values():
        for src, dst in zip(path, path[1:]):
            traffic[src, dst] += REQUEST_BYTES
            traffic[dst, src] += RESPONSE_BYTES
    return traffic


def ideal_nonoverlapped_occupancy(path):
    """Store-and-forward, separate operations; no processing or waiting."""
    return Fraction((len(path) - 1) * (REQUEST_BYTES + RESPONSE_BYTES), WIRE_RATE)


class SharedGateway:
    """Two independent ingress credits and two shared local transaction entries."""

    def __init__(self):
        self.credit = {r.source: h02.Credit() for r in READS}
        self.queue = {}
        self.local = {}
        self.responses = {}
        self.next_source = "A"

    def send(self, read):
        self.credit[read.source].send()

    def arrive(self, read):
        assert read.source not in self.queue
        self.credit[read.source].arrive()
        self.queue[read.source] = read

    def grant_local(self, available_id, target_ready=True):
        if not target_ready or len(self.local) == 2:
            return None
        assert available_id not in self.local
        alternate = "D" if self.next_source == "A" else "A"
        source = next((s for s in (self.next_source, alternate)
                       if s in self.queue), None)
        if source is None:
            return None
        read = self.queue.pop(source)
        self.local[available_id] = read
        self.credit[source].release()
        self.next_source = "D" if source == "A" else "A"
        return read.identity

    def refund(self, source):
        self.credit[source].feedback()

    def local_response(self, rid, data):
        read = self.local[rid]
        assert data == read.value
        assert read.identity not in self.responses
        self.responses[read.identity] = (read.original_id, data)
        # This represents a safe handoff to reserved per-source storage.
        # A request-credit return was a separate, earlier event.
        del self.local[rid]
        return read.identity, self.responses[read.identity]


class H05Arithmetic(unittest.TestCase):
    def test_source_identity_and_round_robin_resources(self):
        self.assertEqual((READ_A.original_id, READ_D.original_id), (0, 0))
        self.assertEqual((READ_A.tag, READ_D.tag), (7, 7))
        self.assertNotEqual(READ_A.identity, READ_D.identity)
        self.assertEqual([r.address - h01.WINDOW_BASE for r in READS],
                         [0x120, 0x124])
        g = SharedGateway()
        for r in READS:
            self.assertEqual(g.credit[r.source].snapshot(), (1, 0, 0, 0))
            g.send(r)
            self.assertEqual(g.credit[r.source].snapshot(), (0, 1, 0, 0))
            g.arrive(r)
            self.assertEqual(g.credit[r.source].snapshot(), (0, 0, 1, 0))
        self.assertEqual(len(g.queue), 2)
        self.assertIsNone(g.grant_local(2, target_ready=False))
        self.assertFalse(g.local)
        # One M service opportunity: arbitrate A, not both sources.
        self.assertEqual(g.grant_local(2), ("A", 7))
        self.assertEqual(g.credit["A"].snapshot(), (0, 0, 0, 1))
        self.assertEqual(g.credit["D"].snapshot(), (0, 0, 1, 0))
        g.refund("A")
        self.assertEqual(g.credit["A"].snapshot(), (1, 0, 0, 0))
        self.assertEqual(g.credit["D"].snapshot(), (0, 0, 1, 0))
        self.assertEqual(g.grant_local(3), ("D", 7))
        self.assertEqual(g.credit["D"].snapshot(), (0, 0, 0, 1))
        g.refund("D")
        self.assertEqual(g.credit["D"].snapshot(), (1, 0, 0, 0))
        # Both request credits have returned, but both transactions remain.
        self.assertEqual({rid: r.identity for rid, r in g.local.items()},
                         {2: ("A", 7), 3: ("D", 7)})
        self.assertIsNone(g.grant_local(4))
        # M may finish different local IDs out of order.
        self.assertEqual(g.local_response(3, 43), (("D", 7), (0, 43)))
        self.assertEqual(g.local_response(2, 42), (("A", 7), (0, 42)))
        self.assertEqual(g.responses, {("D", 7): (0, 43), ("A", 7): (0, 42)})
        self.assertFalse(g.local)

    def test_topology_byte_hops_and_direction_capacity(self):
        direct = directed_byte_hops(DIRECT)
        chain = directed_byte_hops(CHAIN)
        self.assertEqual(direct, {
            ("A", "B"): 16, ("D", "B"): 16,
            ("B", "A"): 32, ("B", "D"): 32,
        })
        self.assertEqual(chain, {
            ("D", "A"): 16, ("A", "B"): 32,
            ("B", "A"): 64, ("A", "D"): 32,
        })
        self.assertEqual((sum(direct.values()), sum(chain.values())), (96, 144))
        self.assertEqual(Fraction(sum(chain.values()), sum(direct.values())),
                         Fraction(3, 2))
        self.assertEqual(2 * READ_BYTES, 8)
        # Each source offers 1 GB/s effective data, or 0.25 Gread/s.
        reads_per_ns = Fraction(1, READ_BYTES)
        direct_load = {edge: n * reads_per_ns for edge, n in direct.items()}
        chain_load = {edge: n * reads_per_ns for edge, n in chain.items()}
        self.assertEqual(direct_load, {
            ("A", "B"): 4, ("D", "B"): 4,
            ("B", "A"): 8, ("B", "D"): 8,
        })
        self.assertEqual(chain_load, {
            ("D", "A"): 4, ("A", "B"): 8,
            ("B", "A"): 16, ("A", "D"): 8,
        })
        self.assertTrue(all(load <= WIRE_RATE for load in direct_load.values()))
        self.assertTrue(all(load <= WIRE_RATE for load in chain_load.values()))
        self.assertEqual(chain_load["B", "A"], WIRE_RATE)
        single_return_limit = WIRE_RATE / RESPONSE_BYTES * READ_BYTES
        self.assertEqual(single_return_limit, 2)
        single_request_limit = WIRE_RATE / REQUEST_BYTES * READ_BYTES
        self.assertEqual(single_request_limit, 4)
        self.assertEqual((2 * single_return_limit, single_return_limit), (4, 2))
        # One local data-placement alternative: D's data is actually local,
        # with no communication for that read; not automatic address mapping.
        self.assertEqual(sum(directed_byte_hops(LOCAL_D).values()), 48)

    def test_ideal_line_time_not_round_trip_latency(self):
        self.assertEqual(WIRE_RATE, 16)
        self.assertEqual(Fraction(REQUEST_BYTES, WIRE_RATE), 1)
        self.assertEqual(Fraction(RESPONSE_BYTES, WIRE_RATE), 2)
        self.assertEqual(ideal_nonoverlapped_occupancy(DIRECT["A"]), 3)
        self.assertEqual(ideal_nonoverlapped_occupancy(DIRECT["D"]), 3)
        self.assertEqual(ideal_nonoverlapped_occupancy(CHAIN["A"]), 3)
        self.assertEqual(ideal_nonoverlapped_occupancy(CHAIN["D"]), 6)

    def test_window_service_and_credit_bounds(self):
        def endpoint_window(entries, mean_ns):
            # Little's law over the same accepted-to-final-R population.
            return Fraction(entries * READ_BYTES, mean_ns)

        physical = {"direct": Fraction(4), "chain": Fraction(2)}
        m = Fraction(3)
        # Initial finite configuration: two initiator entries each, B two
        # local entries held 4 ns on average, one credit per direction.
        local_table = endpoint_window(2, 4)
        per_link_credit = endpoint_window(1, 4)
        self.assertEqual(local_table, 2)
        self.assertEqual(per_link_credit, 1)
        initial = {
            "direct": 2 * endpoint_window(2, 16),
            "chain": endpoint_window(2, 16) + endpoint_window(2, 24),
        }
        self.assertEqual(initial, {"direct": 1, "chain": Fraction(5, 6)})
        initial_credit = {"direct": 2 * per_link_credit, "chain": per_link_credit}
        self.assertEqual(initial_credit, {"direct": 2, "chain": 1})
        initial_bounds = {topology: min(window, local_table, initial_credit[topology],
                                        physical[topology], m)
                          for topology, window in initial.items()}
        self.assertEqual(initial_bounds, initial)

        # Independent expanded configuration. These window bounds assume
        # the same measured mean residence and credit-return times still hold.
        local_table = endpoint_window(4, 4)
        per_link_credit = endpoint_window(2, 4)
        expanded = {
            "direct": 2 * endpoint_window(8, 16),
            "chain": endpoint_window(8, 16) + endpoint_window(8, 24),
        }
        self.assertEqual(local_table, 4)
        self.assertEqual(expanded, {"direct": 4, "chain": Fraction(10, 3)})
        expanded_credit = {"direct": 2 * per_link_credit, "chain": per_link_credit}
        self.assertEqual(expanded_credit, {"direct": 4, "chain": 2})
        expanded_bounds = {topology: min(window, local_table, expanded_credit[topology],
                                         physical[topology], m)
                           for topology, window in expanded.items()}
        self.assertEqual(expanded_bounds, {"direct": 3, "chain": 2})

    def test_shoreline_and_energy_observation_boundaries(self):
        def ports_by_die(paths):
            links = {frozenset((a, b)) for path in paths.values()
                     for a, b in zip(path, path[1:])}
            return Counter(die for link in links for die in link)

        direct_ports, chain_ports = ports_by_die(DIRECT), ports_by_die(CHAIN)
        self.assertEqual(direct_ports, {"A": 1, "B": 2, "D": 1})
        self.assertEqual(chain_ports, {"A": 2, "B": 1, "D": 1})
        # Assume a 1 mm shoreline allocation per duplex port. Directional
        # metrics leave reverse capacity uncounted in this numerator.
        port_shoreline_mm = 1
        self.assertEqual(sum(direct_ports.values()) * port_shoreline_mm, 4)
        self.assertEqual(sum(chain_ports.values()) * port_shoreline_mm, 4)
        self.assertEqual(WIRE_RATE / port_shoreline_mm, 16)
        self.assertEqual(WIRE_RATE * Fraction(READ_BYTES, RESPONSE_BYTES)
                         / port_shoreline_mm, 2)
        per_bit_pj = Fraction(1, 2)  # both ends' active transfer energy
        byte_hops = [sum(directed_byte_hops(p).values()) for p in (DIRECT, CHAIN)]
        energies = [n * 8 * per_bit_pj for n in byte_hops]
        self.assertEqual(energies, [384, 576])
        useful_bits = 2 * READ_BYTES * 8
        self.assertEqual([e / useful_bits for e in energies], [6, 9])
        traffic_gbs_hop = [Fraction(n, 4) for n in byte_hops]
        self.assertEqual(traffic_gbs_hop, [24, 36])
        # (10^9 bit/s) * (10^-12 J/bit) = 10^-3 W; numerical mW.
        self.assertEqual([n * 8 * per_bit_pj for n in traffic_gbs_hop], [96, 144])

    def test_optional_bulk_response_upper_bound(self):
        self.assertEqual(64 + FLIT_HEADER_BYTES, 80)
        self.assertEqual(WIRE_RATE * Fraction(64, 80), Fraction(64, 5))


class H05SourcePage(unittest.TestCase):
    def test_source_figures_and_local_links(self):
        source = (TOPIC / (SLUG + ".md")).read_text(encoding="utf-8")
        previous = (TOPIC / (h04.SLUG + ".md")).read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({h04.SLUG}.md)", source)
        self.assertIn(f"]({SLUG}.md)", previous)
        self.assertIn("](README.md)", source)
        guide_order = [guide.index(f"]({slug}.md)") for slug in
                       (h01.SLUG, h02.SLUG, h03.SLUG, h04.SLUG, SLUG)]
        self.assertEqual(guide_order, sorted(guide_order))
        for r in READS:
            address = f"{r.address:08X}"
            self.assertIn(f"0x{address[:4]}_{address[4:]}", source)
        for name in FIGURES:
            with self.subTest(figure=name):
                root = ET.parse(TOPIC / "assets" / name).getroot()
                self.assertTrue(root.tag.endswith("svg"))
                self.assertIn(f"](assets/{name})", source)
        for link in re.findall(r"\]\(([^)]+)\)", source):
            target = urlsplit(link)
            if target.scheme or target.netloc or not target.path:
                continue
            with self.subTest(link=link):
                self.assertTrue((TOPIC / unquote(target.path)).exists(), link)


class H05PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        guides.InterconnectV2GuideTests.check_article(
            self, h01.ROUTE, h01.TOPIC_TITLE, SLUG, TITLE, FIGURES, (h04.SLUG,),
        )
        guides.InterconnectV2GuideTests.check_article(
            self, h01.ROUTE, h01.TOPIC_TITLE, h04.SLUG, h04.TITLE,
            h04.FIGURES, (h03.SLUG, SLUG),
        )

    def test_topic_guide_links_articles_in_order(self):
        page = (guides.SITE / guides.PREFIX / h01.ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        body = guides.GuideContent(page)
        order = [body.links.index(f"{slug}/") for slug in
                 (h01.SLUG, h02.SLUG, h03.SLUG, h04.SLUG, SLUG)]
        self.assertEqual(order, sorted(order))
