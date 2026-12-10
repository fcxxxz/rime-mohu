#!/usr/bin/env python3
"""重放「简码无重」的输家降级落位，修正主表简码归属。

背景：953ca97（2026-10-22 主表并入简码无重）把同码多位简码字去重为每码位
一个，但只删了输家的简码行，没有执行规则的另一半——输家降到下一级、用
自己读音的辅码前缀再竞争（``build_custom_scheme._unique_shortcode_pass``）。
结果 51 个 (字,读音) 失去全部简码，只能打全码（又/大/子/为/儿/认/及…），
而它们本该落的码位被更低频的字占着（ybr=囿、rfs=讱、zi=字…）。

做法：用项目自己的 ``_unique_shortcode_pass`` 跑去重前的主表，取其单字
一/二/三简行作为应然结果，把当前主表主区块的单字简码行对齐过去。

- 该码位已有行：原地换字；新码位：按码序插进单字简码区。
- 被挤下且无处再落的字删去该简码行；全码行、词行一律不动。
- o 区符号行（〇/々）不参与竞争；飞键区不重算，只镜像主区块的三简换位
  （读音落在飞键源码上时，如 wzw→wkw）。
- 默认干跑；``--apply`` 写回；``--check`` 有偏差时非零退出（写回后幂等）。

写回只动主表；引擎根词表与让位行序要跟着同步，缺一步都会让某层还按旧
归属出字::

    uv run python tools/sync_master_yield.py --apply     # 主表出简让全/让位行序
    uv run python tools/sync_rootlex_3words.py --apply   # 根词表三码组（换主后）
    uv run python tools/sync_rootlex_aux.py --apply      # 根词表四码组与兼容码
    make dict

简码换位已经提交、当时没同步根词表时，给 sync_rootlex_3words 加
``--base <换位之前的提交>``。收尾用 ``make check-code-table check-rootlex-aux
flykey-check`` 与本工具的 ``--check`` 验收。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (str(ROOT / "tools"), str(ROOT / "tools" / "custom")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from build_custom_scheme import (  # noqa: E402
    BuildStats,
    _is_single_han,
    _reading_freq_rank,
    _unique_shortcode_pass,
)
from fly_keys import FLY_ZRM  # noqa: E402
from tiger_aux import load_auxiliary_tsv  # noqa: E402

MASTER = ROOT / "mohu_zrm.dict.yaml"
DEDUP_PARENT = "953ca97^"  # 去重提交的父版本：竞争的输入
FLY_START = "# 开始飞键"
FLY_END = "# 结束飞键"
SHORT_CODE = re.compile(r"[a-z]{1,3}")
WORD_ZONE = "#----------词库----------#"


def canonical_short_rows() -> set[tuple[str, str]]:
    """项目规则函数跑去重前主表得到的单字一/二/三简行。"""
    text = subprocess.run(["git", "show", f"{DEDUP_PARENT}:mohu_zrm.dict.yaml"],
                          capture_output=True, text=True, check=True).stdout
    rank = _reading_freq_rank(lambda s: s)
    lines = _unique_shortcode_pass(
        [line + "\n" for line in text.splitlines()], rank, BuildStats(),
        load_auxiliary_tsv(ROOT / "tools/data/tiger_aux.txt"),
        frequency_rank=rank, reading_aliases={t: s for s, t in FLY_ZRM.items()})
    rows: set[tuple[str, str]] = set()
    for raw in lines:
        fields = raw.rstrip("\n").split("\t")
        if (len(fields) >= 2 and _is_single_han(fields[0])
                and SHORT_CODE.fullmatch(fields[1])):
            rows.add((fields[0], fields[1]))
    return rows


def load_master() -> tuple[list[str], list[tuple[int, str, str, bool]]]:
    """返回全文行与主区块/飞键区里的单字简码行 (行号, 字, 码, 是否飞键区)。"""
    lines = MASTER.read_text(encoding="utf-8").splitlines()
    rows: list[tuple[int, str, str, bool]] = []
    in_body = in_fly = False
    for index, raw in enumerate(lines):
        if raw == "...":
            in_body = True
        elif raw.startswith(FLY_START):
            in_fly = True
        elif raw.startswith(FLY_END):
            in_fly = False
        if not in_body or raw.startswith("#") or "\t" not in raw:
            continue
        text, code = raw.split("\t")[:2]
        if _is_single_han(text) and SHORT_CODE.fullmatch(code):
            rows.append((index, text, code, in_fly))
    return lines, rows


def is_main_block_code(code: str) -> bool:
    """o 区符号行不参与；读音即飞键目标码的别名行归飞键区，不在主区块比对。"""
    return not code.startswith("o") and code[:2] not in FLY_ZRM.values()


def plan(rows, canon: set[tuple[str, str]]):
    """返回主区块与飞键区的变更 {码: (旧字|None, 新字|None)}。"""
    canon = {pair for pair in canon if is_main_block_code(pair[1])}
    main = {(text, code) for _i, text, code, fly in rows
            if not fly and is_main_block_code(code)}
    removed_by_code = {code: text for text, code in main - canon}
    changes: dict[str, tuple[str | None, str | None]] = {}
    for text, code in canon - main:
        changes[code] = (removed_by_code.pop(code, None), text)
    for code, text in removed_by_code.items():
        changes[code] = (text, None)
    # 主区块换了主、读音又落在飞键源码上的三简位，镜像到飞键区
    mirrors = {FLY_ZRM[code[:2]] + code[2:]: pair for code, pair in changes.items()
               if len(code) == 3 and code[:2] in FLY_ZRM}
    return changes, mirrors


def apply_changes(lines, rows, changes, mirrors) -> list[str]:
    lines = list(lines)
    line_of = {(text, code, fly): index for index, text, code, fly in rows}
    word_zone = next(i for i, raw in enumerate(lines) if raw.startswith(WORD_ZONE))

    def sorted_slot(code: str, start: int, end: int) -> int:
        """区间内第一条同首字母、同码长且码更大的单字简码行之前。

        单字简码区按码长分段各自升序（一简/二简在前、三简在后），新行要
        落在与自己同码长的那一段里，不能插在二简行后面。
        """
        for index in range(start, end):
            raw = lines[index]
            if raw.startswith("#") or "\t" not in raw:
                continue
            text, other = raw.split("\t")[:2]
            if (_is_single_han(text) and len(other) == len(code)
                    and other[0] == code[0] and other > code):
                return index
        return end

    def fly_block(alias: str) -> tuple[int, int]:
        start = next(i for i, raw in enumerate(lines) if raw.startswith(FLY_START)
                     and raw.split("->")[-1].strip() == alias)
        end = next(i for i in range(start, len(lines)) if lines[i].startswith(FLY_END))
        return start, end

    edits: list[tuple[int, str, str]] = []  # (行号, 动作, 整行内容)
    for code, (old, new) in changes.items():
        index = line_of.get((old, code, False)) if old else None
        if index is not None:
            edits.append((index, "replace" if new else "delete", new or ""))
        else:
            edits.append((sorted_slot(code, 0, word_zone), "insert", f"{new}\t{code}"))
    for code, (old, new) in mirrors.items():
        index = line_of.get((old, code, True)) if old else None
        if index is not None:
            edits.append((index, "replace" if new else "delete", new or ""))
        else:
            start, end = fly_block(code[:2])
            edits.append((sorted_slot(code, start, end), "insert", f"{new}\t{code}"))
    for index, action, payload in sorted(edits, key=lambda edit: -edit[0]):
        if action == "delete":
            del lines[index]
        elif action == "replace":
            lines[index] = f"{payload}\t{lines[index].split(chr(9))[1]}"
        else:
            lines.insert(index, payload)
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="重放简码无重的输家降级落位")
    parser.add_argument("--apply", action="store_true", help="写回主表（默认干跑）")
    parser.add_argument("--check", action="store_true", help="有偏差时非零退出")
    args = parser.parse_args()
    lines, rows = load_master()
    changes, mirrors = plan(rows, canonical_short_rows())
    print(f"主区块简码行需对齐 {len(changes)} 个码位；飞键区镜像 {len(mirrors)} 行")
    for code, (old, new) in sorted(changes.items()):
        if old and new:
            print(f"  {code}: {old} → {new}")
        elif new:
            print(f"  {code}: 新码位 → {new}")
        else:
            print(f"  {code}: 删 {old}（该字只剩全码）")
    for code, (old, new) in sorted(mirrors.items()):
        print(f"  飞键 {code}: {old} → {new}")
    if args.check and changes:
        return 1
    if args.apply:
        MASTER.write_text("\n".join(apply_changes(lines, rows, changes, mirrors)) + "\n",
                          encoding="utf-8")
        print(f"已写回 {MASTER.name}")
    elif not args.check:
        print("干跑完成；加 --apply 写回")
    return 0


if __name__ == "__main__":
    sys.exit(main())
