"""Check HBF bandwidth modeling examples and published figures."""

from html import unescape
import json
import math
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from test_storage_v2_guides import GuideContent


ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / ".site-build/site"
ROUTE = "storage-v2/09-nonvolatile-storage/"
SLUG = "i07-hbf-workload-and-bandwidth"
RELATIVE = ROUTE + SLUG + "/"
SOURCE = ROOT / "series" / ROUTE
HOST = "https://site.invalid/"
TITLE = "将大模型权重放在 HBF 中，什么时候才能真正用上它的聚合带宽？"
DIAGRAMS = {"i07-hbf-channel-distribution.svg", "i07-hbf-read-amplification.svg", "i07-hbf-prefetch.svg"}
SVG = "{http://www.w3.org/2000/svg}"


class StorageV2I07Tests(unittest.TestCase):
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
        image_names = [Path(urlsplit(src).path).name for src, alt in content.images if alt.strip()]
        self.assertEqual(len(content.images), len(DIAGRAMS))
        self.assertCountEqual(image_names, DIAGRAMS)

        figures = re.findall(r'<figure\b[^>]*>(.*?)</figure>', page, re.S)
        for name in DIAGRAMS:
            with self.subTest(diagram=name):
                original = SOURCE / "assets" / name
                published = SITE / ROUTE / "assets" / name
                self.assertEqual(original.read_bytes(), published.read_bytes())
                svg = ElementTree.parse(published).getroot()
                self.assertEqual(svg.tag, SVG + "svg")
                title, desc = svg.find(SVG + "title"), svg.find(SVG + "desc")
                self.assertIsNotNone(title)
                self.assertIsNotNone(desc)
                self.assertTrue(title.text.strip())
                self.assertTrue(desc.text.strip())
                self.assertEqual(svg.get("role"), "img")
                labelled = svg.get("aria-labelledby", "").split()
                self.assertIn(title.get("id"), labelled)
                self.assertIn(desc.get("id"), labelled)
                captioned = [figure for figure in figures
                             if re.search(r'<img\b[^>]*src="[^"]*' + re.escape(name) + r'"', figure)]
                self.assertEqual(len(captioned), 1)
                self.assertRegex(captioned[0], r'(?s)<figcaption[^>]*>\s*\S.*?</figcaption>')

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

    @staticmethod
    def section(article: str, anchor: str) -> str:
        return article.split("{#" + anchor + "}", 1)[1].split("\n## ", 1)[0]

    @staticmethod
    def svg_text(name: str) -> list[str]:
        root = ElementTree.parse(SOURCE / "assets" / name).getroot()
        return ["".join(node.itertext()).strip() for node in root.iter(SVG + "text")]

    def test_article_plan_and_guide_agree(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        anchors = re.findall(r"^## .+? \{#([^}]+)\}", article, re.M)
        self.assertEqual(anchors, ["weight-demand", "channel-distribution", "read-amplification",
                                   "service-and-concurrency", "prefetch-and-overlap",
                                   "workload-layout", "hbf-modeling", "evidence-boundary"])
        guide = (SOURCE / "README.md").read_text(encoding="utf-8")
        plan = (ROOT / "docs/storage-v2-plan.md").read_text(encoding="utf-8")
        guide_rows = re.findall(r"^\| I07 \| (.*?) \| (.*?) \| (.*?) \| (.*?) \|$", guide, re.M)
        plan_rows = re.findall(r"^\| I07 \| (.*?) \| (.*?) \| (.*?) \| `(.*?)` \| (.*?) \|$", plan, re.M)
        self.assertEqual(len(guide_rows), 1)
        self.assertEqual(len(plan_rows), 1)
        link, scope, prerequisites, status = guide_rows[0]
        self.assertEqual(link, f"[{TITLE}]({SLUG}.md)")
        self.assertTrue(status.startswith("初稿完成"))
        self.assertIn("深化", status)
        self.assertEqual(plan_rows[0], (TITLE, scope, prerequisites, f"{SLUG}.md", status))

    def test_source_version_and_evidence_boundary(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        self.assertIn("v0.7.0（2026-08-03）", article)
        self.assertIn("https://www.opencompute.org/documents/ocp-hbf-architecture-specification-v0-7-0-final-pdf/", article)
        evidence = self.section(article, "evidence-boundary")
        for grade in ("0.384", "1.536", "3.072"):
            self.assertIn(grade, evidence)
        self.assertIn("512 GB", evidence)
        self.assertIn("512 GiB", evidence)
        self.assertIn("1.6 TB/s", evidence)
        self.assertIn("2026-10-29", article)
        self.assertIn("https://investor.sandisk.com/static-files/4ca97b6e-7da4-4d52-b4ac-0e80f462716f", article)

    def test_channel_distribution(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        channel = self.section(article, "channel-distribution")
        channels, stripe = 16, 4 * 1024
        labels = self.svg_text("i07-hbf-channel-distribution.svg")
        self.assertIn("0x0000", channel)
        self.assertIn("0x5000", channel)
        self.assertIn("0xF5000", channel)
        self.assertIn("64 KiB", channel)

        # Recompute the request distribution, then compare each channel's
        # individual page count with the chart labels, not just its total.
        addresses = [list(range(0, channels * stripe, stripe)),
                     [0x5000 + k * channels * stripe for k in range(channels)]]
        self.assertEqual(addresses[1][-1], 0xF5000)
        groups = [[sum((address // stripe) % channels == i for address in group)
                   for i in range(channels)] for group in addresses]
        self.assertEqual(groups[0], [1] * channels)
        self.assertEqual(groups[1], [16 if i == 5 else 0 for i in range(channels)])
        counts = [int(value) for value in labels if value.isdecimal()]
        self.assertEqual(counts, [n for i, (a, b) in enumerate(zip(*groups)) for n in (i, a, b)])
        self.assertEqual([len(group) * stripe for group in addresses], [64 * 1024] * 2)

    def test_read_amplification_across_three_boundaries(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        read = self.section(article, "read-amplification")
        rows = re.findall(r"^\| [^|]+ \| (\d+) × (\d+) (KiB|B) = (\d+) (KiB|B) \|$", read, re.M)
        self.assertEqual(len(rows), 3)

        def nbytes(number: str, unit: str) -> int:
            return int(number) * (1024 if unit == "KiB" else 1)

        volumes = []
        labels = "\n".join(self.svg_text("i07-hbf-read-amplification.svg"))
        for count, quantity, input_unit, total, output_unit in rows:
            amount = nbytes(total, output_unit)
            self.assertEqual(int(count) * nbytes(quantity, input_unit), amount)
            self.assertIn(f"{count} × {quantity} {input_unit} = {total} {output_unit}", labels)
            volumes.append(amount)
        self.assertEqual(volumes, [64 * 1024, 1024, 512])
        nand, host, useful = volumes
        expected = [nand // host, host // useful, nand // useful]
        self.assertEqual(expected, [64, 2, 128])
        self.assertEqual(expected[0] * expected[1], expected[2])

        # The article's and SVG's three ratios use different denominators.
        ratios = re.findall(r"^[-*] [^\n]+读取放大[：:]\s*(\d+) (KiB|B) ÷ (\d+) (KiB|B) = (\d+)",
                            read, re.M)
        self.assertEqual([int(row[-1]) for row in ratios], expected)
        for numerator, nunit, denominator, dunit, result in ratios:
            self.assertEqual(nbytes(numerator, nunit) / nbytes(denominator, dunit), int(result))
        self.assertEqual([int(value) for value in re.findall(r"(?:介质|接口) / (?:接口|应用) = (\d+)", labels)], expected)

    def test_array_rate_and_inflight_estimate(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        service = self.section(article, "service-and-concurrency")
        array = re.search(r"(\d+) × (\d+) B ÷ \((\d+) × 10⁻⁶ s\) = ([\d.]+) GB/s", service)
        self.assertIsNotNone(array)
        units, page_bytes, service_us = map(int, array.groups()[:3])
        self.assertEqual((units, page_bytes, service_us), (8, 4096, 10))
        self.assertAlmostEqual(units * page_bytes / (service_us * 1e-6) / 1e9, float(array[4]))

        # Little's law uses logical read demands and their average residence
        # time rather than AXI transactions or the array service interval.
        little = re.search(
            r"\(([\d.]+) × 10¹² B/s ÷ (\d+) B\) × (\d+) × 10⁻⁶ s = ([\d.]+) 笔",
            service,
        )
        self.assertIsNotNone(little)
        rate, page_bytes, residence_us = float(little[1]), int(little[2]), int(little[3])
        self.assertEqual((rate, page_bytes, residence_us), (1.6, 4096, 10))
        inflight = rate * 1e12 / page_bytes * residence_us * 1e-6
        self.assertAlmostEqual(inflight, float(little[4]))
        self.assertIn(f"{math.ceil(inflight)} 个", service)
        self.assertEqual(math.ceil(inflight), 3907)

    def test_weight_transfer_and_token_rates(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        weight = self.section(article, "weight-demand")
        estimate = re.search(r"(\d+) × 2³⁰ B ÷ \(([\d.]+) × 10¹² B/s\) ≈ ([\d.]+) s", weight)
        self.assertIsNotNone(estimate)
        capacity, bw = int(estimate[1]), float(estimate[2])
        self.assertEqual((capacity, bw), (100, 0.8))
        seconds = capacity * 2**30 / (bw * 1e12)
        self.assertAlmostEqual(seconds, float(estimate[3]), places=3)
        rows = re.findall(
            r"^\| (\d+) \| (\d+) GiB \| (\d+) ÷ ([\d.]+) s ≈ ([\d.]+) tokens/s \|$",
            weight, re.M,
        )
        self.assertEqual([int(row[0]) for row in rows], [1, 8])
        for sequences, transferred, numerator, denominator, rate in rows:
            self.assertEqual(int(transferred), capacity)
            self.assertEqual(sequences, numerator)
            self.assertAlmostEqual(seconds, float(denominator), places=4)
            self.assertAlmostEqual(int(sequences) / seconds, float(rate), delta=0.05)

    def test_prefetch_timing(self):
        article = (SOURCE / f"{SLUG}.md").read_text(encoding="utf-8")
        timeline = self.section(article, "prefetch-and-overlap")
        self.assertIn("第 4 ms", timeline)
        self.assertIn("等待 6 ms", timeline)
        self.assertIn("等待 2 ms", timeline)
        self.assertIn("1 ms", timeline)

        # The three independent teaching cases share the same compute
        # deadline, but the last changes transfer duration.
        need = 4
        start_duration = [(4, 6), (0, 6), (0, 3)]
        arrivals = [start + duration for start, duration in start_duration]
        waits = [max(0, arrived - need) for arrived in arrivals]
        residence = [max(0, need - arrived) for arrived in arrivals]
        self.assertEqual((arrivals, waits, residence), ([10, 6, 3], [6, 2, 0], [0, 0, 1]))
        labels = "\n".join(self.svg_text("i07-hbf-prefetch.svg"))
        results = re.findall(r"^(\d+) ms 可用[^\n]*?空等 (\d+)", labels, re.M)
        self.assertEqual([tuple(map(int, row)) for row in results], list(zip(arrivals, waits)))
        self.assertIn(f"隐藏 {waits[0] - waits[1]} ms", labels)
        self.assertIn(f"驻留 {residence[-1]} ms", labels)

    def test_reader_facing_terms(self):
        # The author-facing IDs are allowed in filenames/links, but not used
        # as names of articles in the reader-facing body.
        rendered = (SITE / RELATIVE / "index.html").read_text(encoding="utf-8")
        article_html = re.search(r"<article\b[^>]*>(.*?)</article>", rendered, re.S)[1]
        visible = unescape(re.sub(r"<[^>]*>", "", article_html))
        self.assertNotRegex(visible, r"(?<![A-Za-z0-9])[A-L]\d{2}(?![A-Za-z0-9])")


if __name__ == "__main__":
    unittest.main()
