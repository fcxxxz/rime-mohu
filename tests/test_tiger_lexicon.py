"""虎码原生词表（tools/build_tiger_lexicon.py）单元测试。"""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_tiger_lexicon as tool  # noqa: E402


def write_dict(path: Path, rows: list[str]) -> None:
    path.write_text(
        "---\nname: t\nversion: \"1\"\nsort: original\n...\n" + "\n".join(rows) + "\n",
        encoding="utf-8",
    )


class BuildTigerLexiconTest(unittest.TestCase):
    def test_rank_follows_merged_row_order(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            main = root / "tiger.dict.yaml"
            user = root / "tiger.user.dict.yaml"
            write_dict(main, ["来\ta", "那个\ta", "书\taa", "的\tue"])
            write_dict(user, ["！\ta", "；\t;"])  # ; 快符行被码限排除
            ranks = {"来": 10, "的": 1, "书": 325}
            rows = tool.build_rows(
                tool.load_tiger_rows(main), tool.load_tiger_rows(user), ranks)

        self.assertEqual(
            rows,
            [
                ("a", "来", 1, 10),
                ("a", "那个", 2, 0),   # 多字词无词典权重
                ("a", "！", 3, tool.UNKNOWN_FREQ_RANK),
                ("aa", "书", 1, 325),
                ("ue", "的", 1, 1),
            ],
        )

    def test_duplicate_rows_dedupe_first_wins(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            main = root / "main.dict.yaml"
            user = root / "user.dict.yaml"
            write_dict(main, ["来\ta"])
            write_dict(user, ["来\ta", "啦\ta"])
            rows = tool.build_rows(
                tool.load_tiger_rows(main), tool.load_tiger_rows(user), {})

        self.assertEqual(rows, [("a", "来", 1, tool.UNKNOWN_FREQ_RANK),
                                ("a", "啦", 2, tool.UNKNOWN_FREQ_RANK)])

    def test_char_freq_ranks_take_max_weight_per_char(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "chars.dict.yaml"
            write_dict(path, ["的\tde;ue\t100", "的\tdi;ue\t300", "一\tyi;fi\t50"])
            ranks = tool.load_char_freq_ranks(path)

        self.assertEqual(ranks, {"的": 1, "一": 2})

    def test_checked_in_artifact_consistent_with_sources(self):
        output = ROOT / "tiger_sentence_native/data/tiger/tiger.lexicon.txt"
        self.assertTrue(output.is_file())
        freq_ranks = tool.load_char_freq_ranks(
            ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
        rows = tool.build_rows(
            tool.load_tiger_rows(ROOT / "tiger.dict.yaml"),
            tool.load_tiger_rows(ROOT / "tiger.user.dict.yaml"),
            freq_ranks)
        rendered = ["# code\ttext\trank\tfreq_rank"]
        rendered.extend(f"{code}\t{text}\t{rank}\t{freq}"
                        for code, text, rank, freq in rows)
        self.assertEqual(output.read_text(encoding="utf-8"),
                         "\n".join(rendered) + "\n")


if __name__ == "__main__":
    unittest.main()
