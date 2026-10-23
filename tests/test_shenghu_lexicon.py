"""声虎码表与原生词表（tools/build_shenghu_dict.py / build_shenghu_lexicon.py）单元测试。"""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_shenghu_dict as dict_tool  # noqa: E402
import build_shenghu_dama as dama_tool  # noqa: E402
import build_shenghu_lexicon as lex_tool  # noqa: E402


def write_file(path: Path, rows: list[str], header: str | None = None) -> None:
    if header is None:
        header = '---\nname: t\nversion: "1"\nsort: original\n...\n'
    path.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")


# 字频名次（权重降序）：的 > 来 > 或 > 好 > 甲 > 行 > 书 ｜ 熭、𨷾 在 top 之外。
CHARS = [
    "的\tde;ue\t9000",   # 声母 d；拆分全码 unid 与表行矛盾 → 回退表内最长行 ue
    "来\tll;ah\t5000",
    "或\tho;pq\t4000",   # 声母 h
    "好\thk;mz\t3000",   # 声母 h
    "甲\tjj;qe\t3500",   # 虎1=q：2简 jq 与词「进去」同槽
    "行\txy;pe\t2000",   # 多音字 x/h，主读音 x
    "行\thh;pe\t100",
    "书\tuu;aa\t1000",   # sh→u；夹具中是 u 声母冠军 → 1简+2简
    "哦\tou;dt\t50",    # top 外中段三简字；与 噢 同抢 3简 odt，频低退全码
    "噢\tou;dt\t60",    # top 外中段三简字；频次高于 哦 → 抢到 3简 odt
    "晵\tou;dt\t62",   # 表内只有全码行的字；3简层按频开放后抢在 噢 前面
    "瞮\tou;dt\t61",   # 全码 dtqz → 占住 odtq（频次高于 噢 → 噢 的兼容码被拦）
    "熭\tww;yy\t90",
    "熐\tww;aa\t85",    # 全码 aabd：与熭同组撞 waab，非首选 → 领兼容码 waad
    "熑\tww;bb\t84",    # 全码 aabe：兼容码 waae 的占用者煝频更低 → 抢占
    "煝\tww;cc\t83",    # 全码 aaex → 占住 waae（被熑抢占后退居次选）
    "𨷾\tyy;qq\t80",     # 无拆分 → 回退表内最长行
    "那\tna;au\t600",
    "个\tge;df\t650",
    "进\tjy;dn\t450",
    "去\tqu;kl\t440",
]

CHAIFEN = [
    "的\t〔白勹丶&nbsp;·&nbsp;unid〕",   # 异常：表行 u/ue 非其前缀 → 回退
    "来\t〔未丷&nbsp;·&nbsp;ahb〕",
    "或\t〔某根&nbsp;·&nbsp;pqs〕",
    "好\t〔女子&nbsp;·&nbsp;mzb〕",
    "行\t〔彳亍&nbsp;·&nbsp;pe〕",
    "书\t〔ヿヿ丨丶&nbsp;·&nbsp;aagi〕",
    "哦\t〔口我&nbsp;·&nbsp;dtup〕",
    "噢\t〔口奥&nbsp;·&nbsp;dtuq〕",
    "晵\t〔日月&nbsp;·&nbsp;dtac〕",
    "瞮\t〔目宅&nbsp;·&nbsp;dtqz〕",
    "熭\t〔火慧&nbsp;·&nbsp;aabc〕",
    "熐\t〔火某&nbsp;·&nbsp;aabd〕",
    "熑\t〔火朋&nbsp;·&nbsp;aabe〕",
    "煝\t〔火眉&nbsp;·&nbsp;aaex〕",
    "甲\t〔田十&nbsp;·&nbsp;qe〕",
]

TIGER = [
    "的\tu",       # 一简行 + 二简行（整句打法：简码截断，全码不上表）
    "的\tue",
    "来\ta",
    "来\tah",
    "或\tpq",
    "好\tmzb",
    "行\tpe",
    "书\taa",
    "哦\tdtu",     # 中段三简字：短行+全码并存
    "哦\tdtup",
    "噢\tdtu",
    "噢\tdtuq",
    "晵\tdtac",
    "瞮\tdtqz",
    "熭\taabc",    # 全码行
    "熐\taabd",
    "熑\taabe",
    "煝\taaex",
    "𨷾\taaaa",    # 无拆分字：表内最长行即全码
    "甲\tqe",
    "那个\ta",     # 虎码简词：转声母串 ng
]

MOHU = [
    "哪里\tnal",    # 3 < 4：并入
    "那个\tng",     # 与虎码转码去重
    "那个\tnage",   # 全码：不并入
    "进去\tjq",     # 2 < 4：并入
    "感觉\tg",      # 一简位词并入
    "阿\t\taa",     # 单字：不并入
    "# 开始飞键 wz -> wk",
    "无微\twk",     # 飞键区：跳过
    "# 结束飞键",
    "# 符号码（CC-BY 4.0）",
    "×\ty",        # 符号码区之后：跳过
]


