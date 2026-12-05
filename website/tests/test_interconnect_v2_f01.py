"""Check the published SoC register-access article and its independent figures."""

import unittest

import test_interconnect_v2_guides as guides


class F01ArticleTests(unittest.TestCase):
    def test_soc_register_access_page(self):
        guides.InterconnectV2GuideTests.check_article(
            self,
            "06-soc-interconnect",
            "片上事务与 SoC 互连",
            "f01-soc-address-and-register-access",
            "CPU 怎样把一次寄存器访问送到目标 IP？",
            ("soc-address-decode.svg", "mmio-read-timeline.svg",
             "mmio-write-task-timeline.svg"),
            (),
        )


if __name__ == "__main__":
    unittest.main()
