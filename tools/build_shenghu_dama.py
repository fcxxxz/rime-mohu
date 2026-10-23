#!/usr/bin/env python3
"""Build the Shenghu dama (声虎·大码) variant code table (shenghu.dama.dict.yaml).

大码版＝去掉全部小码（简码层、1简声母位、兼容码、简词）的纯虎码大码表：
每个字（每个声母）恰好一行＝声母+虎码大码的**最短独占前缀**（2–4 键）。
分配顺序＝大码短者优先、同长按虎码表行序（字根字天然占短打法）——
码被先到者占用就让一位：白(ub)→bu，把(umb)→bu 被占让到 bum，
𤼾(uae)→bua，摆(uygk)→buy。三档全被占（同声母同虎码前缀者众）时
共享 4 键全码，按行序并列。虎码第 4 位仍弃用；大码与声母数据同
build_shenghu_dict.py 的来源。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

ROOT = TOOLS.parent

import build_shenghu_dict as base  # noqa: E402


def build_dama_rows(tiger_rows: list[tuple[str, str]],
                    shengmus: dict[str, set[str]],
                    full_codes: dict[str, str],
                    ) -> list[tuple[str, str, int]]:
    """产出 (code, text, order)：每字每声母一行，order＝分配序。"""
    unique_chars: list[str] = []
    seen: set[str] = set()
    for text, _code in tiger_rows:
        if len(text) == 1 and text not in seen:
            seen.add(text)
            unique_chars.append(text)
    first_order = {char: order for order, char in enumerate(unique_chars)}
    ordered = sorted(
        (char for char in unique_chars
         if full_codes.get(char) and shengmus.get(char)),
        key=lambda char: (len(full_codes[char]), first_order[char]))
    taken: set[str] = set()
    rows: list[tuple[str, str, int]] = []
    for order, char in enumerate(ordered):
        full = full_codes[char]
        for shengmu in sorted(shengmus[char]):
            for length in (1, 2, 3):
                code = shengmu + full[:length]
                if code not in taken:
                    taken.add(code)
                    rows.append((code, char, order))
                    break
            else:
                # 三档全被占：共享 4 键全码，不独占，按序并列。
                rows.append((shengmu + full[:3], char, order))
    return rows


DICT_HEADER = """\
# Rime dictionary: shenghu.dama
# encoding: utf-8
#
# 【声虎·大码码表】无小码变体（由 tools/build_shenghu_dama.py 生成，
# make mohu_lexicons 重建，手改会被覆盖）：去掉简码层、1简声母位、
# 兼容码与简词，每字每声母恰好一行＝声母+虎码大码的最短独占前缀
# （2–4 键），大码短者优先、同长按虎码表行序分配，码被占让一位
# （白=bu、把=bum、𤼾=bua、摆=buy）；三档全被占共享 4 键全码按序并列；
# 弃虎码第 4 位。
# 数据来源与主表相同：tiger_chaifen.txt（虎码大码）＋ tiger.dict.yaml
# （无拆分字回退表内最长行）＋ mohu_zrm.chars.dict.yaml（声母）。

---
name: shenghu.dama
version: "{version}"
sort: original
use_preset_vocabulary: false
columns:
  - text
  - code
...
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tiger-dict", type=Path, default=ROOT / "tiger.dict.yaml")
    parser.add_argument("--chaifen", type=Path,
                        default=ROOT / "tools/data/tiger_chaifen.txt")
    parser.add_argument(
        "--chars-dict", type=Path,
        default=ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
    parser.add_argument("--output", type=Path, default=ROOT / "shenghu.dama.dict.yaml")
    parser.add_argument("--version", default="2026.10.23")
    args = parser.parse_args()

    shengmus, _primary, _ranks = base.load_char_shengmus(args.chars_dict)
    tiger_rows = base.load_dict_rows(args.tiger_dict)
    full_codes = base.resolve_full_codes(
        tiger_rows, base.load_chaifen_full_codes(args.chaifen))
    rows = sorted(build_dama_rows(tiger_rows, shengmus, full_codes),
                  key=lambda r: (r[0], r[2]))
    base.write_variant_rows(args.output, rows, DICT_HEADER, args.version)

    from collections import Counter
    lengths = Counter(len(code) for code, _, _ in rows)
    print(f"shenghu dama rows: {len(rows)}; 码长分布 {dict(sorted(lengths.items()))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
