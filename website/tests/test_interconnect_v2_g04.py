"""Recompute G04's ordering, atomicity and DMA teaching examples.

The models select explicit event and visibility rules for the examples in the
article. They do not implement a complete ISA memory model, a real DMA API or
a commercial coherence protocol.
"""

from html import unescape
from html.parser import HTMLParser
from itertools import permutations
from pathlib import Path
import json
import re
import unittest
from urllib.parse import urljoin
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
TOPIC = 'interconnect-v2/07-coherent-interconnect'
SLUG = 'g04-coherence-ordering-and-io'
PREVIOUS = 'g03-snoop-directory-transients'
TITLE = '缓存一致性已经得到保证，为什么执行结果仍可能不符合预期？'
FIGURES = (
    'g04-message-passing.svg',
    'g04-release-acquire.svg',
    'g04-atomic-rmw.svg',
    'g04-noncoherent-dma.svg',
    'g04-coherent-io.svg',
)
LINE_SIZE = 64
X_OFFSET = 8
Y_OFFSET = 12


def word(data, offset=X_OFFSET):
    return int.from_bytes(data[offset:offset + 4], 'little')


def set_word(data, value, offset=X_OFFSET):
    data[offset:offset + 4] = value.to_bytes(4, 'little')


def initial_line():
    data = bytearray(range(LINE_SIZE))
    set_word(data, 0)
    return data


def ordered_events(events, edges):
    return [order for order in permutations(events)
            if all(order.index(a) < order.index(b) for a, b in edges)]


def observe_publication(order):
    """Observe each address through its own latest-value/coherence history."""
    memory = {'x': 0, 'ready': 0}
    reads = {}
    for event in order:
        direction, location = event.split('_')
        if direction == 'W':
            memory[location] = 1
        else:
            reads[location] = memory[location]
    return reads['ready'], reads['x']


class DmaLine:
    """One CPU cache and one non-caching device with explicit handoff.

    The noncoherent branch implements the article's selected bidirectional
    handoff with a clean copy retained in the CPU. In the coherent branch H
    recalls any dirty data before a device access, and invalidates the CPU
    copy on a device write. Either branch still needs completion and handoff.
    """

    def __init__(self, data, coherent=False):
        self.backing = bytearray(data)
        self.cached = bytearray(data)
        self.dirty = False
        self.coherent = coherent
        self.owner = 'CPU'
        self.completed = False
        self.device_wrote = False

    def _cpu_data(self):
        if self.cached is None:
            self.cached = bytearray(self.backing)
        return self.cached

    def cpu_write(self, value, offset=X_OFFSET):
        if self.owner != 'CPU':
            raise PermissionError('CPU must not access the device-owned buffer')
        set_word(self._cpu_data(), value, offset)
        self.dirty = True

    def cpu_read(self, offset=X_OFFSET):
        if self.owner != 'CPU':
            raise PermissionError('CPU must not access the device-owned buffer')
        return word(self._cpu_data(), offset)

    def _make_backing_current(self):
        if self.dirty:
            self.backing[:] = self.cached
            self.dirty = False

    def handoff_to_device(self):
        if self.owner != 'CPU':
            raise PermissionError('buffer is already device-owned')
        # Noncoherent teaching case: complete Clean before handing over.
        if not self.coherent:
            self._make_backing_current()
        self.owner = 'D'
        self.completed = self.device_wrote = False

    def _check_device_access(self):
        if self.owner != 'D' or self.completed:
            raise PermissionError('device does not own an active buffer')

    def device_read(self):
        self._check_device_access()
        if self.coherent:
            self._make_backing_current()  # H recalls latest dirty data
        return word(self.backing)

    def device_write(self, value, offset=X_OFFSET):
        self._check_device_access()
        if self.coherent:
            self._make_backing_current()  # preserve untouched dirty bytes
            self.cached = None            # after revoking the CPU copy
        set_word(self.backing, value, offset)
        self.device_wrote = True

    def complete(self):
        self._check_device_access()
        self.completed = True

    def handoff_to_cpu(self):
        if self.owner != 'D' or not self.completed:
            raise PermissionError('device must finish before CPU handoff')
        # Exercise the invalidate branch only when the device wrote the line.
        if not self.coherent and self.device_wrote:
            self.cached = None
        self.owner = 'CPU'


class ArticleContent(HTMLParser):
    """Collect actual article links and illustrations, not navigation links."""

    def __init__(self, page):
        super().__init__()
        self.in_article = False
        self.links = []
        self.images = []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'article':
            self.in_article = True
        elif self.in_article and tag == 'a':
            self.links.append(attrs.get('href', ''))
        elif self.in_article and tag == 'img':
            self.images.append((attrs.get('src', ''), attrs.get('alt', '')))

    def handle_endtag(self, tag):
        if tag == 'article':
            self.in_article = False


