"""Check the link-lifecycle article and its teaching recovery invariants."""
import unittest

import test_interconnect_v2_guides as guides


class D03ArticleTests(unittest.TestCase):
    def test_link_lifecycle_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self, "04-link-reliability", "链路可靠传输",
            "d03-link-lifecycle", "链路重置或降级时，在途事务怎么办？",
            ("link-failure-ambiguity.svg", "link-ready-and-recovery.svg",
             "link-session-stale-feedback.svg", "link-transaction-uncertainty.svg"),
            ("d01-framing-and-error-detection", "d02-ack-replay"),
        )
        previous = (guides.SITE / "interconnect-v2/04-link-reliability/"
                    "d02-ack-replay/index.html").read_text(encoding="utf-8")
        self.assertIn("../d03-link-lifecycle/", guides.GuideContent(previous).links)

    def test_preserved_session_credit_and_deduplication(self):
        # R1's base=1,next=3 and replay entries {1,2} in both histories.
        # U, I, H, Q, K are the five credit states established in D02.
        U, I, H, Q, K = range(5)

        for expected, state, accepted, final in (
            (1, [0, 0, 2, 0, 0], [0], [0, 0, 0, 2, 0]),
            (2, [0, 0, 1, 0, 1], [0, 1], [1, 0, 0, 1, 0]),
        ):
            with self.subTest(receiver_expected=expected):
                replay = [1, 2]
                self.assertEqual(sum(state), 2)

                def move(src, dst):
                    self.assertGreater(state[src], 0)
                    state[src] -= 1
                    state[dst] += 1
                    self.assertEqual(sum(state), 2)

                # Reconcile the F1 credit exactly once in history B.
                if state[K]:
                    move(K, U)
                for seq in replay:
                    if seq < expected:  # already accepted, no new credit
                        continue
                    self.assertEqual(seq, expected)
                    move(H, I)
                    move(I, Q)
                    accepted.append(seq)
                    expected += 1
                self.assertEqual(accepted, [0, 1, 2])
                self.assertEqual(expected, 3)
                replay.clear()  # cumulative ACK(3) reaches R1
                self.assertEqual(state, final)
                self.assertEqual(replay, [])

    def test_epoch_boundary_counterexamples(self):
        # New session: sequence numbers alone make an old ACK(2) look valid.
        base, next_seq = 0, 2
        old_ack = 2
        self.assertTrue(base <= old_ack <= next_seq)
        new_replay = [0, 1]
        wrongly_released = [seq for seq in new_replay if seq < old_ack]
        self.assertEqual(wrongly_released, [0, 1])

        # Hypothetical generation check: the old feedback cannot advance
        # the new state even when its sequence number is in range.
        old_epoch, new_epoch = 0, 1
        if old_epoch == new_epoch and base <= old_ack <= next_seq:
            new_replay = [seq for seq in new_replay if seq >= old_ack]
        self.assertEqual(new_replay, [0, 1])

        # The two counterexamples are independent. A stale credit would
        # also violate the actual two-slot capacity (U=0,I=2 before it).
        current = [0, 2, 0, 0, 0]
        self.assertEqual(sum(current), 2)
        wrongly_updated = current.copy()
        wrongly_updated[0] += 1
        self.assertEqual(sum(wrongly_updated), 3)

    def test_unknown_atomic_result(self):
        # The first attempt was either never executed or executed once.
        # Both experiments have no success response at the requester.
        first_results = (42, 43)
        self.assertEqual(tuple(x + 1 for x in first_results), (43, 44))


if __name__ == "__main__":
    unittest.main()
