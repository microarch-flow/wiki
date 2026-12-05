"""Replay E05's bounded reduction isolation and resource-lifetime examples."""

from collections import deque
import struct
import unittest

import test_interconnect_v2_guides as guides


# At the observation point, headers have already been decoded.
ARRIVALS = {
    1: ("A", "T7", 100),
    3: ("A", "T6", 10),
    5: ("B", "T2", 1000),
    6: ("A", "T2", 1),
    9: ("B", "T6", 2000),
    11: ("B", "T7", 3000),
}
MEMBERS = {"T2", "T6", "T7"}


def replay(capacity, only_a=False):
    """One slot per input, one vector commit per edge; no same-edge refill."""
    inputs = {p: None for p in MEMBERS}
    upstream = {p: deque() for p in MEMBERS}
    entries = {}
    complete = {}
    snapshot = {}
    for edge in range(1, 13):
        if edge in ARRIVALS:
            job, port, value = ARRIVALS[edge]
            # Separate/gated source queue: B cannot block A at injection.
            if not only_a or job == "A":
                upstream[port].append((job, value))

        ready_receive = [p for p in inputs if inputs[p] is None and upstream[p]]
        eligible = sorted(
            p for p, token in inputs.items()
            if token is not None and (token[0] in entries or len(entries) < capacity)
        )
        if eligible:
            port = eligible[0]
            job, value = inputs[port]
            acc, seen = entries.get(job, (0, set()))
            assert port not in seen
            seen = seen | {port}
            entries[job] = (acc + value, seen)
            inputs[port] = None
            if seen == MEMBERS:
                complete[job] = edge
        # Complete entries deliberately remain occupied in this trace.
        for port in ready_receive:
            inputs[port] = upstream[port].popleft()
        assert len(entries) <= capacity
        snapshot[edge] = (
            {k: (v, frozenset(seen)) for k, (v, seen) in entries.items()},
            dict(inputs),
            {p: tuple(q) for p, q in upstream.items()},
        )
    return complete, snapshot


class ContextSlot:
    """Minimal generation-safe commit/retirement model, not a wire protocol."""

    def __init__(self):
        self.owner = None
        self.state = "FREE"
        self.sum = 0
        self.seen = set()

    def reserve(self, owner):
        if self.state != "FREE":
            return False
        self.owner = owner
        self.state = "RESERVED"
        self.sum = 0
        self.seen = set()
        return True

    def commit(self, owner, member, value):
        # Validate at commit, including work already issued to a pipeline.
        if (owner != self.owner or self.state not in ("RESERVED", "ACTIVE")
                or member not in MEMBERS or member in self.seen):
            return False
        self.sum += value
        self.seen.add(member)
        self.state = "FINAL" if self.seen == MEMBERS else "ACTIVE"
        return True

    def abort(self, owner):
        if owner != self.owner or self.state == "FREE":
            return False
        self.state = "ABORTING"
        return True

    def handoff(self, owner):
        if owner != self.owner or self.state != "FINAL":
            return False
        self.state = "RETIRING"
        return True

    def retire(self, owner, safe):
        # 'safe' stands for verified drain/ownership/feedback conditions.
        if (not safe or owner != self.owner
                or self.state not in ("RETIRING", "ABORTING")):
            return False
        self.owner = None
        self.state = "FREE"
        return True


