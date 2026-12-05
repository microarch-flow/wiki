"""GPUDirect RDMA path and buffer-lifetime teaching model."""
import unittest
from xml.etree import ElementTree

import test_interconnect_v2_guides as guides


class GPUDirectPathTests(unittest.TestCase):
    def test_one_and_two_host_payload_work(self):
        payload = 4 * 1024
        staged_receive_hops = [("NIC", "switch"), ("switch", "root"),
                               ("root", "switch"), ("switch", "GPU")]
        direct_receive_hops = [("NIC", "switch"), ("switch", "GPU")]
        staged_send_hops = [("GPU", "switch"), ("switch", "root"),
                            ("root", "switch"), ("switch", "NIC")]
        direct_send_hops = [("GPU", "switch"), ("switch", "NIC")]
        staged_b = len(staged_receive_hops) * payload
        direct_b = len(direct_receive_hops) * payload
        self.assertEqual((staged_b, direct_b), (16 * 1024, 8 * 1024))
        self.assertEqual((len(staged_send_hops) * payload + staged_b,
                          len(direct_send_hops) * payload + direct_b),
                         (32 * 1024, 16 * 1024))
        self.assertEqual(sum(payload for e in staged_receive_hops if "root" in e), 8 * 1024)
        self.assertEqual(sum(payload for e in direct_receive_hops if "root" in e), 0)
        self.assertEqual(payload * 2 * 2, 16 * 1024)  # two tmp write/read pairs

    def test_logical_mr_and_independent_transport_granularity(self):
        base, region_size = 0x20000000, 8192
        offset, length = 2048, 4096
        self.assertEqual(base + offset, 0x20000800)
        self.assertLessEqual(offset + length, region_size)
        # Example assumes 128B PCIe payload; not a GPU page size or wire guarantee.
        self.assertEqual(1024 // 128, 8)
        self.assertEqual(length // 128, 32)

    def test_slot_lifetime_separate_from_source(self):
        # The source and destination application-level ownership are independent.
        src_reusable, slot_available = False, False
        notification, visible, consumer_done = False, False, False
        src_reusable = True  # local successful completion, other users finished
        self.assertEqual((src_reusable, slot_available), (True, False))
        notification = True  # B matching receive completion, not GPU visibility
        self.assertFalse(visible)
        visible = True  # platform-specific ordering/visibility contract
        self.assertTrue(notification and visible)
        self.assertFalse(slot_available)
        consumer_done = True
        slot_available = consumer_done  # application return protocol succeeds
        self.assertTrue(slot_available)

    def test_article_navigation_and_figures(self):
        figures = ("m05-staged-vs-direct.svg", "m05-peer-address-mapping.svg",
                   "m05-p2p-topologies.svg", "m05-gpu-consumer-timeline.svg",
                   "m05-gpu-source-read.svg")
        for name in figures:
            root = ElementTree.parse(
                guides.SOURCE / "13-rdma" / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        guides.InterconnectV2GuideTests().check_article(
            "13-rdma", "RDMA 与高性能网络传输",
            "m05-gpu-direct-rdma", "网卡怎样直接访问加速器中的内存？",
            figures, ("m04-roce-congestion",))


if __name__ == "__main__":
    unittest.main()
