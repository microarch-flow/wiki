"""Check the DRAM command-scheduling article, its timing examples and site links."""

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
SLUG = "g02-command-legality-and-scheduling"
RELATIVE = ROUTE + SLUG + "/"
PREVIOUS = ROUTE + "g01-memory-controller-request-path/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "为什么 DRAM 控制器有时优先服务较晚到达的读取请求？"
DIAGRAMS = {
    "g02-choice-state.svg", "g02-policy-timelines.svg", "g02-page-policy.svg",
}

# This reduced model uses the article's DDR4-1600K timing assumptions:
# one command per CK, normal BL8, AL=0, no refresh or other work.
TRCD, TRP, TRAS, TRC = 11, 11, 28, 39
TRTP, TCCD, RL, BURST = 6, 5, 11, 4


def schedule(column_priority, b_arrival):
    """Independently step the single-bank example through legal commands.

    The initially open Row 0 is ready for commands at CK 0. The three
    reads are independent and in arrival order C, A, B; same-edge
    arrivals can participate in arbitration. A placed RD is no longer
    a waiting command, but its future DQ allocation is kept.
    """
    pending = [("C", 1, -2), ("A", 0, -1), ("B", 0, b_arrival)]
    row = 0
    last_act = last_rd = -100
    act_ready = 0
    trace = []
    windows = {}
    for ck in range(100):
        legal = []
        for name, target, arrival in pending:
            if arrival > ck:
                continue
            if row is None:
                command = "ACT"
                ready = ck >= max(act_ready, last_act + TRC)
            elif row != target:
                command = "PRE"
                ready = ck >= max(last_act + TRAS, last_rd + TRTP)
            else:
                command = "RD"
                begin, end = ck + RL, ck + RL + BURST
                ready = (ck >= max(last_act + TRCD, last_rd + TCCD)
                         and all(end <= start or begin >= stop
                                 for start, stop in windows.values()))
            if ready:
                legal.append((name, target, arrival, command))

        if not legal:
            continue
        # Among legal candidates, optionally prefer column reads, then
        # choose the oldest request. PRE/ACT are equally ranked here.
        name, target, arrival, command = min(
            legal, key=lambda item: (
                column_priority and item[3] != "RD", item[2], item[0]))
        trace.append((ck, command, name))
        if command == "PRE":
            row = None
            act_ready = ck + TRP
        elif command == "ACT":
            row = target
            last_act = ck
        else:
            last_rd = ck
            windows[name] = (ck + RL, ck + RL + BURST)
            pending.remove((name, target, arrival))
            if not pending:
                return trace, windows
    raise AssertionError("Example did not finish issuing its three reads")


def next_read_schedule(arrival, target, keep_open):
    """Independent page-policy experiment with PRE first legal at CK 12.

    Row 0 starts open, all other constraints satisfied at the indicated
    reference events. Idle-close issues PRE at CK 12 before the new
    request arrives; open-page keeps Row 0 until a different row is needed.
    """
    earliest_pre = 12
    if keep_open and target == 0:
        return [(arrival, "RD")]
    pre = max(arrival, earliest_pre) if keep_open else earliest_pre
    act = max(arrival, pre + TRP)
    return [(pre, "PRE"), (act, "ACT"), (act + TRCD, "RD")]


class StorageV2G02Tests(unittest.TestCase):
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

    def test_oldest_legal_and_column_priority_schedules(self):
        fcfs, fcfs_dq = schedule(column_priority=False, b_arrival=6)
        self.assertEqual(fcfs, [
            (0, "PRE", "C"), (11, "ACT", "C"), (22, "RD", "C"),
            (39, "PRE", "A"), (50, "ACT", "A"), (61, "RD", "A"), (66, "RD", "B"),
        ])
        self.assertEqual(fcfs_dq, {"C": (33, 37), "A": (72, 76), "B": (77, 81)})

        fr, fr_dq = schedule(column_priority=True, b_arrival=6)
        self.assertEqual(fr, [
            (0, "RD", "A"), (6, "RD", "B"), (12, "PRE", "C"), (23, "ACT", "C"), (34, "RD", "C"),
        ])
        self.assertEqual(fr_dq, {"A": (11, 15), "B": (17, 21), "C": (45, 49)})
        # Reusing the open row trades C's individual delay for a shorter batch.
        self.assertEqual(fr_dq["C"][1] - fcfs_dq["C"][1], 12)
        self.assertEqual(max(stop for _, stop in fcfs_dq.values()) -
                         max(stop for _, stop in fr_dq.values()), 32)
        self.assertEqual(len(fcfs) - len(fr), 2)

    def test_arrival_edge_changes_selection(self):
        trace, windows = schedule(column_priority=True, b_arrival=7)
        self.assertEqual(trace, [
            (0, "RD", "A"), (6, "PRE", "C"), (17, "ACT", "C"), (28, "RD", "C"),
            (45, "PRE", "B"), (56, "ACT", "B"), (67, "RD", "B"),
        ])
        self.assertEqual(windows, {"A": (11, 15), "C": (39, 43), "B": (78, 82)})
        # A one-cycle change to B's arrival lets C close Row 0 first.
        self.assertEqual(windows["B"][1] - schedule(True, 6)[1]["B"][1], 61)

    def test_page_policy_and_hidden_precharge(self):
        self.assertEqual(next_read_schedule(30, 0, True), [(30, "RD")])
        self.assertEqual(next_read_schedule(30, 1, True), [(30, "PRE"), (41, "ACT"), (52, "RD")])
        for target in (0, 1):
            with self.subTest(target=target):
                self.assertEqual(next_read_schedule(30, target, False),
                                 [(12, "PRE"), (30, "ACT"), (41, "RD")])
        # If the conflict arrives at CK 17, PRE has hidden only five CK.
        self.assertEqual(next_read_schedule(17, 1, False), [(12, "PRE"), (23, "ACT"), (34, "RD")])
        self.assertEqual(next_read_schedule(17, 1, True), [(17, "PRE"), (28, "ACT"), (39, "RD")])


if __name__ == "__main__":
    unittest.main()
