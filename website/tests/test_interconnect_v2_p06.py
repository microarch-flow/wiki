"""Recompute P06 teaching measurements and readiness examples, not PHY compliance."""
from fractions import Fraction as F
from itertools import product
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_p01 as p01
import test_interconnect_v2_p02 as p02
import test_interconnect_v2_p03 as p03
import test_interconnect_v2_p04 as p04
import test_interconnect_v2_p05 as p05

TOPIC = p01.TOPIC
SLUG = 'p06-link-training-and-signal-quality'
TITLE = '两端怎样判断一条高速链路已经可以工作？'
FIGURES = ('p06-readiness.svg','p06-training-feedback.svg','p06-dfe-training.svg',
           'p06-eye.svg','p06-bert.svg','p06-fec.svg','p06-retraining.svg')


class P06Examples(unittest.TestCase):
    def test_known_sequence_and_dfe_sweep(self):
        sequence = '0'+p01.BITS[:4]
        self.assertEqual(sequence,'01011')
        observed0,observed3 = F(1,2),F(9,10)
        h0=(observed0+observed3)/2
        h1=(observed3-observed0)/2
        self.assertEqual((h0,h1),(F(7,10),F(2,10)))
        minima = []
        for c in (F(0),F(1,10),F(2,10),F(3,10)):
            samples=[abs(h0*a+(h1-c)*b) for a,b in product([-1,1], repeat=2)]
            minima.append(min(samples))
        self.assertEqual(minima,[F(5,10),F(6,10),F(7,10),F(6,10)])
        self.assertEqual([x*200 for x in minima],[100,120,140,120])

    def test_eye_measurement(self):
        self.assertEqual(75-25,50)
        self.assertEqual(F(50,100),F(1,2))
        self.assertEqual(100-(-100),200)

    def test_ber_counting(self):
        self.assertEqual(F(1,64)*100,F(25,16))
        bits=10**10*(10-2)
        self.assertEqual(bits,8*10**10)
        self.assertEqual(F(8,bits),F(1,10**10))
        self.assertEqual(10**10*300,3*10**12)

    def test_fec_error_distribution(self):
        original='000111'
        sent='01'
        for received,expected in [('100011','01'),('110111','11')]:
            pre=sum(a!=b for a,b in zip(received,original))
            decoded=''.join('1' if received[i:i+3].count('1')>=2 else '0' for i in (0,3))
            self.assertEqual((pre,len(received)),(2,6))
            self.assertEqual(decoded,expected)
            self.assertEqual(sum(a!=b for a,b in zip(decoded,sent)), int(expected!='01'))
            self.assertEqual(len(decoded),2)

    def test_downshift(self):
        ui1=F(p01.PS_PER_S,10**10)
        ui2=F(p01.PS_PER_S,5*10**9)
        self.assertEqual((ui1,ui2),(100,200))
        self.assertEqual((ui1*32,ui2*32),(3200,6400))

    def test_svg_and_links(self):
        source=(TOPIC/f'{SLUG}.md').read_text()
        for name in FIGURES:
            self.assertTrue(ET.parse(TOPIC/'assets'/name).getroot().tag.endswith('svg'))
            self.assertIn(f'(assets/{name})',source)
        self.assertIn('0xB2000000',source)
        self.assertIn(p04.SLUG+'.md',source)
        self.assertIn(SLUG+'.md',(TOPIC/(p05.SLUG+'.md')).read_text())


class P06PublicPage(unittest.TestCase):
    def test_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,'16-electrical-links','电信号传输与高速电链路',
            SLUG,TITLE,FIGURES,(p04.SLUG,p03.SLUG,p02.SLUG))
        guides.InterconnectV2GuideTests.check_article(
            self,'16-electrical-links','电信号传输与高速电链路',
            p05.SLUG,p05.TITLE,p05.FIGURES,(SLUG,p04.SLUG))
