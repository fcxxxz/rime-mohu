-- 虎码方案空窗进度兜底（tiger_progress_hint）
--
-- 形码整句的固有现象：中途前缀不是完整码（或唯一完整码是常用字模式
-- 隐藏的生僻字，如 shs=𡴪、uaw=抺）时候选窗为空——上游虎整句同样
-- 如此。本过滤在「过滤链尽头候选为空」且输入为 2–4 键纯字母时，把
-- 引擎 early 行（已完整消费前缀 + 未成码尾巴的状态）作为低优先级
-- 进度候选补出（shs 时显示 说），让用户知道编码正确、继续打即可。
-- 选择该候选会上屏已打部分（顶屏进度），空格行为相应从清屏变为上屏
-- 进度文本。引擎不可用（mira 等宿主）时不介入，行为与上游一致。
-- 挂接：filters 末段（candidate_shadow_filter 之后、uniquifier 之前）。

local M = { filter = {} }

local engine_module
local engine_module_attempted = false

local function load_engine_module()
  if engine_module_attempted then return engine_module end
  engine_module_attempted = true
  local ok, module = pcall(require, "mohu_sentence")
  if ok and type(module) == "table"
      and type(module.native_ready) == "function"
      and type(module.decode_with_early) == "function" then
    engine_module = module
  end
  return engine_module
end

function M.filter.func(input, env)
  local context = env.engine.context
  local raw = type(context.input) == "string" and context.input or ""
  local eligible = raw:match("^[a-z][a-z][a-z]?[a-z]?$") ~= nil

  local buffered = {}
  if eligible then
    for cand in input:iter() do
      buffered[#buffered + 1] = cand
      if #buffered >= 50 then break end
    end
  end
  if #buffered > 0 or not eligible then
    if not eligible then
      for cand in input:iter() do yield(cand) end
    else
      for _, cand in ipairs(buffered) do yield(cand) end
    end
    return
  end

  -- 空窗：取引擎 early 行作进度候选（已按置信度降序）。
  local module = load_engine_module()
  if not module or not module.native_ready() then return end
  local decoded = module.decode_with_early(raw)
  if not decoded or decoded.truncated or decoded.early_truncated then return end
  local segment = context.composition and context.composition:back()
  local seg_start = (segment and (segment.start or segment._start)) or 0
  local seg_end = (segment and segment._end) or #raw
  local shown = 0
  local seen = {}
  for _, row in ipairs(decoded.early or {}) do
    if type(row.text) == "string" and row.text ~= "" and not seen[row.text] then
      seen[row.text] = true
      local cand = Candidate("tiger_progress", seg_start, seg_end, row.text, "…")
      cand.preedit = (row.segmented or "") .. " …"
      yield(cand)
      shown = shown + 1
      if shown >= 3 then break end
    end
  end
end

-- 单测注入口。
M._test = {
  set_engine_module = function(module)
    engine_module = module
    engine_module_attempted = true
  end,
  reset = function()
    engine_module = nil
    engine_module_attempted = false
  end,
}

return M
