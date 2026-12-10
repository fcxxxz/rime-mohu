# 声虎（shenghu）

虎整框架（TigerClaw `tiger_sentence`）里的「声母+虎码」整句码表，由 `tools/gen_shenghu.py` 生成，勿手改；改规则改生成器重跑。

## 编码规则

- 四码定长上限：全码 = **声母 + 虎码前 3 位**；虎码只有两位的字全码为三码，虎码第 4 位舍弃（同声母同前三的字并入一桶，桶内按字序）。
- 声母位 = 魔虎主表读音首字母（zh→v、ch→i、sh→u、零声母取首字母）；多音字每个声母各一条打法。主表没有读音的字用 `opencc/mohu_pinyinhint.txt` 回退，兼容字先 NFKC 归一。
- 默认字序：完全沿用虎整包字频表 `tiger_sentence_ranks.lua`（榜外 20001，按词表出现顺序决先后）。
- 简码重排按虎整规则：每个码位由前缀人口中字序第一的字占领（r1）；一简字经占领链自动同时挂 1简+2简（更长前缀同理），被顶的字退到更长码可达；桶成员 = 全码命中 ∪ 一层加深命中 ∪ 占领者。
- 简词：魔虎主表 1–3 码简词行**码原样并入**（肌肉记忆不变）；虎整自带 98 个简词重编为各字声母序列；**词一律次选**——同桶首选字（占领者）之后紧跟简词（`;` 次选键直接出词），其余字随后，魔虎源在前。魔虎四码简词（声韵声韵空间）不并入。

## 数据来源（只读）

- 虎整包：`~/Downloads/Rime虎整句-20260826`（lexicon/ranks/框架 lua/schema）。
- 魔虎主表：`mohu_zrm.dict.yaml`（读音 + 简词）。
- 注音回退：`opencc/mohu_pinyinhint.txt`。

## 重新生成

```bash
python3 tools/gen_shenghu.py
```

统计见 `build_report.json`（2026-10-22 版：虎整 21,265 字保留 21,059，206 字无读音弃用；34,224 桶；简词 19,938 行）。

## 部署（鼠须管）

1. 把 `shenghu.schema.yaml`、`shenghu.dict.yaml`、`shenghu.supplement.txt`、`lua/shenghu*.lua` 拷到 `~/Library/Rime/`（`lua/` 下同名）。
2. `rime.lua` 是单文件：若已有虎整的接线，把包内 `rime.lua` 的三行**追加合并**进去，不要整文件覆盖。
3. 语言模型与虎整共用：`models/sentence-ngram-mobile.bin`（装过虎整即已有；否则从虎整包拷）。
4. `default.custom.yaml` 的 `schema_list` 加 `- schema: shenghu`，重新部署。
