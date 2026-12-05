"""Recompute G01's selected write-invalidate teaching examples.

This small model separates raw storage, usable permissions and the location
of dirty data responsibility. The logical latest value is a test oracle,
not a proposed extra hardware field. Deliberately broken branches exist
only to exhibit the article's counterexamples; this is not a cache simulator
or a complete commercial coherence protocol.
"""

from html import unescape
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import unittest
from urllib.parse import urljoin
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
TOPIC = 'interconnect-v2/07-coherent-interconnect'
SLUG = 'g01-coherence-invariants'
NEXT = 'g02-msi-mesi-transactions'
TITLE = '两个核心缓存同一地址，怎样保证读到正确的数据？'
FIGURES = (
    'g01-cache-copies.svg', 'g01-stale-copy.svg',
    'g01-permission-phases.svg', 'g01-value-responsibility.svg',
)
LINE_SIZE = 64
LINE_BASE = 0x1000
X_ADDRESS = 0x1008
X_OFFSET = 8
Y_OFFSET = 12
CORES = ('A', 'B')
INVALID, READ, WRITE = 'invalid', 'read', 'read/write'
BUFFER = 'writeback buffer'


def word(data, offset=X_OFFSET):
    return int.from_bytes(data[offset:offset + 4], 'little')


def set_word(data, value, offset=X_OFFSET):
    data[offset:offset + 4] = value.to_bytes(4, 'little')


class LineExample:
    def __init__(self):
        self.backing = bytearray(range(LINE_SIZE))
        set_word(self.backing, 0)
        self.latest = bytes(self.backing)
        self.data = {}
        self.tag = {}
        self.permission = dict.fromkeys(CORES, INVALID)
        self.requests = 0
        self.pending_writer = None
        self.pending_acks = set()
        self.dirty_owner = None
        self.buffer = None

    def _fill_unchecked(self, node):
        self.data[node] = bytearray(self.backing)
        self.tag[node] = LINE_BASE
        self.permission[node] = READ
        self.requests += 1

    def fill_read(self, node):
        if self.dirty_owner is not None or WRITE in self.permission.values():
            raise ValueError('cannot serve this selected path from old backing')
        self._fill_unchecked(node)

    def read_hit(self, node):
        if self.permission[node] == INVALID:
            raise PermissionError('the residual bits cannot satisfy a cache hit')
        return word(self.data[node])

    def swmr(self):
        writers = [n for n in CORES if self.permission[n] == WRITE]
        return len(writers) <= 1 and (
            not writers or all(self.permission[n] == INVALID
                               for n in CORES if n != writers[0]))

    def authoritative_data(self):
        if self.dirty_owner is None:
            return self.backing
        if self.dirty_owner == BUFFER:
            return self.buffer
        return self.data.get(self.dirty_owner)

    def value_invariant(self):
        # Validate both the accessible copies and the responsible source that
        # must preserve the value for a future ownership phase.
        return (self.authoritative_data() == self.latest and
                all(self.data[n] == self.latest for n in CORES
                    if self.permission[n] != INVALID))

    def begin_upgrade(self, node):
        if self.pending_writer is not None or self.permission[node] != READ:
            raise ValueError('the selected model serializes upgrades from shared')
        self.pending_writer = node
        self.pending_acks = {n for n in CORES
                             if n != node and self.permission[n] != INVALID}

    def revoke(self, node):
        # Revoking access does not need to clear the SRAM bits.
        self.permission[node] = INVALID

    def ack_revocation(self, node):
        if node not in self.pending_acks or self.permission[node] != INVALID:
            raise ValueError('no completed pending revocation')
        self.pending_acks.remove(node)

    def grant_write(self):
        node = self.pending_writer
        if node is None or self.pending_acks or any(
                self.permission[n] != INVALID for n in CORES if n != node):
            raise PermissionError('a conflicting permission or Ack remains')
        self.permission[node] = WRITE
        self.pending_writer = None

    def write(self, node, value, offset=X_OFFSET):
        if self.permission[node] != WRITE:
            raise PermissionError('a write needs exclusive read/write permission')
        set_word(self.data[node], value, offset)
        self.latest = bytes(self.data[node])
        self.dirty_owner = node

    def faulty_direct_write(self, node, value, write_through=False):
        # Deliberately omit the required permission coordination to show
        # why changing local SRAM, or even L, is insufficient.
        set_word(self.data[node], value)
        self.latest = bytes(self.data[node])
        if write_through:
            set_word(self.backing, value)

    def faulty_read_from_old_backing(self, node):
        # Deliberately ignore the current dirty responsibility.
        self._fill_unchecked(node)

    def collect_dirty(self, node):
        if self.dirty_owner != node or self.permission[node] != INVALID:
            raise ValueError('first stop the old owner using the line')
        self.buffer = bytearray(self.data[node])
        self.dirty_owner = BUFFER

    def install_new_writer(self, node):
        if self.dirty_owner != BUFFER or any(
                p != INVALID for p in self.permission.values()):
            raise ValueError('data and exclusive access have not been secured')
        self.data[node] = bytearray(self.buffer)
        self.tag[node] = LINE_BASE
        self.permission[node] = WRITE
        self.dirty_owner = node
        self.buffer = None  # new owner now retains the latest data

    def evict_slot(self, node):
        if self.dirty_owner == node:
            raise ValueError('cannot discard the sole responsible dirty copy')
        self.revoke(node)
        self.data.pop(node, None)
        self.tag.pop(node, None)

    def complete_writeback(self):
        if self.dirty_owner != BUFFER:
            raise ValueError('no dirty data staged for writeback')
        self.backing[:] = self.buffer
        self.dirty_owner = None
        self.release_buffer()

    def release_buffer(self):
        if self.dirty_owner == BUFFER:
            raise ValueError('cannot retire buffer while it owes the latest data')
        self.buffer = None


