"""Independently enumerate L05's teaching workload and design comparison."""

from collections import Counter
from fractions import Fraction
import unittest


# Candidate: weight allocation (B), external service (B/ns),
# background power (E/ns), abstract cost score.
CANDIDATES = {
    "A": (4, 1, Fraction(1), 1),
    "B": (8, 1, Fraction(5, 4), 2),
    "C": (4, 2, Fraction(3, 2), 3),
    "D": (4, 4, Fraction(2), 5),
    "E": (16, 1, Fraction(3, 2), 3),
}


def enumerate_schedule(weight_capacity, bandwidth, weight_write_bandwidth=4):
    """Record each phase in the serial schedule; residency persists across batches."""
    resident_columns = set()
    events = []
    traffic = Counter()
    for batch in range(4):
        events.append((batch, "load X", Fraction(8, bandwidth)))
        traffic["X external read"] += 8
        for column in range(2):
            if column not in resident_columns:
                if len(resident_columns) * 4 == weight_capacity:
                    resident_columns.clear()
                resident_columns.add(column)
                traffic["W external read"] += 4
                traffic["W SRAM write"] += 4
                rate = min(bandwidth, weight_write_bandwidth)
                events.append((batch, "load W", Fraction(4, rate)))
            # Two PEs update their respective outputs with four MAC each,
            # consuming one broadcasted W value at every step.
            for _ in range(4):
                traffic["MAC"] += 2
                traffic["W SRAM read"] += 1
                events.append((batch, "compute", Fraction(1)))
        events.append((batch, "store Y", Fraction(8, bandwidth)))
        traffic["Y external write"] += 8
    return events, traffic


def dominates(a, b):
    """All objectives minimized; at least one must be strictly improved."""
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def frontier(points):
    return {
        name for name, point in points.items()
        if not any(dominates(other, point) for other in points.values())
    }


class StorageV2L05Tests(unittest.TestCase):
    def test_workload_and_residency_traffic(self):
        for capacity, weight_bytes in ((4, 32), (8, 8), (16, 8)):
            with self.subTest(weight_capacity=capacity):
                _, traffic = enumerate_schedule(capacity, 1)
                self.assertEqual(traffic, {
                    "X external read": 32,
                    "W external read": weight_bytes,
                    "Y external write": 32,
                    "W SRAM write": weight_bytes,
                    "W SRAM read": 32,
                    "MAC": 64,
                })
        # Four distinct 8 B X inputs and 8 B Y outputs and one shared 8 B W.
        self.assertEqual(4 * 8 + 4 * 8 + 8, 72)
        self.assertEqual(Fraction(96 - 72, 96), Fraction(1, 4))

    def test_serial_phase_times(self):
        expected = {
            "A": (96, 32, 128), "B": (72, 32, 104),
            "C": (48, 32, 80), "D": (24, 32, 56),
            "E": (72, 32, 104),
        }
        for name, (capacity, bandwidth, _, _) in CANDIDATES.items():
            with self.subTest(candidate=name):
                events, _ = enumerate_schedule(capacity, bandwidth)
                totals = Counter()
                for _, phase, duration in events:
                    totals[phase] += duration
                transfer = totals["load X"] + totals["load W"] + totals["store Y"]
                self.assertEqual((transfer, totals["compute"], sum(totals.values())), expected[name])

        combined, _ = enumerate_schedule(8, 2)
        self.assertEqual(sum(duration for _, _, duration in combined), 68)

    def test_narrow_weight_write_path_and_shared_port(self):
        events, traffic = enumerate_schedule(4, 4, weight_write_bandwidth=1)
        totals = Counter()
        for _, phase, duration in events:
            totals[phase] += duration
        self.assertEqual(totals["load X"] + totals["store Y"], 16)
        self.assertEqual(totals["load W"], 32)
        self.assertEqual(totals["compute"], 32)
        self.assertEqual(sum(totals.values()), 80)
        self.assertEqual(traffic["W SRAM read"] + traffic["W SRAM write"], 64)
        _, retained = enumerate_schedule(8, 4, weight_write_bandwidth=1)
        self.assertEqual(retained["W SRAM read"] + retained["W SRAM write"], 40)

    def test_energy_power_and_pareto_filter(self):
        expected = {
            "A": (128, 640), "B": (104, 522), "C": (80, 632),
            "D": (56, 624), "E": (104, 548),
        }
        points = {}
        mean_power = {}
        for name, (capacity, bandwidth, background, cost) in CANDIDATES.items():
            with self.subTest(candidate=name):
                events, traffic = enumerate_schedule(capacity, bandwidth)
                time = sum(duration for _, _, duration in events)
                external = sum(value for key, value in traffic.items() if "external" in key)
                shared = traffic["W SRAM read"] + traffic["W SRAM write"]
                energy = external * 4 + shared + 64 + background * time
                self.assertEqual((time, energy), expected[name])
                points[name] = (time, energy, cost)
                mean_power[name] = energy / time
        self.assertEqual(mean_power["A"], 5)
        self.assertEqual(mean_power["B"], Fraction(522, 104))
        self.assertEqual(mean_power["C"], Fraction(79, 10))
        self.assertEqual(mean_power["D"], Fraction(624, 56))
        self.assertEqual(mean_power["E"], Fraction(548, 104))
        # D with a different teaching background-power assumption.
        new_d_energy = 96 * 4 + 64 + 64 + Fraction(43, 20) * 56
        self.assertEqual(new_d_energy, Fraction(3162, 5))
        self.assertGreater(new_d_energy, points["C"][1])
        feasible = {name: point for name, point in points.items() if point[0] <= 110}
        self.assertEqual(frontier(feasible), {"B", "C", "D"})
        self.assertTrue(dominates(points["B"], points["E"]))
        self.assertEqual(frontier({
            name: point for name, point in feasible.items() if mean_power[name] <= 8
        }), {"B", "C"})

    def test_weight_only_token_bandwidth(self):
        weight_per_token_gb = Fraction(8, 8)  # eight output tokens share 8 GB
        required_gb_s = weight_per_token_gb * 100
        ddr5_channel_gb_s = Fraction(4800 * 64, 8 * 1000)  # MT/s, bits, decimal GB/s
        self.assertEqual(required_gb_s, 100)
        self.assertEqual(ddr5_channel_gb_s, Fraction(192, 5))
        self.assertLess(2 * ddr5_channel_gb_s, required_gb_s)


if __name__ == "__main__":
    unittest.main()
