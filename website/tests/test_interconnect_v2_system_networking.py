"""Verify the system-networking article's public entry and its teaching example."""
import ipaddress
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides


class SystemNetworkingTests(unittest.TestCase):
    def test_host_nic_article(self):
        route = "12-system-networking"
        slug = "l01-host-nic-data-path"
        figures = (
            "l01-host-network-path.svg",
            "l01-protocol-encapsulation.svg",
            "l01-dma-queues.svg",
            "l01-completion-boundaries.svg",
        )
        guides.InterconnectV2GuideTests.check_article(
            self, route, "Ethernet 与通用系统网络", slug,
            "主机中的数据怎样进入网线，又怎样到达另一台主机？",
            figures, ("l02-ethernet-switching",),
        )
        for name in figures:
            root = ET.parse(guides.SOURCE / route / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")

    def test_example_lengths(self):
        payload = 1024
        udp = payload + 8
        ipv4 = udp + 20
        self.assertLessEqual(ipv4, 1500)
        dma = 14 + max(46, ipv4)
        mac_frame = dma + 4
        self.assertEqual((udp, ipv4, dma, mac_frame), (1032, 1052, 1066, 1070))
        self.assertLessEqual(dma, 2048)
        article = (guides.SOURCE / "12-system-networking" /
                   "l01-host-nic-data-path.md").read_text(encoding="utf-8")
        for length in (payload, udp, ipv4, dma, mac_frame, 2048):
            self.assertIn(f"{length} B", article)


    def test_ethernet_switching_article(self):
        route = "12-system-networking"
        slug = "l02-ethernet-switching"
        figures = (
            "l02-ethernet-frame.svg",
            "l02-fdb-learning.svg",
            "l02-vlan-isolation.svg",
            "l02-loop-and-tree.svg",
        )
        guides.InterconnectV2GuideTests.check_article(
            self, route, "Ethernet 与通用系统网络", slug,
            "一个以太网帧怎样到达目标网口？",
            figures, ("l01-host-nic-data-path", "l03-ip-routing"),
        )
        for name in figures:
            root = ET.parse(guides.SOURCE / route / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")

    def test_ethernet_lengths(self):
        # Classic untagged Ethernet; IPv4 without options, UDP.
        def frame_bytes(payload):
            ip_bytes = 20 + 8 + payload
            return 14 + max(46, ip_bytes) + 4

        self.assertEqual(frame_bytes(1), 64)
        self.assertEqual(46 - (20 + 8 + 1), 17)
        self.assertEqual(frame_bytes(1472), 1518)
        mac = frame_bytes(1024)
        self.assertEqual(mac, 1070)
        self.assertEqual(mac + 4, 1074)
        self.assertEqual(mac + 8 + 12, 1090)
        self.assertAlmostEqual(mac * 8 / 1000, 8.56)
        self.assertAlmostEqual((mac + 8 + 12) * 8 / 1000, 8.72)
        self.assertEqual(mac * 2, 2140)

    def test_teaching_fdb_trace(self):
        # Allowed ordinary frames, one filtering database per VLAN.
        # Device-specific learning limits and policies are outside this model.
        fdb = {}

        def forward(vlan, ingress, src, dst, members):
            fdb[(vlan, src)] = ingress
            if (vlan, dst) in fdb:
                port = fdb[(vlan, dst)]
                return {port} & (members - {ingress})
            return members - {ingress}

        members = {1, 2, 3}
        self.assertEqual(forward(10, 1, "A", "B", members), {2, 3})
        self.assertEqual(fdb, {(10, "A"): 1})
        self.assertEqual(forward(10, 2, "B", "A", members), {1})
        self.assertEqual(fdb, {(10, "A"): 1, (10, "B"): 2})
        self.assertEqual(forward(10, 1, "A", "B", members), {2})
        # A destination learned behind the same ingress is filtered.
        fdb[(10, "B")] = 1
        self.assertEqual(forward(10, 1, "A", "B", members), set())
        # After a fresh learning epoch, VLAN 20 is not a candidate.
        fdb.clear()
        self.assertEqual(forward(10, 1, "A", "B", {1, 2}), {2})


    def test_ip_routing_article(self):
        route = "12-system-networking"
        slug = "l03-ip-routing"
        figures = (
            "l03-two-subnet-path.svg",
            "l03-arp-next-hop.svg",
            "l03-hop-reencapsulation.svg",
            "l03-longest-prefix-match.svg",
            "l03-ecmp-paths.svg",
        )
        guides.InterconnectV2GuideTests.check_article(
            self, route, "Ethernet 与通用系统网络", slug,
            "两个不同子网中的节点怎样通信？",
            figures, ("l01-host-nic-data-path", "l02-ethernet-switching", "l04-tcp-udp-transport"),
        )
        for name in figures:
            root = ET.parse(guides.SOURCE / route / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")

    def test_routing_and_neighbor_example(self):
        a = ipaddress.IPv4Interface("192.0.2.10/24")
        b = ipaddress.IPv4Interface("198.51.100.20/24")
        r_left = ipaddress.IPv4Interface("192.0.2.1/24")
        r_right = ipaddress.IPv4Interface("198.51.100.1/24")
        self.assertNotEqual(a.network, b.network)
        self.assertEqual(a.network, r_left.network)
        self.assertEqual(b.network, r_right.network)

        def lookup(dst, entries):
            matches = [(ipaddress.IPv4Network(prefix), next_hop)
                       for prefix, next_hop in entries
                       if dst in ipaddress.IPv4Network(prefix)]
            return max(matches, key=lambda row: row[0].prefixlen)[1]

        a_routes = [("192.0.2.0/24", None), ("0.0.0.0/0", r_left.ip)]
        next_hop_a = lookup(b.ip, a_routes)
        self.assertEqual(next_hop_a, r_left.ip)
        self.assertIsNone(lookup(ipaddress.IPv4Address("192.0.2.30"), a_routes))
        r_routes = [("192.0.2.0/24", r_left), ("198.51.100.0/24", r_right)]
        self.assertEqual(lookup(b.ip, r_routes), r_right)

        # Each neighbor mapping is scoped to the output interface.
        neighbor = {(a, r_left.ip): "02:00:00:00:01:01",
                    (r_right, b.ip): "02:00:00:00:00:0b"}
        self.assertEqual(neighbor[a, next_hop_a], "02:00:00:00:01:01")
        self.assertEqual(neighbor[r_right, b.ip], "02:00:00:00:00:0b")
        self.assertNotIn((a, b.ip), neighbor)
        ip_length = 20 + 8 + 1024
        self.assertEqual((ip_length, 14 + ip_length + 4, 64 - 1),
                         (1052, 1070, 63))

        overlap = [("198.51.100.0/24", "R2"),
                   ("198.51.100.0/25", "R3"), ("0.0.0.0/0", "R4")]
        self.assertEqual(lookup(b.ip, overlap), "R3")
        self.assertEqual(lookup(ipaddress.IPv4Address("198.51.100.200"), overlap), "R2")
        self.assertEqual(lookup(ipaddress.IPv4Address("203.0.113.9"), overlap), "R4")


    def test_tcp_udp_transport_article(self):
        route = "12-system-networking"
        slug = "l04-tcp-udp-transport"
        figures = (
            "l04-byte-stream.svg",
            "l04-loss-retransmission.svg",
            "l04-receive-window.svg",
            "l04-two-windows.svg",
            "l04-congestion-feedback.svg",
        )
        guides.InterconnectV2GuideTests.check_article(
            self, route, "Ethernet 与通用系统网络", slug,
            "网络可能丢包，TCP 为什么还能交付连续字节流？",
            figures, ("l03-ip-routing", "l05-ethernet-switch-data-plane"),
        )
        article = (guides.SOURCE / route / (slug + ".md")).read_text(encoding="utf-8")
        self.assertIn("(l01-host-nic-data-path.md#completion)", article)
        for name in figures:
            root = ET.parse(guides.SOURCE / route / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")

    def test_tcp_sequence_and_recovery_example(self):
        # Idealized receive/ACK trace with unique sequence bytes; no wraparound.
        start, length = 1000, 1024
        segments = [(start + i * length, start + (i + 1) * length) for i in range(3)]
        self.assertEqual(segments, [(1000, 2024), (2024, 3048), (3048, 4072)])
        seen, expected = set(), start

        def receive(index):
            nonlocal expected
            seen.update(range(*segments[index]))
            while expected in seen:
                expected += 1
            return expected

        self.assertEqual(receive(0), 2024)
        # D1 is missing; D2 occupies buffer but cannot advance the cumulative ACK.
        self.assertEqual(receive(2), 2024)
        self.assertEqual(len(seen), 2048)
        self.assertEqual(receive(1), 4072)
        self.assertEqual(len(seen), 3072)
        self.assertEqual(receive(1), 4072)
        self.assertEqual(len(seen), 3072)
        self.assertEqual(length + 20 + 20 + 18, 1082)
        self.assertEqual(1500 - 20 - 20, 1460)
        self.assertEqual(14 + max(46, 20 + 20) + 4, 64)
        self.assertEqual(1536 * 2, length * 3)

    def test_tcp_window_example(self):
        # Idealized advertised window with no out-of-order bytes at snapshots.
        capacity = 4096
        snapshots = [(1000, 0), (4072, 3072), (4072, 1024)]
        windows = [(ack, capacity - queued, ack + capacity - queued)
                   for ack, queued in snapshots]
        self.assertEqual(windows,
                         [(1000, 4096, 5096), (4072, 1024, 5096), (4072, 3072, 7144)])
        credit = lambda rwnd, cwnd, flight: max(0, min(rwnd, cwnd) - flight)
        self.assertEqual(credit(4096, 2048, 1024), 1024)
        self.assertEqual(credit(1024, 4096, 1024), 0)
        self.assertAlmostEqual(2048 / 100e-6 / 1e6, 20.48)


    def test_ethernet_switch_asic_article(self):
        route = "12-system-networking"
        slug = "l05-ethernet-switch-data-plane"
        figures = (
            "l05-switch-pipeline.svg",
            "l05-forwarding-lookup.svg",
            "l05-buffer-queues.svg",
            "l05-cut-through.svg",
            "l05-incast-queue.svg",
            "l05-ecn-feedback.svg",
        )
        guides.InterconnectV2GuideTests.check_article(
            self, route, "Ethernet 与通用系统网络", slug,
            "网络交换芯片怎样同时处理来自多个端口的报文？",
            figures, ("l04-tcp-udp-transport",),
        )
        for name in figures:
            root = ET.parse(guides.SOURCE / route / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")

    def test_switch_packet_rate_example(self):
        rate = 100e9
        small = rate / (8 * (64 + 20)) / 1e6
        large = rate / (8 * (1082 + 20)) / 1e6
        self.assertAlmostEqual(small, 148.81, places=2)
        self.assertAlmostEqual(large, 11.34, places=2)
        self.assertAlmostEqual(4 * small, 595.24, places=2)
        self.assertAlmostEqual(4 * large, 45.37, places=2)
        self.assertAlmostEqual(small / large, 13.12, places=2)
        self.assertAlmostEqual((1082 + 20) * 8 / rate * 1e9, 88.16)

    def test_incast_queue_and_marking_example(self):
        # Wait slots exclude the frame being serviced. At each edge,
        # release the old service, prefer waiting work, then admit A/D/E.
        def simulate(capacity):
            waiting = []
            active = None
            started, finished = {}, {}
            dropped, marked = set(), set()
            states = []
            arrival = {}
            offered = 0
            for edge in range(7):
                if active is not None:
                    finished[active] = edge
                active = None
                if waiting:
                    active = waiting.pop(0)
                    started[active] = edge
                if edge < 2:
                    for source in "ade":
                        frame = f"{source}{edge}"
                        offered += 1
                        arrival[frame] = edge
                        if active is None:
                            active = frame
                            started[active] = edge
                        elif len(waiting) < capacity:
                            waiting.append(frame)
                            if len(waiting) >= 2:  # all offered packets ECT in model
                                marked.add(frame)
                        else:
                            dropped.add(frame)
                self.assertEqual(offered, len(finished) + (active is not None)
                                 + len(waiting) + len(dropped))
                self.assertLessEqual(len(waiting), capacity)
                states.append((active, tuple(waiting)))
            wait = max(started[f] - arrival[f] for f in finished)
            sojourn = max(finished[f] - arrival[f] for f in finished)
            return states, dropped, marked, max(finished.values()), wait, sojourn

        two = simulate(2)
        four = simulate(4)
        self.assertEqual(two[0],
                         [("a0", ("d0", "e0")), ("d0", ("e0", "a1")), ("e0", ("a1",)),
                          ("a1", ()), (None, ()), (None, ()), (None, ())])
        self.assertEqual(four[0],
                         [("a0", ("d0", "e0")), ("d0", ("e0", "a1", "d1", "e1")),
                          ("e0", ("a1", "d1", "e1")), ("a1", ("d1", "e1")),
                          ("d1", ("e1",)), ("e1", ()), (None, ())])
        self.assertEqual(two[1:], ({"d1", "e1"}, {"e0", "a1"}, 4, 2, 3))
        self.assertEqual(four[1:], (set(), {"e0", "a1", "d1", "e1"}, 6, 4, 5))
        self.assertAlmostEqual(two[-2] * 88.16, 176.32)
        self.assertAlmostEqual(four[-2] * 88.16, 352.64)
        self.assertAlmostEqual(two[-1] * 88.16, 264.48)
        self.assertAlmostEqual(four[-1] * 88.16, 440.80)


if __name__ == "__main__":
    unittest.main()
