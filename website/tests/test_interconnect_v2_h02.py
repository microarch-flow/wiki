"""Recompute H02's teaching gateway state, credits and directional line use.

This is a bounded example, not a UCIe transaction format or cycle simulator.
The gateway is the observable transaction state; any implementation-specific
timing, reliability machinery and physical encoding are outside this model.
"""

from dataclasses import dataclass
from fractions import Fraction
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_h01 as h01


ROUTE = h01.ROUTE
TOPIC = h01.TOPIC
SLUG = "h02-die-to-die-transaction-path"
TITLE = "一笔访问怎样跨越 Die 边界并正确返回？"
FIGURES = (
    "h02-gateway-round-trip.svg",
    "h02-transaction-mapping.svg",
    "h02-request-credit.svg",
    "h02-response-and-backpressure.svg",
    "h02-message-framing.svg",
)
FLIT_BYTES = 16
READ_BYTES = 4
REQUEST_BYTES = FLIT_BYTES
RESPONSE_BYTES = 2 * FLIT_BYTES
DIRECTIONAL_RATE = 16_000_000_000


@dataclass(frozen=True)
class Read:
    original_id: int
    tag: int
    local_id: int
    address: int
    value: int


READS = (
    Read(0, 7, 2, 0x4000_0120, 42),
    Read(1, 8, 3, 0x4000_0124, 43),
)


class Credit:
    """The article's single independent receive-reservation unit: U/F/Q/K."""

    def __init__(self):
        self.state = [1, 0, 0, 0]

    def move(self, before, after):
        assert self.state[before] == 1
        self.state[before] -= 1
        self.state[after] += 1
        assert sum(self.state) == 1

    def snapshot(self):
        return tuple(self.state)

    def send(self):
        self.move(0, 1)

    def arrive(self):
        self.move(1, 2)

    def release(self):
        self.move(2, 3)

    def feedback(self):
        self.move(3, 0)


class TeachingGateway:
    """Two A records with reserved response storage, two B records."""

    def __init__(self, reads, *, same_id=False):
        self.a = {r.tag: [0 if same_id else r.original_id, None] for r in reads}
        self.b = {r.local_id: r for r in reads}
        self.order = [r.tag for r in reads]
        self.reverse = Credit()
        self.assembly = []
        self.pending_return = None
        self.offered = None

    def can_accept(self):
        return len(self.a) < 2

    def receive_local_response(self, local_id):
        # B has accepted the final local R beat; its response queue now
        # holds everything needed to identify and return that result.
        # This conservative model retains the entry during handoff.
        assert self.pending_return is None
        r = self.b[local_id]
        self.pending_return = local_id
        return r.tag, r.value

    def send_response(self, response):
        # Reserve one full 32 B assembly space before either flit is sent.
        assert self.pending_return is not None
        assert self.b[self.pending_return].tag == response[0]
        self.reverse.send()
        return [("head", response[0]), ("data", response[1])]

    def receive_flit(self, flit):
        assert self.reverse.state[1] == 1
        self.assembly.append(flit)
        if len(self.assembly) == 2:
            self.reverse.arrive()

    def transfer_response(self):
        assert self.reverse.state[2] == 1
        (head, tag), (data, value) = self.assembly
        assert (head, data) == ("head", "data")
        assert tag in self.a and self.a[tag][1] is None
        # A's per-transaction reserved response storage is independent of
        # the shared receive slot and independent of C's RREADY.
        self.a[tag][1] = value
        self.assembly.clear()
        # Model a completed B-side handoff of the whole response, not
        # an assumption about the exact real adapter replay retention time.
        self.b.pop(self.pending_return)
        self.pending_return = None
        self.reverse.release()

    def offer(self, tag):
        if tag not in self.a or self.a[tag][1] is None:
            return None
        if self.offered is not None and self.offered != tag:
            return None
        original_id, value = self.a[tag]
        if any(self.a[prior][0] == original_id
               for prior in self.order[:self.order.index(tag)] if prior in self.a):
            return None
        self.offered = tag
        return original_id, value, "OKAY", 1

    def deliver(self, tag, ready):
        response = self.offer(tag)
        if response is None or not ready:
            return None
        self.order.remove(tag)
        del self.a[tag]
        self.offered = None
        return response


