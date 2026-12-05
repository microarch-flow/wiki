"""Check the AXI4 five-channel article, its diagrams, and reading order."""

import unittest

import test_interconnect_v2_guides as guides


class F02ArticleTests(unittest.TestCase):
    def test_axi_five_channel_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "06-soc-interconnect",
            "片上事务与 SoC 互连",
            "f02-axi-five-channel-transactions",
            "一次 AXI 读写为什么需要五条通道？",
            ("axi-five-channels.svg", "axi-read-trace.svg",
             "axi-write-trace.svg", "axi-write-data-first.svg"),
            ("f01-soc-address-and-register-access",),
        )
        previous = (guides.SITE / "interconnect-v2/06-soc-interconnect/"
                    "f01-soc-address-and-register-access/index.html").read_text(encoding="utf-8")
        self.assertIn("../f02-axi-five-channel-transactions/",
                      guides.GuideContent(previous).links)


if __name__ == "__main__":
    unittest.main()
