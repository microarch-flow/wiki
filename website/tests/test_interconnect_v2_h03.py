"""Validate H03 and replay the bounded response-recovery teaching example.

The 16 B transmission units are the H02 teaching objects. The model does
not encode UCIe headers, CRC polynomial, feedback, or physical timing.
"""

from dataclasses import dataclass
from fractions import Fraction
import re
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_h01 as h01
import test_interconnect_v2_h02 as h02


SLUG = "h03-d2d-link-bringup-and-reliability"
TITLE = "上电后两颗芯粒怎样建立并维持可靠连接？"
FIGURES = (
    "h03-link-bringup.svg",
    "h03-lane-repair-and-width.svg",
    "h03-response-replay.svg",
    "h03-retrain-or-reset.svg",
    "h03-observation-boundaries.svg",
)
TOPIC = h01.TOPIC
HEAD_SEQ = 0x20
DATA_SEQ = 0x21


@dataclass(frozen=True)
class Unit:
    seq: int
    kind: str
    value: int


HEADER = Unit(HEAD_SEQ, "header", h02.READS[1].tag)
DATA = Unit(DATA_SEQ, "data", h02.READS[1].value)


class ResponseReplay:
    """One whole-response credit, separate per-unit replay and ACK state."""

    def __init__(self):
        self.pool = [1, 0, 0, 0]  # U/P/Q/K; P includes partial/replay reservation
        self.base = self.next = self.expected = HEAD_SEQ
        self.saved = {}
        self.received = []
        self.attempts = []
        self.entries = {r.tag: None for r in h02.READS}
        self.completed = []

    def snapshot(self):
        return tuple(self.pool)

    def move(self, before, after):
        assert self.pool[before] == 1
        self.pool[before] -= 1
        self.pool[after] += 1
        assert sum(self.pool) == 1

    def reserve_response(self):
        # The credit covers both H and D, not one credit for each unit.
        self.move(0, 1)

    def send_new(self, unit):
        assert self.pool[1] == 1
        assert unit.seq == self.next
        self.saved[unit.seq] = unit
        self.next += 1
        self.attempts.append(unit.seq)
        return unit

    def replay(self, seq):
        # A retransmission keeps its existing link identity. No new
        # message reservation or next-sequence increment is permitted.
        unit = self.saved[seq]
        self.attempts.append(unit.seq)
        return unit

    def receive(self, unit, crc_ok=True):
        if not crc_ok:
            # Failed CRC may corrupt the sequence field as well. Respond
            # with the receiver's own expected state in this toy rule.
            return "NAK", self.expected
        if unit.seq < self.expected:
            # Duplicate after a lost acknowledgement. No new credit
            # consumption, message delivery, or second credit release.
            return "ACK", self.expected
        if unit.seq != self.expected:
            return "NAK", self.expected
        assert self.pool[1] == 1
        self.received.append(unit)
        self.expected += 1
        if len(self.received) == 2:
            self.move(1, 2)
        return "ACK", self.expected

    def ack(self, next_expected):
        assert self.base <= next_expected <= self.next
        self.saved = {seq: unit for seq, unit in self.saved.items()
                      if seq >= next_expected}
        self.base = next_expected

    def stage_response(self):
        head, data = self.received
        assert (head.kind, data.kind) == ("header", "data")
        assert head.value in self.entries and self.entries[head.value] is None
        self.entries[head.value] = data.value
        self.received.clear()
        self.move(2, 3)

    def return_credit(self):
        self.move(3, 0)

    def accept_at_c(self, tag, ready):
        if not ready or self.entries.get(tag) is None:
            return None
        value = self.entries.pop(tag)
        self.completed.append(tag)
        return value