class ShenghuDictRulesTest(unittest.TestCase):
    """合成小表（top_ranks=7）验证「前 N 只有简码、其余全码」规则。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = dict_tool.dedup_and_sort(cls._build())

    @staticmethod
    def _build():
        with TemporaryDirectory() as directory:
            root = Path(directory)
            chars = root / "chars.dict.yaml"
            chaifen = root / "tiger_chaifen.txt"
            tiger = root / "tiger.dict.yaml"
            mohu = root / "mohu_zrm.dict.yaml"
            write_file(chars, CHARS)
            chaifen.write_text("\n".join(CHAIFEN) + "\n", encoding="utf-8")
            write_file(tiger, TIGER)
            write_file(mohu, MOHU)
            shengmus, primary, ranks = dict_tool.load_char_shengmus(chars)
            tiger_rows = dict_tool.load_dict_rows(tiger)
            full_codes = dict_tool.resolve_full_codes(
                tiger_rows, dict_tool.load_chaifen_full_codes(chaifen))
            mohu_words = dict_tool.load_mohu_short_words(mohu)
        return dict_tool.build_rows(tiger_rows, shengmus, primary, ranks,
                                    full_codes, mohu_words, top_ranks=7)

    def codes_of(self, text: str) -> list[str]:
        return [code for word, code in self.rows if word == text]

    def test_1jian_champion_and_dual_2jian(self):
        # 字频冠军占 1简并双占 2简（声母+虎1）：的=d/du、来=l/la、或=h/hp、书=u/ua。
        self.assertEqual(self.codes_of("的"), ["d", "du"])
        self.assertEqual(self.codes_of("来"), ["l", "la"])
        self.assertEqual(self.codes_of("或"), ["h", "hp"])
        self.assertEqual(self.codes_of("书"), ["u", "ua"])
        self.assertEqual(self.codes_of("甲"), ["j", "jq"])

    def test_2jian_taken_retreats_to_3jian(self):
        # 好：h 被 or 占、hp 被或双占 → 2简 hm；行：h/hp 均占且虎1 与或撞
        # → 退 3简 hpe；x 侧 1简空闲 → x/xp。
        self.assertEqual(self.codes_of("好"), ["hm"])
        self.assertEqual(self.codes_of("行"), ["hpe", "x", "xp"])

    def test_top_chars_have_no_full_rows(self):
        # 前 7 名只有简码：书（全码 aagi）仅 1简/2简，无 uaa/uaag；
        # 来（全码 ahb）无 lah/lahb。
        self.assertNotIn("uaa", self.codes_of("书"))
        self.assertEqual(self.codes_of("来"), ["l", "la"])

    def test_beyond_top_3jian_open_by_freq(self):
        # 3简层向全部 1500 名以外的字开放：表内仅有全码行的 熭/𨷾 也按
        # 频抢到 3简（waa/yaa），全码行照发。
        self.assertEqual(self.codes_of("熭"), ["waa", "waab"])
        self.assertEqual(self.codes_of("𨷾"), ["yaa", "yaaa"])

    def test_mid_band_3jian_freq_beats_tiger_membership(self):
        # 晵（表内只有全码行、频次 62）按频抢在虎码三简字 噢(60) 前面：
        # 晵 得 3简 odt＋全码 odta；噢/哦 退全码 odtu；瞮(61) 的全码占住
        # odtq 且频次高于 噢 → 噢 的兼容码被拦（不抢更高频字）。
        self.assertEqual(self.codes_of("晵"), ["odt", "odta"])
        self.assertEqual(self.codes_of("瞮"), ["odtq"])
        self.assertEqual(self.codes_of("噢"), ["odtu"])
        self.assertEqual(self.codes_of("哦"), ["odtu"])

    def test_compat_code_for_full_collisions(self):
        # waab 组＝熭(虎码行序首选)/熐/熑：熐 领兼容码 waad；熑 的兼容码
        # waae 原被 煝(频次更低)的全码占用 → 抢占，煝 退居次选仍在 waae。
        # 熭 抢到 3简 waa 且组内第一不领兼容码。
        self.assertEqual(self.codes_of("熭"), ["waa", "waab"])
        self.assertEqual(self.codes_of("熐"), ["waab", "waad"])
        self.assertEqual(self.codes_of("熑"), ["waab", "waae"])
        self.assertEqual(self.codes_of("煝"), ["waae"])

    def test_full_code_source_prefers_chaifen_over_table_rows(self):
        # 慧式截断在合成表中体现为：书的全码取 aagi（2简=ua 而非表行 aa 的 uaa）。
        self.assertNotIn("uaa", self.codes_of("书"))

    def test_mohu_short_words_merged_full_code_excluded(self):
        self.assertIn("nal", self.codes_of("哪里"))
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


class ShenghuDictArtifactTest(unittest.TestCase):
    def _rebuild(self) -> list[tuple[str, str]]:
        shengmus, primary, ranks = dict_tool.load_char_shengmus(
            ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
        tiger_rows = dict_tool.load_dict_rows(ROOT / "tiger.dict.yaml")
        full_codes = dict_tool.resolve_full_codes(
            tiger_rows,
            dict_tool.load_chaifen_full_codes(ROOT / "tools/data/tiger_chaifen.txt"))
        return dict_tool.dedup_and_sort(dict_tool.build_rows(
            tiger_rows, shengmus, primary, ranks, full_codes,
            dict_tool.load_mohu_short_words(ROOT / "mohu_zrm.dict.yaml")))

    def test_checked_in_dict_consistent_with_sources(self):
        output = ROOT / "shenghu.dict.yaml"
        self.assertTrue(output.is_file())
        rows = self._rebuild()
        with TemporaryDirectory() as directory:
            rebuilt = Path(directory) / "shenghu.dict.yaml"
            dict_tool.write_rows(rebuilt, rows, version="2026.10.23",
                                 root=rebuilt.parent)
            self.assertEqual(output.read_text(encoding="utf-8"),
                             rebuilt.read_text(encoding="utf-8"))

    def test_real_table_key_rules(self):
        rows = self._rebuild()

        def codes_of(text):
            return [code for word, code in rows if word == text]

        # 1简层＝各声母字频冠军（h→或、d→的、x→下），并双占 2简。
        h1 = [w for w, c in rows if c == "h"]
        self.assertEqual(h1[0], "或")
        self.assertIn("hp", codes_of("或"))
        # 一简字只有 1简+2简 两档（来无 3简/全码行）。
        self.assertEqual(codes_of("来"), ["l", "la"])
        # 简码字无全码行：慧（全码 aabh）不再出 4 键 haab；书（全码 aagi、
        # 字频 325 名）抢到 2简 ua，无 uaa/uaag。
        self.assertNotIn("haab", codes_of("慧"))
        self.assertEqual(codes_of("书"), ["ua"])
        # 全码行＝声母+虎全码前 3 位（燚 cccc → yccc；多音字螯 ao →
        # a o 两声母各一行）。2026-10-23 虎整句裸表替换后 熭 不在表，
        # 样例换新表在码字。
        self.assertEqual(codes_of("燚"), ["yccc"])
        self.assertEqual(len(codes_of("螯")), 2)


class ShenghuDamaTest(unittest.TestCase):
    """大码版（tools/build_shenghu_dama.py）：每字一行最短独占前缀。"""

    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            chars = root / "chars.dict.yaml"
            chaifen = root / "tiger_chaifen.txt"
            tiger = root / "tiger.dict.yaml"
            write_file(chars, CHARS)
            chaifen.write_text("\n".join(CHAIFEN) + "\n", encoding="utf-8")
            write_file(tiger, TIGER)
            shengmus, _primary, _ranks = dict_tool.load_char_shengmus(chars)
            tiger_rows = dict_tool.load_dict_rows(tiger)
            full_codes = dict_tool.resolve_full_codes(
                tiger_rows, dict_tool.load_chaifen_full_codes(chaifen))
        cls.rows = dama_tool.build_dama_rows(tiger_rows, shengmus, full_codes)

    def codes_of(self, text: str) -> list[str]:
        return [code for code, word, _ in self.rows if word == text]

    def test_shortest_exclusive_prefix_by_dama_length(self):
        # 大码短者优先：行(pe,2位)先占 hp，或(pqs,3位)让到 hpq；
        # 哦(dtup)先占 od，噢(dtuq)让到 odt——白=bu/把=bum 同款。
        self.assertEqual(self.codes_of("的"), ["du"])
        self.assertEqual(self.codes_of("行"), ["hp", "xp"])
        self.assertEqual(self.codes_of("或"), ["hpq"])
        self.assertEqual(self.codes_of("哦"), ["od"])
        self.assertEqual(self.codes_of("噢"), ["odt"])

    def test_cascade_depth_to_four(self):
        # 熭(aabc)→wa，熐(aabd)→waa，熑(aabe)→waab，煝(aaex)→waae；
        # 同前缀逐级让位，4 键封顶（白/把/𤼾 的级联原型）。
        self.assertEqual(self.codes_of("熭"), ["wa"])
        self.assertEqual(self.codes_of("熐"), ["waa"])
        self.assertEqual(self.codes_of("熑"), ["waab"])
        self.assertEqual(self.codes_of("煝"), ["waae"])

    def test_checked_in_artifact_consistent_with_sources(self):
        output = ROOT / "shenghu.dama.dict.yaml"
        self.assertTrue(output.is_file())
        shengmus, _p, _r = dict_tool.load_char_shengmus(
            ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
        tiger_rows = dict_tool.load_dict_rows(ROOT / "tiger.dict.yaml")
        full_codes = dict_tool.resolve_full_codes(
            tiger_rows,
            dict_tool.load_chaifen_full_codes(ROOT / "tools/data/tiger_chaifen.txt"))
        rows = dama_tool.build_dama_rows(tiger_rows, shengmus, full_codes)
        with TemporaryDirectory() as directory:
            rebuilt = Path(directory) / "shenghu.dama.dict.yaml"
            dict_tool.write_variant_rows(
                rebuilt, rows, dama_tool.DICT_HEADER, "2026.10.23",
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
