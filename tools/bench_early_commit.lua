-- 提前上屏参数基准：mohu_zrm.words 高频短语抽样 → 每字 rank-1 虎码
-- （一简用次选 ≥2 键码）→ 逐键打字仿真 → 多门槛实测误上屏/收尾全对/
-- 自动覆盖率。运行：tiger_sentence_native/lua-5.4.6/src/lua \
--   tools/bench_early_commit.lua . （仓库根目录）
-- 结果与结论见 docs/reports/2026-10-23-early-commit-benchmark.md。
package.path = "tiger_sentence_native/?.lua;lua/?.lua;" .. package.path
local root = arg and arg[1] or "."
local mod = require("mohu_sentence")

-- 虎码词表 → 字→最佳(≥2键)码
local char_best = {}
local multi = {}
local f = io.open(root .. "/tiger_sentence_native/data/tiger/tiger.lexicon.txt")
for line in f:lines() do
  local code, text, rank = line:match("^(%S+)\t(%S+)\t(%d+)")
  if code and text and #code >= 1 then
    multi[#multi + 1] = { code = code, text = text }
    if #text >= 3 and #text <= 4 and #code >= 2 then  -- 单字（UTF-8 3-4 字节）
      local r = tonumber(rank)
      local cur = char_best[text]
      if cur == nil or r < cur.rank then
        char_best[text] = { code = code, rank = r }
      end
    end
  end
end
f:close()
print("lexicon chars:", (function() local n=0 for _ in pairs(char_best) do n=n+1 end return n end)())

-- 高频短语抽样（words dict 前段=高频）
local phrases = {}
local in_body = false
for line in io.lines(root .. "/tools/data/lexicon_sources/zrm/mohu_zrm.words.dict.yaml") do
  if line == "..." then in_body = true
  elseif in_body and not line:match("^#") then
    local word = line:match("^([^\t]+)\t")
    if word and #word >= 12 and #word <= 36 then  -- 4-12 字（UTF-8 字节）
      local ok = true
      for _, c in utf8.codes(word) do
        if not char_best[utf8.char(c)] then ok = false break end
      end
      if ok then phrases[#phrases + 1] = word end
    end
  end
  if #phrases >= 400 then break end
end
math.randomseed(42)
local samples = {}
while #samples < 150 and #phrases > 0 do
  local i = math.random(#phrases)
  local word = table.remove(phrases, i)
  local codes = {}
  for _, c in utf8.codes(word) do codes[#codes + 1] = char_best[utf8.char(c)].code end
  samples[#samples + 1] = { word = word, raw = table.concat(codes) }
end
print("samples:", #samples)

local config_base = {
  ["tiger/engine_lib"] = root .. "/tiger_sentence_native/libtigerengine.dylib",
  ["tiger/model"] = root .. "/tiger_sentence_native/mohu-sentence-ngram-v5.bin",
  ["tiger/lexicon"] = root .. "/tiger_sentence_native/data/tiger/tiger.lexicon.txt",
  ["tiger/scheme"] = "tiger",
  ["tiger/two_char_word_gate"] = "false",
}
local proc = dofile(root .. "/lua/tiger_mode_proc.lua")
local t = proc._test
do
  local cfg = {
    get_string = function(_, key) return config_base[key] end,
    get_int = function() return nil end,
    get_bool = function() return nil end,
  }
  local init_env = { engine = { schema = { config = cfg }, context = {} } }
  pcall(mod.translator.init, init_env)
  assert(mod.native_ready(), "engine not ready")
end

local function run_sample(sample, threshold, push_on)
  local config_values = {}
  for k, v in pairs(config_base) do config_values[k] = v end
  config_values["tiger/early_commit_threshold"] = tostring(threshold)
  if not push_on then config_values["tiger/push_commit"] = "false" end
  local config = {
    get_string = function(_, key) return config_values[key] end,
    get_int = function() return nil end,
    get_bool = function() return nil end,
  }
  local commits, wrong = {}, 0
  local context = {}
  context.input = ""
  context.get_option = function() return true end
  context.push_input = function(_, s) context.input = context.input .. s end
  context.clear = function() context.input = "" end
  local committed = ""
  local penv = {
    _tiger_sentence_option = "sentence",
    _tiger_early_option = "early_commit",
    engine = { schema = { config = config }, context = context,
      commit_text = function(_, text)
        commits[#commits + 1] = text
        committed = committed .. text
        if sample.word:sub(1, #committed) ~= committed then wrong = wrong + 1 end
      end },
  }
  proc.processor.init(penv)
  for i = 1, #sample.raw do
    proc.processor.func({ repr = function() return sample.raw:sub(i, i) end }, penv)
  end
  local final = committed
  if context.input ~= "" then
    local d = mod.decode_with_early(context.input)
    if d and d.items and d.items[1] then final = final .. d.items[1].text end
  end
  return { wrong = wrong, final_ok = final == sample.word,
           auto_chars = #committed, n_commits = #commits }
end

local settings = {
  { thr = 0.995, push = true,  label = "默认: 顶功+0.995" },
  { thr = 0.98,  push = true,  label = "顶功+0.98" },
  { thr = 0.95,  push = true,  label = "顶功+0.95" },
  { thr = 0.93,  push = true,  label = "顶功+0.93" },
  { thr = 0.90,  push = true,  label = "顶功+0.90" },
  { thr = 0.995, push = false, label = "对照: 无顶功 0.995" },
}
-- 误上屏明细（默认档）
for _, smp in ipairs(samples) do
  local r = run_sample(smp, 0.995, true)
  if r.wrong > 0 then
    print("WRONG:", smp.word, " raw=", smp.raw, " wrong_commits=", r.wrong)
  end
end
for _, s in ipairs(settings) do
  local wrong_sent, wrong_commits, ok_sent, auto_chars, total_chars, commits = 0, 0, 0, 0, 0, 0
  local t0 = os.clock()
  for _, smp in ipairs(samples) do
    local r = run_sample(smp, s.thr, s.push)
    if r.wrong > 0 then wrong_sent = wrong_sent + 1 wrong_commits = wrong_commits + r.wrong end
    if r.final_ok then ok_sent = ok_sent + 1 end
    auto_chars = auto_chars + r.auto_chars
    total_chars = total_chars + #smp.word
    commits = commits + r.n_commits
  end
  print(string.format("%s | 误上屏句 %d/%d(%.1f%%) 误笔 %d | 收尾全对 %.1f%% | 自动覆盖 %.1f%% | 均 %.1f 笔 | %.0fs",
    s.label, wrong_sent, #samples, wrong_sent / #samples * 100, wrong_commits,
    ok_sent / #samples * 100, auto_chars / total_chars * 100, commits / #samples, os.clock() - t0))
end
t.reset()
