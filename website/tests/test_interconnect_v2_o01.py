"""Recompute O01 teaching examples and verify its published page."""
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROUTE = "15-platform-management"
TOPIC = guides.SOURCE / ROUTE
SLUG = "o01-board-point-to-point-control"
TITLE = "芯片怎样与电路板上的外围器件交换控制信息？"
FIGURES = (
    "o01-board-control.svg", "o01-gpio-reset-irq.svg",
    "o01-spi-clock-sampling.svg", "o01-spi-temperature-read.svg",
    "o01-controller-completion.svg", "o01-uart-sampling.svg",
)


class O01Examples(unittest.TestCase):
    def test_spi_command_and_temperature(self):
        read_bit = 1
        reg = 2
        command = (read_bit << 6) | (reg << 3)
        self.assertEqual(command, 0x50)
        self.assertEqual(f"{command:08b}", "01010000")
        code = 25 * 16
        flags = 0
        returned = (code << 3) | flags
        self.assertEqual(returned, 0x0C80)
        self.assertEqual(f"{returned:016b}", "0000110010000000")
        self.assertEqual(returned >> 3, 400)
        self.assertEqual((returned >> 3) / 16, 25)

    def test_spi_clock_budget(self):
        rate = 1_000_000
        clocks = 8 + 16
        duration_us = clocks * 1e6 / rate
        self.assertEqual(duration_us, 24)
        self.assertAlmostEqual(16 / duration_us, 2 / 3)
        self.assertEqual(1e9 / rate / 2 - 80, 420)

    def test_uart_data_and_time(self):
        bits = [(0x53 >> i) & 1 for i in range(8)]
        self.assertEqual(bits, [1, 1, 0, 0, 1, 0, 1, 0])
        frame = [0] + bits + [1]
        self.assertEqual(len(frame), 10)
        self.assertEqual(sum(bit << i for i, bit in enumerate(bits)), 0x53)
        bit_us = 1e6 / 115200
        self.assertAlmostEqual(10 * bit_us, 86.81, places=2)
        self.assertAlmostEqual(9.5 * .02 * bit_us, 1.65, places=2)
        self.assertEqual(115200 * 8 // 10, 92160)
        self.assertEqual(115200 // 10, 11520)

    def test_source_guide_and_figures(self):
        source = (TOPIC / f"{SLUG}.md").read_text(encoding="utf-8")
        guide = (TOPIC / "README.md").read_text(encoding="utf-8")
        self.assertTrue(source.startswith("# " + TITLE + "\n"))
        self.assertIn(f"]({SLUG}.md)", guide)
        self.assertRegex(guide, r"(?m)^\| O01 \|[^\n]*已发布 \|$")
        self.assertNotRegex(source, r"\b[ABCDEFGHIJKLMNOPQR]\d{2}\b")
        for name in FIGURES:
            self.assertIn(f"(assets/{name})", source)
            svg = ET.parse(TOPIC / "assets" / name).getroot()
            self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertTrue(svg.attrib.get("viewBox"))
        for token in ("0x50", "0x0C80", "25 °C", "24 µs", "420 ns", "86.81 µs", "92160"):
            self.assertIn(token, source)

    def test_public_page_navigation_search_and_links(self):
        neighbors = [p.stem for p in TOPIC.glob("o02-*.md")]
        guides.InterconnectV2GuideTests().check_article(
            ROUTE, "板级外围与系统管理互连", SLUG, TITLE, FIGURES, neighbors
        )


if __name__ == "__main__":
    unittest.main()
