"""Recompute P04's independent equalizer, decision, phase and deserialization examples."""
from fractions import Fraction as F
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_p01 as p01
import test_interconnect_v2_p02 as p02
import test_interconnect_v2_p03 as p03

TOPIC = p01.TOPIC
SLUG = 'p04-receiver-and-clock-recovery'
TITLE = '接收器怎样恢复数据和时钟？'
FIGURES = (
    'p04-rx-functional-path.svg', 'p04-ctle.svg',
    'p04-sampler-thresholds.svg', 'p04-dfe-samples.svg',
    'p04-dfe-error-propagation.svg', 'p04-cdr-timing.svg',
    'p04-deserializer.svg',
)


def run_dfe(bits, perturbation=None):
    """Fixed sampling, TX FFE and CTLE bypassed; initial history correct."""
    prev_a = prev_dec = -1
    result = []
    for k, bit in enumerate(bits):
        a = 1 if bit == '1' else -1
        r = F(7,10)*a + F(2,10)*prev_a + (perturbation or {}).get(k, 0)
        z = r - F(2,10)*prev_dec
        dec = 1 if z > 0 else -1
        result.append((r,z,dec))
        prev_a, prev_dec = a, dec
    return result


class P04Examples(unittest.TestCase):
    def test_ctle_and_thresholds(self):
        self.assertEqual(F(4,5)*1,F(1,2)*F(8,5))
        self.assertEqual(F(4,5)*2,F(8,5))
        levels = [F(-200),F(-200,3),F(200,3),F(200)]
        thresholds = [(a+b)/2 for a,b in zip(levels, levels[1:])]
        self.assertEqual(thresholds,[F(-400,3),F(0),F(400,3)])
        self.assertEqual(min(abs(x-y) for x in levels for y in thresholds), F(200,3))
        symbol = levels[2]-80
        self.assertTrue(thresholds[0] < symbol < thresholds[1])
        self.assertEqual(200-80,120)

    def test_dfe_samples(self):
        rows = run_dfe(p01.BITS[:8])
        self.assertEqual([r for r,z,d in rows], [F(v,10) for v in (5,-5,5,9,-5,-9,5,-5)])
        self.assertEqual([z for r,z,d in rows], [F(v,10) for v in (7,-7,7,7,-7,-7,7,-7)])
        self.assertEqual(''.join(str(int(d>0)) for r,z,d in rows), '10110010')
        perturbed = run_dfe(p01.BITS[:8], {2:F(-6,10)})
        self.assertEqual(perturbed[2],(F(-1,10),F(1,10),1))

    def test_error_feedback(self):
        no_extra = run_dfe(p01.BITS[:4],{1:F(8,10)})
        self.assertEqual(no_extra[1],(F(3,10),F(1,10),1))
        self.assertEqual(no_extra[2],(F(1,2),F(3,10),1))
        both = run_dfe(p01.BITS[:4],{1:F(8,10),2:F(-35,100)})
        self.assertEqual(both[2],(F(15,100),F(-5,100),-1))
        self.assertEqual(both[3],(F(9,10),F(11,10),1))
        correct_history = run_dfe(p01.BITS[:4],{2:F(-35,100)})
        self.assertEqual(correct_history[2],(F(15,100),F(35,100),1))

    def test_ideal_cdr_and_free_drift(self):
        true = list(range(500,900,100))
        predicted = list(range(490,890,100))
        self.assertEqual([t-p for t,p in zip(true,predicted)],[10]*4)
        self.assertEqual([p+50 for p in predicted],[540,640,740,840])
        self.assertEqual([t+50 for t in true],[550,650,750,850])
        bits = '0' + p01.BITS[:4]
        self.assertEqual([true[k] for k in range(4) if bits[k]!=bits[k+1]], [500,600,700])
        self.assertEqual(F(100,1_000_000)*100, F(1,100))
        self.assertEqual(F(100,1_000_000)*100*5000, 50)

    def test_deserializer_known_boundary(self):
        rows = run_dfe(p01.BITS[:64])
        decoded = ''.join(str(int(d>0)) for _,_,d in rows)
        self.assertEqual(int(decoded[:32],2), p01.W0)
        self.assertEqual(int(decoded[32:],2), p01.W1)
        self.assertEqual(550+31*100,3650)
        self.assertEqual(550+32*100,3750)

    def test_svg_and_links(self):
        source = (TOPIC / f'{SLUG}.md').read_text()
        for name in FIGURES:
            root = ET.parse(TOPIC / 'assets' / name).getroot()
            self.assertTrue(root.tag.endswith('svg'))
            self.assertIn(f'(assets/{name})', source)
        self.assertIn('0xB2000000', source)
        self.assertIn(p03.SLUG + '.md', source)
        self.assertIn(SLUG + '.md', (TOPIC / (p03.SLUG + '.md')).read_text())


class P04PublicPage(unittest.TestCase):
    def test_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self, '16-electrical-links', '电信号传输与高速电链路',
            SLUG, TITLE, FIGURES, (p01.SLUG,p02.SLUG,p03.SLUG))
        guides.InterconnectV2GuideTests.check_article(
            self, '16-electrical-links', '电信号传输与高速电链路',
            p03.SLUG,p03.TITLE,p03.FIGURES,(SLUG,p02.SLUG,p01.SLUG))
