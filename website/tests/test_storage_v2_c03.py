"""Check shared on-chip storage examples, diagrams, and their public reading path."""

from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[2]
ROUTE = "storage-v2/03-on-chip-storage/"
SOURCE = ROOT / "series" / ROUTE
DOCS = ROOT / ".site-build/docs"
SITE = ROOT / ".site-build/site"
SLUG = "c03-shared-on-chip-storage"
TITLE = "两块缓冲区的地址互不重叠，为什么搬运和计算仍可能争用？"
RELATIVE = ROUTE + SLUG + "/"
HOST = "https://site.invalid/"
ARTICLE_URL = HOST + RELATIVE
GUIDE_URL = HOST + ROUTE
DIAGRAMS = {
    "c03-buffer-bank-mapping.svg", "c03-double-buffer-timeline.svg", "c03-shared-read-and-broadcast.svg",
}


class ArticleContent(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.in_article = False
        self.links = []
        self.images = []
        self.ids = set()
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "article":
            self.in_article = True
        elif self.in_article and tag == "a":
            self.links.append(attrs.get("href", ""))
        elif self.in_article and tag == "img":
            self.images.append((attrs.get("src", ""), attrs.get("alt", "")))

    def handle_endtag(self, tag):
        if tag == "article":
            self.in_article = False


class StorageV2C03Tests(unittest.TestCase):
    def test_article_title_guide_navigation_and_search(self):
        source = SOURCE / f"{SLUG}.md"
        self.assertEqual(source.read_text(encoding="utf-8").splitlines()[0], "# " + TITLE)
        staged = DOCS / ROUTE / source.name
        self.assertEqual(staged.read_text(encoding="utf-8").splitlines()[0], "# " + TITLE)
        page = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        body = re.search(r"<article\b[^>]*>(.*?)</article>", page, re.S)[1]
        headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", body, re.S)
        self.assertEqual(len(headings), 1)
        heading = re.sub(r'<a\b[^>]*class="headerlink"[^>]*>.*?</a>', "", headings[0], flags=re.S)
        self.assertEqual(unescape(re.sub(r"<[^>]+>", "", heading)).strip(), TITLE)
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{RELATIVE}">', page)

        guide = ArticleContent((SITE / ROUTE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(ARTICLE_URL, [urljoin(GUIDE_URL, href) for href in guide.links])
        content = ArticleContent(page)
        self.assertIn(GUIDE_URL, [urljoin(ARTICLE_URL, href) for href in content.links])
        previous = ROUTE + "c02-scratchpad-and-tcm/"
        preceding = ArticleContent((SITE / previous / "index.html").read_text(encoding="utf-8"))
        self.assertIn(ARTICLE_URL, [urljoin(HOST + previous, href) for href in preceding.links])

        entries = json.loads((SITE / "search/search_index.json").read_text(encoding="utf-8"))["docs"]
        indexed = [entry for entry in entries if unquote(entry["location"]) == RELATIVE]
        self.assertEqual(len(indexed), 1)
        self.assertEqual(indexed[0]["title"].replace("\u200b", ""), TITLE)

        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        href = re.search(r'href="([^"]+)"', active[0])[1]
        self.assertEqual(urljoin(ARTICLE_URL, unescape(href)), ARTICLE_URL)

        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)[1]
        self.assertIn(f'<span aria-current="page">{TITLE}</span>', crumb)
        crumb_targets = [urljoin(ARTICLE_URL, unescape(href)) for href in re.findall(r'href="([^"]+)"', crumb)]
        self.assertIn(GUIDE_URL, crumb_targets)
        self.assertIn(HOST + "storage-v2/", crumb_targets)

    def test_static_figures_and_local_links(self):
        content = ArticleContent((SITE / RELATIVE / "index.html").read_text(encoding="utf-8"))
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        expected_alts = {name: alt for alt, name in re.findall(
            r"\[!\[(.*?)\]\(assets/(c03-[^/)]+\.svg)\)", article)}
        discovered = {path.name for path in (SOURCE / "assets").glob("c03-*.svg")}
        self.assertTrue(DIAGRAMS.issubset(discovered), DIAGRAMS - discovered)
        for name in sorted(discovered):
            with self.subTest(diagram=name):
                original = SOURCE / "assets" / name
                published = SITE / ROUTE / "assets" / name
                self.assertEqual(original.read_bytes(), published.read_bytes())
                root = ElementTree.parse(published).getroot()
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertIn(name, expected_alts)
                self.assertTrue(expected_alts[name].strip())
                self.assertEqual(root.attrib.get("role"), "img")
                self.assertTrue(root.findtext("{http://www.w3.org/2000/svg}title"))
                self.assertTrue(root.findtext("{http://www.w3.org/2000/svg}desc"))
                ids = {item.attrib["id"] for item in root.iter() if "id" in item.attrib}
                for label_id in root.attrib.get("aria-labelledby", "").split():
                    self.assertIn(label_id, ids)
                for ref_id in re.findall(r"url\(#([^)]+)\)", published.read_text(encoding="utf-8")):
                    self.assertIn(ref_id, ids, (name, ref_id))
                matching = [alt for src, alt in content.images
                            if urljoin(ARTICLE_URL, src) == GUIDE_URL + "assets/" + name]
                self.assertEqual(matching, [expected_alts[name]])

        for ref in [*content.links, *(src for src, _ in content.images)]:
            target = urlsplit(urljoin(ARTICLE_URL, ref))
            if target.netloc != "site.invalid":
                continue
            path = SITE / unquote(target.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            self.assertTrue(path.is_file(), (RELATIVE, ref))
            if path.suffix == ".svg":
                self.assertEqual(ElementTree.parse(path).getroot().tag, "{http://www.w3.org/2000/svg}svg")
            if path.suffix == ".html" and target.fragment:
                self.assertIn(unquote(target.fragment), ArticleContent(path.read_text(encoding="utf-8")).ids,
                              (RELATIVE, ref))

    def test_teaching_examples_are_consistent(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        previous = (SOURCE / "c02-scratchpad-and-tcm.md").read_text(encoding="utf-8")

        # Reuse the actual matrix values and address ranges of the prior article.
        vectors = {name: tuple(map(int, (a, b, c, d)))
                   for name, a, b, c, d in re.findall(
                       r"^\| ([XW] 第 [01] [行列]) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$",
                       previous, re.M)}
        self.assertEqual(set(vectors), {"X 第 0 行", "X 第 1 行", "W 第 0 列", "W 第 1 列"})
        regions = [(int(start, 16), int(end, 16), int(size), use)
                   for start, end, size, use in re.findall(
                       r"^\| `(0x[0-9A-Fa-f]+)`～`(0x[0-9A-Fa-f]+)` \| (\d+) B \| ([^|]+) \|$",
                       article, re.M)]
        self.assertEqual(len(regions), 5)
        self.assertEqual([(start, end) for start, end, _, _ in regions],
                         [(0x2000, 0x2003), (0x2004, 0x2007), (0x2008, 0x2009),
                          (0x200A, 0x200B), (0x200C, 0x200F)])
        self.assertEqual(sum(size for _, _, size, _ in regions), 16)
        for start, end, size, _ in regions:
            self.assertEqual(end - start + 1, size)
        for before, after in zip(regions, regions[1:]):
            self.assertEqual(before[1] + 1, after[0])
        x_region, a_region, y0_region, y1_region, b_region = regions
        self.assertIn("权重槽 A", a_region[3])
        self.assertIn("权重槽 B", b_region[3])
        for region, name in ((x_region, "X 第 0 行"), (a_region, "W 第 0 列"),
                             (b_region, "W 第 1 列")):
            vector = tuple(map(int, re.search(r"（([0-9、]+)）", region[3])[1].split("、")))
            self.assertEqual(vector, vectors[name])
            self.assertEqual(region[2], len(vector))
        self.assertEqual(y0_region[2], y1_region[2])

        base = regions[0][0]
        words = [(int(word), int(start, 16), int(end, 16), int(bank), int(index))
                 for word, start, end, bank, index in re.findall(
                     r"^\| (\d+) \| `(0x[0-9A-Fa-f]+)`～`(0x[0-9A-Fa-f]+)` \| [^|]+ \| (\d+) \| (\d+) \|$",
                     article, re.M)]
        self.assertEqual(len(words), 4)
        for expected, (word, start, end, bank, index) in enumerate(words):
            self.assertEqual(word, expected)
            self.assertEqual((start, end), (base + word * 4, base + word * 4 + 3))
            self.assertEqual((bank, index), (word % 2, word // 2))
        self.assertEqual({word[3] for word in words}, {0, 1})
        for bank in (0, 1):
            self.assertEqual(sum(end - start + 1 for _, start, end, member, _ in words if member == bank), 8)

        # Interleaved vs. contiguous mappings of the same two disjoint buffers.
        offset_a, offset_b = a_region[0] + 1 - base, b_region[0] + 1 - base
        self.assertEqual((offset_a, offset_b), (5, 13))
        self.assertEqual((offset_a // 4, offset_b // 4), (1, 3))
        self.assertEqual((offset_a // 4 % 2, offset_b // 4 % 2), (1, 1))
        self.assertEqual((offset_a // 8, offset_b // 8), (0, 1))
        self.assertEqual((offset_a // 4 % 4, offset_b // 4 % 4), (1, 3))
        self.assertEqual(vectors["W 第 0 列"][1], 5)
        self.assertEqual(vectors["W 第 1 列"][1], 2)
        self.assertIn(f"`0x{base + offset_a:X}`", article)
        self.assertIn(f"`0x{base + offset_b:X}`", article)

        # Verify the point products from both columns, and the intervals in the
        # article, using the declared 1B/request and one request/cycle model.
        results = tuple(sum(x * w for x, w in zip(vectors["X 第 0 行"], vectors[name]))
                        for name in ("W 第 0 列", "W 第 1 列"))
        self.assertEqual(results, (21, 29))
        sequence = [(int(start), int(end), compute, dma)
                    for start, end, compute, dma in re.findall(
                        r"^\| \[(\d+),(\d+)\) \| ([^|]+) \| ([^|]+) \|$", article, re.M)]
        self.assertEqual(len(sequence), 3)
        self.assertIn("等待", sequence[0][3])
        self.assertIn("等待", sequence[1][2])
        self.assertEqual(tuple(map(int, re.findall(r"Y\[0,\d+\] = (\d+)", " ".join(r[2] for r in sequence)))),
                         results)
        compute_a = len(vectors["W 第 0 列"])
        writes_b = b_region[2]
        compute_b = len(vectors["W 第 1 列"])
        serial_end = compute_a + writes_b + compute_b
        parallel_start_b = max(compute_a, writes_b)
        parallel_end = parallel_start_b + compute_b
        self.assertEqual([(start, end) for start, end, _, _ in sequence],
                         [(0, compute_a), (compute_a, compute_a + writes_b),
                          (compute_a + writes_b, serial_end)])
        self.assertEqual((serial_end, parallel_end), (12, 8))
        self.assertIn(f"[{parallel_start_b},{parallel_end})", article)
        self.assertIn(f"{parallel_end} 拍", article)
        self.assertIn(f"{serial_end} 拍", article)

        # The warp example counts 32-bit words, not individual bytes. Padding
        # a 32-word row to 33 words permutes the bank mapping for one column.
        strides = {name: tuple(map(int, banks.split("、")[:4]))
                   for name, banks in re.findall(
                       r"^\| (t|\d+t) \| ([^|]+) \| [^|]+ \|$", article, re.M)}
        self.assertEqual(set(strides), {"t", "32t", "33t"})
        for label, prefix in strides.items():
            stride = int(label[:-1] or 1)
            bank_ids = [(thread * stride) % 32 for thread in range(32)]
            self.assertEqual(tuple(bank_ids[:4]), prefix)
            self.assertEqual(len(set(bank_ids)), 1 if stride == 32 else 32)
        padding_words = 32 * 33 - 32 * 32
        self.assertEqual(padding_words, 32)
        self.assertIn(f"多占了 {padding_words} 个字", article)

        # The broadcast counts one effective 1B operand at the supported SRAM
        # interface, not 1B physical array width; the two receivers count it twice.
        self.assertEqual(vectors["W 第 0 列"][0], 3)
        self.assertIn(f"`0x{a_region[0]:X}`", article)
        broadcast = re.search(r"从源端取得一份 (\d+) B 权重.*?合计 (\d+) B 的有效数据", article)
        self.assertIsNotNone(broadcast)
        from_sram, receivers = map(int, broadcast.groups())
        self.assertEqual((from_sram, receivers), (1, 2 * from_sram))


if __name__ == "__main__":
    unittest.main()
