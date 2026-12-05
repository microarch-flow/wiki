"""Recompute P02's separate lossless-line and discrete-sample teaching models."""
from fractions import Fraction as F
from pathlib import Path
import math
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_p01 as p01

TOPIC = p01.TOPIC
SLUG = 'p02-channel-propagation-and-loss'
TITLE = '为什么发送的电压波形到达接收端时会变形？'
FIGURES = (
    'p02-distributed-line.svg',
    'p02-load-reflection.svg',
    'p02-frequency-loss.svg',
    'p02-isi-samples.svg',
    'p02-crosstalk.svg',
    'p02-skew-jitter.svg',
)
UI_PS = 100


class P02Examples(unittest.TestCase):
    def test_distributed_parameters(self):
        inductance = F(250, 10**9)  # H/m
        capacitance = F(100, 10**12)  # F/m
        self.assertEqual(inductance / capacitance, 50**2)
        self.assertEqual(inductance * capacitance, F(1, (2 * 10**8)**2))
        velocity = 2 * 10**8
        delay = F(1, 10) / velocity * p01.PS_PER_S
        self.assertEqual(delay, 500)
        self.assertEqual(F(250, p01.PS_PER_S) * velocity, F(5, 100))
        self.assertEqual([delay + UI_PS * k + 50 for k in range(8)],
                         list(range(550, 1350, 100)))

    def test_first_reflection(self):
        z0, vi = 50, F(1, 5)
        self.assertEqual(vi / z0, F(4, 1000))
        for load, g, v in [(50, F(0), F(1, 5)),
                           (100, F(1, 3), F(4, 15)),
                           (25, F(-1, 3), F(2, 15))]:
            reflection = F(load - z0, load + z0)
            self.assertEqual(reflection, g)
            vr = reflection * vi
            self.assertEqual(vi + vr, v)
            self.assertEqual((vi - vr) / z0, v / load)
        self.assertEqual(vi + vi, F(2, 5))   # ideal open
        self.assertEqual(vi - vi, 0)         # ideal short

    def test_frequency_and_loss(self):
        self.assertEqual(F(p01.PS_PER_S, 2 * UI_PS), 5_000_000_000)
        self.assertEqual(F(p01.PS_PER_S, 4 * UI_PS), 2_500_000_000)
        magnitude = F(1, 2)
        self.assertEqual(magnitude**2, F(1, 4))
        self.assertAlmostEqual(20 * math.log10(magnitude), -6.0206, places=4)

    def test_isi_and_single_error(self):
        data = [1 if bit == '1' else -1 for bit in p01.BITS[:32]]
        previous = -1
        samples = []
        for a in data:
            samples.append(F(7, 10) * a + F(2, 10) * previous)
            previous = a
        self.assertEqual(samples[:8], [F(x, 10) for x in (5,-5,5,9,-5,-9,5,-5)])
        self.assertEqual([s > 0 for s in samples], [a > 0 for a in data])
        self.assertEqual(samples[2] * F(1, 5), F(1, 10))
        self.assertEqual(samples[3] * F(1, 5), F(18, 100))
        disturbed = samples[:]
        disturbed[2] -= F(6, 10)
        self.assertEqual(disturbed[2], F(-1, 10))
        decoded = int(''.join(str(int(s > 0)) for s in disturbed), 2)
        self.assertEqual(decoded, 0x92000000)
        self.assertEqual(p01.W0 ^ decoded, 1 << 29)

    def test_timing_reference(self):
        self.assertEqual(F(20, UI_PS), F(1, 5))
        nominal = [0, 100, 200, 300]
        actual = [0, 110, 190, 300]
        self.assertEqual([a-n for a,n in zip(actual, nominal)], [0,10,-10,0])

    def test_svg_and_links(self):
        source = (TOPIC / f'{SLUG}.md').read_text()
        for name in FIGURES:
            root = ET.parse(TOPIC / 'assets' / name).getroot()
            self.assertTrue(root.tag.endswith('svg'))
            self.assertIn(f'(assets/{name})', source)
        self.assertIn('0xB2000000', source)
        self.assertIn('0x92000000', source)
        self.assertIn(p01.SLUG + '.md', source)
        self.assertIn(SLUG + '.md', (TOPIC / (p01.SLUG + '.md')).read_text())


class P02PublicPage(unittest.TestCase):
    def test_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self, '16-electrical-links', '电信号传输与高速电链路',
            SLUG, TITLE, FIGURES, (p01.SLUG,))
        guides.InterconnectV2GuideTests.check_article(
            self, '16-electrical-links', '电信号传输与高速电链路',
            p01.SLUG, p01.TITLE, p01.FIGURES, (SLUG,))
