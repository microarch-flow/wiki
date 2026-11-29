"""Check the memory-controller request path, its teaching model and published figures."""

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
SLUG = "g01-memory-controller-request-path"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "控制器收到一笔读写请求，怎样找到目标 Bank 并形成内部事务？"
DIAGRAMS = {
    "g01-split-and-locate.svg", "g01-mapping-comparison.svg",
    "g01-response-tracking.svg",
}


def map_byte(address, mapping):
    """The article's 16 KiB model: channel, rank, bank, row, column group, offset."""
    line, byte = divmod(address, 64)
    channel = (line >> 7) & 1
    rank = (line >> 6) & 1
    row = (line >> 5) & 1
    if mapping in ("Y", "XOR"):
        bank = line & 3
        column = (line >> 2) & 7
        if mapping == "XOR":
            bank ^= column & 3
    else:
        bank = (line >> 3) & 3
        column = line & 7
        if mapping == "channel-interleaved":
            channel, column = column & 1, (column & 6) | channel
    return channel, rank, bank, row, column, byte


def count_row_accesses(lines, mapping):
    opened = {}
    banks = []
    opens = hits = 0
    for line in lines:
        channel, rank, bank, row, *_ = map_byte(line * 64, mapping)
        resource = channel, rank, bank
        banks.append(bank)
        if opened.get(resource) == row:
            hits += 1
        else:
            opened[resource] = row
            opens += 1
    return banks, opens, hits


class StorageV2G01Tests(unittest.TestCase):
    def test_article_is_linked_and_indexed(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertEqual(article.splitlines()[0], "# " + TITLE)

        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{RELATIVE}">', page)
        guide = GuideContent((SITE / ROUTE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(HOST + RELATIVE, [urljoin(HOST + ROUTE, href) for href in guide.links])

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
        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        content = GuideContent(page)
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

    def test_teaching_model_split_and_reassembly(self):
        start, size, granularity = 48, 32, 64
        end = start + size
        first_block = start // granularity
        last_block = (end - 1) // granularity
        children = []
        for line in range(first_block, last_block + 1):
            base = line * granularity
            begin = max(base, start)
            stop = min(base + granularity, end)
            children.append((base, begin - base, stop - begin, begin - start))
        self.assertEqual(children, [(0, 48, 16, 0), (64, 0, 16, 16)])
        self.assertEqual(len(children) * granularity, 128)
        self.assertEqual(sum(item[2] for item in children), size)
        self.assertEqual(size / (len(children) * granularity), 0.25)
        self.assertEqual(map_byte(48, "X"), (0, 0, 0, 0, 0, 48))
        self.assertEqual(map_byte(64, "X"), (0, 0, 0, 0, 1, 0))

        # Simulate the two full reads completing in reverse order, with values
        # chosen to make their original physical addresses observable.
        result = [None] * size
        for base, source, count, destination in reversed(children):
            burst = list(range(base, base + granularity))
            result[destination:destination + count] = burst[source:source + count]
        self.assertEqual(result, list(range(start, end)))

        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for i, (base, source, count, destination) in enumerate(children):
            expected = (f"| P{i} | [{base}, {base + granularity}) | "
                        f"块内偏移 [{source}, {source + count})，{count} B | "
                        f"响应偏移 [{destination}, {destination + count}) |")
            self.assertIn(expected, article)

    def test_teaching_model_mapping_and_row_hit_counts(self):
        # A complete address mapping must be bijective over the declared
        # capacity, not just for the example stream.
        capacity = 2 * 2 * 4 * 2 * 8 * 64
        for mapping in ("X", "Y", "channel-interleaved", "XOR"):
            with self.subTest(mapping=mapping):
                locations = {map_byte(address, mapping) for address in range(capacity)}
                self.assertEqual(len(locations), capacity)
                for location in locations:
                    self.assertTrue(all(0 <= field < limit
                                        for field, limit in zip(location, (2, 2, 4, 2, 8, 64))))

        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        for lines, mapping, expected in (
            (range(8), "X", ([0] * 8, 1, 7)),
            (range(8), "Y", ([0, 1, 2, 3] * 2, 4, 4)),
            (range(0, 32, 4), "X", ([0, 0, 1, 1, 2, 2, 3, 3], 4, 4)),
            (range(0, 32, 4), "Y", ([0] * 8, 1, 7)),
        ):
            with self.subTest(mapping=mapping, lines=list(lines)):
                banks, opens, hits = count_row_accesses(lines, mapping)
                self.assertEqual((banks, opens, hits), expected)
                banks_text = "、".join(str(bank) for bank in banks)
                self.assertIn(f"| 映射 {mapping} | {banks_text} | {opens} | {hits} |", article)

        self.assertEqual([map_byte(line * 64, "channel-interleaved")[0] for line in range(4)],
                         [0, 1, 0, 1])
        self.assertEqual([map_byte(line * 64, "channel-interleaved")[0] for line in (0, 2, 4, 6)],
                         [0] * 4)
        self.assertEqual(count_row_accesses(range(0, 32, 4), "XOR")[0], [0, 1, 2, 3] * 2)
        self.assertEqual(map_byte(1 * 64, "X")[:4], (0, 0, 0, 0))
        self.assertEqual(map_byte(2 * 64, "X")[:4], (0, 0, 0, 0))
        self.assertEqual(map_byte(32 * 64, "X")[:4], (0, 0, 0, 1))


if __name__ == "__main__":
    unittest.main()
