-- 分片 worker：读 TSV 切片跑提前上屏仿真，输出部分统计
-- 用法: tiger_sentence_native/lua-5.4.6/src/lua tools/bench_early_commit_worker.lua \
--         <repo_root> <corpus.tsv> <start_line> <count> <out.stat>
-- 语料: tools/build_bench_corpus.py 生成（句\t码流）。
package.path = arg[1] .. "/tiger_sentence_native/?.lua;" .. arg[1] .. "/lua/?.lua;" .. package.path
local root, tsv, start_line, count, outfile = arg[1], arg[2], tonumber(arg[3]), tonumber(arg[4]), arg[5]
local mod = require("mohu_sentence")
local config_values = {
  ["tiger/engine_lib"] = root .. "/tiger_sentence_native/libtigerengine.dylib",
  ["tiger/model"] = root .. "/tiger_sentence_native/mohu-sentence-ngram-v5.bin",
  ["tiger/lexicon"] = root .. "/tiger_sentence_native/data/tiger/tiger.lexicon.txt",
  ["tiger/scheme"] = "tiger",
  ["tiger/two_char_word_gate"] = "false",
}
local config = {
  get_string = function(_, key) return config_values[key] end,
  get_int = function() return nil end,
  get_bool = function() return nil end,
}
local init_env = { engine = { schema = { config = config }, context = {} } }
pcall(mod.translator.init, init_env)
assert(mod.native_ready(), "engine not ready")
local proc = dofile(root .. "/lua/tiger_mode_proc.lua")
local t = proc._test
t.set_engine_module({
  native_ready = function() return mod.native_ready() end,
  decode_with_early = function(raw) return mod.decode_with_early(raw) end,
  probe_common_code = function(code, cap) return mod.probe_common_code(code, cap) end,
  code_char_rank = function(code, text) return mod.code_char_rank(code, text) end,
})

local S = { n = 0, keys = 0, pk = 0, pc = 0, commits = 0, cchars = 0, tchars = 0,
           wsent = 0, wcommits = 0, final_ok = 0 }
local pending_hist = {}  -- 未上屏键数分布（桶宽1）
local wrong_samples = {}

local function run(word, raw)
  local context = {}
  context.input = ""
  context.get_option = function() return true end
  context.push_input = function(_, s) context.input = context.input .. s end
  context.clear = function() context.input = "" end
  local committed = ""
  local wrong = false
  local penv = {
    _tiger_sentence_option = "sentence",
    _tiger_early_option = "early_commit",
    _tiger_push_commit = true,
    _tiger_threshold = 0.95,
    engine = { schema = { config = {} }, context = context,
      commit_text = function(_, text)
        S.commits = S.commits + 1
        committed = committed .. text
        if word:sub(1, #committed) ~= committed then
          wrong = true
          S.wcommits = S.wcommits + 1
          if #wrong_samples < 30 then
            wrong_samples[#wrong_samples + 1] = word .. "\t" .. raw .. "\t@" .. committed
          end
        end
      end },
  }
  local typed = 0
  for i = 1, #raw do
    proc.processor.func({ repr = function() return raw:sub(i, i) end }, penv)
    typed = typed + 1
    S.keys = S.keys + 1
    local pk = #context.input
    S.pk = S.pk + pk
    S.pc = S.pc + (typed - #committed)
    pending_hist[pk] = (pending_hist[pk] or 0) + 1
  end
  local final = committed
  if context.input ~= "" then
    local d = mod.decode_with_early(context.input)
    if d and d.items and d.items[1] then final = final .. d.items[1].text end
  end
  S.n = S.n + 1
  S.tchars = S.tchars + #word
  S.cchars = S.cchars + #committed
  if wrong then S.wsent = S.wsent + 1 end
  if final == word then S.final_ok = S.final_ok + 1 end
end

local n = 0
for line in io.lines(tsv) do
  n = n + 1
  if n > start_line + count - 1 then break end
  if n >= start_line then
    local word, raw = line:match("^([^\t]+)\t([a-z]+)$")
    if word and raw then run(word, raw) end
  end
end

local out = io.open(outfile, "w")
out:write(string.format("n %d\nkeys %d\npk %d\npc %d\ncommits %d\ncchars %d\ntchars %d\nwsent %d\nwcommits %d\nfinal_ok %d\n",
  S.n, S.keys, S.pk, S.pc, S.commits, S.cchars, S.tchars, S.wsent, S.wcommits, S.final_ok))
for k, v in pairs(pending_hist) do out:write("H " .. k .. " " .. v .. "\n") end
for _, s in ipairs(wrong_samples) do out:write("W " .. s .. "\n") end
out:close()
t.reset()
print("worker done: lines " .. start_line .. "+" .. count .. " -> " .. S.n .. " phrases")
