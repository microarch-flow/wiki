"""Recompute selected ACE/CHI paths in G05 and test the published article.

The small state machines exercise the paths chosen in the article (CHI
IHI 0050E.c, in particular the state/response and DataID tables). They do
not implement a commercial controller, a complete protocol conformance
suite, or real link timing.
"""

from collections import Counter
from dataclasses import dataclass, replace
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
SLUG = 'g05-ace-chi-coherent-interconnect'
PREVIOUS = 'g04-coherence-ordering-and-io'
TITLE = '一致性事务怎样经过真实的片上互连？'
FIGURES = (
    'g05-ace-readshared.svg', 'g05-chi-roles.svg', 'g05-chi-dirty-read.svg',
    'g05-chi-dmt.svg', 'g05-chi-retry.svg',
)
A, B, H, M = 1, 2, 16, 32
REQ_ID = 0x21
SNP_ID = 0x52
COMP_ID = 0x33
MEM_ID = 0x40
LINE_SIZE = 64
X_OFFSET = 8
Y_OFFSET = 12
# E.c Table 2-15: a full 64 B line on a 256-bit data interface.
DATA_BYTES = 256 // 8
DATA_OFFSETS = {0b00: 0, 0b10: 32}


def word(data, offset=X_OFFSET):
    return int.from_bytes(data[offset:offset + 4], 'little')


def set_word(data, value, offset=X_OFFSET):
    data[offset:offset + 4] = value.to_bytes(4, 'little')


class ChosenLine:
    """One line; selected shared-dirty or dirty-responsibility transfer path."""

    def __init__(self):
        self.backing = bytearray(range(LINE_SIZE))
        set_word(self.backing, 0)
        latest = bytearray(self.backing)
        set_word(latest, 1)
        set_word(latest, 9, Y_OFFSET)  # preserve another dirty word
        self.data = {A: latest}
        self.state = {A: 'UD', B: 'I'}
        self.dirty_owner = A

    def shared_snoop(self):
        if self.state[A] != 'UD':
            raise ValueError('this path starts from UD')
        self.state[A] = 'SD'
        return bytes(self.data[A])

    def unique_snoop(self):
        if self.state[A] != 'UD':
            raise ValueError('this path starts from UD')
        self.state[A] = 'I'
        # During handoff the response/receiving transaction retains the only
        # latest copy until it is installed; backing is still stale.
        self.dirty_owner = 'in handoff'
        return bytes(self.data.pop(A))

    def install(self, data, state, pass_dirty=False):
        if self.state[B] != 'I' or len(data) != LINE_SIZE:
            raise ValueError('line needs a complete fill')
        if state == 'UD' and not (pass_dirty and self.state[A] == 'I'
                                  and self.dirty_owner == 'in handoff'):
            raise ValueError('unique dirty installation lacks revoked old owner')
        if state == 'SC' and not (self.state[A] == 'SD' and not pass_dirty):
            raise ValueError('unexpected state for selected shared path')
        self.data[B] = bytearray(data)
        self.state[B] = state
        if pass_dirty:
            self.dirty_owner = B

    def store(self, node, value):
        if self.state[node] != 'UD':
            raise PermissionError('write requires unique writable line')
        set_word(self.data[node], value)


class AceSharedReturn:
    """Collect CR and CD independently for the chosen ReadShared path."""

    def __init__(self):
        self.cr = None
        self.cd = None
        self.r_received = False

    def cr_response(self, data_transfer, pass_dirty, is_shared):
        self.cr = (data_transfer, pass_dirty, is_shared)

    def cd_data(self, data):
        self.cd = bytes(data)

    def return_r(self):
        if self.cr != (1, 0, 1) or self.cd is None or len(self.cd) != LINE_SIZE:
            return None
        return self.cd, (1, 0)  # RRESP IsShared, PassDirty for this path

    def receive_final_r(self):
        if self.return_r() is None:
            raise ValueError('no full return')
        self.r_received = True

    def rack(self):
        if not self.r_received:
            raise ValueError('RACK requires the complete R reception')
        return True


