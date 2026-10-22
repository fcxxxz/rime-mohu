#!/usr/bin/env python3
"""Build the Shenghu (声虎) code table (shenghu.dict.yaml).

声虎＝虎整框架（tiger.schema.yaml 家族）的兄弟方案：四码定长，
第 1 码声母、第 2–4 码取虎码第 1–3 位。本脚本从既有源表派生：

- 字序与虎码：tiger.dict.yaml（sort: original，行序即同码候选序）。
- 声母：tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml 读音列的
  首字母（自然码双拼声母位：zh→v、ch→i、sh→u；零声母取音节首字母）。
  多音字按全部相异声母各出一套码；无读音字（约 1.9 万生僻字）丢弃。
- 简词：魔虎主表 mohu_zrm.dict.yaml 中码长 < 2×字数 的多字词原码并入
  （其码即声母串，天然落在声虎码位；跳过飞键区与符号码区之后的内容，
  丢弃超 4 码行）；tiger.dict.yaml 自带简词按各字主读音（最大权重）转
  声母串后并入，与魔虎简词按 (词, 码) 去重。

编码规则（同码次序＝字按虎码行序在前，词在后）：

- 虎码一码字：1简＝声母、2简＝声母+虎码（一码字同时占 1简/2简）。
- 虎码二码字：仅 3简＝声母+虎码全码（2简层让给一码字与简词）。
- 虎码三码字：3简＝声母+虎12、全码＝声母+虎123。
- 虎码四码字：仅 全码＝声母+虎123（虎码第 4 位弃用）。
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

# 简词来源区界：飞键区（mohu 双拼容错别名，与声虎码位无关）与符号码区跳过。
FLYKEY_START = re.compile(r"^#\s*开始飞键")
FLYKEY_END = re.compile(r"^#\s*结束飞键")
SYMBOL_SECTION = "符号码"

# 同码分组：字在前、虎码简词次之、魔虎简词最后。
GROUP_CHAR, GROUP_TIGER_WORD, GROUP_MOHU_WORD = 0, 1, 2


def load_char_shengmus(path: Path) -> tuple[dict[str, set[str]], dict[str, str]]:
    """chars 读音列 → 每字相异声母集合；及每字主读音声母（最大权重）。"""
    shengmus: dict[str, set[str]] = {}
    best: dict[str, tuple[float, str]] = {}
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
        char, reading = fields[0], fields[1].split(";")[0]
        if not reading:
            continue
        shengmus.setdefault(char, set()).add(reading[0])
        try:
            weight = float(fields[2])
        except ValueError:
            weight = 0.0
        if char not in best or weight > best[char][0]:
            best[char] = (weight, reading[0])
    primary = {char: sm for char, (_, sm) in best.items()}
    return shengmus, primary


def load_dict_rows(path: Path) -> list[tuple[str, str]]:
    """按文件序读 (text, code) 行；只收纯字母 1–4 码。"""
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
        rows.append((text, code))
    return rows


def load_mohu_short_words(path: Path) -> list[tuple[str, str]]:
    """魔虎主表简词：多字词且码长 < 2×字数；跳过飞键区与符号码区之后。"""
    rows: list[tuple[str, str]] = []
    in_body = in_flykey = excluded = False
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped == "...":
            in_body = True
            continue
        if not in_body or not stripped:
            continue
        if stripped.startswith("#"):
            if FLYKEY_START.match(stripped):
                in_flykey = True
            elif FLYKEY_END.match(stripped):
                in_flykey = False
            elif SYMBOL_SECTION in stripped:
                excluded = True
            continue
        if in_flykey or excluded:
            continue
        fields = line.split("\t")
        if len(fields) < 2:
            continue
        text, code = fields[0].strip(), fields[1].strip()
        if len(text) < 2 or not CODE_PATTERN.fullmatch(code):
            continue
        if len(code) < 2 * len(text):
            rows.append((text, code))
    return rows


def char_codes(tiger_code: str) -> list[str]:
    """虎码 → 该字的声虎码形（不含声母位）。"""
    length = len(tiger_code)
    if length == 1:
        return ["", tiger_code]  # 1简（空＝仅声母）、2简
    if length == 2:
        return [tiger_code]  # 3简＝声母+虎码全码
    if length == 3:
        return [tiger_code[:2], tiger_code]  # 3简、全码
    return [tiger_code[:3]]  # 全码＝声母+虎123（弃虎4）


def build_rows(tiger_rows: list[tuple[str, str]],
               shengmus: dict[str, set[str]],
               primary: dict[str, str],
               mohu_words: list[tuple[str, str]],
               ) -> list[tuple[str, str, int, int]]:
    """产出 (code, text, group, order)；order 保持各自源表行序。"""
    rows: list[tuple[str, str, int, int]] = []
    for order, (text, tiger_code) in enumerate(tiger_rows):
        if len(text) != 1:
            continue
        for shengmu in sorted(shengmus.get(text, ())):
            for shape in char_codes(tiger_code):
                rows.append((shengmu + shape, text, GROUP_CHAR, order))
    for order, (text, _tiger_code) in enumerate(tiger_rows):
        if len(text) < 2 or len(text) > 4:
            continue
        code = "".join(primary.get(char, "") for char in text)
        if len(code) != len(text):
            continue
        rows.append((code, text, GROUP_TIGER_WORD, order))
    for order, (text, code) in enumerate(mohu_words):
        rows.append((code, text, GROUP_MOHU_WORD, order))
    return rows


def dedup_and_sort(rows: list[tuple[str, str, int, int]],
                   ) -> list[tuple[str, str]]:
    """(词, 码) 去重（字→虎码词→魔虎词优先），按码分组输出。"""
    seen: set[tuple[str, str]] = set()
    result: list[tuple[str, str]] = []
    for code, text, group, order in sorted(rows, key=lambda r: (r[0], r[2], r[3])):
        if (text, code) in seen:
            continue
        seen.add((text, code))
        result.append((text, code))
    return result


DICT_HEADER = """\
# Rime dictionary: shenghu
# encoding: utf-8
#
# 【声虎码表】声母+虎码123位，四码定长（schema_id: shenghu，虎整框架兄弟方案）。
# 由 tools/build_shenghu_dict.py 派生（make mohu_lexicons 重建）：
# 源＝tiger.dict.yaml（字与虎码、同码字序）＋ mohu_zrm.chars.dict.yaml（声母，
# 自然码双拼声母位 zh→v/ch→i/sh→u，零声母取音节首字母）＋ mohu_zrm.dict.yaml
# （魔虎简词原码并入）。本文件是生成产物，手改会被下次构建覆盖。
# 规则（虎码每行按其码长派生）：一码行出 1简(声母)+2简(声母+虎码)；二码行
# 仅 3简(声母+虎码全码)，2简层只留一码字与简词；三码行出 3简(声母+虎12)+
# 全码(声母+虎123)；四码行仅全码(声母+虎123，弃虎码第4位)。多音字按全部
# 相异声母各出码，无读音字丢弃。
# 简词：魔虎表码长<2×字数的多字词原码并入（跳过飞键区与符号码区），虎码
# 自带简词按主读音转声母串；同码次序＝字(虎码行序)→虎码词→魔虎词，同词同码去重。

