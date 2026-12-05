"""Recompute P05's separate framing, encoding, skew and clock-offset examples."""
from fractions import Fraction as F
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_p01 as p01
import test_interconnect_v2_p02 as p02
import test_interconnect_v2_p03 as p03
import test_interconnect_v2_p04 as p04

TOPIC = p01.TOPIC
SLUG = 'p05-phy-coding-and-lane-alignment'
TITLE = '接收到连续比特后，怎样重新找到正确的数据边界？'
FIGURES = ('p05-word-offset.svg','p05-comma-alignment.svg','p05-scramble.svg',
           'p05-block-lock.svg','p05-lane-deskew.svg','p05-phy-layers.svg')


class P05Examples(unittest.TestCase):
    def test_word_offset(self):
        self.assertEqual(int(p01.BITS[:32],2),0xB2000000)
        self.assertEqual(int(p01.BITS[1:33],2),0x64000001)
        self.assertEqual(((p01.W0<<1)&0xFFFFFFFF)|(p01.W1>>31),0x64000001)
        self.assertEqual((550+31*100,650+31*100),(3650,3750))

    def test_8b10b_and_scramble(self):
        rd_minus, rd_plus = '0011111010','1100000101'
        self.assertEqual((rd_minus.count('1'), rd_plus.count('1')),(6,4))
        self.assertEqual((rd_minus[:7],rd_plus[:7]),('0011111','1100000'))
        self.assertEqual(''.join('1' if b=='0' else '0' for b in rd_minus),rd_plus)
        self.assertEqual(F(8,10)*10,8)
        self.assertEqual(F(10,1)/F(8,10),F(25,2))
        mask = 0b11001010
        data = int(p01.BITS[:8],2)
        scrambled = data^mask
        self.assertEqual(f'{scrambled:08b}','01111000')
        self.assertEqual(scrambled^mask,data)
        self.assertEqual(mask^mask,0)

    def test_64b66b(self):
        # Synthetic partial headers/first body bits, not valid Ethernet frames.
        headers = ['01','10','01']
        first = ['1','1','0']
        stream = ''.join(h+b+'0'*63 for h,b in zip(headers,first))
        self.assertEqual(len(stream),198)
        self.assertEqual([stream[k*66:k*66+2] for k in range(3)],headers)
        self.assertEqual([stream[k*66+1:k*66+3] for k in range(3)],['11','01','10'])
        self.assertEqual(F(10,1)*F(64,66),F(320,33))
        rate = 10**10*F(66,64)
        self.assertEqual(rate,10_312_500_000)
        self.assertAlmostEqual(float(F(p01.PS_PER_S,1)/rate),96.9697,places=4)

    def test_lane_striping_and_relative_skew(self):
        raw = p01.BITS[:8]
        lane0,lane1 = raw[::2],raw[1::2]
        self.assertEqual((lane0,lane1),('1101','0100'))
        self.assertEqual(''.join(a+b for a,b in zip(lane0,lane1)), raw)
        ui=F(p01.PS_PER_S,5_000_000_000)
        self.assertEqual(ui,200)
        t0 = [ui*(k+1) for k in range(4)]
        t1 = [t+400 for t in t0]
        self.assertEqual(t0,[200,400,600,800])
        self.assertEqual(t1,[600,800,1000,1200])
        self.assertEqual(lane0[t0.index(600)]+lane1[t1.index(600)],'00')
        self.assertEqual(lane0[0]+lane1[0],'10')
        self.assertEqual(400/ui,2)
        self.assertEqual(2*5_000_000_000,10_000_000_000)
        self.assertEqual(16_383+1,16_384)

    def test_rate_compensation(self):
        growth=F(312_500_000)*F(100,1_000_000)
        self.assertEqual(growth,31_250)
        self.assertEqual(1_000_000/growth,32)

    def test_svg_and_links(self):
        source=(TOPIC/f'{SLUG}.md').read_text()
        for name in FIGURES:
            self.assertTrue(ET.parse(TOPIC/'assets'/name).getroot().tag.endswith('svg'))
            self.assertIn(f'(assets/{name})',source)
        self.assertIn('0x64000001',source)
        self.assertIn(p04.SLUG+'.md',source)
        self.assertIn(SLUG+'.md',(TOPIC/(p04.SLUG+'.md')).read_text())


class P05PublicPage(unittest.TestCase):
    def test_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,'16-electrical-links','电信号传输与高速电链路',SLUG,TITLE,FIGURES,(p04.SLUG,))
        guides.InterconnectV2GuideTests.check_article(
            self,'16-electrical-links','电信号传输与高速电链路',
            p04.SLUG,p04.TITLE,p04.FIGURES,(SLUG,p03.SLUG))
