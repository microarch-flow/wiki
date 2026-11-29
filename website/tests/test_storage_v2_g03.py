"""Check the DRAM write-drain article, timing examples, and site links."""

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
SLUG = "g03-write-buffer-and-drain"
RELATIVE = ROUTE + SLUG + "/"
PREVIOUS = ROUTE + "g02-command-legality-and-scheduling/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "写请求不断积压时，控制器应该什么时候暂停读取？"
DIAGRAMS = {
    "g03-direction-timing.svg", "g03-write-watermarks.svg", "g03-byte-forwarding.svg",
}

# The same-bank, already-open-row example assumes DDR4-1600K with no
# refresh, AL=0, and full BL8 accesses. CK units, one command per CK.
TCCD_L, RL, WL, BURST, TWTR_L = 5, 11, 9, 4, 6


def schedule_columns(request_order):
    """Issue the requested sequence at its earliest legal CK.

    The direction change constraints are derived from nominal DQ windows:
    read-to-write needs two CK after the read window; write-to-read needs
    tWTR_L CK after the write window to the next internal RD (AL=0).
    """
    trace, windows = [], {}
    last = None
    for request in request_order:
        read = request.startswith("R")
        latency = RL if read else WL
        first_ck = 0 if last is None else last[0] + 1
        for ck in range(first_ck, 100):
            begin, end = ck + latency, ck + latency + BURST
            if last is not None:
                previous_ck, previous_read, previous_end = last
                if previous_read == read:
                    if ck < previous_ck + TCCD_L:
                        continue
                elif previous_read:
                    if begin < previous_end + 2:
                        continue
                elif ck < previous_end + TWTR_L:
                    continue
            if any(begin < stop and start < end
                   for start, stop in windows.values()):
                continue
            trace.append((ck, "RD" if read else "WR", request))
            windows[request] = (begin, end)
            last = ck, read, end
            break
        else:
            raise AssertionError("Did not find a legal column command")
    return trace, windows


class WriteDrain:
    """Simplified admission/watermark model, not a bank/PHY simulator.

    Each queued or issued-but-not-transferred write uses a slot until its
    DQ window ends. Mode is reconsidered on admission or completion.
    """
    CAPACITY, HIGH, LOW = 5, 4, 1

    def __init__(self, writes):
        self.writes = dict.fromkeys(writes, "waiting")
        self.mode = "READ"

    @property
    def occupancy(self):
        return len(self.writes)

    def update_mode(self, read_pending):
        if self.mode == "READ" and self.occupancy >= self.HIGH:
            self.mode = "WRITE"
        elif (self.mode == "WRITE" and read_pending
              and self.occupancy <= self.LOW):
            self.mode = "READ"

    def accept(self, name, read_pending=True):
        if self.occupancy == self.CAPACITY:
            return False
        assert name not in self.writes
        self.writes[name] = "waiting"
        self.update_mode(read_pending)
        return True

    def issue(self, name):
        assert self.mode == "WRITE" and self.writes[name] == "waiting"
        self.writes[name] = "issued"

    def finish(self, name, read_pending=True):
        assert self.writes[name] == "issued"
        del self.writes[name]
        self.update_mode(read_pending)


def read_with_preceding_writes(dram, writes, read_age):
    """Return byte values for a read that must observe preceding writes.

    Writes are (age, {enabled-byte offset: value}); disabled offsets
    are omitted. Restrict selection to the writes ordered before this
    read and use the latest such write to each byte.
    """
    values = list(dram)
    for age, enabled_bytes in sorted(writes, key=lambda item: item[0]):
        if age >= read_age:
            continue
        for offset, value in enabled_bytes.items():
            if 0 <= offset < len(values):
                values[offset] = value
    return values