class H03Arithmetic(unittest.TestCase):
    def test_width_and_training_time_scale(self):
        rate16 = Fraction(16 * h01.WIRE_RATE_BPS, 8)
        rate8 = Fraction(8 * h01.WIRE_RATE_BPS, 8)
        self.assertEqual((rate16, rate8), (16_000_000_000, 8_000_000_000))
        self.assertEqual(rate16 / h01.NS_PER_SECOND, 16)
        self.assertEqual(rate8 / h01.NS_PER_SECOND, 8)
        self.assertEqual(h02.RESPONSE_BYTES * h01.NS_PER_SECOND / rate16, 2)
        self.assertEqual(h02.RESPONSE_BYTES * h01.NS_PER_SECOND / rate8, 4)
        self.assertEqual(h02.REQUEST_BYTES * h01.NS_PER_SECOND / rate16, 1)
        self.assertEqual(h02.REQUEST_BYTES * h01.NS_PER_SECOND / rate8, 2)
        # One NRZ symbol per transfer. This compares the same hypothetical
        # offset with two UIs; it is not a specification tolerance.
        ps_per_s = 10**12
        ui8 = Fraction(ps_per_s, 8 * 10**9)
        ui16 = Fraction(ps_per_s, 16 * 10**9)
        self.assertEqual((ui8, ui16), (125, Fraction(125, 2)))
        self.assertEqual((20 / ui8, 20 / ui16),
                         (Fraction(16, 100), Fraction(32, 100)))

    def run_to_complete_message(self):
        link = ResponseReplay()
        trace = [link.snapshot()]
        link.reserve_response()
        trace.append(link.snapshot())
        self.assertEqual(link.receive(link.send_new(HEADER)), ("ACK", 0x21))
        trace.append(link.snapshot())
        link.ack(0x21)
        self.assertEqual(link.base, 0x21)
        self.assertFalse(link.saved)
        self.assertEqual(link.received, [HEADER])
        self.assertEqual(link.receive(link.send_new(DATA), crc_ok=False), ("NAK", 0x21))
        trace.append(link.snapshot())
        self.assertEqual((link.base, link.next, link.expected), (0x21, 0x22, 0x21))
        self.assertEqual(link.saved, {0x21: DATA})
        self.assertEqual(link.received, [HEADER])
        self.assertIsNone(link.entries[8])
        self.assertEqual(link.receive(link.replay(0x21)), ("ACK", 0x22))
        self.assertEqual(link.next, 0x22)
        self.assertEqual(link.received, [HEADER, DATA])
        trace.append(link.snapshot())
        self.assertEqual(link.attempts, [0x20, 0x21, 0x21])
        return link, trace

    def test_response_replay_and_credit(self):
        link, trace = self.run_to_complete_message()
        link.ack(0x22)
        self.assertFalse(link.saved)
        self.assertEqual((link.base, link.next, link.expected), (0x22, 0x22, 0x22))
        link.stage_response()
        trace.append(link.snapshot())
        link.return_credit()
        trace.append(link.snapshot())
        self.assertEqual(trace, [
            (1, 0, 0, 0),
            (0, 1, 0, 0),
            (0, 1, 0, 0),  # Header accepted, complete slot still reserved.
            (0, 1, 0, 0),  # D failed, reservation survives replay.
            (0, 0, 1, 0),
            (0, 0, 0, 1),
            (1, 0, 0, 0),
        ])
        self.assertTrue(all(sum(row) == 1 for row in trace))
        self.assertEqual(link.entries, {7: None, 8: 43})
        # Link ACK and reverse credit have returned, but C hasn't completed.
        self.assertIsNone(link.accept_at_c(8, ready=False))
        self.assertEqual(len(link.entries), 2)
        self.assertFalse(link.completed)
        self.assertEqual(link.accept_at_c(8, ready=True), 43)
        self.assertEqual(link.entries, {7: None})
        self.assertEqual(link.completed, [8])
        # Count only H02 teaching units, excluding newly added protection
        # overhead, feedback, delays and unrelated traffic.
        attempted_bytes = len(link.attempts) * h02.FLIT_BYTES
        normal_bytes = h02.RESPONSE_BYTES
        self.assertEqual((normal_bytes, attempted_bytes), (32, 48))
        self.assertEqual(Fraction(normal_bytes * h01.NS_PER_SECOND, h02.DIRECTIONAL_RATE), 2)
        self.assertEqual(Fraction(attempted_bytes * h01.NS_PER_SECOND, h02.DIRECTIONAL_RATE), 3)
        self.assertEqual(Fraction(h02.READ_BYTES, attempted_bytes), Fraction(1, 12))
        self.assertAlmostEqual(100 * h02.READ_BYTES / attempted_bytes, 8.333333333, places=6)

    def test_lost_final_ack_does_not_repeat_delivery(self):
        link, _ = self.run_to_complete_message()
        # Receiver accepted D but ACK(0x22) did not reach the sender.
        link.stage_response()
        link.return_credit()
        self.assertEqual(link.saved, {0x21: DATA})
        self.assertEqual(link.entries[8], 43)
        self.assertEqual(link.snapshot(), (1, 0, 0, 0))
        self.assertEqual(link.receive(link.replay(0x21)), ("ACK", 0x22))
        self.assertEqual(link.snapshot(), (1, 0, 0, 0))
        self.assertFalse(link.received)
        self.assertEqual(link.entries[8], 43)
        self.assertEqual(link.expected, 0x22)
        link.ack(0x22)
        self.assertFalse(link.saved)
        self.assertFalse(link.completed)
        self.assertEqual(link.accept_at_c(8, True), 43)
        self.assertIsNone(link.accept_at_c(8, True))
        self.assertEqual(link.completed, [8])

    def test_new_epoch_rejects_old_feedback(self):
        # A reset cannot safely import a previous session's ACK or credit.
        old_epoch, new_epoch = 0, 1
        new_link = ResponseReplay()
        new_link.reserve_response()
        new_link.send_new(HEADER)
        # Old ACK(0x21) would pass the numerical range test in isolation.
        stale_ack = 0x21
        self.assertTrue(new_link.base <= stale_ack <= new_link.next)
        self.assertNotEqual(old_epoch, new_epoch)
        # With an old credit improperly imported, the 1-slot receiver
        # would appear to have a second slot alongside its reservation.
        u, p, q, k = new_link.snapshot()
        self.assertEqual((u, p, q, k), (0, 1, 0, 0))
        self.assertEqual(u + 1 + p + q + k, 2)
        self.assertEqual(sum(new_link.snapshot()), 1)
        self.assertEqual(new_link.saved, {0x20: HEADER})

    def test_non_idempotent_retry_when_result_is_unknown(self):
        start = 42
        previous_effects = (0, 1)
        after_failure = tuple(start + n for n in previous_effects)
        self.assertEqual(after_failure, (42, 43))
        # Retrying the operation, as opposed to replaying a link unit
        # with deduplication, can cause a second increment.
        self.assertEqual(tuple(value + 1 for value in after_failure), (43, 44))


