-- 虎码整句模式处理器（tiger_mode_proc）
--
-- 整句开（sentence 选项，默认开）且原生引擎就绪时截获小写字母键，经
-- push_input 自行追加输入——speller 的 max_code_length/auto_clear（4 码
-- 顶功）与 auto_select 只在单字模式对字母生效，整句可无限续打。
-- 引擎不可用（宿主 Lua 失配、缺 dylib/模型，如 mira 测试宿主）或整句关
-- 时整体让位（kNoop），方案退化为纯单字顶屏——单字行为零改动。
-- ; 快符、` 反查等带非字母前缀的输入不截获；超过 128 键不再追加。
-- 配置：tiger/sentence_option（默认 "sentence"）。

local kRejected = 0 -- 拒: 不作響應, 由操作系統做默認處理
local kAccepted = 1 -- 收: 由rime響應該按鍵
local kNoop     = 2 -- 無: 請下一個processor繼續看

local M = { processor = {} }

local MAX_RAW_LENGTH = 128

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

function M.processor.init(env)
  local cfg = env.engine.schema.config
  local option = "sentence"
  local ok, value = pcall(cfg.get_string, cfg, "tiger/sentence_option")
  if ok and type(value) == "string" and value:match("^[a-z_][a-z0-9_]*$") then
    option = value
  end
  env._tiger_sentence_option = option
end

function M.processor.func(key_event, env)
  local repr = key_event:repr()
  -- 只收单个直击小写字母；组合键、大写（ascii 转换）交给后续组件。
  if not repr:match("^[a-z]$") then return kNoop end
  local context = env.engine.context
  if context.get_option and not context:get_option(env._tiger_sentence_option) then
    return kNoop
  end
  local module = load_engine_module()
  if not module or not module.native_ready() then return kNoop end
  local input = context.input
  if type(input) ~= "string" then return kNoop end
  -- 只接管纯字母输入流；快符（;）、反查（`）等前缀由 speller 原路径处理。
  if input ~= "" and not input:match("^[a-z]+$") then return kNoop end
  if #input >= MAX_RAW_LENGTH then return kNoop end
  context:push_input(repr)
  return kAccepted
end

-- 单测注入口：替换引擎模块探测结果（native_ready 由用例控制）。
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