class G04Tests(unittest.TestCase):
    def test_message_passing_obeys_per_address_order_but_not_all_program_order(self):
        self.assertEqual(0x1008 // LINE_SIZE * LINE_SIZE, 0x1000)
        self.assertEqual(0x1040 // LINE_SIZE * LINE_SIZE, 0x1040)
        events = ('W_x', 'W_ready', 'R_ready', 'R_x')
        a_order = ('W_x', 'W_ready')
        b_order = ('R_ready', 'R_x')

        # The article's weak-order example retains B's read order and permits
        # either order in which A's different-address stores become visible.
        weak = ordered_events(events, [b_order])
        self.assertEqual(len(weak), 12)
        self.assertEqual({observe_publication(order) for order in weak},
                         {(0, 0), (0, 1), (1, 0), (1, 1)})
        self.assertEqual([order for order in weak
                          if observe_publication(order) == (1, 0)],
                         [('W_ready', 'R_ready', 'R_x', 'W_x')])

        # In SC, both program-order edges constrain the logical order.
        sequential = ordered_events(events, [a_order, b_order])
        self.assertEqual(len(sequential), 6)
        self.assertEqual({observe_publication(order) for order in sequential},
                         {(0, 0), (0, 1), (1, 1)})

    def test_release_acquire_rejects_unsafely_consumed_publication(self):
        events = ('W_x', 'W_ready', 'R_ready', 'R_x')
        a_order = ('W_x', 'W_ready')
        b_order = ('R_ready', 'R_x')

        # In this single-publication teaching model, observing ready=1
        # identifies the release write uniquely. Its read-from relation,
        # together with both local ordering edges, orders W_x before R_x.
        read_from_release = ('W_ready', 'R_ready')
        paired = ordered_events(events, [a_order, read_from_release, b_order])
        self.assertEqual(paired, [('W_x', 'W_ready', 'R_ready', 'R_x')])
        self.assertEqual(observe_publication(paired[0]), (1, 1))
        self.assertFalse(ordered_events(events, [a_order, read_from_release,
                                                b_order, ('R_x', 'W_x')]))

        # Either missing constraint can still allow the bad outcome in the
        # abstract model. This is not a claim about every real processor.
        self.assertIn((1, 0), {observe_publication(order) for order in
                              ordered_events(events, [a_order, read_from_release])})
        self.assertIn((1, 0), {observe_publication(order) for order in
                              ordered_events(events, [b_order, read_from_release])})

        # Reading ready=0 does not observe this publication; even with the
        # two local ordering edges, that read need not consume x=1.
        unmatched = [observe_publication(order) for order in
                     ordered_events(events, [a_order, b_order])
                     if observe_publication(order)[0] == 0]
        self.assertEqual(set(unmatched), {(0, 0), (0, 1)})

    def test_split_increments_and_atomic_read_modify_write(self):
        events = [f'{core}_{step}' for core in 'AB' for step in ('load', 'add', 'store')]
        edges = [(f'{core}_{a}', f'{core}_{b}') for core in 'AB'
                 for a, b in [('load', 'add'), ('add', 'store')]]
        split_results = set()
        lost = []
        for order in ordered_events(events, edges):
            x = 0
            registers, old = {}, {}
            for event in order:
                core, step = event.split('_')
                if step == 'load':
                    old[core] = registers[core] = x
                elif step == 'add':
                    registers[core] += 1
                else:
                    x = registers[core]
            split_results.add(x)
            if old == {'A': 0, 'B': 0}:
                lost.append(x)
        self.assertEqual(split_results, {1, 2})
        self.assertTrue(lost)
        self.assertEqual(set(lost), {1})

        # Once both +1 operations are indivisible RMWs in the same-address
        # order, both possible serialization orders preserve the increments.
        for order in permutations('AB'):
            x, old = 0, {}
            for core in order:
                old[core], x = x, x + 1
            self.assertEqual([old[core] for core in order], [0, 1])
            self.assertEqual(x, 2)

    def test_noncoherent_dma_stale_value_and_safe_handoff(self):
        initial = initial_line()
        line = DmaLine(initial)
        line.cpu_write(1)
        self.assertEqual(line.cpu_read(), 1)

        # A raw non-snooping load (outside the legal handoff interface)
        # would see L's old value, not A's dirty cache.
        self.assertEqual(word(line.backing), 0)
        with self.assertRaises(PermissionError):
            line.device_read()
        line.handoff_to_device()
        self.assertFalse(line.dirty)
        self.assertEqual(word(line.backing), 1)
        self.assertEqual(line.device_read(), 1)
        with self.assertRaises(PermissionError):
            line.cpu_read()
        with self.assertRaises(PermissionError):
            line.cpu_write(3)

        line.device_write(2)
        self.assertEqual(word(line.backing), 2)
        # Without invalidate, the retained clean CPU copy would still be
        # stale. It cannot legally be consumed during device ownership.
        self.assertEqual(word(line.cached), 1)
        with self.assertRaises(PermissionError):
            line.handoff_to_cpu()
        line.complete()
        with self.assertRaises(PermissionError):
            line.device_write(3)
        line.handoff_to_cpu()
        self.assertIsNone(line.cached)
        self.assertEqual(line.cpu_read(), 2)
        self.assertEqual(line.cached[:X_OFFSET] + line.cached[X_OFFSET + 4:],
                         initial[:X_OFFSET] + initial[X_OFFSET + 4:])

    def test_coherent_dma_recalls_dirty_line_and_invalidates_old_cpu_copy(self):
        initial = initial_line()
        line = DmaLine(initial, coherent=True)
        line.cpu_write(1)
        line.handoff_to_device()
        self.assertTrue(line.dirty)  # no CPU-side clean in this branch
        self.assertEqual(word(line.backing), 0)
        self.assertEqual(line.device_read(), 1)
        self.assertEqual(word(line.backing), 1)
        self.assertFalse(line.dirty)

        line.device_write(2)
        self.assertIsNone(line.cached)  # revoked by coherent device write
        with self.assertRaises(PermissionError):
            line.handoff_to_cpu()  # coherency is not task completion
        line.complete()
        with self.assertRaises(PermissionError):
            line.cpu_read()  # still no software handoff
        line.handoff_to_cpu()
        self.assertEqual(line.cpu_read(), 2)
        self.assertEqual(line.cached[:X_OFFSET] + line.cached[X_OFFSET + 4:],
                         initial[:X_OFFSET] + initial[X_OFFSET + 4:])

        # Even a direct 4 B coherent device store must retain other latest
        # bytes in a dirty line. This variant deliberately omits the prior
        # coherent device read so that the write must recall dirty data.
        other = DmaLine(initial, coherent=True)
        other.cpu_write(1)
        other.cpu_write(9, Y_OFFSET)
        other.handoff_to_device()
        self.assertTrue(other.dirty)
        other.device_write(2)
        other.complete()
        other.handoff_to_cpu()
        self.assertEqual(other.cpu_read(), 2)
        self.assertEqual(other.cpu_read(Y_OFFSET), 9)
        self.assertEqual(other.cached[:X_OFFSET] + other.cached[Y_OFFSET + 4:],
                         initial[:X_OFFSET] + initial[Y_OFFSET + 4:])

    def test_published_page_and_svg(self):
        source = ROOT / 'series' / TOPIC
        site = ROOT / '.site-build/site'
        relative = f'{TOPIC}/{SLUG}/'
        url = f'https://site.invalid/{relative}'
        page = (site / relative / 'index.html').read_text(encoding='utf-8')
        self.assertIn(TITLE, page)
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{relative}">', page)

        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        self.assertEqual(urljoin(url, unescape(re.search(r'href="([^"]+)"', active[0])[1])), url)
        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)
        self.assertIsNotNone(crumb)
        self.assertIn(TITLE, crumb[1])
        self.assertIn('缓存一致性与一致性互连', crumb[1])

        docs = json.loads((site / 'search/search_index.json').read_text(encoding='utf-8'))['docs']
        self.assertEqual(sum(entry['location'] == relative for entry in docs), 1)
        body = ArticleContent(page)
        figures = {Path(src).name: alt for src, alt in body.images}
        for name in FIGURES:
            with self.subTest(figure=name):
                ET.parse(source / 'assets' / name)
                self.assertTrue((site / TOPIC / 'assets' / name).is_file())
                self.assertTrue(figures.get(name), name)

        previous_url = f'https://site.invalid/{TOPIC}/{PREVIOUS}/'
        guide_url = f'https://site.invalid/{TOPIC}/'
        self.assertIn(previous_url, [urljoin(url, link) for link in body.links])
        self.assertIn(guide_url, [urljoin(url, link) for link in body.links])
        for route in (TOPIC, f'{TOPIC}/{PREVIOUS}'):
            previous_or_guide = ArticleContent((site / route / 'index.html').read_text(encoding='utf-8'))
            self.assertIn(url, [urljoin(f'https://site.invalid/{route}/', link)
                                for link in previous_or_guide.links])


if __name__ == '__main__':
    unittest.main()
