"""Check the DRAM fairness/QoS article, timing examples, and site links."""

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
SLUG = "g05-fairness-and-qos"
RELATIVE = ROUTE + SLUG + "/"
PREVIOUS = ROUTE + "g04-refresh-scheduling/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "多个请求者共享内存，怎样避免其中一个长期得不到服务？"
DIAGRAMS = {
    "g05-policy-timelines.svg", "g05-service-reservation.svg", "g05-admission-isolation.svg",
}

# Timing of the article's reduced DDR4-1600K single-bank model.
# One ordinary command per CK, full aligned BL8 reads, AL=0.
TCCD, TRTP, TRAS, TRP, TRCD, TRC = 5, 6, 28, 11, 11, 39
RL, BURST, TRFC = 11, 4, 280
BURST_BYTES = 64

# Both sources are ready at CK 0. C is the oldest request; D0...D3
# are independent DMA reads. All five target the same bank, initially
# with Row 0 open and all prior timing constraints satisfied.
CPU_READ = ("C", 1, 0)
DMA_READS = [(f"D{i}", 0, i + 1) for i in range(4)]


def schedule_requests(requests, dma_cap=None, refresh_before_cpu=False):
    """Issue legal commands according to a simplified bank scheduler.

    Ordinarily prefer ready column reads and then request age. If the
    limit on successful DMA reads is reached while C waits, reserve the
    bank for C until its RD issues. This suppresses conflicting ordinary
    candidates instead of making an illegal PRE legal. Previously issued
    DQ reservations survive this change of policy.

    The optional REF is an experiment in which one all-bank REF is due
    and is legally issuable after the protective precharge; its recovery
    must finish before ACT. All other banks are assumed precharged. No
    claim is made about other timing states or repeated mandatory work.
    """
    pending = list(requests)
    row = 0
    last_act = last_rd = -100
    act_ready = 0
    windows, trace = {}, []
    dma_reads = 0
    refresh_issued = not refresh_before_cpu
    for ck in range(500):
        protect_cpu = (dma_cap is not None and dma_reads >= dma_cap
                       and CPU_READ in pending)
        if (protect_cpu and row is None and not refresh_issued
                and ck >= act_ready
                and all(stop <= ck for _, stop in windows.values())):
            trace.append((ck, "REF", "-"))
            act_ready = ck + TRFC
            refresh_issued = True
            continue

        candidates = []
        for name, target, age in pending:
            if protect_cpu and name != "C":
                continue
            if row is None:
                cmd = "ACT"
                ready = (refresh_issued and
                         ck >= max(act_ready, last_act + TRC))
            elif row != target:
                cmd = "PRE"
                ready = ck >= max(last_act + TRAS, last_rd + TRTP)
            else:
                cmd = "RD"
                start, end = ck + RL, ck + RL + BURST
                ready = (ck >= max(last_act + TRCD, last_rd + TCCD)
                         and all(end <= begin or start >= stop
                                 for begin, stop in windows.values()))
            if ready:
                candidates.append((name, target, age, cmd))
        if not candidates:
            continue
        name, target, age, cmd = min(
            candidates, key=lambda candidate: (candidate[3] != "RD", candidate[2]))
        trace.append((ck, cmd, name))
        if cmd == "PRE":
            row = None
            act_ready = ck + TRP
        elif cmd == "ACT":
            row = target
            last_act = ck
        else:
            last_rd = ck
            windows[name] = (ck + RL, ck + RL + BURST)
            pending.remove((name, target, age))
            dma_reads += name.startswith("D")
            if not pending:
                return trace, windows
    raise AssertionError("Not all reads received column commands")


def dma_end(windows):
    return max(end for name, (_, end) in windows.items() if name.startswith("D"))


def aligned_burst_service(size):
    """Number of internal full bursts and occupied DQ CK for aligned read."""
    assert size > 0 and size % BURST_BYTES == 0
    bursts = size // BURST_BYTES
    return bursts, bursts * BURST


class RequestSlots:
    """Four independent teaching slots with optional CPU reservation.

    This capacity model checks admission only, not service order or an
    end-to-end latency bound. Slots persist until explicit release.
    """
    CAPACITY = 4

    def __init__(self, reserve_cpu):
        self.reserve_cpu = reserve_cpu
        self.requests = []

    def accept(self, source):
        if len(self.requests) >= self.CAPACITY:
            return False
        if source == "DMA" and self.requests.count("DMA") >= self.CAPACITY - self.reserve_cpu:
            return False
        self.requests.append(source)
        return True