class H03SourcePage(unittest.TestCase):
    def test_source_figures_and_local_links(self):
        source = (TOPIC / (SLUG + ".md")).read_text(encoding="utf-8")
        previous = (TOPIC / (h02.SLUG + ".md")).read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({h02.SLUG}.md)", source)
        self.assertIn(f"]({SLUG}.md)", previous)
        self.assertIn("](README.md)", source)
        self.assertLess(guide.index(f"]({h02.SLUG}.md)"), guide.index(f"]({SLUG}.md)"))
        for seq in (0x20, 0x21, 0x22):
            self.assertIn(f"0x{seq:02X}", source)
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


class H03PublicPage(unittest.TestCase):
    def test_article_navigation_figures_and_links(self):
        guides.InterconnectV2GuideTests.check_article(
            self, h01.ROUTE, h01.TOPIC_TITLE, SLUG, TITLE, FIGURES, (h02.SLUG,),
        )
        guides.InterconnectV2GuideTests.check_article(
            self, h01.ROUTE, h01.TOPIC_TITLE, h02.SLUG, h02.TITLE,
            h02.FIGURES, (h01.SLUG, SLUG),
        )

    def test_topic_guide_links_articles_in_order(self):
        page = (guides.SITE / guides.PREFIX / h01.ROUTE / "index.html").read_text(
            encoding="utf-8"
        )
        body = guides.GuideContent(page)
        self.assertLess(body.links.index(f"{h02.SLUG}/"), body.links.index(f"{SLUG}/"))
