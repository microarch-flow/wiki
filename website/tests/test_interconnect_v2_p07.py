"""Recompute P07's illustrative throughput, channel budget and link energy."""
from fractions import Fraction as F
import math
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_p01 as p01
import test_interconnect_v2_p02 as p02
import test_interconnect_v2_p05 as p05
import test_interconnect_v2_p06 as p06

TOPIC = p01.TOPIC
SLUG = 'p07-electrical-link-budget-and-selection'
TITLE = '为什么同一种互连协议需要不同的物理接口？'
FIGURES = ('p07-physical-paths.svg','p07-lane-rate.svg','p07-channel-budget.svg',
           'p07-reach-and-time.svg','p07-redriver-retimer.svg',
           'p07-retimer-decisions.svg','p07-energy-comparison.svg')


class P07Examples(unittest.TestCase):
    def test_capacity_and_connections(self):
        # lane count, symbols/sec per lane, bits/symbol, conductors/lane, UI in ps
        cases = [(32,312_500_000,1,1,3200),(2,5*10**9,1,2,200),
                 (1,10**10,1,2,100),(1,5*10**9,2,2,200)]
        self.assertEqual([lanes*conductors for lanes,rate,bits,conductors,ui in cases],[32,4,2,2])
        for lanes,rate,bits,conductors,ui in cases:
            self.assertEqual(lanes*rate*bits,10**10)
            self.assertEqual(F(p01.PS_PER_S,rate),ui)
        self.assertEqual(F(10)*F(10,8),F(25,2))
        self.assertEqual(F(10)*F(66,64),F(165,16))
        self.assertEqual(3*16*4,2*48*2)
        self.assertEqual(3*16*4,192)

    def test_propagation_and_serialization(self):
        v = 2*10**8
        short = F(1,10)/v*p01.PS_PER_S
        long = F(1)/v*p01.PS_PER_S
        self.assertEqual((short,long),(500,5000))
        self.assertEqual((short/100,long/100),(5,50))
        self.assertEqual(32*100,3200)
        self.assertEqual((short+3200,long+3200),(3700,8200))

    def test_single_frequency_budget(self):
        simple=F(8,10)+4+F(14,10)+F(8,10)
        extended=simple+5+1
        self.assertEqual((simple,extended),(7,13))
        self.assertEqual((10-simple,10-extended),(3,-3))
        self.assertAlmostEqual(-20*math.log10(.5),6.0206,places=4)
        self.assertEqual(extended-6,7)
        self.assertEqual((10-7,10-6),(3,4))

    def test_retimer_decision_limits(self):
        nominal=100
        impaired=nominal-120
        self.assertEqual(impaired,-20)
        def regenerate(v):
            return 200 if v>0 else -200
        self.assertEqual((regenerate(nominal),regenerate(impaired)),(200,-200))
        self.assertEqual(F(100,20),F(200,40))

    def test_energy_boundary(self):
        p2=2*20+10
        p1=1*45+10
        self.assertEqual((p2,p1),(50,55))
        # mW / (Gb/s) = pJ/bit
        self.assertEqual((F(p2,10),F(p1,10)),(5,F(11,2)))
        self.assertEqual((F(p2,8),F(p1,8)),(F(25,4),F(55,8)))
        self.assertLess(35+10,p2)

    def test_svg_and_links(self):
        source=(TOPIC/f'{SLUG}.md').read_text()
        for name in FIGURES:
            self.assertTrue(ET.parse(TOPIC/'assets'/name).getroot().tag.endswith('svg'))
            self.assertIn(f'(assets/{name})',source)
        self.assertIn('0xB2000000',source)
        self.assertIn(p06.SLUG+'.md',source)
        self.assertIn(SLUG+'.md',(TOPIC/(p06.SLUG+'.md')).read_text())


class P07PublicPage(unittest.TestCase):
    def test_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,'16-electrical-links','电信号传输与高速电链路',
            SLUG,TITLE,FIGURES,(p01.SLUG,p02.SLUG,p06.SLUG))
        guides.InterconnectV2GuideTests.check_article(
            self,'16-electrical-links','电信号传输与高速电链路',
            p06.SLUG,p06.TITLE,p06.FIGURES,(SLUG,p05.SLUG))
