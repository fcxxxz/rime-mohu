#!/usr/bin/env python3
"""Build the Shenghu (声虎) native sentence lexicon (data/shenghu/shenghu.lexicon.txt).

声虎方案（schema_id: shenghu，声母+虎码123位四码定长）的原生整句词表：
直接消费 shenghu 主码表（由 build_shenghu_dict.py 从 tiger.dict.yaml 派生、
并入魔虎简词）与 shenghu.user 静态用户层（仅字母码行），不经过双拼音节
转换，读音先验列（第 5/6 列）恒空——引擎对无读音列保持中性。

列语义与 tiger 词表一致（见 build_tiger_lexicon.py）：
- 同码 rank = 合并后行序（主表在前，用户层在后），与 Rime 表同码次序
  一致（sort: original，行序即候选序）。
- 第 4 列：单字 = 字频名次（chars 词典权重降序排名，缺字 20001），
  多字词 = 0（无词典权重，词频梯度取未知档）。
- 码限 ^[a-z]{1,4}$：`;` 快符等非字母码行不进引擎。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

ROOT = TOOLS.parent

CODE_PATTERN = re.compile(r"[a-z]{1,4}")
UNKNOWN_FREQ_RANK = 20001


def load_dict_rows(path: Path) -> list[tuple[str, str]]:
    """按文件序读 (code, text) 行；只收纯字母 1–4 码。"""
    rows: list[tuple[str, str]] = []
    in_body = False
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw_line.rstrip("\r\n")
        if line.strip() == "...":
            in_body = True
            continue
        if not in_body or not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) < 2 or not fields[0] or not fields[1]:
            raise ValueError(f"invalid row at {path}:{line_no}")
        text, code = fields[0].strip(), fields[1].strip()
        if not CODE_PATTERN.fullmatch(code):
            continue
        rows.append((code, text))
    return rows


def load_char_freq_ranks(path: Path) -> dict[str, int]:
    """chars 词典权重 → 每字（跨读音取最大权重）降序名次。"""
    weights: dict[str, int] = {}
    in_body = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() == "...":
            in_body = True
            continue
        if not in_body or not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) < 3 or len(fields[0]) != 1:
            continue
        try:
            weight = int(float(fields[2]))
        except ValueError:
            continue
        if weight > weights.get(fields[0], -1):
            weights[fields[0]] = weight
    ordered = sorted(weights, key=lambda char: -weights[char])
    return {char: rank for rank, char in enumerate(ordered, 1)}


def build_rows(main_rows: list[tuple[str, str]],
               user_rows: list[tuple[str, str]],
               freq_ranks: dict[str, int],
               ) -> list[tuple[str, str, int, int]]:
    """合并主表与用户层行，产出 (code, text, rank, freq)。

    同 (code, text) 去重先到先得；rank 按同码出现序 1..n。
    """
    result: list[tuple[str, str, int, int]] = []
    seen: set[tuple[str, str]] = set()
    rank_by_code: dict[str, int] = {}
    for code, text in [*main_rows, *user_rows]:
        if (code, text) in seen:
            continue
        seen.add((code, text))
        rank = rank_by_code.get(code, 0) + 1
        rank_by_code[code] = rank
        freq = freq_ranks.get(text, UNKNOWN_FREQ_RANK) if len(text) == 1 else 0
        result.append((code, text, rank, freq))
    return sorted(result, key=lambda row: (row[0], row[2]))


def write_rows(path: Path, rows: list[tuple[str, str, int, int]], root: Path = ROOT) -> None:
    resolved = path.resolve()
    if resolved.is_absolute() and root.resolve() not in resolved.parents:
        raise ValueError(f"output path must be inside repository: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# code\ttext\trank\tfreq_rank"]
    lines.extend(f"{code}\t{text}\t{rank}\t{freq}"
                 for code, text, rank, freq in rows)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main-dict", type=Path, default=ROOT / "shenghu.dict.yaml")
    parser.add_argument("--user-dict", type=Path, default=ROOT / "shenghu.user.dict.yaml")
    parser.add_argument(
        "--chars-dict", type=Path,
        default=ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "tiger_sentence_native/data/shenghu/shenghu.lexicon.txt")
    args = parser.parse_args()

    main_rows = load_dict_rows(args.main_dict)
    user_rows = load_dict_rows(args.user_dict)
    freq_ranks = load_char_freq_ranks(args.chars_dict)
    rows = build_rows(main_rows, user_rows, freq_ranks)
    write_rows(args.output, rows)

    singles = sum(1 for _, text, _, _ in rows if len(text) == 1)
    known = sum(1 for _, text, _, freq, in rows
                if len(text) == 1 and freq != UNKNOWN_FREQ_RANK)
    print(f"shenghu lexicon rows: {len(rows)} "
          f"(main {len(main_rows)}, user {len(user_rows)}); "
          f"single-char rows: {singles}, freq known: {known}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
