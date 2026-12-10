# -*- coding: utf-8 -*-
"""advisor 只读扫描的测试：只碰临时目录，绝不触碰真实文件。"""

import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import advisor  # noqa: E402


class TestHumanSize(unittest.TestCase):
    def test_units(self):
        self.assertEqual(advisor.human(0), "0 B")
        self.assertEqual(advisor.human(1024), "1.0 KB")
        self.assertEqual(advisor.human(1024 ** 3), "1.0 GB")


class TestScanCandidates(unittest.TestCase):
    def test_finds_three_kinds(self):
        with tempfile.TemporaryDirectory() as root:
            big = os.path.join(root, "big.iso")
            with open(big, "wb") as f:
                f.write(b"x" * 4096)

            junk = os.path.join(root, "~$doc.docx")
            with open(junk, "wb") as f:
                f.write(b"y" * 10)

            old = os.path.join(root, "old.txt")
            with open(old, "wb") as f:
                f.write(b"z" * 10)
            past = time.time() - 400 * 86400
            os.utime(old, (past, past))

            items = advisor.scan_candidates(root, min_age_days=180, min_bytes=1024)
            found = {os.path.basename(i["path"]): i["reason"] for i in items}

            self.assertIn("big.iso", found)
            self.assertEqual(found["big.iso"], "大文件")
            self.assertIn("~$doc.docx", found)
            self.assertIn("疑似残留", found["~$doc.docx"])
            self.assertIn("old.txt", found)
            self.assertIn("天没动过", found["old.txt"])

    def test_sorted_by_size_desc(self):
        with tempfile.TemporaryDirectory() as root:
            for name, size in (("a.bin", 2048), ("b.bin", 8192), ("c.bin", 4096)):
                with open(os.path.join(root, name), "wb") as f:
                    f.write(b"x" * size)
            items = advisor.scan_candidates(root, min_age_days=9999, min_bytes=1)
            sizes = [i["size"] for i in items]
            self.assertEqual(sizes, sorted(sizes, reverse=True))

    def test_empty_dir_returns_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(advisor.scan_candidates(root, min_age_days=0, min_bytes=10 ** 12), [])


class TestBuildPrompt(unittest.TestCase):
    def test_prompt_lists_every_item_and_forbids_prose(self):
        items = [{"path": r"D:\x\a.iso", "size": 1024, "reason": "大文件", "mtime": "2026-01-01"}]
        p = advisor.build_prompt(r"D:\x", items)
        self.assertIn("a.iso", p)
        self.assertIn("只输出 JSON", p)
        self.assertIn("安全 / 谨慎 / 别动", p)


class TestParseItems(unittest.TestCase):
    def test_parses_wrapped_json(self):
        text = '好的，结果如下：\n{"items":[{"index":1,"what":"镜像","risk":"谨慎","why":"可能还要用"}]}\n'
        items = advisor.parse_items(text, 1)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["risk"], "谨慎")

    def test_rejects_garbage(self):
        self.assertIsNone(advisor.parse_items("抱歉我无法处理", 1))


if __name__ == "__main__":
    unittest.main()
