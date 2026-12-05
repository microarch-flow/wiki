"""Recompute P03's ideal transmit schedule, driver and FFE sample model."""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_p01 as p01
import test_interconnect_v2_p02 as p02

TOPIC = p01.TOPIC
SLUG = 'p03-transmitter-and-equalization'
TITLE = '串行发送器怎样产生适合通道传输的信号？'
FIGURES = (
    'p03-serializer.svg',
    'p03-tx-clock.svg',
    'p03-differential-driver.svg',
    'p03-ffe-taps.svg',
    'p03-ffe-channel.svg',
    'p03-ffe-peak-tradeoff.svg',
)


class P03Examples(unittest.TestCase):
    def test_serializer_order_and_clock(self):
        for w in [p01.W0, p01.W1]:
            bits = f'{w:032b}'
            odd_bit_indices = bits[::2]  # [31, 29, ..., 1]
            even_bit_indices = bits[1::2]  # [30, 28, ..., 0]
            self.assertEqual(len(odd_bit_indices), 16)
            self.assertEqual(len(even_bit_indices), 16)
            self.assertEqual(''.join(a+b for a,b in zip(odd_bit_indices, even_bit_indices)), bits)
        pll = 100_000_000 * 50
        self.assertEqual(pll, 5_000_000_000)
        self.assertEqual(pll // 16, p01.WORD_HZ)
        self.assertEqual(F(p01.PS_PER_S, pll), 200)
        self.assertEqual(F(p01.PS_PER_S, pll*2), 100)
        self.assertEqual(32 * 100, 3200)
        phases = [F(p01.PS_PER_S, 2_500_000_000)*i/4 for i in range(4)]
        self.assertEqual(phases, [0,100,200,300])

    def test_differential_driver(self):
        for p,n in [(F(6,10),F(4,10)),(F(4,10),F(6,10))]:
            self.assertEqual((p+n)/2, F(1,2))
            self.assertEqual(abs(p-n), F(1,5))
            self.assertEqual(abs((p-n)/100), F(2,1000))
            self.assertEqual((p-n)**2/100, F(4,10000))
        self.assertEqual(F(6,10)-F(4,10), F(1,5))
        self.assertEqual(2*F(1,5), F(2,5))

    def test_taps_and_cascade(self):
        a = [-1, -1] + [1 if bit == '1' else -1 for bit in p01.BITS[:8]]
        x = [F(a[i])-F(1,4)*a[i-1] for i in range(1,len(a))]
        self.assertEqual(x[0], F(-3,4))
        self.assertEqual(x[1:], [F(i,4) for i in (5,-5,5,3,-5,-3,5,-5)])
        r = [F(7,10)*x[i]+F(2,10)*x[i-1] for i in range(1,len(x))]
        expanded = [F(7,10)*a[i]+F(1,40)*a[i-1]-F(1,20)*a[i-2] for i in range(2,len(a))]
        self.assertEqual(r, expanded)
        self.assertEqual(r, [F(i,1000) for i in (725,-625,625,775,-725,-775,725,-625)])
        self.assertEqual([F(4,5)*i for i in r], [F(i,100) for i in (58,-50,50,62,-58,-62,58,-50)])
        self.assertEqual(F(2,10)-F(7,10)*F(2,7), 0)
        self.assertNotEqual(-F(2,10)*F(2,7),0)

    def test_peak_constraint(self):
        bypass, equalized, limited, outgoing = [], [], [], []
        for a, b, c in product([-1,1], repeat=3):
            x, xp = F(a)-F(1,4)*b, F(b)-F(1,4)*c
            y = F(7,10)*x + F(2,10)*xp
            bypass.append(abs(F(7,10)*a+F(2,10)*b))
            equalized.append(abs(y))
            limited.append(abs(F(4,5)*y))
            outgoing.append(abs(x))
            self.assertEqual(y>0,a>0)
        self.assertEqual(max(outgoing), F(5,4))
        self.assertEqual(max(F(4,5)*v for v in outgoing), 1)
        self.assertEqual((min(bypass), max(bypass)), (F(1,2), F(9,10)))
        self.assertEqual((min(equalized), max(equalized)), (F(5,8), F(31,40)))
        self.assertEqual((min(limited), max(limited)), (F(1,2), F(31,50)))

    def test_svg_and_links(self):
        source = (TOPIC / f'{SLUG}.md').read_text()
        for name in FIGURES:
            root = ET.parse(TOPIC / 'assets' / name).getroot()
            self.assertTrue(root.tag.endswith('svg'))
            self.assertIn(f'(assets/{name})', source)
        self.assertIn('0xB2000000', source)
        self.assertIn(p02.SLUG + '.md', source)
        self.assertIn(SLUG + '.md', (TOPIC / (p02.SLUG + '.md')).read_text())


class P03PublicPage(unittest.TestCase):
    def test_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self, '16-electrical-links', '电信号传输与高速电链路',
            SLUG, TITLE, FIGURES, (p02.SLUG, p01.SLUG))
        guides.InterconnectV2GuideTests.check_article(
            self, '16-electrical-links', '电信号传输与高速电链路',
            p02.SLUG, p02.TITLE, p02.FIGURES, (SLUG,p01.SLUG))