class H02Arithmetic(unittest.TestCase):
    def test_address_mapping_and_line_use(self):
        for r, offset in zip(READS, (0x120, 0x124)):
            self.assertEqual(r.address - h01.WINDOW_BASE, offset)
            self.assertEqual(r.address % READ_BYTES, 0)
            self.assertLessEqual(r.address + READ_BYTES - 1, h01.WINDOW_END)
        self.assertEqual([r.value for r in READS], [42, 43])
        self.assertEqual(2**2, READ_BYTES)
        self.assertEqual(REQUEST_BYTES, 16)
        self.assertEqual(RESPONSE_BYTES, 32)
        self.assertEqual(RESPONSE_BYTES - FLIT_BYTES - READ_BYTES, 12)
        rate = Fraction(h01.DATA_WIRES_PER_DIRECTION * h01.WIRE_RATE_BPS, 8)
        self.assertEqual(rate, DIRECTIONAL_RATE)
        self.assertEqual(Fraction(REQUEST_BYTES * h01.NS_PER_SECOND, rate), 1)
        self.assertEqual(Fraction(RESPONSE_BYTES * h01.NS_PER_SECOND, rate), 2)
        self.assertEqual((2 * REQUEST_BYTES, 2 * RESPONSE_BYTES), (32, 64))
        self.assertEqual(Fraction(2 * REQUEST_BYTES * h01.NS_PER_SECOND, rate), 2)
        self.assertEqual(Fraction(2 * RESPONSE_BYTES * h01.NS_PER_SECOND, rate), 4)
        efficiency = Fraction(READ_BYTES, RESPONSE_BYTES)
        self.assertEqual(efficiency, Fraction(1, 8))
        self.assertEqual(100 * efficiency, Fraction(25, 2))
        self.assertEqual(rate * efficiency, 2_000_000_000)

    def test_request_credit_reservation_and_feedback(self):
        # Every transition belongs to one receiver slot. A credit becoming
        # available after a delivery is not a completed read.
        credit = Credit()
        trace = [credit.snapshot()]
        for event in ("send", "arrive", None, "release", "feedback",
                      "send", "arrive", "release", "feedback"):
            if event:
                getattr(credit, event)()
            trace.append(credit.snapshot())
        self.assertEqual(trace, [
            (1, 0, 0, 0),
            (0, 1, 0, 0),
            (0, 0, 1, 0),
            (0, 0, 1, 0),
            (0, 0, 0, 1),
            (1, 0, 0, 0),
            (0, 1, 0, 0),
            (0, 0, 1, 0),
            (0, 0, 0, 1),
            (1, 0, 0, 0),
        ])
        self.assertTrue(all(sum(row) == 1 for row in trace))
        # At release, B has an actual empty slot but A has no available
        # credit until the feedback event takes place.
        self.assertEqual(trace[4][0], 0)
        self.assertEqual(trace[4][2], 0)
        self.assertEqual(trace[5][0], 1)

    def collect_response(self, gateway, local_id, expected_tag):
        response = gateway.receive_local_response(local_id)
        self.assertEqual(response[0], expected_tag)
        flits = gateway.send_response(response)
        self.assertEqual(len(flits), 2)
        self.assertEqual(gateway.reverse.snapshot(), (0, 1, 0, 0))
        gateway.receive_flit(flits[0])
        # Head received; reserve the whole slot until the second flit.
        self.assertEqual(gateway.reverse.snapshot(), (0, 1, 0, 0))
        self.assertIsNone(gateway.a[expected_tag][1])
        gateway.receive_flit(flits[1])
        self.assertEqual(gateway.reverse.snapshot(), (0, 0, 1, 0))
        self.assertIsNone(gateway.a[expected_tag][1])
        gateway.transfer_response()
        self.assertEqual(gateway.reverse.snapshot(), (0, 0, 0, 1))
        gateway.reverse.feedback()
        self.assertEqual(gateway.reverse.snapshot(), (1, 0, 0, 0))
        self.assertIsNotNone(gateway.a[expected_tag][1])

    def test_return_mapping_and_local_backpressure(self):
        gateway = TeachingGateway(READS)
        self.assertEqual(len(gateway.a), 2)
        self.assertEqual(len(gateway.b), 2)
        self.assertFalse(gateway.can_accept())
        self.collect_response(gateway, 3, 8)
        self.assertEqual(gateway.offer(8), (1, 43, "OKAY", 1))
        self.assertIsNone(gateway.deliver(8, False))
        self.assertEqual(len(gateway.a), 2)
        self.assertFalse(gateway.can_accept())
        # Even when C is not accepting R, the independent reverse credit
        # has already returned, so the earlier read can also return.
        self.collect_response(gateway, 2, 7)
        self.assertFalse(gateway.b)
        self.assertEqual(gateway.a, {7: [0, 42], 8: [1, 43]})
        # The R beat already offered to C remains selected and stable
        # while C is not ready; the second response cannot replace it.
        self.assertIsNone(gateway.offer(7))
        self.assertEqual(gateway.offer(8), (1, 43, "OKAY", 1))
        self.assertIsNone(gateway.deliver(8, False))
        self.assertFalse(gateway.can_accept())
        # Different original AXI IDs permit the second read to complete first.
        self.assertEqual(gateway.deliver(8, True), (1, 43, "OKAY", 1))
        self.assertTrue(gateway.can_accept())
        self.assertEqual(gateway.deliver(7, True), (0, 42, "OKAY", 1))
        self.assertFalse(gateway.a)

    def test_same_id_variant_requires_original_order(self):
        gateway = TeachingGateway(READS, same_id=True)
        self.collect_response(gateway, 3, 8)
        self.assertIsNone(gateway.deliver(8, True))
        self.collect_response(gateway, 2, 7)
        self.assertIsNone(gateway.deliver(8, True))
        self.assertEqual(gateway.deliver(7, True), (0, 42, "OKAY", 1))
        self.assertEqual(gateway.deliver(8, True), (0, 43, "OKAY", 1))


