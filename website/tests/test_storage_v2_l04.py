"""Recompute the synthetic calibration and held-out observations in L04."""

from fractions import Fraction
import unittest

from website.tests import test_storage_v2_l03 as l03


class StorageV2L04Tests(unittest.TestCase):
    def setUp(self):
        self.simulate = l03.StorageV2L03Tests().simulate

    def test_batch_endpoint_does_not_identify_latency(self):
        times, _ = self.simulate(l03.TRACE, 2, 4, event_driven=True)
        initial = [times[r][2] for r, _, _ in l03.TRACE]
        reference = [2, 3, 4, 5]
        self.assertEqual(initial, [2, 2, 3, 3])
        self.assertEqual([a - p for a, p in zip(reference, initial)], [0, 1, 1, 2])
        self.assertEqual(Fraction(max(reference) - max(initial), max(reference)), Fraction(2, 5))

        # Fitting only the last response by adding two ns to every response
        # matches the batch endpoint but still misses three request timings.
        shifted = [t + 2 for t in initial]
        self.assertEqual(shifted, [4, 4, 5, 5])
        self.assertEqual(max(shifted), max(reference))
        self.assertEqual(sum(p != a for p, a in zip(shifted, reference)), 3)

    def test_calibration_probes_isolate_return_service(self):
        cases = (
            ([("A", 0, 0)], [(0, 2, 2)], [(0, 2, 2)]),
            ([("A", 0, 0), ("C", 16, 0)], [(0, 2, 2), (1, 3, 3)], [(0, 2, 2), (1, 3, 3)]),
            ([("A", 0, 0), ("B", 4, 0)], [(0, 2, 2), (0, 2, 2)], [(0, 2, 2), (0, 2, 3)]),
        )
        for trace, original, reference in cases:
            with self.subTest(trace=trace):
                times, _ = self.simulate(trace, 2, 4, event_driven=True)
                self.assertEqual([times[r] for r, _, _ in trace], original)
                times, _ = self.simulate(trace, 1, 2, event_driven=True)
                self.assertEqual([times[r] for r, _, _ in trace], reference)

    def test_same_deliveries_different_tracking_usage(self):
        reference_deliveries = [2, 3, 4, 5]
        for capacity, expected in ((4, [2, 4, 3, 2, 1, 0]), (2, [2, 2, 2, 2, 1, 0])):
            with self.subTest(tracking_capacity=capacity):
                times, history = self.simulate(l03.TRACE, 1, capacity, event_driven=False)
                self.assertEqual([times[r][2] for r, _, _ in l03.TRACE], reference_deliveries)
                self.assertEqual([row[-1] for row in history], expected)
                area = sum(row[-1] for row in history[:-1])
                self.assertEqual(area, sum(delivery - admission for admission, _, delivery in times.values()))
                self.assertEqual(Fraction(area, 5), Fraction(12 if capacity == 4 else 9, 5))
        self.assertEqual(Fraction(16, max(reference_deliveries)), Fraction(16, 5))  # B/ns

    def test_tracking_capacity_sensitivity(self):
        for capacity, expected_batch_time in ((1, 8), (2, 5), (4, 5)):
            with self.subTest(tracking_capacity=capacity):
                times, _ = self.simulate(l03.TRACE, 1, capacity, event_driven=True)
                self.assertEqual(max(t[2] for t in times.values()), expected_batch_time)

    def test_held_out_address_assignment_and_per_request_errors(self):
        trace = [("A", 0, 0), ("B", 4, 0), ("C", 20, 0), ("D", 16, 0)]
        reference = [(0, 2, 2), (0, 2, 3), (3, 5, 5), (2, 4, 4)]
        calibrated, _ = self.simulate(trace, 1, 2, event_driven=True)
        self.assertEqual([calibrated[r] for r, _, _ in trace], reference)

        enough_tracking, _ = self.simulate(trace, 1, 4, event_driven=True)
        predictions = [enough_tracking[r] for r, _, _ in trace]
        self.assertEqual(predictions, [(0, 2, 2), (0, 2, 3), (1, 3, 4), (1, 3, 5)])
        self.assertEqual(max(t[2] for t in reference), max(t[2] for t in predictions))
        errors = [a[2] - p[2] for p, a in zip(predictions, reference)]
        self.assertEqual(errors, [0, 0, 1, -1])
        self.assertEqual(Fraction(sum(errors), len(errors)), 0)
        self.assertEqual(Fraction(sum(map(abs, errors)), len(errors)), Fraction(1, 2))


if __name__ == "__main__":
    unittest.main()
