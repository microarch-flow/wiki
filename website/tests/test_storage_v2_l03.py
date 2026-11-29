"""Recompute the four-Bank teaching model in L03, without site dependencies."""

from collections import defaultdict, deque
from random import Random
import unittest


TRACE = [("A", 0, 0), ("B", 4, 0), ("C", 16, 0), ("D", 20, 0)]


class StorageV2L03Tests(unittest.TestCase):
    def simulate(self, trace, return_capacity, tracking_capacity, *, event_driven, receiver_changes=()):
        """Independent, aligned 4 B reads. The receiver starts ready."""
        arrivals = defaultdict(list)
        for request, address, arrival in trace:
            arrivals[arrival].append((request, address // 4 % 4))
        future_arrivals = deque(sorted(arrivals))
        receiver_events = deque(sorted(receiver_changes))
        receiver_ready = True
        queues = [deque() for _ in range(4)]
        next_accept = [0] * 4
        pipeline = {}  # request -> data-ready time
        responses = {}  # request -> data-ready time, retained until delivery
        arrived = set()
        accepted = {}
        ready_at = {}
        delivered = {}
        history = []
        now = 0
        last_external_event = max([*arrivals, *(time for time, _ in receiver_changes)])
        deadline = last_external_event + 3 * len(trace) + 4  # bounded for this model

        while len(delivered) < len(trace):
            self.assertLessEqual(now, deadline)
            if future_arrivals and future_arrivals[0] == now:
                future_arrivals.popleft()
                for request, bank in sorted(arrivals[now]):
                    queues[bank].append(request)
                    arrived.add(request)

            newly_ready = tuple(sorted(r for r, time in pipeline.items() if time == now))
            for request in newly_ready:
                responses[request] = pipeline.pop(request)

            while receiver_events and receiver_events[0][0] == now:
                _, receiver_ready = receiver_events.popleft()

            # Delivery releases the tracking entry before new Bank admissions.
            sent = tuple(sorted(responses, key=lambda r: (responses[r], r))[:return_capacity]) if receiver_ready else ()
            for request in sent:
                self.assertGreaterEqual(now, responses.pop(request))
                self.assertNotIn(request, delivered)
                delivered[request] = now

            new = []
            for bank, queue in enumerate(queues):
                if (queue and now >= next_accept[bank]
                        and len(pipeline) + len(responses) < tracking_capacity):
                    request = queue.popleft()
                    self.assertNotIn(request, accepted)
                    accepted[request] = now
                    next_accept[bank] = now + 1
                    pipeline[request] = ready_at[request] = now + 2
                    new.append(request)

            waiting = tuple(r for queue in queues for r in queue)
            returned_waiting = tuple(sorted(responses, key=lambda r: (responses[r], r)))
            tracked = len(pipeline) + len(responses)
            # The states partition all arrivals, and both shared resources are bounded.
            partition = [*waiting, *pipeline, *responses, *delivered]
            self.assertEqual(set(partition), arrived)
            self.assertEqual(len(partition), len(arrived))
            self.assertLessEqual(tracked, tracking_capacity)
            self.assertLessEqual(len(sent), return_capacity)
            history.append((now, tuple(new), newly_ready, sent, waiting,
                            returned_waiting, tracked))
            if len(delivered) == len(trace):
                break

            if event_driven:
                candidates = list(pipeline.values())
                if future_arrivals:
                    candidates.append(future_arrivals[0])
                if receiver_events:
                    candidates.append(receiver_events[0][0])
                if responses and receiver_ready:
                    candidates.append(now + 1)
                if tracked < tracking_capacity:
                    candidates.extend(max(now + 1, next_accept[b])
                                      for b, queue in enumerate(queues) if queue)
                self.assertTrue(candidates, "Unfinished work without a future event")
                self.assertTrue(all(time > now for time in candidates))
                now = min(candidates)
            else:
                now += 1

        # Check final per-request timing and the acceptance interval of each Bank.
        times = {request: (accepted[request], ready_at[request], delivered[request])
                 for request, _, _ in trace}
        for request, _, arrival in trace:
            admission, ready, delivery = times[request]
            self.assertGreaterEqual(admission, arrival)
            self.assertEqual(ready - admission, 2)
            self.assertGreaterEqual(delivery, ready)
        for bank in range(4):
            admissions = sorted(accepted[r] for r, addr, _ in trace if addr // 4 % 4 == bank)
            self.assertTrue(all(b - a >= 1 for a, b in zip(admissions, admissions[1:])))
        return times, history

    def test_three_teaching_traces(self):
        cases = (
            (2, 4, [(0, 2, 2), (0, 2, 2), (1, 3, 3), (1, 3, 3)]),
            (1, 4, [(0, 2, 2), (0, 2, 3), (1, 3, 4), (1, 3, 5)]),
            (1, 2, [(0, 2, 2), (0, 2, 3), (2, 4, 4), (3, 5, 5)]),
        )
        for capacity, credits, expected in cases:
            with self.subTest(return_capacity=capacity, tracking_capacity=credits):
                for event_driven in (False, True):
                    times, _ = self.simulate(TRACE, capacity, credits,
                                             event_driven=event_driven)
                    self.assertEqual([times[r] for r, _, _ in TRACE], expected)
        self.assertEqual(sum(t[-1] for t in cases[1][2]) / 4, 3.5)
        self.assertEqual(16 / max(t[-1] for t in cases[1][2]), 3.2)

    def test_queues_and_bounded_tracking(self):
        times, history = self.simulate(TRACE, 1, 4, event_driven=True)
        self.assertEqual([(t, waiting, returning) for t, _, _, _, waiting, returning, _ in history], [
            (0, ("C", "D"), ()), (1, (), ()), (2, (), ("B",)),
            (3, (), ("C", "D")), (4, (), ("D",)), (5, (), ()),
        ])
        area = sum(row[-1] * (nxt[0] - row[0]) for row, nxt in zip(history, history[1:]))
        self.assertEqual(area, 12)
        self.assertEqual(area, sum(t[2] - t[0] for t in times.values()))
        _, limited = self.simulate(TRACE, 1, 2, event_driven=True)
        self.assertEqual(max(row[-1] for row in limited), 2)
        self.assertEqual([row[1] for row in limited], [("A", "B"), ("C",), ("D",), (), ()])

    def test_idle_jump(self):
        trace = [("A", 0, 0), ("B", 4, 100)]
        event_times, event_history = self.simulate(trace, 2, 4, event_driven=True)
        cycle_times, _ = self.simulate(trace, 2, 4, event_driven=False)
        self.assertEqual(event_times, cycle_times)
        self.assertEqual(event_times["B"], (100, 102, 102))
        self.assertEqual([row[0] for row in event_history], [0, 2, 100, 102])

    def test_receiver_state_change_wakes_blocked_response(self):
        trace = [("A", 0, 0)]
        changes = [(0, False), (5, True)]
        event_times, history = self.simulate(trace, 1, 1, event_driven=True,
                                             receiver_changes=changes)
        cycle_times, _ = self.simulate(trace, 1, 1, event_driven=False,
                                      receiver_changes=changes)
        self.assertEqual(event_times, cycle_times)
        self.assertEqual(event_times["A"], (0, 2, 5))
        self.assertEqual([row[0] for row in history], [0, 2, 5])
        with self.assertRaisesRegex(AssertionError, "Unfinished work without a future event"):
            self.simulate(trace, 1, 1, event_driven=True, receiver_changes=[(0, False)])

    def test_randomized_event_cycle_equivalence(self):
        rng = Random(20261129)
        for case in range(1000):
            trace = [(r, 4 * rng.randrange(16), rng.randrange(50))
                     for r in range(rng.randrange(1, 40))]
            return_capacity = rng.randrange(1, 5)
            tracking_capacity = rng.randrange(1, 7)
            with self.subTest(case=case):
                event_times, _ = self.simulate(trace, return_capacity, tracking_capacity,
                                               event_driven=True)
                cycle_times, _ = self.simulate(trace, return_capacity, tracking_capacity,
                                               event_driven=False)
                self.assertEqual(event_times, cycle_times)


if __name__ == "__main__":
    unittest.main()
