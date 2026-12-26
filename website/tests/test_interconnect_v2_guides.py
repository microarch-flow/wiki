"""Verify the independent interconnect guides coexist with every legacy topic."""

from collections import Counter
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "series/interconnect-v2"
DOCS = ROOT / ".site-build/docs"
SITE = ROOT / ".site-build/site"
PREFIX = "interconnect-v2/"
ROUTES = (
    "01-foundations", "02-switching-architecture",
    "03-routing-and-flow-control", "04-link-reliability",
    "05-multi-endpoint-communication", "06-soc-interconnect",
    "07-coherent-interconnect", "08-die-to-die", "09-pcie",
    "10-memory-fabric", "11-scale-up", "12-system-networking",
    "13-rdma", "14-scale-out", "15-platform-management",
    "16-electrical-links", "17-optical-interconnect", "18-performance",
)
LEGACY_TOPICS = ("BUS", "NOC", "D2D", "PCIE", "COHERENCE",
                 "SCALEUP", "NETWORK", "SERDES", "CPO")


class GuideContent(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.in_article = False
        self.links = []
        self.images = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.in_article = True
        elif self.in_article and tag == "a":
            self.links.append(attrs.get("href", ""))
        elif self.in_article and tag == "img":
            self.images.append((attrs.get("src", ""), attrs.get("alt", "")))

    def handle_endtag(self, tag):
        if tag == "article":
            self.in_article = False


class InterconnectV2GuideTests(unittest.TestCase):
    def test_planned_articles_have_guides_without_placeholder_links(self):
        plan = (ROOT / "docs/interconnect-v2-plan.md").read_text(encoding="utf-8")
        planned = set(re.findall(r"^\|\s*([A-R]\d{2})\s*\|", plan, re.M))
        self.assertTrue(planned)
        seen = set()
        for prefix, route in zip("ABCDEFGHIJKLMNOPQR", ROUTES):
            directory = SOURCE / route
            guide = (directory / "README.md").read_text(encoding="utf-8")
            for match in re.finditer(r"^\|\s*([A-R]\d{2})\s*\|([^\n]+)", guide, re.M):
                identifier, rest = match.groups()
                self.assertTrue(identifier.startswith(prefix), identifier)
                self.assertIn(identifier, planned)
                self.assertNotIn(identifier, seen, identifier)
                seen.add(identifier)
                fields = rest.split("|")
                title = fields[0].strip()
                if "未发布" in rest:
                    self.assertIsNone(re.match(r"\[[^\]]+\]\([^)]+\.md\)", title), identifier)
                    self.assertFalse(list(directory.glob(f"{identifier.lower()}-*.md")), identifier)
        # The content editor may later mark baseline entries as merged. Every
        # current guide entry must belong to the plan; merged entries may have
        # no separate guide row.
        self.assertTrue(seen)
        for identifier in planned - seen:
            rows = re.findall(rf"^\|\s*{identifier}\s*\|[^\n]+", plan, re.M)
            self.assertTrue(any("合并" in row for row in rows), identifier)

    def test_existing_interconnect_series_stays_the_primary_entry(self):
        entries = json.loads((ROOT / "website/series.json").read_text(encoding="utf-8"))["series"]
        self.assertEqual(len(entries), 8)
        self.assertEqual([entry["page"] for entry in entries if entry.get("page") == "interconnect.md"],
                         ["interconnect.md"])
        self.assertNotIn(PREFIX.rstrip("/"), [entry.get("local", {}).get("publish") for entry in entries])

        legacy = (SITE / "interconnect/index.html").read_text(encoding="utf-8")
        self.assertIn("已收录 97 篇正文", legacy)
        self.assertIn("../interconnect-v2/", GuideContent(legacy).links)
        for topic in LEGACY_TOPICS:
            self.assertTrue((SITE / topic / "wiki/index.html").is_file(), topic)
        home = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertIn('<a class="portal-series-card" href="interconnect/">', home)
        self.assertNotIn('<a class="portal-series-card" href="interconnect-v2/">', home)

    def test_guides_have_valid_public_links_search_and_navigation(self):
        locations = Counter(entry["location"] for entry in json.loads(
            (SITE / "search/search_index.json").read_text(encoding="utf-8"))["docs"] if "#" not in entry["location"])

        for route in ("", *ROUTES):
            relative = PREFIX + (route + "/" if route else "")
            url = "https://site.invalid/" + relative
            with self.subTest(route=route):
                self.assertTrue((SOURCE / route / "README.md").is_file())
                self.assertTrue((DOCS / relative / "README.md").is_file())
                page = (SITE / relative / "index.html").read_text(encoding="utf-8")
                self.assertEqual(locations[relative], 1)
                self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{relative}">', page)

                primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
                    '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
                active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
                self.assertEqual(len(active), 1)
                self.assertIn('aria-current="page"', active[0])
                self.assertEqual(urljoin(url, unescape(re.search(r'href="([^"]+)"', active[0])[1])), url)

                crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)
                self.assertIsNotNone(crumb)
                self.assertIn("芯片与系统互连", crumb.group(1))
                self.assertIn("新版", crumb.group(1) if route else page)
                body = GuideContent(page)
                for link in [*body.links, *(src for src, _ in body.images)]:
                    target = urlsplit(urljoin(url, link))
                    if target.netloc != "site.invalid":
                        continue
                    path = SITE / unquote(target.path).lstrip("/")
                    if path.is_dir():
                        path /= "index.html"
                    self.assertTrue(path.is_file(), (relative, link))

        landing = GuideContent((SITE / PREFIX / "index.html").read_text(encoding="utf-8"))
        self.assertTrue(set(f"{route}/" for route in ROUTES).issubset(landing.links))


    def test_foundations_articles_have_public_navigation_and_figures(self):
        articles = (
            ("a01-one-transaction", "一笔读请求发出后，什么时候才能拿到数据？",
             ("transaction-path.svg", "transaction-timeline.svg")),
            ("a02-handshake-and-ownership", "为什么发送方有数据，接收方却没有收到？",
             ("handshake-interface.svg", "handshake-waveform.svg")),
            ("a03-concurrent-transactions", "多笔请求同时在途，返回的数据应该交给谁？",
             ("transaction-matching.svg", "outstanding-window.svg")),
            ("a04-transfer-granularity", "一笔事务为什么要拆成多个传输单元？",
             ("transaction-transfer-units.svg", "packet-fragment-reassembly.svg")),
            ("a05-link-metrics", "一条链路每秒到底能交付多少有效数据？",
             ("link-payload-throughput.svg", "latency-and-delivery-rate.svg")),
        )
        for index, (slug, title, figure_names) in enumerate(articles):
            neighbors = [articles[i][0] for i in (index - 1, index + 1) if 0 <= i < len(articles)]
            with self.subTest(article=slug):
                self.check_article("01-foundations", "互连共同基础", slug, title, figure_names, neighbors)

    def test_switching_articles_have_public_navigation_and_figures(self):
        self.check_article(
            "02-switching-architecture", "交换架构与拓扑",
            "b01-shared-bus-and-crossbar", "两个端点为什么不能总是同时访问不同目标？",
            ("dedicated-links.svg", "shared-request-bus.svg", "crossbar-connections.svg"),
            ("b02-switch-node",),
        )
        self.check_article(
            "02-switching-architecture", "交换架构与拓扑",
            "b02-switch-node", "一个交换节点怎样把数据送往正确的输出端口？",
            ("switch-node-in-system.svg", "switch-node-datapath.svg", "switch-node-timeline.svg"),
            ("b01-shared-bus-and-crossbar", "b03-network-topologies"),
        )
        self.check_article(
            "02-switching-architecture", "交换架构与拓扑",
            "b03-network-topologies", "多个交换节点怎样组成一个网络？",
            ("ring-shared-path.svg", "mesh-path-alternatives.svg", "torus-wraparound.svg", "tree-shared-uplink.svg"),
            ("b02-switch-node", "b04-switch-buffers"),
        )
        self.check_article(
            "02-switching-architecture", "交换架构与拓扑",
            "b04-switch-buffers", "为什么一个阻塞的数据包会挡住另一个可以发送的数据包？",
            ("switch-fifo-hol.svg", "switch-voq.svg", "input-output-queueing.svg", "switch-shared-buffer.svg"),
            ("b03-network-topologies", "b05-multistage-fabrics"),
        )
        self.check_article(
            "02-switching-architecture", "交换架构与拓扑",
            "b05-multistage-fabrics", "当端口越来越多时，为什么要采用多级交换？",
            ("grouped-single-middle.svg", "clos-three-stage.svg", "clos-rearrangeable.svg", "folded-clos-cut.svg"),
            ("b04-switch-buffers",),
        )

    def test_routing_article_has_public_navigation_and_figures(self):
        self.check_article(
            "03-routing-and-flow-control", "路由、仲裁与流控",
            "c01-routing", "一个数据包怎样找到下一跳？",
            ("routing-xy-yx.svg", "routing-decision-transfer.svg"),
            ("c02-arbitration",),
        )

    def test_arbitration_article_has_public_navigation_and_figures(self):
        self.check_article(
            "03-routing-and-flow-control", "路由、仲裁与流控",
            "c02-arbitration", "多个输入争用同一个输出时，谁能够先发送？",
            ("arbitration-shared-output.svg", "arbitration-transfer-timeline.svg",
             "arbitration-switch-matching.svg"),
            ("c01-routing", "c03-credit-backpressure"),
        )

    def test_credit_backpressure_article_has_public_navigation_and_figures(self):
        self.check_article(
            "03-routing-and-flow-control", "路由、仲裁与流控",
            "c03-credit-backpressure", "下一跳没有空间时，发送方怎样知道？",
            ("credit-slot-lifecycle.svg", "credit-roundtrip-timeline.svg",
             "backpressure-propagation.svg"),
            ("c02-arbitration", "c04-packet-switching"),
        )

    def test_packet_switching_article_has_public_navigation_and_figures(self):
        self.check_article(
            "03-routing-and-flow-control", "路由、仲裁与流控",
            "c04-packet-switching", "为什么路由器不一定要等整个数据包到齐再转发？",
            ("packet-switching-timeline.svg", "packet-switching-blocked.svg",
             "wormhole-release-timeline.svg"),
            ("c03-credit-backpressure", "c05-virtual-channels"),
        )

    def test_virtual_channels_article_has_public_navigation_and_figures(self):
        self.check_article(
            "03-routing-and-flow-control", "路由、仲裁与流控",
            "c05-virtual-channels", "为什么一条物理链路还需要多个虚通道？",
            ("vc-bypass-hol.svg", "vc-shared-link-allocation.svg",
             "vc-credit-release-timeline.svg"),
            ("c04-packet-switching", "c06-congestion-and-qos"),
        )

    def test_congestion_qos_article_has_public_navigation_and_figures(self):
        self.check_article(
            "03-routing-and-flow-control", "路由、仲裁与流控",
            "c06-congestion-and-qos", "为什么仅靠反压不能消除网络拥塞？",
            ("congestion-shared-bottleneck.svg", "congestion-finite-queues.svg",
             "congestion-feedback-loop.svg"),
            ("c05-virtual-channels", "c07-forward-progress"),
        )

    def test_forward_progress_article_has_public_navigation_and_figures(self):
        self.check_article(
            "03-routing-and-flow-control", "路由、仲裁与流控",
            "c07-forward-progress", "每个节点都在等待，为什么网络可能永远无法继续？",
            ("deadlock-four-packet-cycle.svg", "deadlock-routing-dependencies.svg",
             "deadlock-protocol-endpoint.svg", "deadlock-escape-vc.svg"),
            ("c06-congestion-and-qos", "c08-deterministic-service"),
        )

    def test_deterministic_service_article_has_public_navigation_and_figures(self):
        self.check_article(
            "03-routing-and-flow-control", "路由、仲裁与流控",
            "c08-deterministic-service", "固定路由为什么仍然不能保证固定传输时间？",
            ("c08-fixed-route-contention.svg", "c08-tdm-slot-phases.svg",
             "c08-admission-and-timing.svg"),
            ("c07-forward-progress",),
        )

    def test_multicast_distribution_article_has_public_navigation_and_figures(self):
        self.check_article(
            "05-multi-endpoint-communication", "多端通信与网内计算",
            "e01-multicast-distribution", "同一份数据送往多个目的端，必须发送多份吗？",
            ("multicast-path-comparison.svg", "multicast-branch-datapath.svg",
             "multicast-link-traffic.svg"),
            (),
        )

    def test_framing_and_error_detection_article_has_public_navigation_and_figures(self):
        self.check_article(
            "04-link-reliability", "链路可靠传输",
            "d01-framing-and-error-detection", "接收端怎样判断数据的边界和内容是否正确？",
            ("framing-and-alignment.svg", "crc-detection.svg", "link-integrity-scope.svg"),
            (),
        )

        # The toy format is a 2-bit link sequence, 8-bit data and CRC-3.
        def remainder(word):
            value = int(word, 2)
            for bit in range(len(word) - 1, 2, -1):
                if value & (1 << bit):
                    value ^= 0b1011 << (bit - 3)
            return f"{value:03b}"

        frames = (("0010110010", "110"), ("0110100101", "011"),
                  ("1000111100", "110"))
        for data, crc in frames:
            self.assertEqual(remainder(data + "000"), crc)
            self.assertEqual(remainder(data + crc), "000")
        self.assertEqual(remainder("0110110101011"), "001")
        self.assertEqual(remainder("0110100100000"), "000")

    def test_pcie_enumeration_article_has_public_navigation_and_figures(self):
        self.check_article(
            "09-pcie", "主机与设备 I/O 互连（PCIe）",
            "i01-pcie-topology-and-enumeration", "主机怎样从一棵 PCIe 拓扑树找到设备？",
            ("pcie-physical-logical-topology.svg", "pcie-enumeration-bus-numbers.svg",
             "pcie-config-read-path.svg"), ("i02-pcie-address-windows-bar",),
        )

    def test_pcie_bar_address_article_has_public_navigation_and_figures(self):
        self.check_article(
            "09-pcie", "主机与设备 I/O 互连（PCIe）",
            "i02-pcie-address-windows-bar", "CPU 访问一个 BAR 地址时，请求怎样找到设备？",
            ("pcie-config-vs-memory-address.svg", "pcie-bar-size-and-base.svg",
             "pcie-bridge-window-routing.svg", "pcie-mmio-read-address-path.svg"),
            ("i01-pcie-topology-and-enumeration", "i03-pcie-tlp-read-write-completion"),
        )

    def test_pcie_read_write_article_has_public_navigation_and_figures(self):
        self.check_article(
            "09-pcie", "主机与设备 I/O 互连（PCIe）",
            "i03-pcie-tlp-read-write-completion", "为什么 PCIe 读取需要 Completion，而普通写入通常不需要？",
            ("pcie-read-write-tlp.svg", "pcie-read-completion-path.svg",
             "pcie-posted-write-events.svg", "pcie-completion-boundaries.svg"),
            ("i02-pcie-address-windows-bar", "i04-pcie-ordering-and-credit"),
        )

    def test_pcie_ordering_and_credit_article_has_public_navigation_and_figures(self):
        self.check_article(
            "09-pcie", "主机与设备 I/O 互连（PCIe）",
            "i04-pcie-ordering-and-credit", "多笔 PCIe 事务同时在途时，怎样进行控制？",
            ("pcie-request-completion-splitting.svg", "pcie-request-4k-boundary.svg",
             "pcie-outstanding-read-matching.svg", "pcie-credit-pools.svg",
             "pcie-credit-update-lifecycle.svg", "pcie-ordering-and-progress.svg"),
            ("i03-pcie-tlp-read-write-completion", "i05-pcie-link-lifecycle-and-reliability"),
        )

    def test_pcie_link_lifecycle_article_has_public_navigation_and_figures(self):
        self.check_article(
            "09-pcie", "主机与设备 I/O 互连（PCIe）",
            "i05-pcie-link-lifecycle-and-reliability", "PCIe 链路怎样建立，传输出错后又怎样恢复？",
            ("pcie-link-training-lifecycle.svg", "pcie-link-replay-sequence.svg",
             "pcie-nonflit-flit-protection.svg", "pcie-link-recovery-boundaries.svg",
             "pcie-dpc-containment-tree.svg"),
            ("i04-pcie-ordering-and-credit", "i06-pcie-switch-architecture"),
        )

    def test_pcie_switch_article_has_public_navigation_and_figures(self):
        self.check_article(
            "09-pcie", "主机与设备 I/O 互连（PCIe）",
            "i06-pcie-switch-architecture", "PCIe Switch 怎样同时接收和转发多个端口的 TLP？",
            ("pcie-switch-forwarding-pipeline.svg", "pcie-switch-routing-cases.svg",
             "pcie-switch-parallel-paths.svg", "pcie-switch-hol-queues.svg",
             "pcie-switch-buffer-credit-lifecycle.svg", "pcie-switch-capacity-and-bottleneck.svg"),
            ("i05-pcie-link-lifecycle-and-reliability", "i07-pcie-device-dma-and-p2p"),
        )

    def test_pcie_device_dma_and_p2p_article_has_public_navigation_and_figures(self):
        self.check_article(
            "09-pcie", "主机与设备 I/O 互连（PCIe）",
            "i07-pcie-device-dma-and-p2p", "PCIe 设备怎样在主机内存和其他设备之间搬运数据？",
            ("pcie-dma-address-views.svg", "pcie-dma-submission-lifecycle.svg",
             "pcie-dma-host-read-write.svg", "pcie-dma-completion-boundaries.svg",
             "pcie-p2p-push-pull.svg", "pcie-p2p-direct-vs-staged.svg"),
            ("i06-pcie-switch-architecture", "i08-pcie-virtualization-and-multi-host"),
        )

    def test_pcie_virtualization_article_has_public_navigation_and_figures(self):
        self.check_article(
            "09-pcie", "主机与设备 I/O 互连（PCIe）",
            "i08-pcie-virtualization-and-multi-host", "一个 PCIe 设备怎样服务多个执行上下文或主机？（深化）",
            ("pcie-sriov-pf-vf.svg", "pcie-function-pasid-contexts.svg",
             "pcie-ats-pri-translation.svg", "pcie-multi-host-partitions.svg",
             "pcie-ntb-memory-window.svg", "pcie-context-resource-lifecycle.svg"),
            ("i07-pcie-device-dma-and-p2p",),
        )

    def test_pcie_virtualization_and_multi_host_worked_example(self):
        # Independent single-root SR-IOV example, two enabled VFs.
        pf = 0x0300
        vf = [pf + 1 + i for i in range(2)]
        self.assertEqual(vf, [0x0301, 0x0302])
        self.assertEqual([(rid >> 8, (rid >> 3) & 31, rid & 7) for rid in [pf, *vf]],
                         [(3,0,0), (3,0,1), (3,0,2)])
        self.assertEqual(len({(rid,0x21) for rid in vf}), 2)
        base, size, nvf = 0x80020000, 64*1024, 2
        self.assertEqual(base % (size*nvf), 0)
        windows = [(base+i*size, base+(i+1)*size-1) for i in range(nvf)]
        self.assertEqual(windows, [(0x80020000,0x8002FFFF),(0x80030000,0x8003FFFF)])
        self.assertLess(0x8000FFFF, windows[0][0])
        self.assertLessEqual(windows[1][1], 0x800FFFFF)
        self.assertEqual(windows[-1][1]-windows[0][0]+1,128*1024)
        vf_mapping = {(vf[0],0x30000000):0x1000,(vf[1],0x30000000):0x2000}
        sva_mapping = {(pf,0x21,0x00403000):0x1000,(pf,0x22,0x00403000):0x2000}
        self.assertNotEqual(vf_mapping[(vf[0],0x30000000)],vf_mapping[(vf[1],0x30000000)])
        self.assertNotEqual(sva_mapping[(pf,0x21,0x00403000)],sva_mapping[(pf,0x22,0x00403000)])
        capacity = 16e9 * 8 / 8 * 128/130 / 1e9
        self.assertAlmostEqual(capacity,15.754,places=3)
        payload = capacity*128/140
        self.assertAlmostEqual(payload,14.40,places=2)
        self.assertAlmostEqual(payload/2,7.20,places=2)
        self.assertGreater(8+8,payload)

        # Separate multi-root NTB example, authorized mapped window.
        local, remote, length, offset, window = 0x90000000,0x31000000,512,0x200,64*1024
        self.assertEqual((local%window,remote%window),(0,0))
        self.assertLessEqual(offset+length,window)
        self.assertEqual((local+offset,local+offset+length-1),(0x90000200,0x900003FF))
        self.assertEqual((remote+offset,remote+offset+length-1),(0x31000200,0x310003FF))

    def test_pcie_device_dma_and_p2p_worked_example(self):
        # CPU and DMA address views share the same physical storage.
        source, dest, peer_a, peer_b = 0x30000000, 0x30001000, 0x80000200, 0x80100200
        length, mps, hdr = 512, 128, 12
        host = {source: 0x1000, dest: 0x6000, 0x31001000: 0x6000}
        self.assertEqual(host[dest], host[0x31001000])
        for addr in (source, dest, peer_a, peer_b):
            self.assertLess(addr + length - 1, 2**32)
            self.assertEqual(addr % mps, 0)
            self.assertEqual(addr >> 12, (addr + length - 1) >> 12)
        self.assertEqual(0x80000000 + 0x108, 0x80000108)
        self.assertEqual(0x480000000 + 0x108, 0x480000108)
        count = length // mps
        self.assertEqual(count, 4)
        self.assertEqual(length // 4, 128)
        self.assertEqual([length - idx * mps for idx in range(count)], [512,384,256,128])
        self.assertEqual([(source + idx*mps) & 0x7F for idx in range(count)], [0]*4)
        self.assertEqual([dest + idx*mps for idx in range(count)],
                         [0x30001000,0x30001080,0x30001100,0x30001180])
        self.assertEqual([peer_b+idx*mps for idx in range(count)],
                         [0x80100200,0x80100280,0x80100300,0x80100380])
        self.assertEqual((count, count*(mps//16)), (4,32))
        rid_a, rid_b = (3 << 8), (4 << 8)
        self.assertEqual((rid_a,rid_b), (0x0300,0x0400))
        writes = count * (hdr + mps)
        read = hdr + writes
        self.assertEqual((writes,read), (560,572))
        self.assertEqual((2*writes,2*read), (1120,1144))
        self.assertEqual((2*length,4*length), (1024,2048))
        self.assertEqual(2*writes+2*read, 2264)
        self.assertEqual((writes+hdr,writes), (572,560))  # RP--USP upstream/downstream.
        self.assertEqual(12.8e9 * 1e-6 / length, 25)

    def test_pcie_switch_forwarding_queues_and_capacity_example(self):
        # Independent eligible transfers; two grants can share a full-duplex
        # port only when they use different directions.
        packets = {"C0": ("A", "U", 140), "CB": ("B", "U", 16),
                   "W": ("U", "B", 16)}
        for epoch in (("C0", "W"), ("CB",)):
            self.assertEqual(len({packets[name][0] for name in epoch}), len(epoch))
            self.assertEqual(len({packets[name][1] for name in epoch}), len(epoch))
        self.assertEqual(packets["C0"][1], packets["CB"][1])
        self.assertEqual(sum(packets[name][2] for name in ("C0", "CB")), 156)

        # Same TC, independent NP requests: per-output eligible selection
        # can make progress despite A's unavailable NPH credit.
        requests = [("A", "NP"), ("B", "NP")]
        nph = {"A": 0, "B": 1}
        self.assertFalse(nph[requests[0][0]])
        self.assertEqual([dest for dest, typ in requests if nph[dest]], ["B"])
        # A's ingress Cpl credits: a safe transfer to separately reserved
        # egress storage releases one header and eight data credits.
        limit = (2, 16)
        used = (2, 16)
        self.assertEqual(tuple(l-u for l,u in zip(limit, used)), (0, 0))
        limit = tuple(l + freed for l, freed in zip(limit, (1, 128//16)))
        self.assertEqual(limit, (3, 24))
        self.assertEqual(tuple(l-u for l,u in zip(limit, used)), (1, 8))
        used = tuple(u + new for u, new in zip(used, (1, 8)))
        self.assertEqual(used, limit)

        capacity = {p: 16 * lanes / 8 * 128 / 130
                    for p, lanes in (("U", 16), ("A", 8), ("B", 8))}
        self.assertAlmostEqual(capacity["U"], capacity["A"] + capacity["B"])
        self.assertAlmostEqual(sum(capacity.values()), 63.015, places=3)
        self.assertAlmostEqual(2 * sum(capacity.values()), 126.031, places=3)
        self.assertAlmostEqual(capacity["A"] / 2, 7.877, places=3)
        self.assertAlmostEqual(capacity["A"] * 128 / 140, 14.40, places=2)
        self.assertAlmostEqual(capacity["A"] * 1000 / 140, 112.53, places=2)
        self.assertAlmostEqual(capacity["A"] * 1000 / 16, 984.62, places=2)
        self.assertAlmostEqual(capacity["A"] * 4 / 16, 3.94, places=2)

    def test_pcie_link_replay_and_mode_example(self):
        # A -> DSP A: independent Non-Flit experiment, enough initial credits.
        expected = 0x010
        accepted = []
        progress = []
        nak = None
        arrivals = [(0x010, True), (0x011, False), (0x012, True),
                    (0x011, True), (0x012, True)]
        for seq, valid in arrivals:
            if valid and seq == expected:
                accepted.append(seq)
                expected = (expected + 1) % 4096
            elif nak is None:
                nak = (expected - 1) % 4096
            progress.append(expected)
        self.assertEqual(progress, [0x011, 0x011, 0x011, 0x012, 0x013])
        self.assertEqual(nak, 0x010)
        self.assertEqual((expected - 1) % 4096, 0x012)
        self.assertEqual(accepted, [0x010, 0x011, 0x012])
        # Base TLP bytes only, not wire bytes; no new Credit for retransmission.
        payload, hdr = 128, 12
        self.assertEqual(len(arrivals) * (payload + hdr), 700)
        self.assertEqual(len(accepted) * (payload + hdr), 420)
        self.assertEqual(len(accepted) * payload, 384)
        self.assertEqual(512 - payload, 384)  # Separate link-loss experiment.
        self.assertEqual(236 + 6, 242)
        self.assertEqual(236 + 6 + 8 + 6, 256)
        for rate, lanes, capacity in ((16, 8, 15.754), (8, 4, 3.938),
                                      (8, 8, 7.877), (16, 4, 7.877)):
            self.assertAlmostEqual(rate * lanes / 8 * 128 / 130, capacity, places=3)

    def test_pcie_request_splitting_and_window_example(self):
        import math

        start, size, mps, mrrs, rcb = 0x80000200, 512, 128, 512, 128
        self.assertLessEqual(size, mrrs)
        self.assertEqual(start >> 12, (start + size - 1) >> 12)
        self.assertEqual(start % rcb, 0)
        self.assertEqual(size // 4, 128)
        pieces = [(start + off, min(mps, size - off)) for off in range(0, size, mps)]
        self.assertEqual([addr for addr, _ in pieces],
                         [0x80000200, 0x80000280, 0x80000300, 0x80000380])
        self.assertEqual([length // 4 for _, length in pieces], [32] * 4)
        self.assertEqual([size - addr + start for addr, _ in pieces], [512, 384, 256, 128])
        self.assertEqual([addr & 0x7f for addr, _ in pieces], [0] * 4)
        self.assertEqual(2 * (12 + sum(12 + length for _, length in pieces)), 1144)
        crossing, total = 0x80000F80, 512
        first = min(total, mrrs, 4096 - (crossing % 4096))
        chunks = [(crossing, first), (crossing + first, total - first)]
        self.assertEqual(chunks, [(0x80000F80, 128), (0x80001000, 384)])
        self.assertEqual(chunks[-1][0] + chunks[-1][1] - 1, 0x8000117F)
        for addr, length in chunks:
            self.assertEqual(addr >> 12, (addr + length - 1) >> 12)
        pending = {}
        events = ((0x12, 512), (0x13, 4), (0x12, -128), (0x13, -4),
                  (0x12, -128), (0x12, -128), (0x12, -128))
        counts = []
        for tag, change in events:
            if change > 0:
                self.assertNotIn(tag, pending)
                pending[tag] = change
            else:
                pending[tag] += change
                self.assertGreaterEqual(pending[tag], 0)
                if pending[tag] == 0:
                    del pending[tag]
            counts.append(len(pending))
        self.assertEqual(counts, [1, 2, 2, 1, 1, 1, 0])
        self.assertAlmostEqual(16e9 * 8 * 128 / 130 / 8 / 1e9, 15.753846, places=5)
        self.assertAlmostEqual(16e9 * 8 * 128 / 130 / 8 * 512 / 560 / 1e9,
                               14.403516, places=5)
        self.assertEqual(math.ceil(12.8e9 * 1e-6 / 512), 25)
        self.assertAlmostEqual(16 * 512 / 1e-6 / 1e9, 8.192)
        self.assertAlmostEqual(32 * 512 / 1e-6 / 1e9, 16.384)

    def test_pcie_credit_limit_consumed_example(self):
        import math

        self.assertEqual([math.ceil(x / 16) for x in (128, 0, 128, 4)], [8, 0, 8, 1])
        # (receive advertised cumulative limit, transmit cumulative consumed).
        states = [
            ((2, 16), (0, 0)), ((2, 16), (2, 16)),  # initial, send C0 and C1
            ((2, 16), (2, 16)), ((2, 16), (2, 16)),  # ACK, UpdateFC in flight
            ((3, 24), (2, 16)), ((3, 24), (3, 24)),  # update received, send C2
            ((4, 32), (3, 24)), ((4, 32), (4, 32)),  # update received, send C3
        ]
        available = [tuple(l - u for l, u in zip(limit, used)) for limit, used in states]
        self.assertEqual(available,
                         [(2, 16), (0, 0), (0, 0), (0, 0), (1, 8), (0, 0), (1, 8), (0, 0)])


    def test_pcie_read_write_example(self):
        # PCIe 4.0 Non-Flit, 32-bit PCIe address despite a wider Host PA.
        host_pa = 0x480000120
        bus_address = 0x80000000 + (host_pa - 0x480000000)
        local_address = 0x40000000 + (bus_address - 0x80000000)
        self.assertEqual(bus_address, 0x80000120)
        self.assertEqual(local_address, 0x40000120)
        self.assertLess(bus_address, 1 << 32)
        self.assertGreater(host_pa, 1 << 32)
        rid = (0 << 8) | (1 << 3) | 0
        cid = (3 << 8) | (0 << 3) | 0
        tag = 0x12
        self.assertEqual((rid, cid), (0x0008, 0x0300))
        self.assertLess(tag, 1 << 5)
        first_be, last_be = 0b1111, 0
        length_dw = 1
        self.assertEqual((first_be.bit_count(), last_be), (4, 0))
        self.assertEqual(bus_address & 0x7f, 0x20)
        self.assertEqual(length_dw * 4, 4)
        mrd, mwrd, cpld = 3 * 4, 3 * 4 + length_dw * 4, 3 * 4 + length_dw * 4
        self.assertEqual((mrd, mwrd, cpld), (12, 16, 16))
        # Only base TLP bytes, no prefixes, ECRC, DLLP or PHY overhead.
        hop_count = 2
        self.assertEqual(hop_count * (mrd + cpld), 56)
        self.assertEqual(hop_count * mwrd, 32)
        self.assertEqual((0x2a, 0x2b), (42, 43))


    def test_pcie_bar_address_example(self):
        # Traditional 32-bit, fixed-size non-prefetchable BAR0.
        mask = 0xFFFF0000 & 0xFFFFFFF0
        size = ((~mask) & 0xFFFFFFFF) + 1
        self.assertEqual(size, 64 * 1024)
        bar = {"A": 0x80000000, "B": 0x80100000}
        ranges = {name: (base, base + size - 1) for name, base in bar.items()}
        for base in bar.values():
            self.assertEqual(base % size, 0)
        bridge = {"A": (0x800, 0x800), "B": (0x801, 0x801)}
        windows = {name: (base << 20, (limit << 20) | 0xFFFFF)
                   for name, (base, limit) in bridge.items()}
        root_window = (0x80000000, 0x801FFFFF)
        self.assertEqual(root_window[1] - root_window[0] + 1, 2 * 1024 * 1024)
        self.assertEqual(windows["A"][1] + 1, windows["B"][0])
        for name in ("A", "B"):
            self.assertEqual(windows[name][1] - windows[name][0] + 1, 1024 * 1024)
            self.assertTrue(windows[name][0] <= ranges[name][0] <= ranges[name][1] <= windows[name][1])
            self.assertTrue(root_window[0] <= windows[name][0] <= windows[name][1] <= root_window[1])

        def contains(window, address, length=4):
            return window[0] <= address and address + length - 1 <= window[1]

        # Main example: CPU host address -> PCIe bus address -> local address.
        host_base, bus_base, local_base = 0x480000000, 0x80000000, 0x40000000
        for offset, expected_bus, expected_local in (
            (0x100, 0x80000100, 0x40000100),
            (0x120, 0x80000120, 0x40000120),
        ):
            host = host_base + offset
            bus = bus_base + (host - host_base)
            self.assertEqual(bus, expected_bus)
            self.assertTrue(contains(root_window, bus))
            self.assertEqual([name for name, window in windows.items() if contains(window, bus)], ["A"])
            self.assertTrue(contains(ranges["A"], bus))
            self.assertEqual(local_base + bus - bar["A"], expected_local)
        self.assertTrue(contains(windows["A"], 0x80010100))
        self.assertFalse(contains(ranges["A"], 0x80010100))


    def test_pcie_enumeration_example(self):
        # Four logical bridges in a single segment, one shared parent and two
        # disjoint downstream subtrees; Bus 02 is internal to the switch.
        bridges = {"RP": (0, 1, 4), "USP": (1, 2, 4),
                   "DSP A": (2, 3, 3), "DSP B": (2, 4, 4)}
        def covers(bridge, bus):
            _, secondary, subordinate = bridges[bridge]
            return secondary <= bus <= subordinate

        for bus, branch in ((3, "DSP A"), (4, "DSP B")):
            self.assertTrue(covers("RP", bus) and covers("USP", bus))
            self.assertEqual([name for name in ("DSP A", "DSP B") if covers(name, bus)], [branch])
            self.assertEqual(bridges[branch][1], bus)
        # Traditional ECAM: a 4 KiB function slot, 32 KiB device slot,
        # 1 MiB bus slot, and an aperture beginning at Bus 00.
        bus, device, function, offset = 4, 0, 0, 0
        self.assertEqual((bus << 20) | (device << 15) | (function << 12) | offset, 0x00400000)

    def check_article(self, route, topic, slug, title, figure_names, neighbors):
        relative = PREFIX + f"{route}/{slug}/"
        url = "https://site.invalid/" + relative
        source = SOURCE / f"{route}/{slug}.md"
        self.assertTrue(source.is_file())
        page = (SITE / relative / "index.html").read_text(encoding="utf-8")
        self.assertIn(title, page)
        self.assertIn(f'<link rel="canonical" href="https://microarch-flow.github.io/wiki/{relative}">', page)
        primary = page.split('<div class="md-sidebar md-sidebar--primary"', 1)[1].split(
            '<div class="md-sidebar md-sidebar--secondary"', 1)[0]
        active = re.findall(r'<a\b[^>]*class="[^"]*\bmd-nav__link--active\b[^"]*"[^>]*>', primary)
        self.assertEqual(len(active), 1)
        self.assertIn('aria-current="page"', active[0])
        self.assertEqual(urljoin(url, unescape(re.search(r'href="([^"]+)"', active[0])[1])), url)
        crumb = re.search(r'<nav class="site-breadcrumbs"[^>]*>(.*?)</nav>', page, re.S)
        self.assertIsNotNone(crumb)
        self.assertIn(topic, crumb.group(1))
        self.assertIn(title, crumb.group(1))

        search = json.loads((SITE / "search/search_index.json").read_text(encoding="utf-8"))
        self.assertEqual(sum(entry["location"] == relative for entry in search["docs"]), 1)
        body = GuideContent(page)
        for neighbor in neighbors:
            self.assertIn("https://site.invalid/" + PREFIX + f"{route}/{neighbor}/",
                          [urljoin(url, link) for link in body.links])
        figures = {Path(src).name: alt for src, alt in body.images}
        for name in figure_names:
            self.assertTrue(figures.get(name), name)
        for link in [*body.links, *(src for src, _ in body.images)]:
            target = urlsplit(urljoin(url, link))
            if target.netloc != "site.invalid":
                continue
            path = SITE / unquote(target.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            self.assertTrue(path.is_file(), (relative, link))


if __name__ == "__main__":
    unittest.main()