class H02SourcePage(unittest.TestCase):
    def test_source_case_figures_and_local_links(self):
        source = (TOPIC / (SLUG + ".md")).read_text(encoding="utf-8")
        previous = (TOPIC / (h01.SLUG + ".md")).read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({h01.SLUG}.md)", source)
        self.assertIn(f"]({SLUG}.md)", previous)
        self.assertIn("](README.md)", source)
        self.assertLess(guide.index(f"]({h01.SLUG}.md)"), guide.index(f"]({SLUG}.md)"))
        for r in READS:
            address = f"{r.address:08X}"
            self.assertIn(f"0x{address[:4]}_{address[4:]}", source)
            self.assertRegex(source, rf"(?<!\d){r.value}(?!\d)")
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


class H02PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, h01.TOPIC_TITLE, SLUG, TITLE, FIGURES, (h01.SLUG,),
        )
        guides.InterconnectV2GuideTests.check_article(
            self, ROUTE, h01.TOPIC_TITLE, h01.SLUG, h01.TITLE,
            h01.FIGURES, (SLUG,),
        )

    def test_topic_guide_links_both_articles_in_order(self):
        page = (guides.SITE / guides.PREFIX / ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        body = guides.GuideContent(page)
        self.assertIn(f"{h01.SLUG}/", body.links)
        self.assertIn(f"{SLUG}/", body.links)
        self.assertLess(body.links.index(f"{h01.SLUG}/"), body.links.index(f"{SLUG}/"))
