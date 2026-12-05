"""Verify the system-networking article's public entry and its teaching example."""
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
            figures, ("l01-host-nic-data-path",),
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


if __name__ == "__main__":
    unittest.main()
