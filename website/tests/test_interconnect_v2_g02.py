"""Check the G02 teaching model (not an implementation of a commercial protocol)."""

from pathlib import Path
from collections import namedtuple
import json
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
TOPIC = 'interconnect-v2/07-coherent-interconnect'
SLUG = 'g02-msi-mesi-transactions'
FIGURES = ('g02-upgrade.svg', 'g02-dirty-read.svg',
           'g02-write-miss.svg', 'g02-mesi-first-read.svg')
Snapshot = namedtuple('Snapshot', 'a b backing latest responsibility')


def check_invariants(test, snapshot):
    """Stable permissions only; waiting is represented as no usable access."""
    a, b, backing, latest, responsible = snapshot
    valid = [(state, value) for state, value in (a, b)
             if state in ('S', 'M', 'E')]
    writers = sum(state in ('M', 'E') for state, _ in valid)
    test.assertLessEqual(writers, 1)
    if writers:
        test.assertEqual(len(valid), 1)
    for _, value in valid:
        test.assertEqual(value, latest)
    if responsible == 'L':
        test.assertEqual(backing, latest)
    elif responsible in ('A', 'B'):
        test.assertEqual((a if responsible == 'A' else b)[1], latest)
    else:
        test.assertEqual(responsible, 'H')


class G02Tests(unittest.TestCase):
    def test_line_geometry_and_partial_writes(self):
        self.assertEqual(0x1008 // 64 * 64, 0x1000)
        data = bytearray(range(64))
        data[8:12] = (0).to_bytes(4, 'little')
        old = bytes(data)
        for value in (1, 2):
            data[8:12] = value.to_bytes(4, 'little')
            self.assertEqual(int.from_bytes(data[8:12], 'little'), value)
            self.assertEqual(data[:8] + data[12:], old[:8] + old[12:])

    def test_permission_and_data_handoff_snapshots(self):
        shared = Snapshot(('S', 0), ('S', 0), 0, 0, 'L')
        dirty = Snapshot(('M', 1), ('I', None), 0, 1, 'A')
        upgrade = [
            shared,
            Snapshot(('S', 0), ('I', None), 0, 0, 'L'),
            Snapshot(('M', 0), ('I', None), 0, 0, 'A'),
            dirty,
        ]
        shared_read = [
            dirty,
            Snapshot(('WAIT', 1), ('WAIT', None), 0, 1, 'A'),
            Snapshot(('WAIT', 1), ('WAIT', None), 0, 1, 'H'),
            Snapshot(('WAIT', 1), ('WAIT', None), 1, 1, 'L'),
            Snapshot(('S', 1), ('S', 1), 1, 1, 'L'),
        ]
        write_miss = [
            dirty,
            Snapshot(('I', 1), ('WAIT', None), 0, 1, 'A'),
            Snapshot(('I', None), ('WAIT', None), 0, 1, 'H'),
            Snapshot(('I', None), ('M', 1), 0, 1, 'B'),
            Snapshot(('I', None), ('M', 2), 0, 2, 'B'),
        ]
        for trace in (upgrade, shared_read, write_miss):
            for snapshot in trace:
                check_invariants(self, snapshot)
        self.assertEqual(shared_read[-1].b, ('S', 1))
        self.assertEqual(write_miss[-1].b, ('M', 2))
        self.assertEqual(write_miss[-1].backing, 0)

    def test_published_page_and_svg(self):
        source = ROOT / 'series' / TOPIC
        site = ROOT / '.site-build/site'
        page = (site / TOPIC / SLUG / 'index.html').read_text()
        self.assertIn('一个核心写入共享缓存行时，其他副本怎样变化？', page)
        self.assertIn(
            f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{TOPIC}/{SLUG}/">',
            page,
        )
        self.assertIn('md-nav__link--active', page)
        self.assertIn('site-breadcrumbs', page)
        search = json.loads((site / 'search/search_index.json').read_text())
        self.assertEqual(sum(e['location'] == f'{TOPIC}/{SLUG}/'
                             for e in search['docs']), 1)
        for name in FIGURES:
            with self.subTest(figure=name):
                ET.parse(source / 'assets' / name)
                self.assertTrue((site / TOPIC / 'assets' / name).is_file())
                self.assertIn(name, page)
        self.assertIn(SLUG, (site / TOPIC / 'index.html').read_text())


if __name__ == '__main__':
    unittest.main()
