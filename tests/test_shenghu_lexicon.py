"""声虎码表与原生词表（tools/build_shenghu_dict.py / build_shenghu_lexicon.py）单元测试。"""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_shenghu_dict as dict_tool  # noqa: E402
import build_shenghu_lexicon as lex_tool  # noqa: E402


def write_file(path: Path, rows: list[str], header: str | None = None) -> None:
    if header is None:
        header = '---\nname: t\nversion: "1"\nsort: original\n...\n'
    path.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")


CHARS = [
    "啊\taa;dt\t100",   # 零声母 a
    "来\tll;ah\t900",
    "书\tuu;aa\t500",   # sh→u
    "行\txy;px\t10",    # 多音字 x/h，主读音 h（权重 20）
    "行\thh;px\t20",
    "大\tda;md\t700",
    "的\tde;ue\t800",
    "而\ter;le\t50",    # 零声母 e
    "慧\thu;xx\t400",
    "熭\tww;yy\t300",
    "甲\tjj;qq\t200",
    "那\tna;au\t600",
    "个\tge;df\t650",
    "进\tjy;dn\t450",
    "去\tqu;kl\t440",
]

TIGER = [
    "来\ta",       # 一码字：1简 l + 2简 la
    "来\tah",      # 二码行：3简 lah
    "书\tuu",      # 二码字：仅 3简 uuu（退让，无 2简）
    "大\tm",       # 一码字：d + dm
    "的\tue",      # 二码字：仅 3简 due
    "而\tl",       # 一码字：e + el
    "行\tp",       # 一码字（多声母）：h/x + hp/xp
    "行\tpx",      # 二码行：hpx/xpx
    "慧\taab",     # 三码字：3简 haa + 全码 haab
    "熭\taabc",    # 四码字：仅全码 waab（弃虎4）
    "甲\tq",       # 一码字：j + jq
    "𨷾\taaaa",    # 无读音：丢弃
    "那个\ta",     # 虎码简词：转声母串 ng
]

MOHU = [
    "哪里\tnal",    # 3 < 4：并入
    "那个\tng",     # 2 < 4：并入（与虎码转码重合，去重）
    "那个\tnage",   # 4 == 4：全码，不并入
    "进去\tjq",     # 2 < 4：并入
    "感觉\tg",      # 1 < 4：一简位词并入
    "阿\t\taa",     # 单字：不并入
    "# 中性注释",
    "# 开始飞键 wz -> wk",
    "无微\twk",     # 飞键区：跳过
    "# 结束飞键",
    "# 符号码（CC-BY 4.0）",
    "×\ty",        # 符号码区之后：跳过
]


