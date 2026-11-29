"""Check the DRAM refresh-scheduling article, timing examples, and site links."""

from html import unescape
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from test_storage_v2_guides import GuideContent


ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / ".site-build/site"
ROUTE = "storage-v2/07-memory-controller/"
SLUG = "g04-refresh-scheduling"
RELATIVE = ROUTE + SLUG + "/"
PREVIOUS = ROUTE + "g03-write-buffer-and-drain/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "控制器怎样在满足刷新期限的同时，尽量减少对普通访问的影响？"
DIAGRAMS = {
    "g04-refresh-deadline.svg", "g04-refresh-shift.svg", "g04-refresh-scope.svg",
}

# CK units for the article's DDR4-1600K example, AL=0, ordinary BL8.
TRAS, TRTP, TWR, TRP, TRFC = 28, 6, 12, 11, 280
TRCD, RL, WL, BURST = 11, 11, 9, 4


def data_window(command, ck):
    """Nominal DQ window, separate from command issue and recovery."""
    latency = {"RD": RL, "WR": WL}[command]
    return ck + latency, ck + latency + BURST


def earliest_refresh(now, last_act, reads, writes):
    """Earliest PRE, REF and post-refresh readiness for one open bank.

    All other banks are already precharged, and unrelated rank/device
    constraints and earlier command spacing have been satisfied. This is
    the article's simplified timing calculation, not a DRAM simulator.
    """
    pre = max(
        [now, last_act + TRAS]
        + [rd + TRTP for rd in reads]
        + [data_window("WR", wr)[1] + TWR for wr in writes]
    )
    ref = pre + TRP
    return pre, ref, ref + TRFC


def read_closed_bank(arrival, available):
    """Independent read to a precharged bank, without other conflicts."""
    act = max(arrival, available)
    rd = act + TRCD
    return act, rd, data_window("RD", rd)


def refresh_balance(now, period, issued):
    """Illustrative refresh ledger with first obligation at one period.

    A positive value counts accrued but unissued obligations; a negative
    value counts advance credit. Accrue an obligation exactly once at
    each nominal point. Only REF issue events spend obligations; tRFC
    recovery constrains later commands but must not debit a second time.
    This accounting alone does not prove compliance with any device spec.
    """
    return now // period - sum(ck <= now for ck in issued)