@dataclass(frozen=True)
class DataPacket:
    src: int
    tgt: int
    txn: int
    home: int
    dbid: int
    resp: str
    pass_dirty: bool
    data_id: int
    data: bytes


def packets(data, src, tgt, txn, home, dbid, resp, pass_dirty=False):
    if len(data) != LINE_SIZE:
        raise ValueError('the selected example transfers a full line')
    return tuple(DataPacket(src, tgt, txn, home, dbid, resp, pass_dirty,
                            data_id, bytes(data[offset:offset + DATA_BYTES]))
                 for data_id, offset in DATA_OFFSETS.items())


class RequesterFill:
    """Aggregate two CompData data portions and recover the CompAck key."""

    def __init__(self, source, home=H, req_id=REQ_ID):
        self.source, self.home, self.req_id = source, home, req_id
        self.received = {}
        self.response = None

    def receive(self, packet):
        if (packet.src, packet.tgt, packet.txn, packet.home) != (
                self.source, B, self.req_id, self.home):
            return False
        if packet.data_id not in DATA_OFFSETS or len(packet.data) != DATA_BYTES:
            return False
        response = (packet.dbid, packet.resp, packet.pass_dirty)
        if self.response is not None and response != self.response:
            return False
        if packet.data_id in self.received:
            return False
        self.response = response
        self.received[packet.data_id] = packet.data
        return True

    @property
    def complete(self):
        return self.received.keys() == DATA_OFFSETS.keys()

    def full_data(self):
        if not self.complete:
            raise ValueError('full line not received')
        return b''.join(self.received[data_id]
                        for data_id in sorted(DATA_OFFSETS, key=DATA_OFFSETS.get))

    def comp_ack(self):
        if not self.complete:
            raise ValueError('must finish the selected full-data return')
        return B, self.home, self.response[0]  # SrcID/TgtID/TxnID=DBID


class HomeRead:
    """Match the H-originated snoop to B's request; hold completion until Ack."""

    def __init__(self, completion_id=COMP_ID):
        self.request = (B, H, REQ_ID)
        self.snoop = (H, A, SNP_ID)  # A is logical destination, no SNP TgtID
        self.completion_id = completion_id
        self.snoop_result = None
        self.acked = False

    def snoop_data(self, src, tgt, txn, response, pass_dirty, data):
        if (src, tgt, txn) != (A, H, self.snoop[2]) or len(data) != LINE_SIZE:
            return False
        self.snoop_result = response, pass_dirty, bytes(data)
        return True

    def comp_data(self, unique=False):
        if self.snoop_result is None:
            raise ValueError('the selected path needs snoop data')
        response, pass_dirty, data = self.snoop_result
        if (response, pass_dirty) != (('I', True) if unique else ('SD', False)):
            raise ValueError('unexpected response for the selected state path')
        return packets(data, H, B, self.request[2], H, self.completion_id,
                       'UD' if unique else 'SC', pass_dirty)

    def comp_ack(self, key):
        if key != (B, H, self.completion_id):
            return False
        self.acked = True
        return True

    def can_snoop_requester(self):
        return self.acked  # chosen same-line read/CompAck path


class LinkCredits:
    """Selected established channel, one available credit per Flit."""

    def __init__(self, count):
        self.available = count

    def send(self):
        if self.available == 0:
            raise ValueError('no L-Credit')
        self.available -= 1

    def returned(self):
        self.available += 1