class StorageV2G05Tests(unittest.TestCase):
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

    def test_column_priority_and_protected_read_timing(self):
        requests = [CPU_READ, *DMA_READS]
        ordinary, ordinary_windows = schedule_requests(requests)
        protected, protected_windows = schedule_requests(requests, dma_cap=2)

        self.assertEqual(ordinary, [
            (0, "RD", "D0"), (5, "RD", "D1"),
            (10, "RD", "D2"), (15, "RD", "D3"),
            (21, "PRE", "C"), (32, "ACT", "C"), (43, "RD", "C"),
        ])
        self.assertEqual(ordinary_windows, {
            "D0": (11, 15), "D1": (16, 20),
            "D2": (21, 25), "D3": (26, 30), "C": (54, 58),
        })

        # After D1 at CK 5, D2 would be legal at CK 10, but C's PRE
        # cannot issue before CK 11. Raising C's priority only among
        # currently legal commands therefore cannot select it at CK 10.
        self.assertLess(5 + TCCD, 5 + TRTP)
        self.assertNotIn(10, {ck for ck, _, _ in protected})

        self.assertEqual(protected, [
            (0, "RD", "D0"), (5, "RD", "D1"),
            (11, "PRE", "C"), (22, "ACT", "C"), (33, "RD", "C"),
            (50, "PRE", "D2"), (61, "ACT", "D2"),
            (72, "RD", "D2"), (77, "RD", "D3"),
        ])
        self.assertEqual(protected_windows, {
            "D0": (11, 15), "D1": (16, 20), "C": (44, 48),
            "D2": (83, 87), "D3": (88, 92),
        })
        for windows in (ordinary_windows, protected_windows):
            self.assertEqual(len(windows), len(requests))
            ordered = sorted(windows.values())
            self.assertTrue(all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:])))
            self.assertEqual(sum(end - start for start, end in windows.values()),
                             len(requests) * BURST)

        self.assertEqual((ordinary_windows["C"][1], dma_end(ordinary_windows)), (58, 30))
        self.assertEqual((protected_windows["C"][1], dma_end(protected_windows)), (48, 92))
        self.assertEqual(ordinary_windows["C"][1] - protected_windows["C"][1], 10)
        self.assertEqual(dma_end(protected_windows) - dma_end(ordinary_windows), 62)

    def test_shared_versus_isolated_completion(self):
        _, cpu_alone = schedule_requests([CPU_READ])
        _, dma_alone = schedule_requests(DMA_READS)
        self.assertEqual(cpu_alone, {"C": (33, 37)})
        self.assertEqual(dma_end(dma_alone), 30)

        _, ordinary = schedule_requests([CPU_READ, *DMA_READS])
        _, protected = schedule_requests([CPU_READ, *DMA_READS], dma_cap=2)
        # These ratios are elapsed batch-to-last-DQ comparisons with an
        # identical CK 0 initial state, not application runtime slowdown
        # or a general fairness guarantee.
        self.assertAlmostEqual(ordinary["C"][1] / cpu_alone["C"][1], 1.57, places=2)
        self.assertAlmostEqual(protected["C"][1] / cpu_alone["C"][1], 1.30, places=2)
        self.assertEqual(dma_end(ordinary) / dma_end(dma_alone), 1)
        self.assertAlmostEqual(dma_end(protected) / dma_end(dma_alone), 3.07, places=2)

    def test_one_required_refresh_before_protected_read(self):
        requests = [CPU_READ, *DMA_READS]
        _, protected = schedule_requests(requests, dma_cap=2)
        trace, with_refresh = schedule_requests(requests, dma_cap=2, refresh_before_cpu=True)
        self.assertEqual(trace[:6], [
            (0, "RD", "D0"), (5, "RD", "D1"), (11, "PRE", "C"),
            (22, "REF", "-"), (302, "ACT", "C"), (313, "RD", "C"),
        ])
        self.assertEqual(with_refresh["C"], (324, 328))
        self.assertEqual(with_refresh["C"][1] - protected["C"][1], TRFC)
        self.assertEqual(with_refresh["D0"], (11, 15))
        self.assertEqual(with_refresh["D1"], (16, 20))
        ordered = sorted(with_refresh.values())
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:])))

    def test_upstream_requests_versus_internal_burst_service(self):
        # Counting one parent request for each source does not allocate
        # equal transfer bytes or occupied DQ time.
        cpu = aligned_burst_service(64)
        dma = aligned_burst_service(256)
        self.assertEqual(cpu, (1, 4))
        self.assertEqual(dma, (4, 16))
        self.assertEqual(dma[1] // cpu[1], 4)

    def test_admission_reservation(self):
        shared = RequestSlots(reserve_cpu=0)
        self.assertEqual([shared.accept("DMA") for _ in range(4)], [True] * 4)
        self.assertFalse(shared.accept("CPU"))

        reserved = RequestSlots(reserve_cpu=1)
        self.assertEqual([reserved.accept("DMA") for _ in range(4)], [True] * 3 + [False])
        self.assertTrue(reserved.accept("CPU"))
        self.assertEqual(reserved.requests, ["DMA"] * 3 + ["CPU"])
        self.assertFalse(reserved.accept("CPU"))


if __name__ == "__main__":
    unittest.main()
