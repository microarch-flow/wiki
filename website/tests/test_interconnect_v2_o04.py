"""Recompute O04 management examples and verify topic closure and page."""
import unittest
import re
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROUTE = "15-platform-management"
TOPIC = guides.SOURCE / ROUTE
SLUG = "o04-platform-management-messages"
TITLE = "管理控制器怎样发现、监控和管理远端组件？"
FIGURES = (
    "o04-management-layers.svg", "o04-endpoint-addressing.svg",
    "o04-mctp-request-response.svg", "o04-mctp-fragmentation.svg",
    "o04-pldm-sensor.svg", "o04-spdm-trust.svg",
)
SLUGS = (
    "o01-board-point-to-point-control", "o02-board-shared-control-bus",
    "o03-board-bring-up", SLUG,
)


class O04Examples(unittest.TestCase):
    def test_address_scopes(self):
        addresses = {8: 0x20, 9: 0x30, 10: 0x31}
        self.assertEqual(len(set(addresses.values())), 3)
        self.assertEqual(addresses[9] << 1, 0x60)
        self.assertEqual(addresses[8] << 1, 0x40)
        self.assertEqual((addresses[8] << 1) | 1, 0x41)
        self.assertEqual((addresses[9] << 1) | 1, 0x61)
        sensor_addresses = {("local-H", 0x48): "T", ("local-H2", 0x48): "T2"}
        self.assertEqual(len(sensor_addresses), 2)
        self.assertEqual(len({address for _, address in sensor_addresses}), 1)

    def test_fragmentation(self):
        message = bytes(range(100))  # includes message-type byte
        unit = 64
        packets = [message[i:i+unit] for i in range(0,len(message),unit)]
        self.assertEqual([len(p) for p in packets],[64,36])
        self.assertEqual(b"".join(packets),message)
        self.assertEqual(sum(4+len(p) for p in packets),108)
        seq = [(0+i)%4 for i in range(len(packets))]
        self.assertEqual(seq,[0,1])
        self.assertEqual([(int(i==0),int(i==len(packets)-1))
                          for i in range(len(packets))],[(1,0),(0,1)])

    def test_pdr_and_read_size(self):
        temperature = 0x0C80 / 128
        self.assertEqual(temperature,25)
        raw_reading = int(temperature * 100)
        self.assertEqual(raw_reading,2500)
        self.assertEqual(raw_reading.to_bytes(2, "little", signed=True), bytes([0xC4,0x09]))
        self.assertTrue(-32768 <= raw_reading <= 32767)
        self.assertAlmostEqual((raw_reading * 1 + 0) * 10**(-2),25)
        # PLDM type byte (1), header (3), command-specific payload.
        request = 1 + 3 + 2 + 1
        response = 1 + 3 + 7 + 2
        self.assertEqual((request,response),(7,13))
        self.assertEqual((5+request,5+response),(12,18))
        # Dest addr, command, count, source addr+MCTP header, PEC.
        self.assertEqual((9+request,9+response),(16,22))
        clocks = (16+22)*9
        self.assertEqual(clocks,342)
        self.assertAlmostEqual(clocks*1e6/400000,855)

    def test_source_guide_and_figures(self):
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# "+TITLE+"\n"))
        self.assertIn(f"]({SLUG}.md)",guide)
        self.assertNotRegex(source,r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})",source)
            svg = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(svg.tag,"{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        for token in ("0x60","0x40","64 B","36 B","108 B","Sensor ID 42",
                      "2500","25 °C","342","855 µs","DSP0251","Unavailable"):
            self.assertIn(token,source)

    def test_topic_closed_with_all_four_articles(self):
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        plan = (guides.ROOT / "docs/interconnect-v2-plan.md").read_text(encoding="utf-8")
        paths = sorted(p.stem for p in TOPIC.glob("o[0-9][0-9]-*.md"))
        self.assertEqual(paths,list(SLUGS))
        for i,slug in enumerate(SLUGS,1):
            self.assertRegex(guide,rf"(?m)^\| O0{i} \|[^\n]*\({slug}\.md\)[^\n]*已发布 \|$")
            self.assertRegex(plan,rf"(?m)^\| O0{i} \|[^\n]*已发布 \|$")
            source = (TOPIC / f"{slug}.md").read_text(encoding="utf-8")
            if i<len(SLUGS):
                self.assertIn(f"({SLUGS[i]}.md)",source)
            if i>1:
                self.assertIn(f"({SLUGS[i-2]}.md)",source)

    def test_public_page_navigation_search_and_links(self):
        guides.InterconnectV2GuideTests().check_article(
            ROUTE,"板级外围与系统管理互连",SLUG,TITLE,FIGURES,[SLUGS[2]]
        )


if __name__ == "__main__":
    unittest.main()