class RetryRequest:
    """One rejected request and a pool keyed by grant issuer and type."""

    def __init__(self):
        self.credits = Counter()
        self.needed_type = None
        self.sent = False
        self.accepted = False
        self.completed = False

    def first(self, link):
        link.send()
        self.sent = True
        return {'TxnID': REQ_ID, 'AllowRetry': 1, 'PCrdType': 0}

    def retry_ack(self, issuer, txn, pcrd_type):
        if not self.sent or issuer != H or txn != REQ_ID:
            return False
        self.needed_type = pcrd_type
        return True

    def grant(self, issuer, pcrd_type):
        # A Grant can precede RetryAck and is not bound to an original TxnID.
        self.credits[issuer, pcrd_type] += 1

    @property
    def can_retry(self):
        return (self.needed_type is not None
                and not self.accepted
                and self.credits[H, self.needed_type] > 0)

    def retry(self, link):
        if not self.can_retry:
            raise ValueError('both RetryAck and matching P-Credit are required')
        link.send()
        self.credits[H, self.needed_type] -= 1
        self.accepted = True
        return {'TxnID': REQ_ID, 'AllowRetry': 0, 'PCrdType': self.needed_type}

    def pcrd_return(self, link, pcrd_type):
        if not self.can_retry or self.needed_type != pcrd_type:
            raise ValueError('both RetryAck and matching P-Credit are required')
        link.send()
        self.credits[H, pcrd_type] -= 1
        self.needed_type = None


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


