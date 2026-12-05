"""Check link replay article navigation and its teaching event model."""
import unittest

import test_interconnect_v2_guides as guides


class D02ArticleTests(unittest.TestCase):
    def test_ack_replay_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self, "04-link-reliability", "链路可靠传输",
            "d02-ack-replay", "链路出错后，怎样只重发需要恢复的数据？",
            ("replay-gap-timeline.svg", "replay-timeout-ambiguity.svg",
             "replay-strategy-comparison.svg", "replay-credit-lifetimes.svg"),
            ("d01-framing-and-error-detection",),
        )
        previous = (guides.SITE / "interconnect-v2/04-link-reliability/"
                    "d01-framing-and-error-detection/index.html").read_text(encoding="utf-8")
        self.assertIn("../d02-ack-replay/", guides.GuideContent(previous).links)

    def test_gbn_gap_and_duplicate(self):
        # No wraparound, 3 source frames, W=2. CRC-invalid input never
        # advances expected. ACK(n) confirms the contiguous prefix [0,n).
        base = next_seq = expected = 0
        replay = {}
        accepted = []
        attempts = []

        def send_new():
            nonlocal next_seq
            self.assertLess(next_seq - base, 2)
            seq = next_seq
            replay[seq] = (0xB2, 0xA5, 0x3C)[seq]
            attempts.append(seq)
            next_seq += 1
            return seq

        def receive(seq, valid=True):
            nonlocal expected
            if valid and seq == expected:
                accepted.append(seq)
                expected += 1
                return ("ACK", expected)
            if valid and seq < expected:
                return ("ACK", expected)
            if not valid:
                return ("NAK", expected)
            # The same gap already has a pending NAK; drop the later frame.
            return None

        def ack(n):
            nonlocal base
            self.assertLessEqual(base, n)
            self.assertLessEqual(n, next_seq)
            for seq in range(base, n):
                del replay[seq]
            base = n

        self.assertEqual(send_new(), 0)
        self.assertEqual(send_new(), 1)
        self.assertEqual(receive(0), ("ACK", 1))
        self.assertEqual(receive(1, valid=False), ("NAK", 1))
        ack(1)
        self.assertEqual(send_new(), 2)
        self.assertIsNone(receive(2))
        self.assertEqual(list(replay), [1, 2])
        for seq in list(replay):
            attempts.append(seq)
            self.assertEqual(receive(seq), ("ACK", seq + 1))
        ack(2)
        # Assume the first ACK(3) was lost. Replaying the old frame again
        # produces feedback but must not append a second accepted frame.
        self.assertEqual(accepted, [0, 1, 2])
        self.assertEqual(attempts, [0, 1, 2, 1, 2])
        attempts.append(2)
        self.assertEqual(receive(2), ("ACK", 3))
        self.assertEqual(accepted, [0, 1, 2])
        ack(3)
        self.assertEqual((base, next_seq, expected, replay), (3, 3, 3, {}))

    def test_credit_reservation_lifecycle(self):
        # U: unused, I: in flight, H: awaiting replay, Q: occupied,
        # K: returning. ACK events change no capacity counter.
        state = [2, 0, 0, 0, 0]
        U, I, H, Q, K = range(5)

        def move(src, dst):
            self.assertGreater(state[src], 0)
            state[src] -= 1
            state[dst] += 1
            self.assertEqual(sum(state), 2)

        move(U, I)  # F0
        move(U, I)  # F1
        move(I, Q)  # F0 accepted
        self.assertEqual(state, [0, 1, 0, 1, 0])
        move(I, H)  # F1 failed
        move(Q, K)  # F0 consumed
        move(K, U)  # credit arrives
        move(U, I)  # F2
        move(I, H)  # F2 discarded
        self.assertEqual(state, [0, 0, 2, 0, 0])
        move(H, I)  # F1 replay uses existing authorization
        move(I, Q)
        move(H, I)  # F2 replay uses existing authorization
        move(I, Q)
        self.assertEqual(state, [0, 0, 0, 2, 0])

    def test_selective_repeat_wraparound_example(self):
        self.assertEqual({0, 1, 2} & {3, 0, 1}, {0, 1})
        self.assertFalse({0, 1} & {2, 3})


if __name__ == "__main__":
    unittest.main()
