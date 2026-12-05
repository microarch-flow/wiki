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
            figures, (),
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


if __name__ == "__main__":
    unittest.main()
