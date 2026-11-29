"""Check explicit local-memory examples and their public reading path."""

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
SLUG = "c02-scratchpad-and-tcm"
TITLE = "计算单元怎样找到并使用显式放在片上存储中的数据？"
RELATIVE = ROUTE + SLUG + "/"
HOST = "https://site.invalid/"
ARTICLE_URL = HOST + RELATIVE
GUIDE_URL = HOST + ROUTE
DIAGRAMS = {
    "c02-explicit-placement.svg", "c02-local-address-spaces.svg", "c02-tcm-path.svg",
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


class StorageV2C02Tests(unittest.TestCase):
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
            r"\[!\[(.*?)\]\(assets/(c02-[^/)]+\.svg)\)", article)}
        discovered = {path.name for path in (SOURCE / "assets").glob("c02-*.svg")}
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

        # The matrix values, contiguous source columns, and local address map
        # are data in the article, not independent copies of the worked answer.
        vectors = {name: tuple(map(int, (a, b, c, d)))
                   for name, a, b, c, d in re.findall(
                       r"^\| ([XW] 第 [01] [行列]) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$",
                       article, re.M)}
        self.assertEqual(set(vectors), {"X 第 0 行", "X 第 1 行", "W 第 0 列", "W 第 1 列"})
        self.assertTrue(all(0 <= n < 16 for values in vectors.values() for n in values))

        regions = [(kind, int(start, 16), int(end, 16), desc)
                   for kind, start, end, desc in re.findall(
                       r"^\| (外层存储|Scratchpad) \| `(0x[0-9A-Fa-f]+)`～`(0x[0-9A-Fa-f]+)` \| ([^|]+) \|$",
                       article, re.M)]
        remote = [(start, end, desc) for kind, start, end, desc in regions if kind == "外层存储"]
        local = [(start, end, desc) for kind, start, end, desc in regions if kind == "Scratchpad"]
        self.assertEqual(len(remote), 2)
        self.assertEqual(len(local), 4)
        self.assertEqual([(start, end) for start, end, _ in remote],
                         [(0x1000, 0x1003), (0x1004, 0x1007)])
        self.assertEqual([(start, end) for start, end, _ in local],
                         [(0x2000, 0x2003), (0x2004, 0x2007), (0x2008, 0x2009), (0x200A, 0x200F)])
        self.assertEqual(sum(end - start + 1 for start, end, _ in local), 16)
        for (_, _, desc), name in zip(remote, ("W 第 0 列", "W 第 1 列")):
            self.assertIn(name, desc)
            self.assertEqual(tuple(map(int, desc.split("：", 1)[1].split("、"))), vectors[name])
        self.assertEqual(tuple(map(int, local[0][2].split("：", 1)[1].split("、"))), vectors["X 第 0 行"])
        self.assertEqual(local[1][1] - local[1][0] + 1, len(vectors["W 第 0 列"]))
        self.assertEqual(local[2][1] - local[2][0] + 1, 16 // 8)

        # Independently read each row of the MAC table, check local address
        # offsets / operands, and accumulate the result from zero.
        rows = re.findall(r"^\| (\d+) \| `(0x[0-9A-Fa-f]+)` \| (\d+) \| `(0x[0-9A-Fa-f]+)` \| (\d+) \| (\d+) \|$",
                          article, re.M)
        self.assertEqual(len(rows), 4)
        acc = 0
        for index, (k, xaddr, x, waddr, w, total) in enumerate(rows):
            self.assertEqual(int(k), index)
            self.assertEqual(int(xaddr, 16), local[0][0] + index)
            self.assertEqual(int(waddr, 16), local[1][0] + index)
            self.assertEqual(int(x), vectors["X 第 0 行"][index])
            self.assertEqual(int(w), vectors["W 第 0 列"][index])
            acc += int(x) * int(w)
            self.assertEqual(int(total), acc)
        self.assertEqual(acc, 21)
        # k=1 selects slot 1 in the weight block, but offset 5 in the SPM.
        address = local[1][0] + 1
        self.assertEqual(address, 0x2005)
        self.assertEqual(address - local[0][0], 5)
        self.assertEqual(divmod(address - local[0][0], 32 // 8), (1, 1))
        # Same local offset in two private memories is not the same data.
        self.assertEqual(vectors["W 第 0 列"][1], 5)
        self.assertEqual(vectors["W 第 1 列"][1], 2)

        timing = {name: tuple(map(int, (start, ready, response)))
                  for name, start, ready, response in re.findall(
                      r"^\| (Cache 按需填充|Scratchpad 提前搬入) \| (\d+) \| (\d+) \| (\d+) \|$", article, re.M)}
        self.assertEqual(set(timing), {"Cache 按需填充", "Scratchpad 提前搬入"})
        request = 10
        for start, ready, response in timing.values():
            self.assertEqual(ready - start, 4)
            self.assertEqual(response, max(request, ready) + 1)
        self.assertEqual(timing["Cache 按需填充"][2] - request, 5)
        self.assertEqual(timing["Scratchpad 提前搬入"][2] - request, 1)

        readiness = [(stage, state, condition) for stage, state, condition in re.findall(
            r"^\| (分配|搬入|就绪|使用|可复用) \| ([^|]+?) \| ([^|]+?) \|$", article, re.M)]
        self.assertEqual([stage for stage, _, _ in readiness], ["分配", "搬入", "就绪", "使用", "可复用"])
        self.assertIn("可见", readiness[2][1])
        self.assertRegex(readiness[-1][1], r"读取|访问")
        self.assertRegex(readiness[-1][1], r"结束|完成")


if __name__ == "__main__":
    unittest.main()