def shared_initial():
    model = LineExample()
    for node in CORES:
        model.fill_read(node)
    return model


def written_by_a():
    model = shared_initial()
    model.begin_upgrade('A')
    model.revoke('B')
    model.ack_revocation('B')
    model.grant_write()
    model.write('A', 1)
    return model


class ArticleContent(HTMLParser):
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


class G01Tests(unittest.TestCase):
    def test_line_geometry_and_independent_local_copies(self):
        self.assertEqual((X_ADDRESS // LINE_SIZE * LINE_SIZE,
                          X_ADDRESS % LINE_SIZE), (LINE_BASE, X_OFFSET))
        self.assertEqual((LINE_BASE, LINE_BASE + LINE_SIZE - 1),
                         (0x1000, 0x103F))
        self.assertEqual((X_ADDRESS, X_ADDRESS + 3), (0x1008, 0x100B))

        model = shared_initial()
        self.assertEqual(model.tag, {'A': LINE_BASE, 'B': LINE_BASE})
        self.assertEqual(len(model.data['A']), LINE_SIZE)
        self.assertEqual(len(model.data['B']), LINE_SIZE)
        self.assertIsNot(model.data['A'], model.data['B'])
        self.assertIsNot(model.data['A'], model.backing)
        self.assertEqual(model.data['A'], model.data['B'])
        self.assertEqual(model.requests, 2)
        for node in CORES:
            self.assertEqual(model.read_hit(node), 0)
        self.assertEqual(model.requests, 2)  # second reads use local copies
        self.assertTrue(model.swmr())
        self.assertTrue(model.value_invariant())

    def test_uncoordinated_local_store_and_write_through_counterexamples(self):
        for write_through in (False, True):
            with self.subTest(write_through=write_through):
                model = shared_initial()
                with self.assertRaises(PermissionError):
                    model.write('A', 1)
                # Deliberate broken protocol, not legal coherent writing.
                model.faulty_direct_write('A', 1, write_through)
                self.assertEqual(model.read_hit('A'), 1)
                self.assertEqual(model.read_hit('B'), 0)
                self.assertEqual(word(model.backing), int(write_through))
                self.assertEqual(model.requests, 2)
                self.assertFalse(model.value_invariant())

    def test_swmr_denies_early_grant_and_raw_invalid_bits(self):
        model = shared_initial()
        unchanged = bytes(model.data['A'])
        model.begin_upgrade('A')
        self.assertEqual(model.pending_acks, {'B'})
        self.assertEqual(model.read_hit('B'), 0)
        with self.assertRaises(PermissionError):
            model.grant_write()
        with self.assertRaises(ValueError):
            model.ack_revocation('B')
        with self.assertRaises(PermissionError):
            model.write('A', 1)
        model.revoke('B')
        self.assertTrue(model.swmr())
        self.assertEqual(word(model.data['B']), 0)  # stale residual SRAM bits
        self.assertEqual(model.tag['B'], LINE_BASE)
        with self.assertRaises(PermissionError):
            model.read_hit('B')
        with self.assertRaises(PermissionError):
            model.grant_write()  # revoke completed, but Ack not yet received
        model.ack_revocation('B')
        model.grant_write()
        self.assertEqual(model.permission, {'A': WRITE, 'B': INVALID})
        self.assertEqual(model.read_hit('A'), 0)
        self.assertTrue(model.value_invariant())  # same bits but new permission
        model.write('A', 1)
        self.assertEqual(model.read_hit('A'), 1)
        self.assertEqual(word(model.backing), 0)
        self.assertEqual(model.dirty_owner, 'A')
        # A changes 4 B, not all 64 B; the other 60 B are unchanged.
        self.assertEqual(model.data['A'][:X_OFFSET] + model.data['A'][X_OFFSET + 4:],
                         unchanged[:X_OFFSET] + unchanged[X_OFFSET + 4:])
        self.assertTrue(model.swmr())
        self.assertTrue(model.value_invariant())
        with self.assertRaises(PermissionError):
            model.read_hit('B')

    def test_data_value_invariant_not_implied_by_swmr(self):
        broken = written_by_a()
        broken.revoke('A')
        self.assertTrue(broken.swmr())
        with self.assertRaises(ValueError):
            broken.fill_read('B')
        # An intentionally bad source selection gives B a fresh *permission*
        # but stale bytes. There is no conflicting writer.
        broken.faulty_read_from_old_backing('B')
        self.assertTrue(broken.swmr())
        self.assertEqual(broken.read_hit('B'), 0)
        self.assertEqual(word(broken.latest), 1)
        self.assertFalse(broken.value_invariant())

        # Chosen correct path: preserve A's latest line, update L and grant
        # shared permission only with the corresponding current data.
        correct = written_by_a()
        correct.revoke('A')
        correct.collect_dirty('A')
        self.assertEqual(correct.dirty_owner, BUFFER)
        self.assertEqual(word(correct.buffer), 1)
        self.assertTrue(correct.value_invariant())
        correct.complete_writeback()
        for node in CORES:
            correct.fill_read(node)
        self.assertEqual([correct.read_hit(n) for n in CORES], [1, 1])
        self.assertTrue(correct.swmr())
        self.assertTrue(correct.value_invariant())

    def test_dirty_responsibility_transfer_and_safe_eviction(self):
        model = written_by_a()
        model.write('A', 9, Y_OFFSET)
        previous = bytes(model.data['A'])
        model.revoke('A')
        with self.assertRaises(ValueError):
            model.evict_slot('A')
        model.collect_dirty('A')
        model.evict_slot('A')  # buffer, not discarded SRAM, now owes data
        self.assertEqual(model.dirty_owner, BUFFER)
        self.assertTrue(model.value_invariant())
        with self.assertRaises(ValueError):
            model.release_buffer()

        # Alternative safe handoff: another cache takes responsibility,
        # instead of writing L first.
        model.install_new_writer('B')
        self.assertEqual(model.dirty_owner, 'B')
        self.assertEqual(model.permission, {'A': INVALID, 'B': WRITE})
        self.assertEqual(model.read_hit('B'), 1)
        self.assertEqual(word(model.backing), 0)
        model.write('B', 2)
        self.assertEqual(word(model.data['B'], Y_OFFSET), 9)
        self.assertEqual(model.data['B'][:X_OFFSET] + model.data['B'][X_OFFSET + 4:],
                         previous[:X_OFFSET] + previous[X_OFFSET + 4:])
        self.assertTrue(model.value_invariant())

        # B must secure its data before eviction too. After staging it, do
        # not retire the buffer until L becomes the responsible source.
        model.revoke('B')
        with self.assertRaises(ValueError):
            model.evict_slot('B')
        model.collect_dirty('B')
        model.evict_slot('B')
        with self.assertRaises(ValueError):
            model.release_buffer()
        model.complete_writeback()
        self.assertIsNone(model.dirty_owner)
        self.assertIsNone(model.buffer)
        self.assertEqual(word(model.backing), 2)
        model.fill_read('A')
        self.assertEqual(model.read_hit('A'), 2)
        self.assertTrue(model.swmr())
        self.assertTrue(model.value_invariant())

    def test_noncoherent_backing_observation_is_outside_cpu_domain(self):
        model = written_by_a()
        self.assertTrue(model.swmr())
        self.assertTrue(model.value_invariant())
        self.assertEqual(model.read_hit('A'), 1)
        # A raw non-snooping device observation, outside the permitted
        # CPU-cache-hit interface, can miss the newer dirty CPU data.
        self.assertEqual(word(model.backing), 0)
        model.revoke('A')
        model.collect_dirty('A')
        model.complete_writeback()
        self.assertEqual(word(model.backing), 1)
        # Cache maintenance and device ownership/completion still have to
        # follow the real platform contract (covered in G04).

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

        next_url = f'https://site.invalid/{TOPIC}/{NEXT}/'
        guide_url = f'https://site.invalid/{TOPIC}/'
        self.assertIn(next_url, [urljoin(url, link) for link in body.links])
        self.assertIn(guide_url, [urljoin(url, link) for link in body.links])
        for route in (TOPIC, f'{TOPIC}/{NEXT}'):
            other_page = ArticleContent((site / route / 'index.html').read_text(encoding='utf-8'))
            self.assertIn(url, [urljoin(f'https://site.invalid/{route}/', link)
                                for link in other_page.links])


if __name__ == '__main__':
    unittest.main()