class StorageV2G04Tests(unittest.TestCase):
    def test_article_is_linked_and_indexed(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertEqual(article.splitlines()[0], "# " + TITLE)

        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{RELATIVE}">', page)
        for location in (ROUTE, PREVIOUS):
            previous = GuideContent((SITE / location / "index.html").read_text(encoding="utf-8"))
            self.assertIn(HOST + RELATIVE, [urljoin(HOST + location, href) for href in previous.links], location)

        index = json.loads((SITE / "search/search_index.json").read_text(encoding="utf-8"))["docs"]
        matches = [item for item in index if unquote(item["location"]) == RELATIVE]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["title"].replace("\u200b", ""), TITLE)

        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        href = re.search(r'href="([^"]+)"', active[0])[1]
        self.assertEqual(urljoin(HOST + RELATIVE, unescape(href)), HOST + RELATIVE)
        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)[1]
        self.assertIn(f'<span aria-current="page">{TITLE}</span>', crumb)
        self.assertIn(HOST + ROUTE, [
            urljoin(HOST + RELATIVE, unescape(href)) for href in re.findall(r'href="([^"]+)"', crumb)
        ])

    def test_figures_and_local_links(self):
        content = GuideContent((SITE / RELATIVE / "index.html").read_text(encoding="utf-8"))
        names = {Path(urlsplit(src).path).name for src, alt in content.images if alt.strip()}
        self.assertEqual(names, DIAGRAMS)
        namespace = "{http://www.w3.org/2000/svg}"
        for name in DIAGRAMS:
            original = SOURCE / "assets" / name
            published = SITE / ROUTE / "assets" / name
            self.assertEqual(original.read_bytes(), published.read_bytes(), name)
            svg = ElementTree.parse(published).getroot()
            self.assertEqual(svg.tag, namespace + "svg")
            self.assertTrue(svg.findtext(namespace + "title"), name)
            self.assertTrue(svg.findtext(namespace + "desc"), name)

        for ref in [*content.links, *(src for src, _ in content.images)]:
            target = urlsplit(urljoin(HOST + RELATIVE, ref))
            if target.netloc != "site.invalid":
                continue
            path = SITE / unquote(target.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            self.assertTrue(path.is_file(), (RELATIVE, ref))
            if target.fragment and path.suffix == ".html":
                self.assertIn(f'id="{unquote(target.fragment)}"', path.read_text(encoding="utf-8"),
                              (RELATIVE, ref))

    def test_refresh_issue_deadline_and_write_admission(self):
        reads, writes = [0, 5], [13]
        self.assertEqual(data_window("RD", 0), (11, 15))
        self.assertEqual(data_window("RD", 5), (16, 20))
        self.assertEqual(data_window("WR", 13), (22, 26))
        self.assertEqual(data_window("WR", 18), (27, 31))

        # Assume Row 0 was already open and its ACT recovery was
        # satisfied before the first ordinary command at CK 0.
        ready = earliest_refresh(18, -TRAS, reads, writes)
        blocked = earliest_refresh(18, -TRAS, reads, writes + [18])
        self.assertEqual(ready, (38, 49, 329))
        self.assertEqual(blocked, (43, 54, 334))
        deadline = 50  # A teaching/controller REF issue deadline.
        self.assertLessEqual(ready[1], deadline)
        self.assertGreater(blocked[1], deadline)

        # A later write moves the required write recovery bound. Solve for
        # its latest possible command issue without violating REF deadline.
        last_write_bound = deadline - TRP - WL - BURST - TWR
        self.assertEqual(last_write_bound, 14)
        self.assertEqual(earliest_refresh(14, -TRAS, reads, [14])[1],
                         deadline)
        self.assertGreater(earliest_refresh(15, -TRAS, reads, [15])[1],
                           deadline)
        # This is a necessary bound, not proof that a WR at 14 is legal:
        # the same-bank column interval and other constraints still apply.

        self.assertEqual(read_closed_bank(50, ready[2]),
                         (329, 340, (351, 355)))

    def test_refresh_shift_and_read_latency(self):
        nominal, issue_deadline, arrival = 1000, 1100, 1001
        fixed_recovery = nominal + TRFC
        self.assertEqual(fixed_recovery, 1280)
        fixed = read_closed_bank(arrival, fixed_recovery)
        self.assertEqual(fixed, (1280, 1291, (1302, 1306)))

        # If the controller delays REF, the read opens a row before REF
        # can issue. This creates a fresh precharge/restore obligation.
        early_read = read_closed_bank(arrival, available=0)
        self.assertEqual(early_read, (1001, 1012, (1023, 1027)))
        act, rd, _ = early_read
        delayed = earliest_refresh(rd, act, [rd], [])
        self.assertEqual(delayed, (1029, 1040, 1320))
        self.assertLessEqual(delayed[1], issue_deadline)
        self.assertEqual(fixed[2][0] - early_read[2][0], 279)
        self.assertEqual(delayed[2] - fixed_recovery, 40)
        # The read was moved ahead of refresh; the REF itself is still
        # exactly 280 CK. Later ordinary requests may see a later recovery.
        self.assertEqual(delayed[2] - delayed[1], TRFC)

    def test_refresh_ledger_counts_each_obligation_once(self):
        period = 1000
        self.assertEqual([refresh_balance(ck, period, [])
                          for ck in (999, 1000, 1001, 1002)], [0, 1, 1, 1])
        self.assertEqual([refresh_balance(ck, period, [1040])
                          for ck in (1039, 1040, 1319, 1320, 1999, 2000)],
                         [1, 0, 0, 0, 0, 1])
        self.assertEqual([refresh_balance(ck, period, [980])
                          for ck in (979, 980, 999, 1000, 2000)],
                         [0, -1, -1, 0, 1])
        # One pulled-in REF pays one later nominal obligation, not all of
        # them. Real devices additionally constrain issue intervals,
        # advance/postpone amounts, mode, temperature, and command timing.

    def test_refresh_scope_selected_bank_index(self):
        # DDR5 x8 example: eight groups of four banks. REFsb selects the
        # same bank index in every group, not a single bank of the rank.
        banks = {(group, bank) for group in range(8) for bank in range(4)}
        target = {coord for coord in banks if coord[1] == 2}
        self.assertEqual(len(banks), 32)
        self.assertEqual(len(target), 8)
        self.assertEqual(len(banks - target), 24)
        # This count is the refresh target, not a claim of unrestricted
        # access or guaranteed throughput for the remaining banks.


if __name__ == "__main__":
    unittest.main()
