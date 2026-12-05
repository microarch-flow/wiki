"""Recompute the ideal P01 electrical-link teaching model, not a PHY simulation."""
from fractions import Fraction
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides

ROOT = Path(__file__).resolve().parents[2]
TOPIC = ROOT / 'series/interconnect-v2/16-electrical-links'
TITLE = '一组并行数据为什么要通过更少的线路发送？'
SLUG = 'p01-parallel-and-serial-links'
FIGURES = (
    'p01-parallel-serial.svg',
    'p01-single-ended-differential.svg',
    'p01-clock-forwarding-and-recovery.svg',
    'p01-nrz-pam4.svg',
    'p01-propagation-vs-rate.svg',
)
W0, W1 = 0xB2000000, 0xA5A5A5A5
BITS = f'{W0:032b}{W1:032b}'
WORD_HZ = 312_500_000
PS_PER_S = 10**12


class P01Examples(unittest.TestCase):
    def test_word_order_and_transition(self):
        self.assertEqual(BITS[:8], '10110010')
        self.assertEqual(BITS[8:32], '0' * 24)
        self.assertEqual(BITS[32:34], '10')
        self.assertEqual(int(BITS[:32], 2), W0)
        self.assertEqual(int(BITS[32:], 2), W1)

    def test_paths_and_serial_time(self):
        rate = 32 * WORD_HZ
        self.assertEqual(rate, 10**10)
        self.assertEqual(rate // 8, 1_250_000_000)
        for lanes, ui in [(32, 3200), (8, 800), (4, 400), (1, 100)]:
            symbols = 32 // lanes
            self.assertEqual(Fraction(PS_PER_S, rate // lanes), ui)
            self.assertEqual(symbols * ui, 3200)
        self.assertEqual(len(BITS[:8]) * 100, 800)

    def test_modulation(self):
        mapping = {'00': -3, '01': -1, '11': 1, '10': 3}
        pairs = [BITS[i:i+2] for i in range(0, 8, 2)]
        self.assertEqual(pairs, ['10', '11', '00', '10'])
        self.assertEqual([mapping[pair] for pair in pairs], [3, 1, -3, 3])
        self.assertEqual(len(pairs) * 200, 8 * 100)
        self.assertEqual(Fraction(PS_PER_S, 5_000_000_000), 200)
        self.assertEqual([int(b) * 6 - 3 for b in BITS[:8]], [3, -3, 3, 3, -3, -3, 3, -3])
        for left, right in zip(mapping, list(mapping)[1:]):
            self.assertEqual(sum(a != b for a, b in zip(left, right)), 1)
        self.assertEqual(Fraction(PS_PER_S, 32_000_000_000), Fraction(125, 4))

    def test_differential_and_propagation(self):
        p, n, interference = Fraction(6, 10), Fraction(4, 10), Fraction(1, 10)
        self.assertEqual(p-n, Fraction(2, 10))
        self.assertEqual(n-p, -Fraction(2, 10))
        self.assertEqual((p+interference)-(n+interference), p-n)
        delay = Fraction(1, 10) / (2 * 10**8) * PS_PER_S
        self.assertEqual(delay, 500)
        tx = [i*100 for i in range(8)]
        rx = [t+delay for t in tx]
        self.assertEqual(rx, list(range(500, 1300, 100)))

    def test_svg_and_paragraphs(self):
        source = (TOPIC / f'{SLUG}.md').read_text()
        for name in FIGURES:
            root = ET.parse(TOPIC / 'assets' / name).getroot()
            self.assertTrue(root.tag.endswith('svg'))
            self.assertIn(f'(assets/{name})', source)
        self.assertIn('0xB2000000', source)
        self.assertIn('0xA5A5A5A5', source)
        self.assertNotIn('P02', source)


class P01PublicPage(unittest.TestCase):
    def test_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self, '16-electrical-links', '电信号传输与高速电链路',
            SLUG, TITLE, FIGURES, ())
