#!/usr/bin/env python3
"""声虎码表生成器：虎整框架（TigerClaw tiger_sentence）的声母变体。

规则（用户 2026-10-22 拍板）：
- 以虎整包（~/Downloads/Rime虎整句-20260826）的码表为基底拷贝改码，名字「声虎」。
- 四码定长上限：全码 = 声母 + 虎码前 3 位（虎码不足 3 位则更短，虎码第 4 位舍弃并入同桶）。
- 声母位 = 魔虎主表（mohu_zrm.dict.yaml）读音码首字母（zh→v、ch→i、sh→u、零声母取首字母），
  主表没有的字用 mohu_pinyinhint.txt 全拼注音回退，兼容字先 NFKC 归一；多音字每个声母各生成一条。
- 默认字序：完全沿用虎整码表自己的字序（lua/tiger_sentence_ranks.lua 字频表，
  榜外 20001，再按词表出现顺序决先后）。
- 简码重排按虎整规则：每码位由前缀人口中字序第一的字占领（r1），
  一简字经前缀占领链自动同时挂 1简+2简（更长前缀同理），被顶的字退到更长码可达；
  桶成员 = 全码命中 + 一层加深命中 + 占领者，桶内按字序。
- 简词并入：魔虎主表 1-3 码简词行码原样保留（肌肉记忆不变）；
  虎整自带简词重编为各字声母序列；同桶字前词后，魔虎源在前。
  魔虎四码简词（声韵声韵空间）不并入，与声虎四码全码语义冲突，另行拍板。

输入只读；产物写入 shenghu/（dict + lexicon + ranks + 改名框架件）。
"""

from __future__ import annotations

import argparse
import datetime as _dt
import re
import shutil
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HZPKG = Path.home() / "Downloads" / "Rime虎整句-20260826"
OUT = REPO / "shenghu"

UNKNOWN_RANK = 20001


def parse_tiger_lexicon(pkg: Path):
    """返回 (buckets, chars)：buckets[code]=[(text,rank)]；chars 保留出现顺序。"""
    src = (pkg / "lua" / "tiger_sentence_lexicon.lua").read_text(encoding="utf-8")
    body = src.split("M.codes = {", 1)[1]
    buckets: dict[str, list[tuple[str, int]]] = {}
    order: list[str] = []
    pat = re.compile(r'\["([a-z]+)"\] = \{((?:\s*\{t="[^"]*",r=\d+\},?)+)\s*\}')
    for m in pat.finditer(body):
        cands = re.findall(r'\{t="([^"]*)",r=(\d+)\}', m.group(2))
        buckets[m.group(1)] = [(t, int(r)) for t, r in cands]
        for t, _ in buckets[m.group(1)]:
            if len(t) == 1 and t not in order:
                order.append(t)
    return buckets, order


def load_ranks(pkg: Path) -> dict[str, int]:
    src = (pkg / "lua" / "tiger_sentence_ranks.lua").read_text(encoding="utf-8")
    return {m.group(1): int(m.group(2)) for m in re.finditer(r'\["([^"]+)"\]=(\d+)', src)}


def load_zrm_initials() -> dict[str, set[str]]:
    """魔虎主表单字读音 → 首字母集合（含多音字全部读音）。"""
    out: dict[str, set[str]] = {}
    for line in (REPO / "mohu_zrm.dict.yaml").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or line == "...":
            continue
        parts = line.split("\t")
        if len(parts) >= 2 and len(parts[0]) == 1 and re.fullmatch(r"[a-z]+", parts[1]):
            out.setdefault(parts[0], set()).add(parts[1][0])
    return out


def syllable_to_letter(syl: str) -> str | None:
    syl = syl.strip()
    if not syl or not re.fullmatch(r"[a-z]+", syl):
        return None
    if syl.startswith("zh"):
        return "v"
    if syl.startswith("ch"):
        return "i"
    if syl.startswith("sh"):
        return "u"
    return syl[0]


