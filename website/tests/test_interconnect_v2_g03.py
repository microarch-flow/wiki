"""Recompute the G03 teaching examples and check their published page.

The small event models below exercise the explicitly selected protocol rules;
they are not implementations of a commercial coherence protocol.
"""

from itertools import permutations
from pathlib import Path
import json
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
TOPIC = 'interconnect-v2/07-coherent-interconnect'
SLUG = 'g03-snoop-directory-transients'
FIGURES = (
    'g03-snoop-vs-directory.svg', 'g03-concurrent-upgrades.svg',
    'g03-data-and-acks.svg', 'g03-writeback-race.svg',
    'g03-false-sharing.svg',
)
CACHE_IDS = ('A', 'B', 'C', 'D', 'E', 'F', 'G', 'J')
LINE_SIZE = 64
X_OFFSET = 8
Y_OFFSET = 12


def word(data, offset):
    return int.from_bytes(data[offset:offset + 4], 'little')


def store_word(data, offset, value):
    data[offset:offset + 4] = value.to_bytes(4, 'little')


def sharer_bitmap(sharers):
    return sum(1 << index for index, node in enumerate(CACHE_IDS)
               if node in sharers)


def decode_sharers(bitmap):
    return {node for index, node in enumerate(CACHE_IDS)
            if bitmap & (1 << index)}


class SerialLine:
    """One Home, one active transaction; queued Upgrade is not a grant."""

    def __init__(self, initial_data):
        self.backing = bytes(initial_data)
        self.data = {node: bytearray(initial_data) for node in 'ABC'}
        self.shared = set(self.data)
        self.owner = None
        self.active = None
        self.queue = []
        self.pending = set()

    def submit_upgrade(self, txn, requester):
        if requester not in self.shared:
            raise ValueError('Upgrade requires an existing shared copy')
        self.queue.append((txn, requester))

    def select(self):
        if self.active is not None:
            raise ValueError('active line transaction has not completed')
        self.active = self.queue.pop(0)
        _, requester = self.active
        if requester not in self.shared:
            self.active = None
            return 'RetryGetM'
        self.pending = self.shared - {requester}
        return 'Inv'

    def inv_and_ack(self, txn, target):
        if self.active is None or txn != self.active[0]:
            return False
        if target not in self.pending:
            return False
        self.shared.remove(target)
        del self.data[target]  # any stale physical bits are not usable
        self.pending.remove(target)
        return True

    def grant_upgrade(self):
        if self.active is None or self.pending:
            return False
        _, requester = self.active
        if self.shared != {requester} or self.owner is not None:
            return False
        self.shared.clear()
        self.owner = requester
        return True

    def done(self, txn):
        if self.active is None or self.active[0] != txn:
            raise ValueError('Done must match the active transaction')
        self.active = None

    def transfer_owner(self, txn, requester):
        if self.active is not None or self.owner is None:
            raise ValueError('requires an idle Home and exclusive owner')
        self.active = (txn, requester)
        old = self.owner
        latest = self.data.pop(old)  # RecallI removes old permission
        self.owner = None
        self.data[requester] = bytearray(latest)  # hand off 64 B, not L
        self.owner = requester  # data and GrantM installed

    def store(self, requester, offset, value):
        if self.owner != requester:
            raise PermissionError('cannot Store without M')
        store_word(self.data[requester], offset, value)


class WritebackJoin:
    """Pair a PutM with EvictNotice for the already active GetS."""

    def __init__(self, line, generation, owner, read_txn):
        self.line = line
        self.generation = generation
        self.owner = owner
        self.read_txn = read_txn
        self.puts = {}
        self.notices = set()
        self.backing = None

    def current(self, key):
        return key[:3] == (self.line, self.generation, self.owner)

    def put(self, key, data):
        if self.current(key):
            self.puts[key] = bytes(data)

    def notice(self, key, read_txn):
        if self.current(key) and read_txn == self.read_txn:
            self.notices.add(key)

    def complete(self):
        matched = self.notices & self.puts.keys()
        if len(matched) != 1:
            return None
        key = matched.pop()
        self.backing = self.puts[key]
        return key[3], self.backing  # PutAck's tW and B's returned shared data


