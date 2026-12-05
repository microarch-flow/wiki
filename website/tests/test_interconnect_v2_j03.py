"""Check the selected CXL.cache teaching flow and its published page.

This is an abstract one-line example, not a protocol implementation. The
model intentionally chooses no conflicting requests and a host writeback at
the end of the final shared read.
"""
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
TOPIC = "interconnect-v2/10-memory-fabric"
SLUG = "j03-cxl-cache-and-coherence"
TITLE = "设备缓存主机内存时，怎样保证数据副本一致？"
FIGURES = ("j03-shared-read.svg", "j03-host-write-invalidate.svg",
           "j03-device-own-and-forward.svg", "j03-hdm-coherence-modes.svg")
SOURCE = ROOT / "series" / TOPIC
SITE = ROOT / ".site-build/site"
LINE_ADDRESS = 0x1000
Y_ADDRESS = 0x1008


def word(line):
    return int.from_bytes(line[8:12], "little")


def updated(line, value):
    return line[:8] + value.to_bytes(4, "little") + line[12:]


class ArticleLinks(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.article = False
        self.links = []
        self.images = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.article = True
        elif self.article and tag == "a":
            self.links.append(attrs.get("href", ""))
        elif self.article and tag == "img":
            self.images.append((attrs.get("src", ""), attrs.get("alt", "")))

    def handle_endtag(self, tag):
        if tag == "article":
            self.article = False


class CXLCacheArticleTests(unittest.TestCase):
    def test_selected_permission_and_data_flow(self):
        self.assertEqual(Y_ADDRESS // 64 * 64, LINE_ADDRESS)
        self.assertEqual(Y_ADDRESS - LINE_ADDRESS, 8)
        backing = updated(bytes(range(64)), 7)
        original = backing
        cpu, dev = backing, None
        c_state, a_state = "S", "I"

        # RdShared: data + GO-S with the same CQID. The selected implementation
        # installs a reusable cache line after both; no general fixed arrival
        # order or early-consumption prohibition is asserted.
        req_cqid = 0x21
        data, go = (req_cqid, backing), (req_cqid, "S")
        self.assertEqual(data[0], go[0])
        dev, a_state = data[1], go[1]
        self.assertEqual((c_state, word(cpu), a_state, word(dev)), ("S", 7, "S", 7))

        # SnpInv removes the clean device copy before conflicting CPU write.
        snp_uqid = 0x31
        a_state, dev = "I", None
        rsp = (snp_uqid, "RspIHitSE")
        self.assertEqual(rsp, (snp_uqid, "RspIHitSE"))
        c_state, cpu = "M", updated(cpu, 8)
        self.assertEqual((word(cpu), word(backing)), (8, 7))
        self.assertIsNone(dev)

        # RdOwn obtains a genuinely modified line (GO-M), rather than a
        # clean line with GO-E. The host passes on dirty responsibility.
        req_cqid = 0x22
        data, go = (req_cqid, cpu), (req_cqid, "M")
        self.assertNotEqual(data[1], backing)
        c_state, cpu = "I", None
        self.assertEqual(data[0], go[0])
        a_state, dev = go[1], updated(data[1], 9)
        self.assertEqual((a_state, word(dev), word(backing)), ("M", 9, 7))

        # SnpData with RspSFwdM: response alone does not complete the snoop.
        snp_uqid = 0x32
        a_state = "S"
        response = (snp_uqid, "RspSFwdM")
        forwarded = (snp_uqid, dev)
        for order in ((response, forwarded), (forwarded, response)):
            received_rsp = received_data = False
            for i, message in enumerate(order):
                self.assertEqual(message[0], snp_uqid)
                received_rsp |= isinstance(message[1], str)
                received_data |= isinstance(message[1], bytes)
                self.assertEqual(received_rsp and received_data, i == 1)
        c_state, cpu = "S", forwarded[1]
        self.assertEqual(word(cpu), 9)
        self.assertEqual(word(backing), 7)  # CPU supply is not a DRAM write.
        backing = forwarded[1]  # chosen eventual host writeback
        self.assertEqual((c_state, a_state, word(cpu), word(dev), word(backing)),
                         ("S", "S", 9, 9, 9))
        self.assertEqual(backing[:8] + backing[12:], original[:8] + original[12:])

    def test_page_and_figures(self):
        relative = f"{TOPIC}/{SLUG}/"
        page = (SITE / relative / "index.html").read_text()
        body = ArticleLinks(page)
        self.assertIn(TITLE, page)
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{relative}">', page)
        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)
        self.assertIsNotNone(crumb)
        self.assertIn("系统级内存互连", crumb.group(1))

        images = {Path(src).name: alt for src, alt in body.images}
        for figure in FIGURES:
            self.assertTrue(images[figure], figure)
            xml = ET.parse(SOURCE / "assets" / figure).getroot()
            ns = "{http://www.w3.org/2000/svg}"
            self.assertIsNotNone(xml.find(ns + "title"), figure)
            self.assertIsNotNone(xml.find(ns + "desc"), figure)
            self.assertTrue((SITE / TOPIC / "assets" / figure).is_file())
        for href in [*body.links, *(src for src, _ in body.images)]:
            target = urlsplit(urljoin("https://site.invalid/" + relative, href))
            if target.netloc != "site.invalid":
                continue
            path = SITE / unquote(target.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            self.assertTrue(path.is_file(), href)
        guide = ArticleLinks((SITE / TOPIC / "index.html").read_text())
        self.assertIn(SLUG + "/", guide.links)
        for predecessor in ("j01-cxl-io-cache-mem-semantics",
                            "j02-cxl-memory-access-and-hdm-decoder"):
            previous = ArticleLinks((SITE / TOPIC / predecessor / "index.html").read_text())
            self.assertIn("../" + SLUG + "/", previous.links)
        records = json.loads((SITE / "search/search_index.json").read_text())["docs"]
        self.assertEqual(sum(r["location"] == relative for r in records), 1)


if __name__ == "__main__":
    unittest.main()
