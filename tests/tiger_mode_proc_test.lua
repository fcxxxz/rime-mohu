-- tiger_mode_proc 单元测试：整句模式字母接管的门控条件。
package.path = "./lua/?.lua;" .. package.path

local proc = dofile("lua/tiger_mode_proc.lua")

local failures = 0
local function check(name, ok)
    if ok then
        print("ok - " .. name)
    else
        failures = failures + 1
        print("FAIL - " .. name)
    end
end

local kAccepted, kNoop = 1, 2

local function make_key(repr)
    return { repr = function() return repr end }
end

local function make_env(options, input)
    options = options or {}
    local pushed = {}
    local context = {
        input = input or "",
        get_option = function(_, name) return options[name] end,
        push_input = function(_, text) pushed[#pushed + 1] = text end,
    }
    local env = {
        _tiger_sentence_option = "sentence",
        engine = {
            schema = { config = {} },
            context = context,
        },
    }
    return env, pushed
end

local fake_ready = { native_ready = function() return true end }
local fake_offline = { native_ready = function() return false end }

proc._test.reset()

-- 引擎未就绪：整体让位（mira 宿主/缺 dylib 的降级路径）。
do
    local env, pushed = make_env({ sentence = true }, "")
    proc._test.set_engine_module(fake_offline)
    check("offline engine passes letters through",
          proc.processor.func(make_key("a"), env) == kNoop and #pushed == 0)
end

-- 引擎就绪 + 整句开：字母被接管并追加输入。
do
    local env, pushed = make_env({ sentence = true }, "ue")
    proc._test.set_engine_module(fake_ready)
    check("ready engine accepts and appends letter",
          proc.processor.func(make_key("a"), env) == kAccepted
          and pushed[1] == "a" and env.engine.context.input == "ue")
end

-- 整句关：字母交回 speller（单字顶屏模式）。
do
    local env, pushed = make_env({ sentence = false }, "ue")
    check("sentence off passes letters through",
          proc.processor.func(make_key("a"), env) == kNoop and #pushed == 0)
end

-- 前缀输入（反查 `、快符 ;）不接管。
do
    local env, pushed = make_env({ sentence = true }, "`hu")
    check("backtick prefix not taken over",
          proc.processor.func(make_key("o"), env) == kNoop and #pushed == 0)
end
do
    local env, pushed = make_env({ sentence = true }, ";")
    check("semicolon prefix not taken over",
          proc.processor.func(make_key("w"), env) == kNoop and #pushed == 0)
end

-- 非直击小写字母（组合键、大写、编辑键）不接管。
for _, repr in ipairs({ "space", "Shift+a", "Control+a", "BackSpace", "A" }) do
    local env, pushed = make_env({ sentence = true }, "")
    check(("non-plain key %s passes through"):format(repr),
          proc.processor.func(make_key(repr), env) == kNoop and #pushed == 0)
end

-- 128 键上限：不再追加。
do
    local env, pushed = make_env({ sentence = true }, string.rep("a", 128))
    check("raw length cap stops appending",
          proc.processor.func(make_key("b"), env) == kNoop and #pushed == 0)
end

proc._test.reset()

if failures > 0 then
    print(("FAILED %d checks"):format(failures))
    os.exit(1)
end
print("all checks passed")
