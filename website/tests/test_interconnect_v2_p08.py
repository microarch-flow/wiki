"""Recompute P08's continuous channel, adaptation and statistical teaching models."""
import cmath
from fractions import Fraction as F
import math
import re
import unittest
import xml.etree.ElementTree as ET

import test_interconnect_v2_guides as guides
import test_interconnect_v2_p01 as p01
import test_interconnect_v2_p02 as p02
import test_interconnect_v2_p04 as p04
import test_interconnect_v2_p06 as p06
import test_interconnect_v2_p07 as p07

TOPIC = p01.TOPIC
SLUG = 'p08-advanced-signal-integrity-modeling'
TITLE = '怎样从信道模型预测高速链路的工作边界？（深化）'
FIGURES = ('p08-sparameters.svg','p08-two-path-pulse.svg','p08-frequency-phase.svg',
           'p08-ami-flow.svg','p08-dfe-adaptation.svg','p08-cdr-transfer.svg',
           'p08-noise-tail.svg','p08-ber-confidence.svg')


class P08Examples(unittest.TestCase):
    def test_sparameters(self):
        self.assertAlmostEqual(.2**2,.04)
        self.assertAlmostEqual(-20*math.log10(.2),13.9794,places=4)
        self.assertEqual(.5**2,.25)
        self.assertAlmostEqual(-20*math.log10(.5),6.0206,places=4)

    def test_continuous_channel(self):
        a = [-1,-1]+[2*int(bit)-1 for bit in p01.BITS]
        def symbol(t):
            if t < 0:
                return F(-1)
            k,phase = divmod(t,100)
            old,new = a[k+1],a[k+2]
            return old+(new-old)*min(F(phase,20),1)
        def received(t):
            return F(7,10)*symbol(t-500)+F(2,10)*symbol(t-600)
        points = [(500,-.9),(510,-.2),(520,.5),(550,.5),(600,.5),
                  (610,0),(620,-.5),(650,-.5),(700,-.5),(710,0),
                  (720,.5),(750,.5),(800,.5),(810,.7),(820,.9),(850,.9)]
        for t,value in points:
            self.assertEqual(received(t),F(str(value)),t)
        for k in range(64):
            self.assertEqual(received(550+100*k),F(7,10)*a[k+2]+F(2,10)*a[k+1])

    def test_frequency_response_and_grid(self):
        def H(f):
            return .7+.2*cmath.exp(-2j*math.pi*f*100e-12)
        for f,expected in [(0,.9),(2.5e9,.7-.2j),(5e9,.5)]:
            self.assertAlmostEqual(abs(H(f)-expected),0)
            self.assertAlmostEqual(abs(H(f)*cmath.exp(-2j*math.pi*f*500e-12)),abs(H(f)))
        self.assertAlmostEqual(abs(H(2.5e9)),.728,places=3)
        self.assertEqual(F(10**9,10**8),10)  # ns
        self.assertEqual(F(10**12,2*20*10**9),25)  # ps

    def test_dfe_update(self):
        c = F(0)
        prior = -1
        actual = []
        for bit in p01.BITS[:4]:
            a = 2*int(bit)-1
            r = F(7,10)*a+F(2,10)*prior
            z = r-c*prior
            e = z-F(7,10)*a
            c += F(1,2)*e*prior
            actual.append(c)
            prior = a
        self.assertEqual(actual,[F(1,10),F(3,20),F(7,40),F(3,16)])

    def test_cdr_complex_residual(self):
        for ratio,tracked,residual in [(.1,9.95037,.995037),(10,.995037,9.95037)]:
            h=1/(1+1j*ratio)
            self.assertAlmostEqual(10*abs(h),tracked,places=5)
            self.assertAlmostEqual(10*abs(1-h),residual,places=5)

    def test_adc(self):
        step = F(400,2**3)
        self.assertEqual(step,50)
        self.assertEqual(-200+step*((115+200)//step+F(1,2)),125)
        self.assertEqual(step/2,25)
        self.assertEqual(10*2,20)

    def test_conditional_noise_probability(self):
        bits='0'+p01.BITS
        flips=sum(a!=b for a,b in zip(bits,bits[1:]))
        self.assertEqual(flips,31)
        q=lambda x: .5*math.erfc(x/math.sqrt(2))
        self.assertTrue(math.isclose(q(5),2.8665157188e-7,rel_tol=1e-9))
        self.assertTrue(math.isclose(q(9),1.128588406e-19,rel_tol=1e-9))
        self.assertTrue(math.isclose((flips*q(5)+(64-flips)*q(9))/64,
                                     1.388468551e-7,rel_tol=1e-9))

    def test_prbs_and_zero_error_confidence(self):
        self.assertAlmostEqual((2**31-1)/1e10,.215,places=3)
        bound=lambda n: -math.expm1(math.log(.05)/n)
        self.assertTrue(math.isclose(bound(10**12),2.99573227355e-12,rel_tol=1e-9))
        self.assertGreater(bound(10**12),1e-12)
        self.assertTrue(math.isclose(bound(3*10**12),9.98577424517e-13,rel_tol=1e-9))
        self.assertLess(bound(3*10**12),1e-12)

    def test_corner_sensitivity(self):
        self.assertEqual((F(70,100)-F(20,100))*200,100)
        self.assertEqual((F(58,100)-F(24,100))*200,68)

    def test_topic_completion_and_figures(self):
        source=(TOPIC/f'{SLUG}.md').read_text()
        guide=(TOPIC/'README.md').read_text()
        for name in FIGURES:
            self.assertTrue(ET.parse(TOPIC/'assets'/name).getroot().tag.endswith('svg'))
            self.assertIn(f'(assets/{name})',source)
        self.assertEqual(len(list(TOPIC.glob('p[0-9][0-9]-*.md'))),8)
        for i in range(1,9):
            self.assertRegex(guide,rf'\| P{i:02d} \| \[.+\]\(p{i:02d}-.+\.md\).*\| 已发布 \|')
        self.assertNotRegex(source,r'\bP0[1-8]\b')
        self.assertNotIn('$$',source)  # The site math renderer is not enabled for this series.
        for paragraph in re.split(r'\n\s*\n',source):
            if paragraph.startswith(('#','-','|','<','[','$$')):
                continue
            visible=re.sub(r"\[([^]]+)\]\([^)]+\)",r"\1",paragraph)
            self.assertLessEqual(len(visible),150,paragraph)
        self.assertIn(SLUG+'.md',(TOPIC/f'{p07.SLUG}.md').read_text())


class P08PublicPage(unittest.TestCase):
    def test_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,'16-electrical-links','电信号传输与高速电链路',SLUG,TITLE,FIGURES,
            (p02.SLUG,p04.SLUG,p06.SLUG,p07.SLUG))
        page=(guides.SITE / 'interconnect-v2/16-electrical-links' / SLUG / 'index.html').read_text()
        self.assertNotIn('$$',page.split('<article ',1)[1].split('</article>',1)[0])
        self.assertIn('0.7a[k] + 0.2a[k−1]',page)
        guides.InterconnectV2GuideTests.check_article(
            self,'16-electrical-links','电信号传输与高速电链路',
            p07.SLUG,p07.TITLE,p07.FIGURES,(SLUG,p06.SLUG))