class StorageV2G03Tests(unittest.TestCase):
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

    def test_direction_switches_and_batching(self):
        alternating, alt_dq = schedule_columns(["R0", "W0", "R1", "W1"])
        self.assertEqual(alternating, [
            (0, "RD", "R0"), (8, "WR", "W0"),
            (27, "RD", "R1"), (35, "WR", "W1"),
        ])
        self.assertEqual(alt_dq, {
            "R0": (11, 15), "W0": (17, 21),
            "R1": (38, 42), "W1": (44, 48),
        })

        grouped, group_dq = schedule_columns(["R0", "R1", "W0", "W1"])
        self.assertEqual(grouped, [
            (0, "RD", "R0"), (5, "RD", "R1"),
            (13, "WR", "W0"), (18, "WR", "W1"),
        ])
        self.assertEqual(group_dq, {
            "R0": (11, 15), "R1": (16, 20),
            "W0": (22, 26), "W1": (27, 31),
        })
        for windows, span in ((alt_dq, 37), (group_dq, 20)):
            self.assertEqual(max(end for _, end in windows.values())
                             - min(start for start, _ in windows.values()),
                             span)
            self.assertEqual(sum(end - start for start, end
                                 in windows.values()), 16)
        # The two schedules move exactly the same 256 B on the DQ bus.
        self.assertEqual(len(alt_dq) * 64, len(group_dq) * 64)

    def test_watermarks_and_admission(self):
        drain = WriteDrain(["W0", "W1"])
        history = [(drain.occupancy, drain.mode)]
        for request in ("W2", "W3", "W4"):
            self.assertTrue(drain.accept(request))
            history.append((drain.occupancy, drain.mode))
        self.assertFalse(drain.accept("W5"))  # No slot for another write.
        self.assertNotIn("W5", drain.writes)
        drain.issue("W0")
        history.append((drain.occupancy, drain.mode))
        # Issuing WR schedules a future data window; it does not free a slot.
        self.assertFalse(drain.accept("W5"))
        drain.finish("W0")
        history.append((drain.occupancy, drain.mode))
        for request in ("W1", "W2", "W3"):
            drain.issue(request)
            drain.finish(request)
            history.append((drain.occupancy, drain.mode))
        self.assertEqual(history, [
            (2, "READ"), (3, "READ"), (4, "WRITE"), (5, "WRITE"),
            (5, "WRITE"), (4, "WRITE"), (3, "WRITE"), (2, "WRITE"),
            (1, "READ"),
        ])
        self.assertEqual(drain.writes, {"W4": "waiting"})

        # Dropping to the low watermark does not interrupt useful writes
        # if no read is waiting. Nor does entering read mode require
        # cancellation of write data already scheduled on DQ.
        drain = WriteDrain(["W0", "W1", "W2", "W3"])
        drain.update_mode(read_pending=False)
        for request in ("W0", "W1", "W2"):
            drain.issue(request)
            drain.finish(request, read_pending=False)
        self.assertEqual((drain.occupancy, drain.mode), (1, "WRITE"))
        drain.issue("W3")
        drain.update_mode(read_pending=True)
        self.assertEqual(drain.mode, "READ")
        self.assertEqual(drain.writes, {"W3": "issued"})
        drain.finish("W3")
        self.assertEqual((drain.occupancy, drain.mode), (0, "READ"))

    def test_latest_preceding_enabled_byte(self):
        # Four bytes of the original 64 B block, in hexadecimal.
        dram = [0x10, 0x20, 0x30, 0x40]
        writes = [
            (0, {0: 0xA0, 1: 0xB0}),  # W0 before W1.
            (1, {1: 0xB1}),          # W1 only enables byte 1.
            (3, {0: 0xA2, 2: 0xC2}), # W2 comes after the read at age 2.
        ]
        self.assertEqual(read_with_preceding_writes(dram, writes, 2),
                         [0xA0, 0xB1, 0x30, 0x40])
        self.assertEqual(read_with_preceding_writes(dram, writes, 1),
                         [0xA0, 0xB0, 0x30, 0x40])
        self.assertEqual(read_with_preceding_writes(dram, writes, 0), dram)
        # Buffer enumeration order must not change per-byte age selection.
        self.assertEqual(read_with_preceding_writes(dram, list(reversed(writes)), 2),
                         [0xA0, 0xB1, 0x30, 0x40])


if __name__ == "__main__":
    unittest.main()