class G03Tests(unittest.TestCase):
    def test_probe_targets_and_directory_capacity(self):
        endpoints = set(CACHE_IDS)
        shared = {'A', 'B', 'C'}
        requester = 'A'
        broadcast = endpoints - {requester}
        directed = decode_sharers(sharer_bitmap(shared)) - {requester}
        self.assertEqual(broadcast, {'B', 'C', 'D', 'E', 'F', 'G', 'J'})
        self.assertEqual(directed, {'B', 'C'})
        self.assertEqual(broadcast & shared, directed)
        # All probed endpoints reply once in this teaching comparison.
        deliveries = {name: len(targets) * 2 for name, targets in
                      [('broadcast', broadcast), ('directory', directed)]}
        self.assertEqual(deliveries, {'broadcast': 14, 'directory': 4})
        self.assertEqual(deliveries['broadcast'] - deliveries['directory'], 10)
        # Conservative extra entries remain safe; false negatives do not.
        actual_others = shared - {requester}
        self.assertTrue(actual_others <= decode_sharers(sharer_bitmap(shared | {'D'})))
        self.assertFalse(actual_others <= decode_sharers(sharer_bitmap(shared - {'B'})))
        accumulated = set()
        bitmaps = [sharer_bitmap(accumulated)]
        for node in 'ABC':
            accumulated.add(node)
            bitmaps.append(sharer_bitmap(accumulated))
        self.assertEqual([f'{b:08b}' for b in bitmaps],
                         ['00000000', '00000001', '00000011', '00000111'])
        self.assertEqual(sharer_bitmap(set(CACHE_IDS)), 0xFF)
        entries = (1 << 30) // LINE_SIZE
        bitmap_bytes = entries * 64 // 8
        self.assertEqual(entries, 1 << 24)
        self.assertEqual(bitmap_bytes, 128 * (1 << 20))

    def test_queued_upgrade_must_revalidate_and_fetch_latest_data(self):
        initial = bytearray(range(LINE_SIZE))
        store_word(initial, X_OFFSET, 0)
        store_word(initial, Y_OFFSET, 0)
        model = SerialLine(initial)
        model.submit_upgrade('tA', 'A')
        model.submit_upgrade('tB', 'B')
        self.assertEqual(model.select(), 'Inv')
        with self.assertRaises(ValueError):
            model.select()  # not safe to overlap the two upgrades
        self.assertEqual(model.pending, {'B', 'C'})
        self.assertFalse(model.grant_upgrade())
        with self.assertRaises(PermissionError):
            model.store('A', X_OFFSET, 1)
        self.assertTrue(model.inv_and_ack('tA', 'B'))
        self.assertEqual(model.queue, [('tB', 'B')])
        self.assertNotIn('B', model.shared)
        self.assertFalse(model.inv_and_ack('tA', 'B'))  # duplicate
        self.assertFalse(model.inv_and_ack('tB', 'C'))  # wrong transaction
        self.assertFalse(model.grant_upgrade())
        self.assertTrue(model.inv_and_ack('tA', 'C'))
        self.assertTrue(model.grant_upgrade())
        model.store('A', X_OFFSET, 1)
        model.store('A', Y_OFFSET, 9)  # another modified word in latest line
        model.done('tA')
        self.assertEqual(model.select(), 'RetryGetM')
        self.assertEqual(model.owner, 'A')
        self.assertEqual(word(model.backing, X_OFFSET), 0)
        with self.assertRaises(PermissionError):
            model.store('B', X_OFFSET, 2)
        model.transfer_owner('tB-new', 'B')
        self.assertEqual(model.shared, set())
        self.assertEqual(set(model.data), {'B'})
        self.assertEqual(word(model.data['B'], X_OFFSET), 1)
        model.store('B', X_OFFSET, 2)
        model.done('tB-new')
        self.assertEqual(word(model.data['B'], X_OFFSET), 2)
        self.assertEqual(word(model.data['B'], Y_OFFSET), 9)
        self.assertEqual(model.data['B'][:8] + model.data['B'][16:],
                         initial[:8] + initial[16:])
        self.assertEqual(model.backing, initial)

    def test_split_data_and_permission_arrival_orders(self):
        # Grant may arrive after all Ack but on either side of Data.
        seen_orders = set()
        for order in permutations(('A', 'B', 'C', 'D_DATA', 'D_GRANT')):
            if any(order.index(ack) > order.index('D_GRANT') for ack in 'ABC'):
                continue
            seen_orders.add(order.index('D_DATA') < order.index('D_GRANT'))
            with self.subTest(order=order):
                pending = set('ABC')
                holders = set('ABC')
                data_valid = grant_valid = False
                writes = []
                for event in order:
                    if event in 'ABC':
                        holders.remove(event)  # revoke before Ack
                        pending.discard(event)
                        # Duplicate confirmation cannot account for another node.
                        pending.discard(event)
                    elif event == 'D_DATA':
                        data_valid = True
                    elif event == 'D_GRANT':
                        self.assertEqual(pending, set())
                        grant_valid = True
                    if data_valid and grant_valid and not writes:
                        writes.append(1)
                        self.assertEqual(holders, set())
                    elif not data_valid or not grant_valid:
                        self.assertEqual(writes, [])
                self.assertEqual(writes, [1])
        self.assertEqual(seen_orders, {False, True})

    def test_writeback_and_recall_join_either_order(self):
        # tW's bytes live in the writeback buffer until PutAck.
        latest = bytearray(range(LINE_SIZE))
        store_word(latest, X_OFFSET, 1)
        key = (0x1000, 7, 'A', 'tW')
        stale_key = (0x1000, 6, 'A', 'oldW')
        unrelated = (0x1000, 7, 'A', 'otherW')
        for order in permutations(('put', 'notice')):
            with self.subTest(order=order):
                merge = WritebackJoin(0x1000, 7, 'A', 'tR')
                buffer = bytes(latest)
                merge.put(stale_key, bytes(LINE_SIZE))
                merge.notice(key, 'wrong-read')
                merge.notice(unrelated, 'tR')
                for i, event in enumerate(order):
                    if event == 'put':
                        merge.put(key, buffer)
                    else:
                        merge.notice(key, 'tR')
                    result = merge.complete()
                    if i == 0:
                        self.assertIsNone(result)
                        self.assertIsNone(merge.backing)
                        self.assertEqual(buffer, latest)
                    else:
                        put_ack, returned = result
                        self.assertEqual(put_ack, 'tW')
                        self.assertEqual(returned, latest)
                        self.assertEqual(merge.backing, latest)
                        self.assertEqual(word(returned, X_OFFSET), 1)
                        buffer = None  # A may release only after matching PutAck
                self.assertIsNone(buffer)

    def test_false_sharing_tracks_entire_line_transfers(self):
        accesses = [('A', 0x1008, 1), ('B', 0x100C, 1),
                    ('A', 0x1008, 2), ('B', 0x100C, 2)]

        def exercise(split):
            addresses = {0x1008: 0x1008, 0x100C: 0x1040 if split else 0x100C}
            lines = {address // LINE_SIZE: bytearray(LINE_SIZE)
                     for address in addresses.values()}
            owners = {0x1008 // LINE_SIZE: 'A'}
            if split:
                owners[addresses[0x100C] // LINE_SIZE] = 'B'
            transferred = 0
            transfer_writes = 0
            states = []
            for requester, field, value in accesses:
                address = addresses[field]
                index, offset = divmod(address, LINE_SIZE)
                if owners[index] != requester:
                    transferred += len(lines[index])
                    transfer_writes += 4
                    owners[index] = requester
                store_word(lines[index], offset, value)
                states.append(tuple(word(lines[a // LINE_SIZE], a % LINE_SIZE)
                                    for a in addresses.values()))
            return transferred, transfer_writes, states

        payload, updated_bytes, states = exercise(split=False)
        self.assertEqual(states, [(1, 0), (1, 1), (2, 1), (2, 2)])
        self.assertEqual(payload, 3 * LINE_SIZE)
        self.assertEqual(updated_bytes, 12)
        self.assertEqual(updated_bytes / payload, 0.0625)
        self.assertEqual(payload * 2, 384)  # H receive and H forward
        self.assertEqual(exercise(split=True), (0, 0, states))

    def test_published_page_and_svg(self):
        source = ROOT / 'series' / TOPIC
        site = ROOT / '.site-build/site'
        page = (site / TOPIC / SLUG / 'index.html').read_text(encoding='utf-8')
        self.assertIn('核心越来越多，怎样定位副本并处理并发访问？', page)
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