class E05ArticleTests(unittest.TestCase):
    def test_collective_offload_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "05-multi-endpoint-communication",
            "多端通信与网内计算",
            "e05-collective-offload",
            "多个任务同时进行网内归约时，怎样隔离资源与状态？",
            ("offload-context-matching.svg", "offload-admission-progress.svg",
             "offload-tree-reservation.svg", "offload-context-lifecycle.svg"),
            ("e04-collective-traffic",),
        )

    def test_topic_reading_chain(self):
        topic = guides.SOURCE / "05-multi-endpoint-communication"
        slugs = ("e01-multicast-distribution", "e02-multicast-progress",
                 "e03-in-network-reduction", "e04-collective-traffic",
                 "e05-collective-offload")
        guide = (topic / "README.md").read_text(encoding="utf-8")
        for i, slug in enumerate(slugs):
            self.assertIn(f"]({slug}.md)", guide)
            body = (topic / f"{slug}.md").read_text(encoding="utf-8")
            for neighbor in (i - 1, i + 1):
                if 0 <= neighbor < len(slugs):
                    self.assertIn(f"]({slugs[neighbor]}.md)", body)

    def test_identity_mixing_counterexample(self):
        self.assertEqual(100 + 10 + 1000, 1110)
        self.assertEqual(100 + 10 + 1, 111)
        self.assertEqual(1000 + 2000 + 3000, 6000)

    def test_single_slot_reachable_wait_cycle(self):
        completed, trace = replay(1)
        entries, inputs, upstream = trace[6]
        self.assertEqual(entries, {"A": (110, frozenset({"T7", "T6"}))})
        self.assertEqual(inputs["T2"], ("B", 1000))
        self.assertEqual(upstream["T2"], (("A", 1),))
        self.assertFalse(completed)
        # Even if B's remaining contributions arrive, no entry becomes free.
        self.assertEqual(trace[12][0], entries)

    def test_two_slots_enable_specific_trace(self):
        completed, trace = replay(2)
        self.assertEqual(trace[6][0]["B"], (1000, frozenset({"T2"})))
        self.assertIsNone(trace[6][1]["T2"])
        self.assertEqual(trace[7][1]["T2"], ("A", 1))
        self.assertEqual(trace[8][0]["A"], (111, frozenset(MEMBERS)))
        self.assertEqual(trace[10][0]["B"][0], 3000)
        self.assertEqual(trace[12][0]["B"], (6000, frozenset(MEMBERS)))
        self.assertEqual(completed, {"A": 8, "B": 12})

    def test_single_slot_source_admission(self):
        completed, trace = replay(1, only_a=True)
        self.assertEqual(trace[6][1]["T2"], ("A", 1))
        self.assertEqual(completed, {"A": 7})
        self.assertEqual(trace[7][0]["A"], (111, frozenset(MEMBERS)))
        # Arithmetic completion alone has not made the context reusable.
        self.assertEqual(len(trace[12][0]), 1)

    def test_reservation_order_counterexample(self):
        owners = {"R2": None, "R1": None}

        def reserve_unordered(job, resource):
            if owners[resource] is not None:
                return False
            owners[resource] = job
            return True

        self.assertTrue(reserve_unordered("A", "R2"))
        self.assertTrue(reserve_unordered("B", "R1"))
        self.assertFalse(reserve_unordered("A", "R1"))
        self.assertFalse(reserve_unordered("B", "R2"))
        # A waits for R1 (B), B waits for R2 (A).
        waits = {"A": owners["R1"], "B": owners["R2"]}
        self.assertEqual(waits, {"A": "B", "B": "A"})

        ordered = {"R2": None, "R1": None}

        def reserve(job, resource):
            if resource == "R1" and ordered["R2"] != job:
                return False
            if ordered[resource] is not None:
                return False
            ordered[resource] = job
            return True

        self.assertTrue(reserve("A", "R2"))
        self.assertFalse(reserve("B", "R2"))
        self.assertFalse(reserve("B", "R1"))
        self.assertTrue(reserve("A", "R1"))
        ordered = {"R2": None, "R1": None}  # A completed and safely retired.
        self.assertTrue(reserve("B", "R2"))
        self.assertTrue(reserve("B", "R1"))

    def test_stale_commit_and_release_cannot_modify_new_generation(self):
        slot = ContextSlot()
        old, new = ("A", 7, 0), ("A", 8, 0)
        self.assertTrue(slot.reserve(old))
        self.assertTrue(slot.commit(old, "T7", 100))
        self.assertTrue(slot.abort(old))
        self.assertFalse(slot.commit(old, "T6", 10))
        self.assertFalse(slot.retire(old, safe=False))
        self.assertFalse(slot.reserve(new))
        self.assertTrue(slot.retire(old, safe=True))
        self.assertTrue(slot.reserve(new))
        self.assertTrue(slot.commit(new, "T2", 1))
        self.assertFalse(slot.commit(old, "T6", 10))
        self.assertFalse(slot.retire(old, safe=True))
        self.assertEqual(slot.sum, 1)
        self.assertEqual(slot.owner, new)
        self.assertTrue(slot.commit(new, "T6", 10))
        self.assertTrue(slot.commit(new, "T7", 100))
        self.assertEqual(slot.state, "FINAL")
        self.assertEqual(slot.sum, 111)
        self.assertFalse(slot.reserve(("B", 1, 0)))
        self.assertFalse(slot.retire(new, safe=True))
        self.assertTrue(slot.handoff(new))
        self.assertFalse(slot.retire(old, safe=True))
        self.assertFalse(slot.retire(new, safe=False))
        self.assertTrue(slot.retire(new, safe=True))
        self.assertFalse(slot.retire(new, safe=True))
        self.assertTrue(slot.reserve(("B", 1, 0)))

    def test_float32_order(self):
        def f32(x):
            return struct.unpack("f", struct.pack("f", x))[0]

        a, b, c = map(f32, (100000000, -100000000, 1))
        self.assertEqual(f32(f32(a + b) + c), 1)
        self.assertEqual(f32(f32(a + c) + b), 0)


if __name__ == "__main__":
    unittest.main()
