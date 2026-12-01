"""名冊頁內容一致性測試（只讀 index.html，不連外、不寫檔）。

這個 repo 只有一張靜態網頁，沒有金額、日期計算或對外寫入；
最容易壞、也真的壞過的是「統計數字跟卡片對不上」「標題不統一」
（見 commit 261f0c8），所以鎖住這幾件事。

執行：python3 -m unittest discover -s tests
"""
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

INDEX = Path(__file__).resolve().parent.parent / "index.html"


class RosterParser(HTMLParser):
    """收集各區塊（section-title）底下的卡片名稱、統計數字、標題。"""

    def __init__(self):
        super().__init__()
        self.stack = []          # 每層 div 的 class 字串
        self.capture = None      # 目前正在收集文字的欄位名
        self.buf = []
        self.current_section = None
        self.cards = {}          # 區塊名稱 -> [卡片名稱]
        self.stats = []          # [(數字, 說明)]
        self.title = ""
        self.h1 = ""
        self.scripts = 0
        self._pending_number = None

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class") or ""
        if tag == "script":
            self.scripts += 1
        if tag in ("title", "h1"):
            self._start(tag)
        if tag == "div":
            self.stack.append(cls)
            for key in ("section-title", "card-name", "stat-number", "stat-label"):
                if key in cls.split():
                    self._start(key)

    def handle_endtag(self, tag):
        if tag == "div" and self.stack:
            cls = self.stack.pop()
            for key in ("section-title", "card-name", "stat-number", "stat-label"):
                if key in cls.split() and self.capture == key:
                    self._finish()
        elif tag in ("title", "h1") and self.capture == tag:
            self._finish()

    def handle_data(self, data):
        if self.capture:
            self.buf.append(data)

    def _start(self, key):
        self.capture = key
        self.buf = []

    def _finish(self):
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        key, self.capture = self.capture, None
        if key == "section-title":
            self.current_section = text
            self.cards.setdefault(text, [])
        elif key == "card-name":
            self.cards.setdefault(self.current_section, []).append(text)
        elif key == "stat-number":
            self._pending_number = text
        elif key == "stat-label":
            self.stats.append((self._pending_number, text))
        elif key == "title":
            self.title = text
        elif key == "h1":
            self.h1 = text


def parse():
    p = RosterParser()
    p.feed(INDEX.read_text(encoding="utf-8"))
    p.close()
    return p


class TestHeadcountMatchesCards(unittest.TestCase):
    """統計列寫的「N AI 員工＋M 自動化工具」要跟實際卡片數一致。"""

    def setUp(self):
        self.page = parse()

    def _headcount_stat(self):
        for number, label in self.page.stats:
            m = re.fullmatch(r"AI 員工＋(\d+) 自動化工具", label)
            if m:
                return int(number), int(m.group(1))
        self.fail(f"找不到「AI 員工＋N 自動化工具」統計，現有：{self.page.stats}")

    def test_ai_staff_count(self):
        staff, _ = self._headcount_stat()
        actual = len(self.page.cards.get("指揮官", [])) + len(self.page.cards.get("專責 AI 員工", []))
        self.assertEqual(staff, actual, f"統計寫 {staff} 位，卡片有 {actual} 張：{self.page.cards}")

    def test_tool_count(self):
        _, tools = self._headcount_stat()
        actual = len(self.page.cards.get("自動化引擎", []))
        self.assertEqual(tools, actual, f"統計寫 {tools} 項工具，卡片有 {actual} 張")

    def test_card_names_unique_and_nonempty(self):
        names = [n for ns in self.page.cards.values() for n in ns]
        self.assertTrue(all(names), "有卡片沒有名稱")
        self.assertEqual(len(names), len(set(names)), f"卡片名稱重複：{names}")


class TestPageIdentity(unittest.TestCase):
    """標題統一、對話入口與現況一致、維持純靜態頁（不夾帶腳本對外送資料）。"""

    def setUp(self):
        self.page = parse()
        self.html = INDEX.read_text(encoding="utf-8")

    def test_title_matches_h1(self):
        self.assertEqual(self.page.title, self.page.h1)
        self.assertIn("特助團隊", self.page.h1)

    def test_no_telegram_mention(self):
        self.assertNotRegex(self.html, r"(?i)telegram", "對話入口已改 Discord，頁面不該再提 Telegram")

    def test_no_retired_staff_listed(self):
        # 簡家財務 Bot 2026-10-02 停用（launchd disabled、無程序；vault Claude_Bot集群架構），名冊不再列
        names = [n for ns in self.page.cards.values() for n in ns]
        for retired in ("簡家財務",):
            self.assertNotIn(retired, names, f"{retired} 已停用，名冊不該再列")

    def test_static_page_has_no_script(self):
        self.assertEqual(self.page.scripts, 0, "名冊頁應為純靜態頁，不該有 <script>")


if __name__ == "__main__":
    unittest.main()