def load_pinyinhint_initials() -> dict[str, set[str]]:
    """opencc/mohu_pinyinhint.txt（虎码全字集拼音注音）→ 首字母集合。"""
    out: dict[str, set[str]] = {}
    pat = re.compile(r"〔([a-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜüńňǹǹ]+)〕")
    for line in (REPO / "opencc" / "mohu_pinyinhint.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or len(parts[0]) != 1:
            continue
        letters = set()
        for syl in pat.findall(line):
            bare = re.sub(r"[āáǎà]", "a", syl)
            bare = re.sub(r"[ēéěè]", "e", bare)
            bare = re.sub(r"[īíǐì]", "i", bare)
            bare = re.sub(r"[ōóǒò]", "o", bare)
            bare = re.sub(r"[ūúǔù]", "u", bare)
            bare = re.sub(r"[ǖǘǚǜ]", "v", bare)
            bare = re.sub(r"[ńňǹ]", "n", bare)
            letter = syllable_to_letter(bare)
            if letter:
                letters.add(letter)
        if letters:
            out.setdefault(parts[0], set()).update(letters)
    return out


def load_mohu_short_words() -> list[tuple[str, str]]:
    """魔虎主表 1-3 码简词行（按文件序），码纯小写字母。"""
    words: list[tuple[str, str]] = []
    for line in (REPO / "mohu_zrm.dict.yaml").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or line == "...":
            continue
        parts = line.split("\t")
        if len(parts) >= 2 and len(parts[0]) >= 2 and re.fullmatch(r"[a-z]{1,3}", parts[1]):
            words.append((parts[0], parts[1]))
    return words


def build(args):
    buckets_tc, char_order = parse_tiger_lexicon(HZPKG)
    ranks = load_ranks(HZPKG)
    zrm_ini = load_zrm_initials()
    hint_ini = load_pinyinhint_initials()

    # ── 字序：虎整字频表为主，榜外 20001，再按词表出现顺序 ──
    order_key = {c: (ranks.get(c, UNKNOWN_RANK), i) for i, c in enumerate(char_order)}

    # ── 每字虎码全码 = 词表中最长码（并列取先出现）──
    tiger_full: dict[str, str] = {}
    for code, cands in buckets_tc.items():
        for t, _ in cands:
            if len(t) != 1:
                continue
            cur = tiger_full.get(t)
            if cur is None or len(code) > len(cur):
                tiger_full[t] = code

    # ── 声母解析：魔虎读音 → 注音表 → NFKC 归一后重试 ──
    def initials_for(ch: str) -> set[str]:
        if ch in zrm_ini:
            return zrm_ini[ch]
        if ch in hint_ini:
            return hint_ini[ch]
        nf = unicodedata.normalize("NFKC", ch)
        if nf != ch and len(nf) == 1:
            if nf in zrm_ini:
                return zrm_ini[nf]
            if nf in hint_ini:
                return hint_ini[nf]
        return set()

    dropped: list[str] = []
    # F: 声虎全码 → 该码人口（每 (字,声母) 一条，去重）
    fulls: dict[str, list[str]] = {}
    for ch in char_order:
        ini = initials_for(ch)
        if not ini:
            dropped.append(ch)
            continue
        tcode = tiger_full[ch]
        for letter in sorted(ini):
            f = (letter + tcode)[:4]
            lst = fulls.setdefault(f, [])
            if ch not in lst:
                lst.append(ch)

    # 前缀人口预计算：population[p] = 声虎全码以 p 为前缀的全部字，按字序
    population: dict[str, list[str]] = {}

    def _add_to_prefixes(f: str, ch: str) -> None:
        for k in range(1, len(f) + 1):
            population.setdefault(f[:k], []).append(ch)

    for f, chs in fulls.items():
        for ch in chs:
            _add_to_prefixes(f, ch)
    for p in population:
        population[p].sort(key=lambda c: order_key[c])

    # ── 建桶：全码命中 ∪ 一层加深命中 ∪ 占领者；字序排列 ──
    shenghu: dict[str, list[tuple[str, int]]] = {}

    def bucket(code: str) -> list[tuple[str, int]]:
        if code not in shenghu:
            shenghu[code] = []
        return shenghu[code]

    exacts: dict[str, list[str]] = {}
    deeper: dict[str, list[str]] = {}
    for f, chs in fulls.items():
        exacts.setdefault(f, []).extend(chs)
        for ch in chs:
            deeper.setdefault(f[:-1], []).append(ch)

    for p in population:
        members: list[str] = []
        members.extend(exacts.get(p, []))
        members.extend(deeper.get(p, []))
        members.append(population[p][0])  # 占领者
        ordered = sorted(set(members), key=lambda c: order_key[c])
        shenghu[p] = [(ch, i + 1) for i, ch in enumerate(ordered)]

    # ── 简词：魔虎 1-3 码原样 + 虎整简词重编声母序列 ──
    def word_initials(text: str) -> list[str] | None:
        seq = []
        for ch in text:
            ini = initials_for(ch)
            if not ini:
                return None
            seq.append(sorted(ini)[0])
        return seq

    mohu_words = load_mohu_short_words()
    tc_words: list[str] = []
    for code, cands in buckets_tc.items():
        for t, _ in cands:
            if len(t) > 1 and t not in tc_words:
                tc_words.append(t)

    merged_words: dict[str, list[str]] = {}
    seen_pairs: set[tuple[str, str]] = set()
    tc_word_skipped: list[str] = []
    for text, code in mohu_words:
        if (code, text) not in seen_pairs:
            seen_pairs.add((code, text))
            merged_words.setdefault(code, []).append(text)
    for text in tc_words:
        seq = word_initials(text)
        if seq is None:
            tc_word_skipped.append(text)
            continue
        code = "".join(seq)
        if len(code) > 4 or (code, text) in seen_pairs:
            continue
        seen_pairs.add((code, text))
        merged_words.setdefault(code, []).append(text)

    for code, texts in merged_words.items():
        if not re.fullmatch(r"[a-z]{1,4}", code):
            continue
        bl = bucket(code)
        for text in texts:
            bl.append((text, 0))  # 词尾随字，稍后统一编号

    # 词一律次选：首选字（占领者）之后紧跟简词，其余字随后
    words_moved = 0
    for code, cands in shenghu.items():
        chars = [c for c in cands if len(c[0]) == 1]
        words = [c for c in cands if len(c[0]) > 1]
        ordered = chars[:1] + words + chars[1:]
        if words and len(chars) > 1:
            words_moved += 1
        shenghu[code] = [(t, i + 1) for i, (t, _) in enumerate(ordered)]

    # ── 产物 ──
    OUT.mkdir(exist_ok=True)
    (OUT / "lua").mkdir(exist_ok=True)
    today = _dt.date.today().strftime("%Y.%m.%d")

    lines = [
        "# Rime dictionary: shenghu（声虎）",
        "# encoding: utf-8",
        "#",
        "# 【声虎码表】由 tools/gen_shenghu.py 生成，勿手改；改规则改生成器重跑。",
        "# 规则：四码定长上限＝声母+虎码前3位；字序沿用虎整字频表；",
        "# 简码按虎整规则重排（码位占领者 r1，被顶字退长码）；",
        "# 简词＝魔虎 1-3 码简词（码原样）∪ 虎整简词（重编声母序列）。",
        "---",
        "name: shenghu",
        f'version: "{today}"',
        "sort: original",
        "use_preset_vocabulary: false",
        "columns:",
        "  - text",
        "  - code",
        "...",
        "",
    ]

    def select_suffix(rank: int) -> list[str]:
        # 虎整口径：r2→"2"/";"，r3→"3"/"'"，r4-r9 数字，r10→"0"，r11+ 不出选重行
        if rank == 2:
            return ["2", ";"]
        if rank == 3:
            return ["3", "'"]
        if 4 <= rank <= 9:
            return [str(rank)]
        if rank == 10:
            return ["0"]
        return []

    n_select = 0
    n_r11 = 0
    for code in sorted(shenghu):
        for text, rank in shenghu[code]:
            lines.append(f"{text}\t{code}")
            for suf in select_suffix(rank):
                lines.append(f"{text}\t{code}{suf}")
                n_select += 1
            if rank >= 11:
                n_r11 += 1
    (OUT / "shenghu.dict.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    lex_lines = [
        "-- Generated by tools/gen_shenghu.py. Do not edit.",
        "local M = {}",
        "M.lengths = { 1, 2, 3, 4 }",
        "M.codes = {",
    ]
    for code in sorted(shenghu):
        cands = ", ".join(f'{{t="{t}",r={r}}}' for t, r in shenghu[code])
        lex_lines.append(f'  ["{code}"] = {{{cands}}},')
    lex_lines += ["}", "return M", ""]
    (OUT / "lua" / "shenghu_lexicon.lua").write_text("\n".join(lex_lines), encoding="utf-8")

    # ranks 原样沿用（同一批字的字频表）
    ranks_src = (HZPKG / "lua" / "tiger_sentence_ranks.lua").read_text(encoding="utf-8")
    ranks_src = ranks_src.replace("export_tiger_sentence_rime.py", "gen_shenghu.py")
    (OUT / "lua" / "shenghu_ranks.lua").write_text(ranks_src, encoding="utf-8")

    # 框架件整包拷贝并改名 tiger_sentence → shenghu
    for rel in [
        "tiger_sentence.schema.yaml",
        "lua/tiger_sentence.lua",
        "lua/tiger_sentence_kn.lua",
        "lua/tiger_sentence_supplement.lua",
        "rime.lua",
    ]:
        src_text = (HZPKG / rel).read_text(encoding="utf-8")
        src_text = src_text.replace("tiger_sentence", "shenghu")
        dst = OUT / rel.replace("tiger_sentence", "shenghu")
        dst.write_text(src_text, encoding="utf-8")
    # schema 显示名与描述
    schema_path = OUT / "shenghu.schema.yaml"
    schema = schema_path.read_text(encoding="utf-8")
    schema = schema.replace('name: 虎整句', 'name: 声虎')
    schema = schema.replace(
        "从虎整句常用字词表生成的变长整句方案。",
        "声虎（声母+虎码）整句方案：四码定长上限，声母位+虎码前三位；由 tools/gen_shenghu.py 生成。",
    )
    schema = schema.replace('version: "1.0"', f'version: "{today}"')
    schema_path.write_text(schema, encoding="utf-8")
    # supplement 模板（只留说明头）
    (OUT / "shenghu.supplement.txt").write_text(
        "# 声虎补充语料：每行「词条 [权重]」，省略权重默认 1000；修改后重新部署生效。\n",
        encoding="utf-8",
    )

    # ── 统计 ──
    n_char_rows = sum(1 for c in shenghu.values() for t, _ in c if len(t) == 1)
    n_word_rows = sum(1 for c in shenghu.values() for t, _ in c if len(t) > 1)
    len_dist: dict[int, int] = {}
    size_max: dict[int, int] = {}
    for code, cands in shenghu.items():
        len_dist[len(code)] = len_dist.get(len(code), 0) + 1
        size_max[len(code)] = max(size_max.get(len(code), 0), len(cands))
    firsts = {code: shenghu[code][0][0] for code in shenghu if len(code) == 1}
    report = {
        "tiger_chars_total": len(char_order),
        "chars_dropped_no_reading": len(dropped),
        "dropped_sample": dropped[:20],
        "shenghu_buckets": len(shenghu),
        "bucket_len_dist": len_dist,
        "bucket_max_size": size_max,
        "char_rows": n_char_rows,
        "word_rows": n_word_rows,
        "mohu_word_rows": len(mohu_words),
        "tc_words": len(tc_words),
        "tc_word_skipped": tc_word_skipped,
        "select_rows": n_select,
        "rank_ge11_no_select": n_r11,
        "buckets_word_promoted_to_r2": words_moved,
        "jian1_by_letter": firsts,
    }
    import json

    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    (OUT / "build_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hzpkg", default=str(HZPKG))
    args = ap.parse_args()
    HZPKG = Path(args.hzpkg)
    build(args)
