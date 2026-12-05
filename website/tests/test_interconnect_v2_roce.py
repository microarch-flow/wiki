"""RoCE framing and PFC/ECN idealized queue examples; not device settings."""
import unittest
from xml.etree import ElementTree

import test_interconnect_v2_guides as guides


class RoCECongestionTests(unittest.TestCase):
    def test_encapsulation_and_mtu(self):
        # No VLAN, no optional IP fields, RDMA 1 KiB per data packet.
        payload = 1024
        headers = {"ib": 8, "v1": 14 + 40, "v2_ipv4": 14 + 20 + 8,
                   "v2_ipv6": 14 + 40 + 8}
        checks = {
            "ib": (1066, 1050, 4216, 12648),
            "v1": (1114, 1098, 4408, 13224),
            "v2_ipv4": (1102, 1086, 4360, 13080),
            "v2_ipv6": (1122, 1106, 4440, 13320),
        }
        for name, header in headers.items():
            with self.subTest(format=name):
                trailer = 4 + (2 if name == "ib" else 4)
                other = header + 12 + payload + trailer
                first = other + 16
                total = first + 3 * other
                self.assertEqual((first, other, total, total * 3), checks[name])
        self.assertEqual(checks["v1"][0] - 14 - 4, 1096)
        self.assertEqual(checks["v2_ipv4"][0] - 14 - 4, 1084)
        self.assertLessEqual(1096, 1500)

    def test_pause_time_and_headroom(self):
        per_link_B_us = 100_000_000_000 / 8 / 1_000_000
        self.assertEqual(per_link_B_us, 12_500)
        self.assertAlmostEqual(512 / 100e9 * 1e9, 5.12)
        self.assertAlmostEqual(1000 * 512 / 100e9 * 1e6, 5.12)
        capacity, xoff, xon = 50_000, 37_500, 25_000
        self.assertEqual(capacity - xoff, per_link_B_us * 1)
        service = per_link_B_us / 2
        self.assertEqual(xoff + per_link_B_us - service, 43_750)
        self.assertEqual((43_750 - xon) / service, 3)

    def test_two_independent_fluid_queue_paths(self):
        # Equal service and no other arrivals. All rates use the same byte basis.
        initial_net = (2 * 100 - 100) * 125
        early_net = (2 * 40 - 100) * 125
        late_net_after_stop = -100 * 125
        self.assertEqual(initial_net, 12_500)
        self.assertEqual(early_net, -2_500)
        def early(t):
            return max(0, initial_net * min(t, 5) + early_net * max(0, t - 5))
        def late(t):
            self.assertLessEqual(t, 10)
            return initial_net * min(t, 7) + late_net_after_stop * max(0, t - 7)
        times = (2, 5, 6, 7, 10, 30)
        self.assertEqual([early(t) for t in times], [25_000, 62_500, 60_000, 57_500, 50_000, 0])
        self.assertEqual([late(t) for t in times[:-1]], [25_000, 62_500, 75_000, 87_500, 50_000])
        self.assertEqual(late(6) / 2, 37_500)
        self.assertEqual(late(10) / 2, 25_000)

    def test_original_rate_reduction_and_recovery_example(self):
        for alpha, expected in [(1, 50), (0.5, 75)]:
            self.assertEqual(100 * (1 - alpha / 2), expected)
        self.assertEqual((100 + 50) / 2, 75)
        self.assertEqual(2 * 50 - 100, 0)

    def test_article_navigation_and_figures(self):
        figures = ("m04-roce-encapsulation.svg", "m04-roce-routing.svg",
                   "m04-pfc-headroom.svg", "m04-ecn-cnp-loop.svg",
                   "m04-congestion-timeline.svg")
        for name in figures:
            root = ElementTree.parse(
                guides.SOURCE / "13-rdma" / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        guides.InterconnectV2GuideTests().check_article(
            "13-rdma", "RDMA 与高性能网络传输",
            "m04-roce-congestion", "RDMA 怎样运行在以太网上，遇到拥塞怎么办？",
            figures, ("m03-infiniband-fabric",))


if __name__ == "__main__":
    unittest.main()
