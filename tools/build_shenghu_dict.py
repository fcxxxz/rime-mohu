#!/usr/bin/env python3
"""Build the Shenghu (声虎) code table (shenghu.dict.yaml).

声虎＝虎整框架（tiger.schema.yaml 家族）的兄弟方案：四码定长，
第 1 码声母、第 2–4 码取虎码全码第 1–3 位。

数据源：
- 虎码全码：tools/data/tiger_chaifen.txt（每字拆分附全码，如来=ahb、
  书=aagi、慧=aabh）。tiger.dict.yaml 是整句打法码表——高频头部字
  （实测约 960 字）只有简码截断行、不上全码行，直接按表内行取码会
  把虎码长度抄错；无拆分或拆分与表行矛盾的 5000 余字回退用表内最长行
  当全码。
- 声母与字频：tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml
  （读音列首字母，自然码双拼声母位 zh→v、ch→i、sh→u，零声母取音节
  首字母；多音字按全部相异声母各出一套码；字频＝每字最大读音权重）。
- 字序：全码层＝tiger.dict.yaml 行序；简词并入同 mohu_zrm.dict.yaml
  码长 < 2×字数 的多字词原码（跳过飞键区与符号码区，丢弃超 4 码行），
  tiger.dict.yaml 自带简词按主读音转声母串，按 (词, 码) 去重。

镜像虎码表的简码结构（成员按声虎字频重算，与虎码原 960 集不同）：
- 字频前 1500 名：只有简码、没有全码行。按频率名次依次抢最短空位——
  1简（声母）＋2简（声母+虎1，一简字双占两档）；1简被占试 2简，2简
  被占退 3简（声母+虎12）；三档全被占时兜底发全码形。
- 1500 名以后：按字频续抢 3简 空位（声母+虎12，向全部字开放、抢完为止，
  被占者退全码 4 键）＋发全码行＝声母+虎全码前 3 位（虎码第 4 位弃用）。
- 兼容码：4 码重码中字（原全码上不是首选且虎码有第 4 位）按字频领
  声母+虎码 124 位（跳过虎 3、用虎 4）；码位上没有简码字、也没有
  更高频全码字才发——可以抢更低频生僻字的全码位（生僻字退居次选），
  每个兼容码位至多一个字。
- 同码次序：简码层按字频名次 → 全码字按虎码行序 → 虎码词 → 魔虎词。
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
CHAIFEN_PATTERN = re.compile(r"^(.)\t〔.*?·&nbsp;([a-z]+)〕\s*$")

# 字频前 N 名只有简码、没有全码行（镜像虎码表约 960 字的规则，取整 1500）。
SHORT_ONLY_TOP_RANKS = 1500

# 简词来源区界：飞键区（mohu 双拼容错别名，与声虎码位无关）与符号码区跳过。
FLYKEY_START = re.compile(r"^#\s*开始飞键")
FLYKEY_END = re.compile(r"^#\s*结束飞键")
SYMBOL_SECTION = "符号码"

# 同码分层：简码字（字频序）→ 中段三简（虎码行序）→ 兼容码（字频序）
# → 全码字（虎码行序）→ 虎码词 → 魔虎词。
GROUP_SHORT, GROUP_MID, GROUP_COMPAT, GROUP_FULL, GROUP_TIGER_WORD, GROUP_MOHU_WORD = 0, 1, 2, 3, 4, 5


def load_char_shengmus(path: Path) -> tuple[dict[str, set[str]], dict[str, str], dict[str, int]]:
    """chars 读音列 → 相异声母集合、主读音声母（最大权重）、字频名次。"""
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
    ordered = sorted(best, key=lambda char: (-best[char][0], char))
    ranks = {char: rank for rank, char in enumerate(ordered, 1)}
    return shengmus, primary, ranks


def load_chaifen_full_codes(path: Path) -> dict[str, str]:
    """拆分文件 → 每字虎码全码。"""
    full_codes: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = CHAIFEN_PATTERN.match(line)
        if match:
            full_codes[match.group(1)] = match.group(2)
    return full_codes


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


def resolve_full_codes(tiger_rows: list[tuple[str, str]],
                       chaifen: dict[str, str],
                       ) -> dict[str, str]:
    """每字虎码全码：拆分表优先，无拆分或与表行矛盾时回退表内最长行。"""
    rows_by_char: dict[str, list[str]] = {}
    for text, code in tiger_rows:
        if len(text) == 1:
            rows_by_char.setdefault(text, []).append(code)
    full_codes: dict[str, str] = {}
    for char, codes in rows_by_char.items():
        chaifen_code = chaifen.get(char)
        if (chaifen_code and chaifen_code in codes) or (
                chaifen_code
                and all(len(c) < len(chaifen_code) and chaifen_code.startswith(c)
                        for c in codes)):
            full_codes[char] = chaifen_code
        else:
            full_codes[char] = max(codes, key=len)
    return full_codes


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


def build_short_rows(top_chars: list[str],
                     mid_chars: list[str],
                     shengmus: dict[str, set[str]],
                     full_codes: dict[str, str],
                     ) -> list[tuple[str, str, int]]:
    """简码分配：头部依次抢最短空位，中段只抢 3简，返回 (code, text, seq)。

    头部（字频前 N 名）：一简字（抢到 1简）双占 1简+2简；1简被占试 2简；
    2简被占退 3简；三档全被占兜底发全码形（声母+虎全码前 3 位）。
    中段（虎码表「全码+短行」并存的三简字）：按字频续抢 3简 空位，
    被占者不发 3简、退全码（全码行由全码循环统一发）。
    """
    slot1: set[str] = set()
    slot2: set[str] = set()
    slot3: set[str] = set()
    rows: list[tuple[str, str, int]] = []
    for seq, char in enumerate(top_chars):
        full = full_codes[char]
        for shengmu in sorted(shengmus.get(char, ())):
            code1 = shengmu
            code2 = shengmu + full[:1]
            code3 = shengmu + full[:2]
            if code1 not in slot1:
                slot1.add(code1)
                rows.append((code1, char, seq))
                if code2 not in slot2:
                    slot2.add(code2)
                    rows.append((code2, char, seq))
            elif code2 not in slot2:
                slot2.add(code2)
                rows.append((code2, char, seq))
            elif len(full) >= 2 and code3 not in slot3:
                slot3.add(code3)
                rows.append((code3, char, seq))
            else:
                rows.append((shengmu + full[:3], char, seq))
    for seq, char in enumerate(mid_chars, start=len(top_chars)):
        full = full_codes[char]
        for shengmu in sorted(shengmus.get(char, ())):
            code3 = shengmu + full[:2]
            if len(full) >= 2 and code3 not in slot3:
                slot3.add(code3)
                rows.append((code3, char, seq))
    return rows


def build_rows(tiger_rows: list[tuple[str, str]],
               shengmus: dict[str, set[str]],
               primary: dict[str, str],
               ranks: dict[str, int],
               full_codes: dict[str, str],
               mohu_words: list[tuple[str, str]],
               top_ranks: int = SHORT_ONLY_TOP_RANKS,
               ) -> list[tuple[str, str, int, int]]:
    """产出 (code, text, group, order)；order 保持各自来源序。"""
    rows: list[tuple[str, str, int, int]] = []

    chars = [text for text, _ in tiger_rows if len(text) == 1]
    unique_chars = list(dict.fromkeys(chars))
    first_order = {ch: order for order, ch in enumerate(unique_chars)}
    beyond = len(ranks) + 1
    ranked = sorted(unique_chars,
                    key=lambda ch: (ranks.get(ch, beyond), first_order[ch]))
    top = [ch for ch in ranked
           if ranks.get(ch, beyond) <= top_ranks
           and shengmus.get(ch) and full_codes.get(ch)]
    top_set = set(top)
    order_of: dict[str, int] = {}
    for order, (text, _) in enumerate(tiger_rows):
        if len(text) == 1 and text not in order_of:
            order_of[text] = order
    # 中段＝1500 名以外的全部字按字频开放（不再限定虎码三简字——否则
    # 繁体/生僻的虎码三简字会抢走简体常用字的 3简 位）。
    mid = [ch for ch in ranked
           if ch not in top_set and shengmus.get(ch) and full_codes.get(ch)]
    rows.extend((code, text, GROUP_SHORT, seq)
                for code, text, seq in build_short_rows(top, mid, shengmus, full_codes))

    for char in unique_chars:
        if char in top_set or not shengmus.get(char) or not full_codes.get(char):
            continue
        for shengmu in sorted(shengmus[char]):
            rows.append((shengmu + full_codes[char][:3], char,
                         GROUP_FULL, order_of[char]))

    # 兼容码：4 码重码中字（原全码＝声母+虎123 上不是首选、虎码有第 4 位）
    # 按字频领 声母+虎124 位。码位上没有简码字、也没有更高频的全码字才发
    # ——可以抢更低频生僻字的全码位（兼容码组排序在全码字前，生僻字退居
    # 次选）；每个兼容码位至多一个字。
    by_code: dict[str, list[str]] = {}
    seen: set[tuple[str, str]] = set()
    short_held: set[str] = set()
    full_best_rank: dict[str, int] = {}
    for code, text, group, order in sorted(rows, key=lambda r: (r[0], r[2], r[3])):
        if (text, code) in seen:
            continue
        seen.add((text, code))
        by_code.setdefault(code, []).append(text)
        if group == GROUP_SHORT:
            short_held.add(code)
        elif group == GROUP_FULL:
            full_best_rank[code] = min(full_best_rank.get(code, beyond),
                                       ranks.get(text, beyond))
    claimants: list[tuple[str, str, str]] = []
    for code, chars in by_code.items():
        if len(code) != 4:
            continue
        for char in chars[1:]:
            full = full_codes.get(char, "")
            if len(full) == 4:
                claimants.append((char, code, full))
    claimants.sort(
        key=lambda item: (ranks.get(item[0], beyond), first_order.get(item[0], 0)))
    claimed: set[str] = set()
    for seq, (char, code, full) in enumerate(claimants):
        compat = code[:3] + full[3]  # 声母+虎12 + 虎码第 4 位（跳过虎3）
        if compat in short_held or compat in claimed:
            continue
        best = full_best_rank.get(compat)
        if best is not None and ranks.get(char, beyond) >= best:
            continue  # 码位上有更高频全码字，抢占会伤常用字
        claimed.add(compat)
        rows.append((compat, char, GROUP_COMPAT, seq))

    for order, (text, _tiger_code) in enumerate(tiger_rows):
        if not 2 <= len(text) <= 4:
            continue
        code = "".join(primary.get(ch, "") for ch in text)
        if len(code) != len(text):
            continue
        rows.append((code, text, GROUP_TIGER_WORD, order))
    for order, (text, code) in enumerate(mohu_words):
        rows.append((code, text, GROUP_MOHU_WORD, order))
    return rows


def dedup_and_sort(rows: list[tuple[str, str, int, int]],
                   ) -> list[tuple[str, str]]:
    """(词, 码) 去重（简码字→全码字→虎码词→魔虎词优先），按码分组输出。"""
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
# 源＝tiger_chaifen.txt（虎码全码）＋ tiger.dict.yaml（字序/简词/无拆分字兜底）
# ＋ mohu_zrm.chars.dict.yaml（声母：自然码双拼声母位 zh→v/ch→i/sh→u，
# 零声母取音节首字母；字频）＋ mohu_zrm.dict.yaml（魔虎简词原码并入）。
# 本文件是生成产物，手改会被下次构建覆盖。
# 规则（镜像虎码表「高频头部只有简码、没有全码」的结构，成员按声虎字频重算）：
# 字频前 1500 名只有简码——按频率依次抢最短空位：一简=声母（双占 1简+2简＝
# 声母+虎1），1简被占试 2简，2简被占退 3简（声母+虎12），不上全码行；
# 1500 名以后按字频续抢 3简 空位（声母+虎12，向全部字开放、抢完为止，
# 被占者退全码），全码行＝声母+虎全码前 3 位（弃虎码第 4 位）。4 码重码
# 字按字频领「声母+虎码124」兼容码（跳过虎3 用虎4），码位无简码字与
# 更高频全码字才发（可抢更低频生僻字码位、生僻字退居次选），每码位至多
# 一字。
# 多音字按全部相异声母各出码，无读音字丢弃。简词：魔虎表码长<2×字数的
# 多字词原码并入（跳过飞键区与符号码区），虎码自带简词按主读音转声母串；
# 同码次序＝简码字(字频序)→全码字(虎码行序)→虎码词→魔虎词，同词同码去重。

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
    write_variant_rows(path, [(code, text, 0) for text, code in rows],
                       DICT_HEADER, version, root)


def write_variant_rows(path: Path,
                       rows: list[tuple[str, str, int]],
                       header: str,
                       version: str,
                       root: Path = ROOT) -> None:
    """变体码表输出：rows＝(code, text, order)，按码分组、组内按 order。"""
    resolved = path.resolve()
    if resolved.is_absolute() and root.resolve() not in resolved.parents:
        raise ValueError(f"output path must be inside repository: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"{text}\t{code}\n" for code, text, _order in
                   sorted(rows, key=lambda r: r[0]))
    path.write_text(header.format(version=version) + body, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tiger-dict", type=Path, default=ROOT / "tiger.dict.yaml")
    parser.add_argument("--chaifen", type=Path,
                        default=ROOT / "tools/data/tiger_chaifen.txt")
    parser.add_argument(
        "--chars-dict", type=Path,
        default=ROOT / "tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml")
    parser.add_argument("--mohu-dict", type=Path, default=ROOT / "mohu_zrm.dict.yaml")
    parser.add_argument("--output", type=Path, default=ROOT / "shenghu.dict.yaml")
    parser.add_argument("--version", default="2026.10.23")
    args = parser.parse_args()

    shengmus, primary, ranks = load_char_shengmus(args.chars_dict)
    tiger_rows = load_dict_rows(args.tiger_dict)
    full_codes = resolve_full_codes(tiger_rows, load_chaifen_full_codes(args.chaifen))
    mohu_words = load_mohu_short_words(args.mohu_dict)
    rows = dedup_and_sort(build_rows(tiger_rows, shengmus, primary, ranks,
                                     full_codes, mohu_words))
    write_rows(args.output, rows, args.version)

    chars = sum(1 for text, _ in rows if len(text) == 1)
    tier1 = sum(1 for code, text in rows if len(code) == 1 and len(text) == 1)
    print(f"shenghu dict rows: {len(rows)} (single-char {chars}, words {len(rows) - chars}); "
          f"1简字 {tier1}; tiger rows in: {len(tiger_rows)}, "
          f"mohu short words in: {len(mohu_words)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
