"""核心逻辑的纯函数测试（不需要联网、不需要 API Key）。

运行：
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from datetime import datetime
from pathlib import Path

# 让 tests 目录下的脚本能 import 到包
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qqfish import config, humanize, onebot  # noqa: E402


class TestSplitReply(unittest.TestCase):
    def test_short_text_is_single_part(self):
        self.assertEqual(humanize.split_reply("你好呀", max_len=45), ["你好呀"])

    def test_long_text_splits(self):
        text = "今天下午上课困死了。一直在打瞌睡。老师还点我名。我完全不知道在问什么，就随便嗯了一声。"
        parts = humanize.split_reply(text, max_len=30, max_parts=3)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= 30 for p in parts))

    def test_hard_split_without_punctuation(self):
        text = "字" * 100
        parts = humanize.split_reply(text, max_len=45, max_parts=3)
        self.assertEqual([len(p) for p in parts], [45, 45, 10])


class TestTypingDelay(unittest.TestCase):
    def test_range(self):
        for text in ("嗯", "你好呀", "字" * 200):
            d = humanize.typing_delay(text)
            self.assertGreaterEqual(d, 1.0)
            self.assertLessEqual(d, config.TYPING_MAX)


class TestNight(unittest.TestCase):
    def test_daytime(self):
        self.assertFalse(humanize.is_night(datetime(2026, 1, 1, 12, 0)))
        self.assertFalse(humanize.is_night(datetime(2026, 1, 1, 8, 0)))

    def test_night(self):
        self.assertTrue(humanize.is_night(datetime(2026, 1, 1, 23, 40)))
        self.assertTrue(humanize.is_night(datetime(2026, 1, 1, 3, 0)))


class TestOneBot(unittest.TestCase):
    def test_build_text(self):
        segs = [
            {"type": "at", "data": {"qq": "10000"}},
            {"type": "text", "data": {"text": "在吗"}},
            {"type": "image", "data": {"file": "a.jpg"}},
            {"type": "at", "data": {"qq": "123"}},
        ]
        self.assertEqual(onebot.build_text(segs, "10000"),
                         "[@我]在吗[图片]@123")

    def test_cq_to_segs(self):
        segs = onebot.cq_to_segs("你好[CQ:at,qq=10000] 在吗")
        self.assertEqual(segs[0], {"type": "text", "data": {"text": "你好"}})
        self.assertEqual(segs[1], {"type": "at", "data": {"qq": "10000"}})
        self.assertEqual(segs[2]["data"]["text"], " 在吗")


if __name__ == "__main__":
    unittest.main()
