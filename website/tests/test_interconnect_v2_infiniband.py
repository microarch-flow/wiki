"""Classic InfiniBand teaching-model arithmetic and published M03 page."""
import unittest
from xml.etree import ElementTree

import test_interconnect_v2_guides as guides


class InfiniBandFabricTests(unittest.TestCase):
    def test_fixed_forwarding_tables(self):
        # Switch port numbers are local, and destination LIDs are subnet IDs.
        lft = {"S1": {0x11: 1, 0x22: 3, 0x33: 2},
               "S2": {0x11: 1, 0x22: 2, 0x33: 1}}
        links = {("S1", 1): "A", ("S1", 2): "C", ("S1", 3): "S2",
                 ("S2", 1): "S1", ("S2", 2): "B"}
        def path(first, destination):
            result = [first]
            while result[-1] in lft:
                switch = result[-1]
                result.append(links[(switch, lft[switch][destination])])
            return result
        self.assertEqual(path("S1", 0x22), ["S1", "S2", "B"])
        self.assertEqual(path("S2", 0x11), ["S2", "S1", "A"])
        self.assertEqual(path("S2", 0x33), ["S2", "S1", "C"])

    def test_classic_packet_lengths(self):
        # No GRH/Immediate/pad; classic LRH, BTH, RETH on first, two CRCs.
        payload = [1024] * 4
        sizes = [8 + 12 + (16 if i == 0 else 0) + n + 4 + 2
                 for i, n in enumerate(payload)]
        self.assertEqual(sizes, [1066, 1050, 1050, 1050])
        self.assertEqual(sum(sizes), 4216)
        self.assertEqual(sum(sizes) * 3, 12648)
        self.assertEqual(sum(payload) * 3, 12288)
        blocks = [(n + 63) // 64 for n in sizes]
        self.assertEqual(blocks, [17] * 4)
        self.assertEqual(sum(blocks), 68)

    def test_cumulative_credit(self):
        sent, limit, received, occupancy = 0, 34, 0, 0
        states = [limit - sent]
        def emit():
            nonlocal sent, received, occupancy
            self.assertGreaterEqual(limit - sent, 17)
            sent += 17
            received += 17  # no loss; the example waits until reception
            occupancy += 17
            self.assertLessEqual(occupancy, 34)
            states.append(limit - sent)
        def release():
            nonlocal occupancy
            occupancy -= 17
            self.assertGreaterEqual(occupancy, 0)
            return received + 34 - occupancy
        emit()
        emit()
        advertised = release()
        states.append(limit - sent)  # receiver released, update still in flight
        self.assertEqual(advertised, 51)
        limit = advertised
        states.append(limit - sent)
        emit()
        limit = release()
        self.assertEqual(limit, 68)
        states.append(limit - sent)
        emit()
        self.assertEqual(states, [34, 17, 0, 0, 17, 0, 17, 0])
        self.assertEqual((sent, received, occupancy), (68, 68, 34))

    def test_classic_rc_missing_packet_example(self):
        expected = 0x100
        accepted = []
        # P1 initially missing, P2 out of sequence, P3 not yet sent.
        for psn in [0x100, 0x102, 0x101, 0x102, 0x103]:
            if psn == expected:
                accepted.append(psn)
                expected += 1
        self.assertEqual(accepted, list(range(0x100, 0x104)))
        self.assertEqual(expected, 0x104)
        self.assertEqual(len(accepted) * 1024, 4096)

    def test_article_navigation_and_figures(self):
        figures = ("m03-fabric-path.svg", "m03-packet-headers.svg",
                   "m03-sl-vl-mapping.svg", "m03-vl-credit.svg", "m03-rc-recovery.svg")
        for name in figures:
            root = ElementTree.parse(
                guides.SOURCE / "13-rdma" / "assets" / name).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        guides.InterconnectV2GuideTests().check_article(
            "13-rdma", "RDMA 与高性能网络传输",
            "m03-infiniband-fabric", "InfiniBand 怎样通过专用 Fabric 传输 RDMA 操作？",
            figures, ("m02-rdma-operations-completion",))


if __name__ == "__main__":
    unittest.main()
