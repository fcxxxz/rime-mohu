-- 虎码整句模式处理器（tiger_mode_proc）
--
-- ① 整句模式字母接管：整句开（sentence 选项，默认开）且原生引擎就绪时
-- 截获小写字母键经 push_input 自行追加输入——speller 的 max_code_length/
-- auto_clear（4 码顶功）与 auto_select 只在单字模式对字母生效，整句可
-- 无限续打。引擎不可用（宿主 Lua 失配、缺 dylib/模型，如 mira 测试宿主）
-- 或整句关时整体让位（kNoop），方案退化为纯单字顶屏——单字行为零改动。
-- ; 快符、` 反查等带非字母前缀的输入不截获；超过 128 键不再追加。
--
-- ② 提前上屏（early_commit 选项，默认开，仅整句模式）：移植虎整句
-- tiger_sentence.lua 的置信度提前上屏规则（TigerClaw MIT 自用版）：
--   - 每次解码用「已提交码串 + 存活码」整串（LM 左上文随码流进入）；
--   - 置信源：有 incomplete tail 时用引擎 early 行，否则用终态候选行
--     （两者都带 pathmap 字数→码长边界）；截断（beam 被裁）即放弃；
--   - 候选行须延伸已提交文本；提案 = 前缀质量（logsumexp）占比
--     ≥0.995 的最长前缀，边界取自 pathmap 切点；
--   - 最近 3 次「严格单键续打」的提案取公共文本前缀，且该前缀在三次
--     提案中的码长边界完全一致才稳定；不稳定则逐字收缩；
--   - 门槛：全句 >4 键、本次提交 >0 字、存活 ≥3 键、边界不超过全串；
--   - 触发即 engine:commit_text(增量文本) + clear + push_input(余码)；
--   - BackSpace 清提案史；翻页/方向键浏览挂起本句提前上屏；整句清空
--     （空格全句上屏/Esc）重置全部状态。
-- 配置：tiger/sentence_option（默认 "sentence"）、
-- tiger/early_commit_option（默认 "early_commit"）。

local kRejected = 0 -- 拒: 不作響應, 由操作系統做默認處理
local kAccepted = 1 -- 收: 由rime響應該按鍵
local kNoop     = 2 -- 無: 請下一個processor繼續看

local M = { processor = {} }

local MAX_RAW_LENGTH = 128
-- 默认置信门槛：0.95（150 句高频词基准零误、覆盖 62.8%；0.995 保守
-- 口径覆盖 60.1%；低于 0.90 进入「不知首领是谁又是谁带他去的」错读
-- 峰值 90.3% 区间，见 docs/reports/2026-10-23-early-commit-benchmark.md）。
local CONFIDENCE_THRESHOLD = 0.95
local HISTORY_SIZE = 3
local MIN_TOTAL_KEYS = 4      -- 全句（含已提交）至少 >4 键才允许提案
local MIN_LIVE_KEYS = 3       -- 提交时存活码至少 3 键
local MAX_HISTORY_AGE = 40    -- 提案史最长期数（防长句噪声堆积）

local engine_module
local engine_module_attempted = false

local function load_engine_module()
  if engine_module_attempted then return engine_module end
  engine_module_attempted = true
  local ok, module = pcall(require, "mohu_sentence")
  if ok and type(module) == "table" and type(module.native_ready) == "function" then
    engine_module = module
  end
  return engine_module
end

-- 按字节长度取前缀（引擎 text_length/consensus_text_bytes 均为 UTF-8
-- 字节数；边界由引擎保证落在字符边界）。
local function prefix_by_bytes(text, nbytes)
  if nbytes <= 0 then return "" end
  local index = 1
  while index <= #text and index <= nbytes do
    local byte = text:byte(index)
    local width = byte < 0x80 and 1 or byte < 0xE0 and 2 or byte < 0xF0 and 3 or 4
    if index + width - 1 > nbytes then break end
    index = index + width
  end
  return text:sub(1, index - 1)
end

-- 提前上屏会话状态（模块级：跨 env 共享一个方案实例的状态）。
local early = {
  history = {},      -- { { proposal=文本, raw=全串, lengths={前缀文本→码长} } }
  suspended = false, -- 本句挂起（用户翻页/浏览）
  committed_text = "",
  committed_raw = "", -- 已提交的原始码串（逐次累积）
}

-- 顶功式确定性首字上屏（v4：模型首选 + 封死校验）。
-- 取引擎首选读法（终态行优先；行首码须有常用单字——生僻终态如 rpl=𢂵
-- 让位 early 行的 皮）的首边界 b；b 被更长前缀封死（无常用单字/词表
-- 词延伸——hoi 时 ho 未封死、rpl 时 rp 已封死）且其后还有键时，顶上
-- 该行在 b 处的文本，余键续打。词粒度交给模型：committed_raw 链全串
-- 解码，我 顶上后 们 的组合概率模型自会排前；码表全码词（tuja=我们）
-- 仍挡封死、保持整词读法。模型偏好歧义（dgrn=哼 挡住 中 的封死）时
-- 不顶，交给置信度路径。
local function push_closed_first_char(module, env)
  local context = env.engine.context
  local raw = context.input
  if type(raw) ~= "string" or #raw < 3 or #raw > 8 then return false end
  local function boundary_flags(b)
    if module.probe_common_code then
      return module.probe_common_code(raw:sub(1, b), 20000)
    end
    if module.probe_code then return module.probe_code(raw:sub(1, b)) end
    return nil
  end
  local function extends(b2)
    local flags = boundary_flags(b2)
    return flags ~= nil and (flags % 2 == 1 or math.floor(flags / 4) % 2 == 1)
  end

  local decoded = module.decode_with_early(raw)
  if not decoded then return false end
  -- 收集终态/early 前三行（行, 首边界），行首码须有常用单字；生僻
  -- 专属行（rpl=𢂵）不参与。全部有效行边界必须一致（只看首选两行时
  -- 排名第 2 的正确读法不参与投票，实测一片哗然 被顶成 一刮/七大姑…
  -- 被顶成 七大灵）。只认 ≤3 键边界：四码字歧义窗太宽，孤立短前缀上
  -- 模型易误判，交给置信度路径。
  local eligible = {}
  local rows = {}
  for i = 1, 3 do
    rows[#rows + 1] = decoded.items and decoded.items[i] or nil
    rows[#rows + 1] = decoded.early and decoded.early[i] or nil
  end
  for _, top in ipairs(rows) do
    if type(top) == "table" and type(top.text) == "string" then
      local first_boundary = nil
      for _, length in pairs(top.raw_lengths or {}) do
        if type(length) == "number" and length > 0 and
            (first_boundary == nil or length < first_boundary) then
          first_boundary = length
        end
      end
      if first_boundary and first_boundary < #raw and first_boundary <= 3 then
        local flags = boundary_flags(first_boundary)
        if flags and flags % 2 == 1 then
          eligible[#eligible + 1] = { row = top, boundary = first_boundary }
        end
      end
    end
  end
  if #eligible == 0 then return false end
  local commit_boundary = eligible[1].boundary
  for i = 2, #eligible do
    if eligible[i].boundary ~= commit_boundary then return false end
  end
  local closed = true
  for b2 = commit_boundary + 1, math.min(4, #raw) do
    if extends(b2) then closed = false break end
  end
  if not closed then return false end
  local commit_text = nil
  for bytes, length in pairs(eligible[1].row.raw_lengths or {}) do
    if type(length) == "number" and length == commit_boundary and bytes > 0 then
      commit_text = prefix_by_bytes(eligible[1].row.text, bytes)
      break
    end
  end
  if not commit_text or commit_text == "" then return false end
  -- 同码多字守卫：提交文本是单字且其码下有档位信息时，只顶码表序首选
  -- （gc=声1/坏2：模型短窗口偶把「坏」排前，顶了就是一整句错——非首选
  -- 就等窗口变长收敛，或留给置信度/手选）。多字词提交不查（词有词典
  -- 权重序，且同码词竞争由词频先验处理）。
  local single_char = #commit_text >= 3 and #commit_text <= 4  -- 单字 UTF-8 字节长
  if single_char and module.code_char_rank then
    local rank = module.code_char_rank(raw:sub(1, commit_boundary), commit_text)
    if rank and rank > 1 then return false end
  end
  early.committed_text = early.committed_text .. commit_text
  early.committed_raw = early.committed_raw .. raw:sub(1, commit_boundary)
  early.history = {}
  env.engine:commit_text(commit_text)
  context:clear()
  local tail = raw:sub(commit_boundary + 1)
  if tail ~= "" then context:push_input(tail) end
  return true
end


local function utf8_chars(text)
  local chars = {}
  local index = 1
  while index <= #text do
    local byte = text:byte(index)
    local width = byte < 0x80 and 1 or byte < 0xE0 and 2 or byte < 0xF0 and 3 or 4
    chars[#chars + 1] = text:sub(index, index + width - 1)
    index = index + width
  end
  return chars
end

local function utf8_length(text)
  return #utf8_chars(text)
end

local function logsumexp(values)
  local peak = -math.huge
  for _, value in ipairs(values) do
    if value > peak then peak = value end
  end
  if peak == -math.huge then return peak end
  local sum = 0.0
  for _, value in ipairs(values) do
    sum = sum + math.exp(value - peak)
  end
  return peak + math.log(sum)
end

-- 行的 raw_lengths（引擎 pathmap 解析产物：{ 文本字节长 → 码长 }，
-- build_pathmap 的 text_length 是 UTF-8 字节长度）；单测的模拟行可直接
-- 给 pathmap 字符串。
local function pathmap_lengths(row)
  local lengths = {}
  for bytes, raw_len in (row.pathmap or ""):gmatch("(%d+):(%d+)") do
    lengths[tonumber(bytes)] = tonumber(raw_len)
  end
  return lengths
end

local function row_lengths(row)
  return row.raw_lengths or pathmap_lengths(row)
end

-- 按字节长度取文本前缀（路径边界只落在字符边界上）。
local function prefix_by_bytes(text, nbytes)
  local index = 1
  while index <= #text and index <= nbytes do
    local byte = text:byte(index)
    local width = byte < 0x80 and 1 or byte < 0xE0 and 2 or byte < 0xF0 and 3 or 4
    if index + width - 1 > nbytes then break end
    index = index + width
  end
  return text:sub(1, index - 1)
end

-- 提案前缀的边界表：{ 前缀文本 → 码长 }，从行边界收集（行文本须以该
-- 前缀开头）。对应虎整句 raw_lengths_for_proposal。
local function raw_lengths_for_proposal(proposal, rows)
  local lengths = {}
  local chars = utf8_chars(proposal)
  local prefix_by_bytes_length = {}
  local parts = {}
  for i = 1, #chars do
    parts[i] = chars[i]
    prefix_by_bytes_length[#table.concat(parts)] = table.concat(parts)
  end
  local found = 0
  for _, row in ipairs(rows) do
    local map = row_lengths(row)
    for byte_count, wanted in pairs(prefix_by_bytes_length) do
      if map[byte_count] and lengths[wanted] == nil
          and row.text:sub(1, #wanted) == wanted then
        lengths[wanted] = map[byte_count]
        found = found + 1
      end
    end
    if found == #chars then break end
  end
  return lengths
end

-- 最长置信前缀：切点取自行 raw_lengths（字节长→码长，不要求整行文本），
-- 按字数降序尝试，前缀质量 = 以该前缀开头的行质量 logsumexp，
-- 占比 ≥ 阈值即稳定。
local function confidence_proposal(rows, raw_length, threshold)
  threshold = threshold or CONFIDENCE_THRESHOLD
  if not rows or #rows == 0 then return nil end
  local masses = {}
  for _, row in ipairs(rows) do
    masses[#masses + 1] = row.confidence
  end
  local total = logsumexp(masses)
  if total == -math.huge then return nil end

  local ordered = {}
  for _, row in ipairs(rows) do ordered[#ordered + 1] = row end
  table.sort(ordered, function(a, b) return a.confidence > b.confidence end)

  local cuts = {}
  for _, row in ipairs(ordered) do
    for byte_count, boundary in pairs(row_lengths(row)) do
      if type(byte_count) == "number" and type(boundary) == "number"
          and byte_count > 0 and boundary <= raw_length and not cuts[byte_count] then
        cuts[byte_count] = {
          bytes = byte_count,
          boundary = boundary,
          sample = row.text,
        }
      end
    end
  end
  local sorted_cuts = {}
  for _, cut in pairs(cuts) do sorted_cuts[#sorted_cuts + 1] = cut end
  if #sorted_cuts == 0 then return nil end
  table.sort(sorted_cuts, function(a, b) return a.bytes > b.bytes end)

  for _, cut in ipairs(sorted_cuts) do
    local prefix = prefix_by_bytes(cut.sample, cut.bytes)
    if prefix ~= "" then
      local prefix_mass = {}
      for _, row in ipairs(rows) do
        if row.text:sub(1, #prefix) == prefix then
          prefix_mass[#prefix_mass + 1] = row.confidence
        end
      end
      if #prefix_mass > 0 then
        local mass = logsumexp(prefix_mass)
        if math.exp(mass - total) >= threshold then
          return prefix
        end
      end
    end
  end
  return nil
end

-- 最近 HISTORY_SIZE 次提案的公共文本前缀。只看最近 3 次：若要求全史
-- 一致，模型未收敛期的一条分叉提案（第 5 键 维及 vs 之后稳定的 退化…）
-- 会把公共前缀永久打成空——逐字收缩无从救起，整句零提交。
local function common_history_prefix(history)
  if #history == 0 then return "" end
  local base = math.max(1, #history - HISTORY_SIZE + 1)
  local common = utf8_chars(history[base].proposal or "")
  for index = base + 1, #history do
    local chars = utf8_chars(history[index].proposal or "")
    local count = math.min(#common, #chars)
    local matched = 0
    while matched < count and common[matched + 1] == chars[matched + 1] do
      matched = matched + 1
    end
    while #common > matched do common[#common] = nil end
    if #common == 0 then return "" end
  end
  return table.concat(common)
end

-- 公共前缀在最近 HISTORY_SIZE 次提案中的码长边界完全一致才稳定（0=不稳定）。
local function stable_history_raw_length(history, text)
  if text == "" or #history < HISTORY_SIZE then return 0 end
  local stable = 0
  for index = math.max(1, #history - HISTORY_SIZE + 1), #history do
    local raw_length = (history[index].lengths or {})[text] or 0
    if raw_length <= 0 then return 0 end
    if stable == 0 then
      stable = raw_length
    elseif stable ~= raw_length then
      return 0
    end
  end
  return stable
end

local function reset_early_state(full)
  early.history = {}
  early.suspended = false
  if full then
    early.committed_text = ""
    early.committed_raw = ""
  end
end

local function record_and_maybe_commit(env)
  local context = env.engine.context
  local live_raw = context.input
  if type(live_raw) ~= "string" or live_raw == "" then
    reset_early_state(true)
    return
  end
  local module = load_engine_module()
  if not module or not module.native_ready() then return end
  if early.suspended then return end

  local full_raw = early.committed_raw .. live_raw
  if #full_raw <= MIN_TOTAL_KEYS then
    early.history = {}
    return
  end

  local decoded = module.decode_with_early(full_raw)
  if not decoded then return end
  -- 置信源：incomplete tail 存在用 early 行，否则终态行；完整视图走
  -- 前缀质量提案。截断时不再直接放弃：引擎对有界视图给出可见共识
  -- （全部可见路径的共同文本前缀 + 一致码边界，且已禁止整候选提交），
  -- visible_consensus=1 时以其为提案——长输入（≥9 键起 items/early 双双
  -- 触顶）由此恢复提前上屏；无共识才放弃。
  local rows, truncated
  if decoded.uses_incomplete and #(decoded.early or {}) > 0 then
    rows = decoded.early
    truncated = decoded.early_truncated
  else
    rows = decoded.items
    truncated = decoded.truncated
  end
  local proposal, candidates
  if truncated then
    if not decoded.visible_consensus then
      early.history = {}
      return
    end
    -- 可见行（items+early 各至多 20）是 200 态束的有界视图：结构共识
    -- （全部可见路径共同前缀）在长句上常为空（第三字即分叉），退而用
    -- 可见行前缀质量提案——引擎警告不可把可见交集当完整证据，此处只
    -- 作提案，仍须通过 3 次单键续打一致边界才算稳定，误判由一致性
    -- 规则吸收。结构共识非空时优先用它（更便宜且是完备证明）。
    -- 与非截断分支同规：只统计延伸已提交文本的行，否则已提交前缀的
    -- 兄弟家族（不知首(领) 对 不知道）会分掉前缀质量、提案永远缩回
    -- 已提交长度，第二笔提交断流。
    candidates = {}
    for _, row in ipairs(decoded.items or {}) do
      if early.committed_text == ""
          or row.text:sub(1, #early.committed_text) == early.committed_text then
        candidates[#candidates + 1] = row
      end
    end
    for _, row in ipairs(decoded.early or {}) do
      if early.committed_text == ""
          or row.text:sub(1, #early.committed_text) == early.committed_text then
        candidates[#candidates + 1] = row
      end
    end
    if (decoded.consensus_text_bytes or 0) > 0 then
      local sample = decoded.items[1] or decoded.early[1]
      if sample then
        proposal = prefix_by_bytes(sample.text, decoded.consensus_text_bytes)
      end
    end
    if not proposal then
      proposal = confidence_proposal(candidates, #full_raw, env._tiger_threshold)
    end
    if not proposal or proposal == "" or #proposal <= #early.committed_text then
      early.history = {}
      return
    end
  else
    candidates = {}
    for _, row in ipairs(rows or {}) do
      if early.committed_text == ""
          or row.text:sub(1, #early.committed_text) == early.committed_text then
        candidates[#candidates + 1] = row
      end
    end
  end
  if #candidates == 0 then
    early.history = {}
    return
  end

  if not proposal then
    proposal = confidence_proposal(candidates, #full_raw, env._tiger_threshold)
  end
  if not proposal or #proposal <= #early.committed_text then
    early.history = {}
    return
  end

  -- 严格单键续打：全串比上一提案恰多 1 键且前缀一致，否则提案史清零。
  local history = early.history
  local previous_raw = #history > 0 and history[#history].raw or ""
  local extends_evidence = previous_raw ~= ""
      and #full_raw == #previous_raw + 1
      and full_raw:sub(1, #previous_raw) == previous_raw
  if not extends_evidence then
    history = {}
  end
  history[#history + 1] = {
    proposal = proposal,
    raw = full_raw,
    lengths = raw_lengths_for_proposal(proposal, candidates),
  }
  while #history > MAX_HISTORY_AGE do table.remove(history, 1) end
  early.history = history
  if #history < HISTORY_SIZE then return end

  local stable_text = common_history_prefix(history)
  local consumed = stable_history_raw_length(history, stable_text)
  -- 边界不一致时逐字收缩提案，直到找到一致边界（或放弃）。
  while #stable_text > #early.committed_text and consumed == 0 do
    local chars = utf8_chars(stable_text)
    chars[#chars] = nil
    stable_text = table.concat(chars)
    consumed = stable_history_raw_length(history, stable_text)
  end
  if consumed <= #early.committed_raw or consumed > #full_raw then return end
  local commit = stable_text:sub(#early.committed_text + 1)
  if utf8_length(commit) < 1 or #live_raw < MIN_LIVE_KEYS then return end

  early.committed_text = stable_text
  early.committed_raw = full_raw:sub(1, consumed)
  early.history = {}
  env.engine:commit_text(commit)
  context:clear()
  local remaining = full_raw:sub(consumed + 1)
  if remaining ~= "" then context:push_input(remaining) end
end

function M.processor.init(env)
  local cfg = env.engine.schema.config
  local option = "sentence"
  local ok, value = pcall(cfg.get_string, cfg, "tiger/sentence_option")
  if ok and type(value) == "string" and value:match("^[a-z_][a-z0-9_]*$") then
    option = value
  end
  env._tiger_sentence_option = option
  local early_option = "early_commit"
  local e_ok, e_value = pcall(cfg.get_string, cfg, "tiger/early_commit_option")
  if e_ok and type(e_value) == "string" and e_value:match("^[a-z_][a-z0-9_]*$") then
    early_option = e_value
  end
  env._tiger_early_option = early_option
  -- 提前上屏置信门槛（0.5–1.0，默认 0.995 与虎整句原版一致）。调低更
  -- 激进：实测「不知首领是谁又是谁带他去的」一例，错读「不知道给」族
  -- 在第 14 键冲到 90.3%、正确族 16 键后才稳定 94.5%——门槛必须落在
  -- (0.903, 0.945] 才能既不错上又跟上正确族，安全边际极窄，慎调。
  local threshold = CONFIDENCE_THRESHOLD
  local t_ok, t_value = pcall(cfg.get_string, cfg, "tiger/early_commit_threshold")
  local number = t_ok and tonumber(t_value) or nil
  if number == nil then
    local i_ok, i_value = pcall(cfg.get_int, cfg, "tiger/early_commit_threshold")
    number = i_ok and tonumber(i_value) or nil
  end
  if number ~= nil and tonumber(string.format("%.2f", number)) == number
      and number > 0.5 and number <= 1.0 then
    threshold = number
  end
  env._tiger_threshold = threshold
  -- 顶功式确定性首字上屏（实验，默认关）：tiger/push_commit "true" 开。
  -- 核心场景已验证（rpl→皮顶上 l 续打、hoij→j 键到达后顶首），但整句
  -- 流里词表无全码词时保护失灵会逐字顶散、且存在行匹配边角（顶错
  -- 相邻字），需打磨后再默认开。
  -- 顶功式确定性首字上屏（默认开）：tiger/push_commit "false" 关。
  env._tiger_push_commit = true
  local p_ok, p_value = pcall(cfg.get_string, cfg, "tiger/push_commit")
  if p_ok and (p_value == "false" or p_value == "0") then
    env._tiger_push_commit = false
  end
end

local BROWSE_KEYS = {
  ["Up"] = true, ["Down"] = true, ["Left"] = true, ["Right"] = true,
  ["Page_Up"] = true, ["Page_Down"] = true, ["Tab"] = true,
  ["Shift+Tab"] = true, ["Home"] = true, ["End"] = true,
}

function M.processor.func(key_event, env)
  local context = env.engine.context
  local raw = context.input
  if type(raw) ~= "string" then raw = "" end
  if raw == "" then reset_early_state(true) end
  local repr = key_event:repr()
  if BROWSE_KEYS[repr] and raw ~= "" then
    early.suspended = true
    return kNoop
  end
  if repr == "BackSpace" then
    early.history = {}
    return kNoop
  end
  -- 只收单个直击小写字母；组合键、大写（ascii 转换）交给后续组件。
  if not repr:match("^[a-z]$") then return kNoop end
  if context.get_option and not context:get_option(env._tiger_sentence_option) then
    return kNoop
  end
  local module = load_engine_module()
  if not module or not module.native_ready() then return kNoop end
  -- 只接管纯字母输入流；快符（;）、反查（`）等前缀由 speller 原路径处理。
  if raw ~= "" and not raw:match("^[a-z]+$") then return kNoop end
  if #raw >= MAX_RAW_LENGTH then return kNoop end
  context:push_input(repr)
  if context.get_option and not context:get_option(env._tiger_early_option) then
    return kAccepted
  end
  if env._tiger_push_commit and push_closed_first_char(module, env) then
    return kAccepted
  end
  record_and_maybe_commit(env)
  return kAccepted
end

-- 单测注入口：替换引擎模块探测结果与提前上屏状态。
M._test = {
  set_engine_module = function(module)
    engine_module = module
    engine_module_attempted = true
  end,
  reset = function()
    engine_module = nil
    engine_module_attempted = false
    reset_early_state(true)
  end,
  state = early,
  confidence_proposal = confidence_proposal,
  raw_lengths_for_proposal = raw_lengths_for_proposal,
  common_history_prefix = common_history_prefix,
  stable_history_raw_length = stable_history_raw_length,
  utf8_length = utf8_length,
}

return M