class ShenghuDictRulesTest(unittest.TestCase):
    """合成小表验证编码规则。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = dict_tool.dedup_and_sort(cls._build())

    @staticmethod
    def _build():
        with TemporaryDirectory() as directory:
            root = Path(directory)
            chars = root / "chars.dict.yaml"
            tiger = root / "tiger.dict.yaml"
            mohu = root / "mohu_zrm.dict.yaml"
            write_file(chars, CHARS)
            write_file(tiger, TIGER)
            write_file(mohu, MOHU)
            shengmus, primary = dict_tool.load_char_shengmus(chars)
            tiger_rows = dict_tool.load_dict_rows(tiger)
            mohu_words = dict_tool.load_mohu_short_words(mohu)
        return dict_tool.build_rows(tiger_rows, shengmus, primary, mohu_words)

    def codes_of(self, text: str) -> list[str]:
        return [code for word, code in self.rows if word == text]

    def test_one_code_char_takes_1jian_and_2jian(self):
        self.assertEqual(self.codes_of("来"), ["l", "la", "lah"])
        self.assertEqual(self.codes_of("大"), ["d", "dm"])
        self.assertEqual(self.codes_of("而"), ["e", "el"])

    def test_multi_shengmu_char_emits_all(self):
        self.assertEqual(self.codes_of("行"),
                         ["h", "hp", "hpx", "x", "xp", "xpx"])

    def test_two_code_char_retreats_to_3jian_only(self):
        self.assertEqual(self.codes_of("书"), ["uuu"])
        self.assertEqual(self.codes_of("的"), ["due"])

    def test_three_code_char_gets_3jian_and_full(self):
        self.assertEqual(self.codes_of("慧"), ["haa", "haab"])

    def test_four_code_char_full_only_drops_tiger4(self):
        self.assertEqual(self.codes_of("熭"), ["waab"])

    def test_char_without_reading_dropped(self):
        self.assertEqual(self.codes_of("𨷾"), [])

    def test_tiger_word_converted_to_shengmu_string(self):
        self.assertIn("ng", self.codes_of("那个"))

    def test_mohu_short_words_merged_full_code_excluded(self):
        self.assertIn("nal", self.codes_of("哪里"))
        self.assertIn("jq", self.codes_of("进去"))
        self.assertIn("g", self.codes_of("感觉"))
        self.assertNotIn("nage", self.codes_of("那个"))

    def test_flykey_and_symbol_regions_skipped(self):
        self.assertEqual(self.codes_of("无微"), [])
        self.assertEqual(self.codes_of("×"), [])

    def test_dedup_and_char_before_word(self):
        # jq 槽：字（甲）在前、词（进去）在后；那个/ng 虎码与魔虎转码去重为一行。
        jq = [word for word, code in self.rows if code == "jq"]
        self.assertEqual(jq, ["甲", "进去"])
        ng = [word for word, code in self.rows if code == "ng"]
        self.assertEqual(ng, ["那个"])

    def test_same_code_char_order_follows_tiger_file_order(self):
        # d 槽：大（一码字）。合成表中仅大映射 d。
        d = [word for word, code in self.rows if code == "d"]
        self.assertEqual(d, ["大"])


class ShenghuDictArtifactTest(unittest.TestCase):
    def test_checked_in_dict_consistent_with_sources(self):
        output = ROOT / "shenghu.dict.yaml"
        self.assertTrue(output.is_file())
        shengmus, primary = dict_tool.load_char_shengmus(
            ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
        rows = dict_tool.dedup_and_sort(dict_tool.build_rows(
            dict_tool.load_dict_rows(ROOT / "tiger.dict.yaml"),
            shengmus, primary,
            dict_tool.load_mohu_short_words(ROOT / "mohu_zrm.dict.yaml")))
        with TemporaryDirectory() as directory:
            rebuilt = Path(directory) / "shenghu.dict.yaml"
            dict_tool.write_rows(rebuilt, rows, version="2026.10.22",
                                 root=rebuilt.parent)
            self.assertEqual(output.read_text(encoding="utf-8"),
                             rebuilt.read_text(encoding="utf-8"))


class ShenghuLexiconTest(unittest.TestCase):
    def test_user_semicolon_rows_excluded_and_rank_order(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            main = root / "shenghu.dict.yaml"
            user = root / "shenghu.user.dict.yaml"
            write_file(main, ["来\tl", "来\tla", "那个\tng"])
            write_file(user, ["！\ta", "？\t;w"])  # ; 快符行被码限排除
            ranks = {"来": 10}
            rows = lex_tool.build_rows(
                lex_tool.load_dict_rows(main), lex_tool.load_dict_rows(user), ranks)

        self.assertEqual(
            rows,
            [
                ("a", "！", 1, lex_tool.UNKNOWN_FREQ_RANK),
                ("l", "来", 1, 10),
                ("la", "来", 1, 10),
                ("ng", "那个", 1, 0),   # 多字词无词典权重
            ],
        )

    def test_checked_in_lexicon_consistent_with_sources(self):
        output = ROOT / "tiger_sentence_native/data/shenghu/shenghu.lexicon.txt"
        self.assertTrue(output.is_file())
        freq_ranks = lex_tool.load_char_freq_ranks(
            ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
        rows = lex_tool.build_rows(
            lex_tool.load_dict_rows(ROOT / "shenghu.dict.yaml"),
            lex_tool.load_dict_rows(ROOT / "shenghu.user.dict.yaml"),
            freq_ranks)
        rendered = ["# code\ttext\trank\tfreq_rank"]
        rendered.extend(f"{code}\t{text}\t{rank}\t{freq}"
                        for code, text, rank, freq in rows)
        self.assertEqual(output.read_text(encoding="utf-8"),
                         "\n".join(rendered) + "\n")


if __name__ == "__main__":
    unittest.main()