---
name: shenghu
version: "{version}"
sort: original
use_preset_vocabulary: false
columns:
  - text
  - code
...
"""


def write_rows(path: Path, rows: list[tuple[str, str]], version: str,
               root: Path = ROOT) -> None:
    resolved = path.resolve()
    if resolved.is_absolute() and root.resolve() not in resolved.parents:
        raise ValueError(f"output path must be inside repository: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"{text}\t{code}\n" for text, code in rows)
    path.write_text(DICT_HEADER.format(version=version) + body, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tiger-dict", type=Path, default=ROOT / "tiger.dict.yaml")
    parser.add_argument(
        "--chars-dict", type=Path,
        default=ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
    parser.add_argument("--mohu-dict", type=Path, default=ROOT / "mohu_zrm.dict.yaml")
    parser.add_argument("--output", type=Path, default=ROOT / "shenghu.dict.yaml")
    parser.add_argument("--version", default="2026.10.22")
    args = parser.parse_args()

    shengmus, primary = load_char_shengmus(args.chars_dict)
    tiger_rows = load_dict_rows(args.tiger_dict)
    mohu_words = load_mohu_short_words(args.mohu_dict)
    rows = dedup_and_sort(build_rows(tiger_rows, shengmus, primary, mohu_words))
    write_rows(args.output, rows, args.version)

    chars = sum(1 for text, _ in rows if len(text) == 1)
    print(f"shenghu dict rows: {len(rows)} "
          f"(single-char {chars}, words {len(rows) - chars}); "
          f"tiger rows in: {len(tiger_rows)}, mohu short words in: {len(mohu_words)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
