"""Independent checks of the RDMA endpoint teaching example and site page."""
import unittest
from xml.etree import ElementTree

import test_interconnect_v2_guides as guides


class RDMAEndpointTests(unittest.TestCase):
    def test_registration_and_copy_example(self):
        page_bytes = 4096
        mr_base, mr_bytes = 0x20000000, 8192
        slot_base, payload = mr_base + 2048, 4096
        self.assertEqual(slot_base, 0x20000800)
        self.assertEqual(slot_base + payload, 0x20001800)
        self.assertLessEqual(slot_base + payload, mr_base + mr_bytes)
        first = page_bytes - (slot_base % page_bytes)
        self.assertEqual((first, payload - first), (2048, 2048))
        self.assertEqual(2 * payload, 8192)  # two CPU intermediate copies
        self.assertEqual(2 * 2 * payload, 16384)  # each copy reads and writes

    def test_software_work_credit_example(self):
        # Counts unretired software work, not physical WQE slots.
        work = set()
        capacity = 2
        observed = [len(work)]
        for event, identifier in (("submit", "W0"), ("submit", "W1"),
                                  ("fetch", "W0"), ("retire", "W0")):
            if event == "submit":
                self.assertLess(len(work), capacity)
                work.add(identifier)
            elif event == "fetch":
                self.assertIn(identifier, work)
            else:
                work.remove(identifier)
            observed.append(len(work))
        self.assertEqual(observed, [0, 1, 2, 2, 1])

    def test_endpoint_page_and_figures(self):
        figures = ("m01-host-paths.svg", "m01-memory-registration.svg",
                   "m01-rnic-resources.svg", "m01-write-path.svg")
        for figure in figures:
            root = ElementTree.parse(
                guides.SOURCE / "13-rdma" / "assets" / figure).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        guides.InterconnectV2GuideTests().check_article(
            "13-rdma", "RDMA 与高性能网络传输",
            "m01-rdma-resources", "为什么网卡可以直接访问应用程序的内存？",
            figures, ())
