<h1 align="center">魔虎 Rime 输入方案</h1>
<h3 align="center">虎码用户想打舒适区</h3>



授权协议：完整的方案发行依 [GPL v3](https://www.gnu.org/licenses/gpl-3.0.en.html) 协议发布。若某文件中另有说明，则该文件可依对应许可协议再发行。

---

本项目基于魔然的优秀音形基座和虎码字根的高离散性，规则相对清晰，学习成本相对集中，堪称虎码用户的终极退路

> ### 🔄 有自己的码表？开个 Issue 就能转
>
> 手里是别的「双拼+辅助码」方案的单字码表？点 [**转码表 Issue**](https://github.com/fcxxxz/rime-mohu/issues/new?template=custom-schema.yml)，
> 把文件拖进表单提交，几分钟后机器人回复一个**可直接安装的魔虎派生方案包**（带整句引擎、与魔虎共存）。
> 不用装软件、不用命令行、不用 fork——[详细说明与常见问题](#零门槛用自己的码表生成专属方案)

方案用双拼+虎码字根前两码，提供自然码与小鹤两组方案。两个发布包均只提供一个主方案，整句、辅助码和简快码能力已合并到主方案中。

```
推荐下载晴跟打Pro，全免费，包含双拼和虎码字根练习，以及后续的练单发文练习
```

双拼方案的反查为无声调全拼反查，由 `ohm` 或反引号 `` ` `` 引导，提示为〔拼〕：打全拼查字词的魔虎打法，候选注释给出固顶码表编码（单字简码与全码+辅码，>4 字简码词给出其简码）；纯虎码方案使用反引号引导无声调全拼反查。


| 简快码                              | 整句辅助模式                   | 快捷加词                    |
|-------------------------------------|--------------------------|-------------------------|
| ![简快码](./etc/screenshot-bql.png) | ![整句辅助码](./etc/vgju.png) | ![快捷加词](./etc/jwci.gif) |


## 符号与斜杠命令

简快符号与虎码保持一致，例如 `;w` 输入「？」、`;d` 输入「、」、`;v` 输入「《」。符号菜单使用斜杠引导，例如 `/bd`（标点）、`/bq`（表情）、`/fh`（符号）、`/jt`（箭头）和 `/sx`（数学符号）。只输入 `/` 会显示常用命令提示。

日期时间命令包括 `/date`、`/time`、`/week`、`/cdate` 和 `/fjq`，也可使用首字母入口 `/rq`、`/sj`、`/xq`、`/nl`、`/jq`。日期、时间、象棋、节气符号分别使用 `/rqfh`、`/sjfh`、`/xqfh`、`/jqfh`。原有的 `odate`、`otime`、`oweek`、`ocdate`、`ojq` 等输入方式继续保留。表情与符号联想词库合并了魔虎和虎码的数据，保留双方独有的触发词与候选。

辅助码后缀使用 `编码/` 查询，使用 `编码//` 后按空格进入自由加词。

## 魔虎方案

自然码用户下载 `rime-mohu-zrm-latest.zip`，小鹤用户下载 `rime-mohu-flypy-latest.zip`。解压包内文件到 Rime 用户目录后执行一次“重新部署”。两个包分别只启用对应方案，包内不含语言模型。

完整安装步骤、模型放置、macOS 专用的 `解除隔离.command`、Rime 同步助手和常见问题统一见 [安装说明](安装说明.md)。

V5 的跨候选上下文重排由运行时引擎、Lua filter/桥接和 schema 配置共同启用，不需要替换模型文件。使用同一模型的既有安装如需此能力，必须同步更新这些运行时文件。2026-09-03 的隔离五方案基准以 1,000 个二字目标词、每词 20 个训练集精确去重的真实前缀测量：魔虎在一位末辅上的上下文修好率为自然码 66.67%、小鹤 66.91%，完整口径与排名见 [报告](docs/reports/2026-09-03-tail-auxiliary-context-benchmark.md)。

更新运行时文件或从旧版 `mohu_llm_*` 迁移后，除“重新部署”外还必须完全退出并重启 Squirrel；动态库按宿主进程生命周期加载，旧进程可能继续使用已移入废纸篓的旧 `libtigerengine.dylib`。若模型文件存在但首选仍是 smart 候选，请先查看日志中的 `mohu_tiger_sentence` 错误，并用 `lsof -p $(pgrep -x Squirrel)` 核对实际加载路径。

如果 native 已加载但结果仍受个人历史影响，请检查 `mohu/config/user-ngram.snapshot`。默认 `tiger/user_model: true`、`user_model_weight: 0.85` 会把上屏记录与 V5 模型融合；清空或暂时关闭该用户层，才能观察纯 V5 模型排序。

### 放置 V5 模型

从 GitHub Release 下载 `mohu-sentence-ngram-v5.bin`，放到：

```text
~/Library/Rime/mohu/model/mohu-sentence-ngram-v5.bin
```

运行时固定读取 `mohu-sentence-ngram-v5.bin`；没有模型文件时会记录一次错误并回退到普通候选。模型资源由发布/部署步骤单独校验，不在输入热路径扫描目录。

## 虎码·整句方案（tiger）

虎码用户的整句方案：连续敲虎码直接出整句，与魔虎双拼方案共用 `libtigerengine` 引擎、V5 模型与用户学习层；整句词表独立（`mohu/data/tiger/tiger.lexicon.txt`，由 `tiger.dict.yaml` 生成）。

- **整句/单字双模式**：`sentence` 开关（默认开，Ctrl+T 切换）。整句开＝连续虎码出整句候选，字母键不受 4 码顶功限制；整句关＝虎码单字顶屏（4 码顶功、空码/唯一候选顶字，与 fcxxxz/rime-tiger 手感一致）。引擎不可用（宿主 Lua 失配、缺 dylib/模型）时整句模式自动退化为单字。
- **提前上屏**：`early_commit` 开关（默认开，Ctrl+Y 切换）。整句模式下按置信度自动提交稳定前缀（0.995 前缀质量 + 3 连续提案一致边界，移植自 TigerClaw 虎整句），退格清提案史、翻页浏览挂起本句。
- **反查**：`` ` `` 前缀进入魔虎反查，Ctrl+R 循环 自然码双拼 → 小鹤双拼 → 全拼（按已安装词典自动跳过缺席码式）；双拼模式复用魔虎 prism，辅码与句中辅打法可用，候选注释给出虎码。
- **用户词**：魔虎套件——`编码// + 空格`（或编码 + Ctrl+;）加词，两段式 Shift+Delete 删词，Ctrl+减号/等号 调序，`==` 打开管理器；调序库独立（`tiger_candidate_override`）。

首次使用：把 `tiger.schema.yaml`、`tiger.dict.yaml`、`tiger.extended.dict.yaml`、`tiger.user.dict.yaml`、`lua/` 与 `mohu/data/tiger/` 放入用户目录，`default.yaml` 的 `schema_list` 加 `- schema: tiger`，重新部署即可（已装魔虎的用户引擎与模型直接复用）。

## 声虎·整句方案（shenghu）

虎整框架的兄弟方案：**声母＋虎码前三位，四码定长**。码表由虎码码表机械派生（`shenghu.dict.yaml`，`make mohu_lexicons` 自动重建），并把魔虎简词（声母串：那个=ng、进去=jq、机难轻失=jnqu）原码并入，整句词表独立（`mohu/data/shenghu/shenghu.lexicon.txt`）。

- **编码规则**（镜像虎码表「高频头部只有简码、没有全码」的整句打法结构，成员按声虎字频重算）：虎码全码取自 `tools/data/tiger_chaifen.txt`（tiger.dict.yaml 的高频字只有简码截断行）。**字频前 1500 名**按频率依次抢最短空位——1简＝声母（一简字双占 1简+2简＝声母+虎1）；1简被占试 2简；2简被占退 3简（声母+虎12）——**不上全码行**。**1500 名以后发全码行**＝声母+虎全码前 3 位（弃虎码第 4 位；无拆分的字用表内最长行兜底），其中虎码表里「全码行+短行」并存的三简字（约 1.2 万）按字频续抢 3简 空位，**被占者退全码（4 键）**——3简层一字一位，同槽不再并列。**4 码重码字另有兼容码**＝声母+虎码 124 位（跳过虎 3、用弃掉的虎 4；如 幕=mlor）：原全码上不是首选的字按字频领码，码位上没有任何字占用才发、每码位至多一字——打兼容码即首选直上。声母取自然码双拼声母位（zh→v、ch→i、sh→u，零声母取音节首字母），多音字按全部相异声母各出码，无读音生僻字丢弃。实测 1简 26 字（h→或、d→的、x→下）、2简 534、3简约 9 千、全码约 9.7 万。
- **双模式与提前上屏**：与虎码·整句完全一致（`sentence` Ctrl+T、`early_commit` Ctrl+Y），共用 `libtigerengine`、V5 模型与用户学习层。
- **反查**：`` ` `` 前缀魔虎反查同虎码方案，候选注释给出声虎码。
- **用户词**：魔虎套件同款；置顶/调序库独立（`shenghu_pin`、`shenghu_candidate_override`）。

首次使用：把 `shenghu.schema.yaml`、`shenghu.dict.yaml`、`shenghu.extended.dict.yaml`、`shenghu.user.dict.yaml`、`lua/` 与 `mohu/data/shenghu/` 放入用户目录，`default.yaml` 的 `schema_list` 加 `- schema: shenghu`，重新部署即可。

**纯单字临时版**（主表去简词，规则不变；不入库、`make` 不重建，需要时重新剥离）：

```bash
uv run python -c "
src = open('shenghu.dict.yaml', encoding='utf-8').read()
head, body = src.split('...\n', 1)
rows = [l for l in body.splitlines() if l and len(l.split('\t')[0]) == 1]
open('shenghu.danzi.dict.yaml', 'w', encoding='utf-8').write(
    head.replace('name: shenghu', 'name: shenghu.danzi', 1) + '...\n' + '\n'.join(rows) + '\n')
"
```



## 零门槛：用自己的码表生成专属方案

手里有别的输入方案的单字码表，就能把它变成一个**带整句引擎、可与魔虎共存**的专属方案。不用装任何软件，不用命令行，也不用 fork 仓库——**开一个 Issue 就行**。

**适合的码表长这样**：一张 txt/tsv 文本文件，每行「编码<Tab>字」或「字<Tab>编码」，其中 4 键行 = 前两键双拼 + 后两键辅助码，例如：

```
aayk	阿
aatn	吖
bkdp	暴
bk	报
```

（两键行是音节、三键行是渐进，自动跳过；码在前还是在后都认；日文假名、符号行自动忽略。）

### 三步操作

1. **开表单**：点直达链接 [**开一个转码表 Issue**](https://github.com/fcxxxz/rime-mohu/issues/new?template=custom-schema.yml)（或者手动走：**Issues** 标签 → **New issue** → 选 **🔄 转码表（生成我的专属方案）**）。
2. **填表提交**：把码表 txt/tsv **直接拖进「码表文件」框**（会自动变成附件）；填方案名（小写英文，如 `mycode`）；显示名可用中文（如 `我的码`）；双拼布局默认自动识别。简码无重是固定规则：一/二/三简每个码位只留一个字，撞位字按读音降级到更长编码。
3. **等机器人回复**：几分钟后这个 Issue 里会出现方案包的下载链接（需登录 GitHub 下载，7 天内有效）。如果构建失败，按回复里的报错提示**编辑同一个 Issue**、改好保存，会自动重新构建。

下载的 zip 建议用 [Bandizip](https://www.bandisoft.com/bandizip/) 或 7-Zip 解压（Windows 自带解压对包内中文文件名可能乱码），按包内《安装说明.md》安装；整句模型从 [Releases](https://github.com/fcxxxz/rime-mohu/releases) 下载 `mohu-sentence-ngram-v5.bin` 放到 `mohu/model/`，装一次即可（已装过魔虎的用户通常已有）。

### 常见问题

- **报「没有提取到任何辅码」**：这张表里全是两键的纯音码，不含辅码信息，转不了。
- **报「命中率」相关错误**：双拼自动识别失败。编辑 Issue 把「双拼布局」改成「自然码 / 小鹤 / 加加」对应的选项再保存。
- **某几个音节的打法变了**：极少数方案在 ü 上用 v 形（如把「居」打成 `jv`），转换后这几个音节按魔虎布局的打法走（`ju`），辅码不受影响，构建报告会列出这些前缀。
- **生僻字、繁体字的辅助码还是虎码**：码表没覆盖的字自动回退虎码辅码，日常简体输入不受影响。
- **下载链接过期了**：开一个新 Issue 重跑即可。
- **想微调个别字的辅码、或想在本地跑**：见[进阶文档](docs/custom-scheme.md)（命令行玩法）。

# 文件入口：码表、词库与配置

第一次维护时，先看这张入口表：

| 你要改的内容 | 应修改的文件 | 是否自动生成 |
|---|---|---|
| 字、词的编码、简码、完整码、同码初始顺序 | `mohu_zrm.dict.yaml` | 否，主码表 |
| 小鹤版本的对应编码 | `mohu_flypy.dict.yaml` | 是，由自然码主表转换 |
| 单字读音、虎码辅码、字频等整句基础数据 | `tools/data/lexicon_sources/zrm/mohu_zrm.chars.dict.yaml` | 是，由 `mohu_zrm.dict.yaml` 等源生成 |
| 人工维护的整句词条 | `tools/data/lexicon_sources/zrm/mohu_zrm.words.dict.yaml` | 否，词库源 |
| 腾讯、万象、经典等外部词库 | `tools/data/lexicon_sources/zrm/` 对应来源文件 | 按来源脚本同步或生成 |
| 运行时整句词库 | `mohu_zrm.words.dict.yaml`、`mohu_flypy.words.dict.yaml` | 是，合并来源，不直接编辑 |
| 自然码/小鹤方案配置 | `mohu_zrm.schema.yaml`、`mohu_flypy.schema.yaml` | 两主方案直接维护；编译垫片派生 |
| 虎码·整句方案（连续虎码整句/单字顶屏双模式） | `tiger.schema.yaml` | 否，直接维护 |
| 虎码码表（单字+简词，兼虎码反查与整句词表来源） | `tiger.dict.yaml` | 否，用户自备码表；`tiger.user.dict.yaml` 为用户层（`;` 快符等） |
| 虎码原生整句词表 | `tiger_sentence_native/data/tiger/tiger.lexicon.txt` | 是，`make mohu_lexicons` 由虎码码表生成 |
| 声虎·整句方案（声母+虎码123位四码定长） | `shenghu.schema.yaml` | 否，直接维护 |
| 声虎码表（虎码派生＋魔虎简词并入） | `shenghu.dict.yaml` | 是，`make mohu_lexicons` 由虎码码表+chars 读音+魔虎简词生成；`shenghu.user.dict.yaml` 为用户层（`;` 快符等） |
| 声虎原生整句词表 | `tiger_sentence_native/data/shenghu/shenghu.lexicon.txt` | 是，`make mohu_lexicons` 由声虎码表生成 |
| 全局 Rime 配置 | `default.yaml` | 否 |
| 常用字/全字集过滤名单 | `mohu_charset.dict.yaml` | 来源于虎码数据；字后的 `t` 是分类标记 |
| 虎码反查与拼音反查 | `tiger.dict.yaml`、`mohu_pinyin.dict.yaml` | `mohu_pinyin.dict.yaml` 自动生成 |
| 换双拼布局/辅助码自建方案 | `tools/custom/`（布局 YAML + 辅码/形码 TSV） | 是，一条命令构建派生方案 |

最常见的两个入口是：**改编码去 `mohu_zrm.dict.yaml`，加人工整句词去 `tools/data/lexicon_sources/zrm/mohu_zrm.words.dict.yaml`**。改完后运行 `make check-code-table` 和 `make dict`；不要直接改 `mohu_*.words.dict.yaml`，因为下一次构建会重新生成它。想用自己的双拼或辅助码构建一个可共存的魔虎派生方案（含原生整句引擎），开 Issue 就能转（见上面的「零门槛」一节）；本地命令行玩法见 [自定义双拼/辅助码](docs/custom-scheme.md)。

`tools/data/lexicon_sources/flypy/` 和根目录的 `mohu_flypy.words.dict.yaml` 都是小鹤派生/合并结果，通常不直接维护。发布包通过白名单选择运行文件，构建中间文件不会全部进入 Git。

# 日常打包：只记一个命令

在仓库根目录执行：

```bash
make pack
```

它会更新源数据的派生文件、编译引擎并生成两份桌面包：

- `rime-mohu-zrm.zip`：自然码。
- `rime-mohu-flypy.zip`：小鹤。

对应展开目录仍是 `dist-zrm/` 和 `dist-flypy/`。zip 内文件直接位于根目录，解压到 Rime 用户目录后重新部署；更新引擎时还需完全退出并重启鼠须管。包内不带模型，保留原有 `mohu/model/mohu-sentence-ngram-v5.bin`。

四码单字与二字词撞码的基础顺序也直接改主码表的同码行序，不再维护单独的字词避让表。三字以上四码简词仍跟在正常首选之后。单字有短码时，输入完整四码还会受 `mohu/ijrq/enable` 的“出简让全”规则影响：完整码保留，首选后移；不用从主码表删除完整码。

<details>
<summary>只更新数据、单独打包或运行测试时的其他命令</summary>

```bash
make dict                # 更新字词派生资源
make quick               # 更新单字、反查、拆分等资源
make dist-zrm            # 仅生成自然码目录
make dist-flypy          # 仅生成小鹤目录
make test                # 测试
```

</details>

日常个人定制（个人拼写别名、加词入口对照、自定义短语、哪些设置会自动保存）见 [个人定制与组词规则](docs/dingzhi-个人定制与组词规则.md)。字词编码、简码与同码顺序直接维护在 `mohu_zrm.dict.yaml`，见 [字词码表维护](docs/code-table.md)。

### 万象 nightly

万象词库每日自动同步。同步检查通过并合并到 `main` 后，GitHub Actions 会更新 [nightly 滚动 Release](https://github.com/fcxxxz/rime-mohu/releases/tag/nightly)，其中提供：

- [自然码 nightly](https://github.com/fcxxxz/rime-mohu/releases/download/nightly/rime-mohu-zrm-nightly.zip)
- [小鹤 nightly](https://github.com/fcxxxz/rime-mohu/releases/download/nightly/rime-mohu-flypy-nightly.zip)

这是预发布版本，固定使用 `nightly` 标签和资产名。Release 说明会记录万象上游 revision、主分支合并提交、增删统计和 CC BY 4.0 署名信息；如果某次发布失败，下一次定时运行会检查 revision 或资产是否缺失并自动补发。

## 从魔然迁移

这次方案 ID 改名不保留兼容入口。先退出输入法，再预览迁移：

```bash
uv run tools/migrate_moran_to_mohu.py ~/Library/Rime
```

确认操作清单后执行：

```bash
uv run tools/migrate_moran_to_mohu.py ~/Library/Rime --apply
```

脚本会在用户目录中创建 `mohu-migration-backup-时间戳` 备份，把旧配置和学习数据迁入自然码组；小鹤组从空用户数据开始。遇到未知旧引用时脚本会在写入前停止。完成后重新部署 Rime。

发布包的方案字词数据已收敛为 `mohu_<scheme>.dict.yaml`（字词码表）与 `mohu_<scheme>.words.dict.yaml`（合并整句词库）。构建原料留在 `tools/data/lexicon_sources/`，不随包分发；反查和字集分类的三个辅助词典仍保留。详见 [字词码表维护](docs/code-table.md)。