class G05Tests(unittest.TestCase):
    def test_ace_readshared_data_response_and_rack(self):
        # Check the two independent response components. This join is for
        # graphics/teaching; it is not a claim about physical timing.
        for order in permutations(('CR', 'CD')):
            with self.subTest(order=order):
                line = ChosenLine()
                ret = AceSharedReturn()
                latest = line.shared_snoop()
                for i, event in enumerate(order):
                    if event == 'CR':
                        ret.cr_response(data_transfer=1, pass_dirty=0, is_shared=1)
                    else:
                        ret.cd_data(latest)
                    if i == 0:
                        self.assertIsNone(ret.return_r())
                data, (is_shared, pass_dirty) = ret.return_r()
                self.assertEqual((is_shared, pass_dirty), (1, 0))
                line.install(data, 'SC')
                with self.assertRaises(ValueError):
                    ret.rack()
                ret.receive_final_r()
                self.assertTrue(ret.rack())
                self.assertEqual(line.state, {A: 'SD', B: 'SC'})
                self.assertEqual((word(line.data[A]), word(line.data[B])), (1, 1))
                self.assertEqual(line.dirty_owner, A)
                self.assertEqual(word(line.backing), 0)

    def test_chi_dirty_shared_read_and_dataid_reassembly(self):
        self.assertEqual(DATA_BYTES, 32)
        self.assertEqual(len(DATA_OFFSETS) * DATA_BYTES, LINE_SIZE)
        self.assertEqual(0x1000 + DATA_OFFSETS[0b10], 0x1020)
        for order in permutations((0, 1)):
            with self.subTest(order=order):
                line = ChosenLine()
                home = HomeRead()
                with self.assertRaises(ValueError):
                    home.comp_data()
                data = line.shared_snoop()
                self.assertFalse(home.snoop_data(A, H, REQ_ID, 'SD', False, data))
                self.assertTrue(home.snoop_data(A, H, SNP_ID, 'SD', False, data))
                flits = home.comp_data()
                self.assertEqual({p.data_id for p in flits}, {0b00, 0b10})
                self.assertEqual([(p.src, p.tgt, p.txn, p.home, p.dbid)
                                  for p in flits], [(H, B, REQ_ID, H, COMP_ID)] * 2)
                receiver = RequesterFill(source=H)
                first, second = (flits[i] for i in order)
                self.assertFalse(receiver.receive(replace(first, txn=SNP_ID)))
                self.assertFalse(receiver.receive(replace(first, data_id=0b01)))
                self.assertTrue(receiver.receive(first))
                self.assertFalse(receiver.complete)
                with self.assertRaises(ValueError):
                    receiver.full_data()
                with self.assertRaises(ValueError):
                    receiver.comp_ack()
                self.assertFalse(home.can_snoop_requester())
                self.assertFalse(receiver.receive(replace(second, dbid=MEM_ID)))
                self.assertTrue(receiver.receive(second))
                self.assertEqual(receiver.full_data(), data)
                _, state, pd = receiver.response
                self.assertEqual((state, pd), ('SC', False))
                line.install(receiver.full_data(), state, pd)
                self.assertEqual(line.state, {A: 'SD', B: 'SC'})
                self.assertEqual(line.dirty_owner, A)
                self.assertEqual(word(line.data[B]), 1)
                self.assertEqual(word(line.backing), 0)

                # CompAck returns DBID and HomeNID, not B's original TxnID.
                self.assertFalse(home.comp_ack((B, H, REQ_ID)))
                self.assertFalse(home.can_snoop_requester())
                self.assertEqual(receiver.comp_ack(), (B, H, COMP_ID))
                self.assertTrue(home.comp_ack(receiver.comp_ack()))
                self.assertTrue(home.can_snoop_requester())

    def test_chi_readunique_moves_dirty_responsibility_and_preserves_bytes(self):
        line = ChosenLine()
        home = HomeRead()
        before = bytes(line.data[A])
        with self.assertRaises(PermissionError):
            line.store(B, 2)
        data = line.unique_snoop()
        # Selected E.c SnpUnique from UD: SnpRespData_I_PD.
        self.assertEqual(line.state, {A: 'I', B: 'I'})
        self.assertEqual(line.dirty_owner, 'in handoff')
        self.assertTrue(home.snoop_data(A, H, SNP_ID, 'I', True, data))
        receiver = RequesterFill(source=H)
        for packet in home.comp_data(unique=True):
            self.assertTrue(receiver.receive(packet))
            self.assertEqual((packet.resp, packet.pass_dirty), ('UD', True))
            if not receiver.complete:
                with self.assertRaises(PermissionError):
                    line.store(B, 2)
        # Selected CompData_UD_PD returns current data, uniqueness and debt.
        _, state, pd = receiver.response
        line.install(receiver.full_data(), state, pd)
        self.assertEqual(line.state, {A: 'I', B: 'UD'})
        self.assertEqual(line.dirty_owner, B)
        line.store(B, 2)
        self.assertEqual(word(line.data[B]), 2)
        self.assertEqual(word(line.data[B], Y_OFFSET), 9)
        self.assertEqual(line.data[B][:X_OFFSET] + line.data[B][X_OFFSET + 4:],
                         before[:X_OFFSET] + before[X_OFFSET + 4:])
        self.assertEqual(word(line.backing), 0)

    def test_chi_dmt_uses_return_destination_and_home_completion(self):
        # Independent branch: both RN I; lower storage L holds x=1.
        lower_data = bytearray(ChosenLine().backing)
        set_word(lower_data, 1)
        return_nid, return_txn = B, REQ_ID
        read_no_snp = {'SrcID': H, 'TgtID': M, 'TxnID': MEM_ID,
                       'ReturnNID': return_nid, 'ReturnTxnID': return_txn}
        # E.c Fig. 5-1: SN forms a DAT directly to RN using the two return
        # fields. HomeNID and DBID point the resulting CompAck back at H.
        direct = packets(lower_data, src=read_no_snp['TgtID'],
                         tgt=read_no_snp['ReturnNID'],
                         txn=read_no_snp['ReturnTxnID'],
                         home=read_no_snp['SrcID'], dbid=read_no_snp['TxnID'],
                         resp='UC')
        receiver = RequesterFill(source=M)
        home = HomeRead(completion_id=MEM_ID)
        for packet in reversed(direct):
            self.assertEqual((packet.src, packet.tgt, packet.txn),
                             (M, B, REQ_ID))
            self.assertTrue(receiver.receive(packet))
        self.assertEqual(word(receiver.full_data()), 1)
        self.assertEqual(receiver.response, (MEM_ID, 'UC', False))
        self.assertFalse(home.comp_ack((B, H, REQ_ID)))
        self.assertFalse(home.can_snoop_requester())
        self.assertEqual(receiver.comp_ack(), (B, H, MEM_ID))
        self.assertTrue(home.comp_ack(receiver.comp_ack()))
        self.assertTrue(home.can_snoop_requester())
        self.assertIsNone(home.snoop_result)  # no required snoops in this branch
        # With these assumptions, a two-segment H-staged transfer delivers
        # two full payloads vs one direct payload; not physical link bytes.
        staged_m_h = packets(lower_data, M, H, MEM_ID, H, MEM_ID, 'UC')
        staged_h_b = packets(lower_data, H, B, REQ_ID, H, COMP_ID, 'UC')
        direct_bytes = sum(len(packet.data) for packet in direct)
        staged_bytes = sum(len(packet.data) for packet in staged_m_h + staged_h_b)
        self.assertEqual((len(direct), direct_bytes), (2, 64))
        self.assertEqual((len(staged_m_h + staged_h_b), staged_bytes), (4, 128))

    def test_retry_requires_both_ack_and_matching_protocol_credit(self):
        for order in permutations(('RetryAck', 'PCrdGrant')):
            with self.subTest(order=order):
                request = RetryRequest()
                link = LinkCredits(2)
                self.assertEqual(request.first(link),
                                 {'TxnID': REQ_ID, 'AllowRetry': 1, 'PCrdType': 0})
                self.assertTrue(request.sent)
                self.assertFalse(request.retry_ack(H, COMP_ID, 3))  # wrong TxnID
                request.grant(H, 4)  # wrong type
                request.grant(M, 3)  # wrong issuer
                self.assertFalse(request.can_retry)
                for i, event in enumerate(order):
                    if event == 'RetryAck':
                        self.assertTrue(request.retry_ack(H, REQ_ID, 3))
                    else:
                        request.grant(H, 3)
                    if i == 0:
                        self.assertFalse(request.can_retry)
                        with self.assertRaises(ValueError):
                            request.retry(link)
                self.assertTrue(request.can_retry)
                self.assertFalse(request.accepted)
                self.assertEqual(link.available, 1)  # grants are not L-Credit

                # Exhaust the link separately. It cannot consume P-Credit
                # until a retry REQ can be sent.
                link.send()
                with self.assertRaises(ValueError):
                    request.retry(link)
                self.assertEqual(request.credits[H, 3], 1)
                link.returned()
                self.assertEqual(request.retry(link),
                                 {'TxnID': REQ_ID, 'AllowRetry': 0, 'PCrdType': 3})
                self.assertTrue(request.accepted)
                self.assertFalse(request.completed)
                self.assertFalse(request.can_retry)
                self.assertEqual(request.credits[H, 3], 0)
                self.assertEqual(request.credits[H, 4], 1)
                self.assertEqual(request.credits[M, 3], 1)
                self.assertEqual(link.available, 0)

    def test_link_credit_and_protocol_credit_return_are_distinct(self):
        link = LinkCredits(2)
        link.send()
        link.send()
        self.assertEqual(link.available, 0)
        with self.assertRaises(ValueError):
            link.send()
        link.returned()
        self.assertEqual(link.available, 1)
        link.send()
        self.assertEqual(link.available, 0)
        # A no-longer-needed retry credit can be returned instead of being
        # used for a second REQ. Returning L-Credit is not PCrdReturn.
        request = RetryRequest()
        req_link = LinkCredits(1)
        request.first(req_link)
        request.grant(H, 3)
        req_link.returned()
        with self.assertRaises(ValueError):
            request.pcrd_return(req_link, 3)  # early grant alone is not enough
        self.assertEqual(request.credits[H, 3], 1)
        self.assertEqual(req_link.available, 1)
        self.assertTrue(request.retry_ack(H, REQ_ID, 3))
        req_link.send()
        with self.assertRaises(ValueError):
            request.pcrd_return(req_link, 3)  # no link credit
        self.assertEqual(request.credits[H, 3], 1)
        req_link.returned()
        request.pcrd_return(req_link, 3)
        self.assertEqual(request.credits[H, 3], 0)
        self.assertEqual(req_link.available, 0)
        self.assertFalse(request.can_retry)
        self.assertFalse(request.accepted)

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
            other_page = ArticleContent((site / route / 'index.html').read_text(encoding='utf-8'))
            self.assertIn(url, [urljoin(f'https://site.invalid/{route}/', link)
                                for link in other_page.links])


if __name__ == '__main__':
    unittest.main()
