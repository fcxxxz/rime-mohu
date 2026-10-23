-- tiger_mode_proc 单元测试：整句模式字母接管门控 + 提前上屏规则。
package.path = "./lua/?.lua;" .. package.path

local proc = dofile("lua/tiger_mode_proc.lua")
local t = proc._test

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
    local commits = {}
    local context = {}
    context.input = input or ""
    context.get_option = function(_, name) return options[name] end
    context.push_input = function(_, text)
        pushed[#pushed + 1] = text
        context.input = context.input .. text
    end
    context.clear = function() context.input = "" end
    local env = {
        _tiger_sentence_option = "sentence",
        _tiger_early_option = "early_commit",
        engine = {
            schema = { config = {} },
            context = context,
            commit_text = function(_, text) commits[#commits + 1] = text end,
        },
    }
    return env, pushed, commits, context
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
          and pushed[1] == "a" and env.engine.context.input == "uea")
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

-- utf8_length
check("utf8_length ascii", t.utf8_length("abc") == 3)
check("utf8_length cjk", t.utf8_length("虎码整句") == 4)

-- confidence_proposal：前缀质量（0.995 阈值）与 pathmap 切点。
do
    local rows = {
        { text = "整句输入", confidence = math.log(0.90), pathmap = "6:4,12:8" },
        { text = "整句输出", confidence = math.log(0.09), pathmap = "6:4,12:8" },
        { text = "整句输入法", confidence = math.log(0.005), pathmap = "6:4,12:8,15:10" },
    }
    -- "整句" 前缀质量 = 0.995 恰过阈值；"整句输入" = 0.905 不过。
    check("confidence prefix picks longest passing prefix",
          t.confidence_proposal(rows, 10) == "整句")
end
do
    local rows = {
        { text = "整句输入", confidence = math.log(0.90), pathmap = "6:4,12:8" },
        { text = "别的文本", confidence = math.log(0.10), pathmap = "6:4,12:8" },
    }
    -- 所有前缀质量 0.9 < 0.995：无提案。
    check("below threshold yields shorter or none",
          t.confidence_proposal(rows, 8) == nil)
end
do
    check("empty rows give no proposal", t.confidence_proposal({}, 8) == nil)
end

-- raw_lengths_for_proposal：前缀文本 → 一致码长。
do
    local rows = {
        { text = "整句输入", confidence = 0, pathmap = "6:4,12:8" },
    }
    local lengths = t.raw_lengths_for_proposal("整句输入", rows)
    check("proposal boundaries from pathmap",
          lengths["整句"] == 4 and lengths["整句输入"] == 8)
end

-- common_history_prefix / stable_history_raw_length。
do
    local history = {
        { proposal = "整句输入方", lengths = { ["整句"] = 4, ["整句输入"] = 8 } },
        { proposal = "整句输入方法", lengths = { ["整句"] = 4, ["整句输入"] = 8 } },
        { proposal = "整句输入方法好", lengths = { ["整句"] = 4, ["整句输入"] = 8 } },
    }
    check("common prefix across history",
          t.common_history_prefix(history) == "整句输入方")
    check("stable boundary requires consistent raw length",
          t.stable_history_raw_length(history, "整句") == 4)
    check("missing boundary entry is unstable",
          t.stable_history_raw_length(history, "整句输入方") == 0)
end
do
    local history = {
        { proposal = "整句", lengths = { ["整句"] = 4 } },
        { proposal = "整句", lengths = { ["整句"] = 5 } }, -- 边界不一致
        { proposal = "整句", lengths = { ["整句"] = 4 } },
    }
    check("inconsistent boundary is unstable",
          t.stable_history_raw_length(history, "整句") == 0)
end
do
    -- 超出最近 3 条窗口的早期分叉提案（模型未收敛期）不得污染公共前缀。
    local history = {
        { proposal = "维及", lengths = {} },
        { proposal = "退化", lengths = { ["退化"] = 6 } },
        { proposal = "退化", lengths = { ["退化"] = 6 } },
        { proposal = "退化出", lengths = { ["退化"] = 6 } },
    }
    check("divergent proposal outside last 3 does not poison prefix",
          t.common_history_prefix(history) == "退化")
    check("stability judged on last 3 entries only",
          t.stable_history_raw_length(history, "退化") == 6)
end

-- 端到端：模拟连续打字（终态置信源），第 3 个一致提案触发提前上屏。
-- >4 键门槛下提案史从第 5 键起记录，第 7 键集齐 3 连续；提案 "整句"
-- 边界 4，存活 3 键全提交（余码 0，不 push）。
do
    proc._test.reset()
    t.set_engine_module({
        native_ready = function() return true end,
        decode_with_early = function(raw)
            return {
                truncated = false, early_truncated = false, uses_incomplete = false,
                items = {
                    { text = "整句输入", confidence = math.log(0.999),
                      pathmap = "6:4,12:8" },
                },
                early = {},
            }
        end,
    })
    local env, pushed, commits, context = make_env(
        { sentence = true, early_commit = true }, "")
    for _, key in ipairs({ "x", "h", "f", "g", "j", "y", "j" }) do
        proc.processor.func(make_key(key), env)
    end
    check("early commit fires on third consecutive proposal",
          commits[1] == "整句")
    -- 全串 7 键、稳定边界 4：余码 jyj 回填输入。
    check("remaining raw pushed back", context.input == "jyj")
end

-- 提前上屏关：只接管字母，不提交。
do
    proc._test.reset()
    t.set_engine_module({
        native_ready = function() return true end,
        decode_with_early = function(raw)
            return {
                truncated = false, uses_incomplete = false,
                items = {
                    { text = "整句输入", confidence = math.log(0.999),
                      pathmap = "6:4,12:8" } },
                early = {},
            }
        end,
    })
    local env, _, commits = make_env({ sentence = true, early_commit = false }, "")
    for _, key in ipairs({ "x", "h", "f", "g", "j", "y", "j" }) do
        proc.processor.func(make_key(key), env)
    end
    check("early_commit off never commits", #commits == 0)
end

-- 截断 + 可见共识：退用可见行前缀质量提案，长输入仍可触发提交。
do
    proc._test.reset()
    t.set_engine_module({
        native_ready = function() return true end,
        decode_with_early = function(raw)
            return {
                truncated = true, early_truncated = true,
                visible_consensus = true, consensus_complete = true,
                consensus_text_bytes = 0, consensus_raw_length = 0,
                items = {
                    { text = "不知首领", confidence = math.log(0.90),
                      pathmap = "3:2,6:4,9:6,12:8" },
                },
                early = {},
            }
        end,
    })
    local env, _, commits = make_env({ sentence = true, early_commit = true }, "")
    -- c=不 b=不? 用 4 键一族模拟：>4 键后每键提案「不知」（质量 0.90<0.995
    -- 拿不到——构造可见质量 0.999 的「不知」行确保过阈值）。
    local stronger = {
        native_ready = function() return true end,
        decode_with_early = function(raw)
            return {
                truncated = true, early_truncated = true,
                visible_consensus = true, consensus_complete = true,
                consensus_text_bytes = 0, consensus_raw_length = 0,
                items = {
                    { text = "不知去向", confidence = math.log(0.999),
                      pathmap = "3:2,6:4,9:6,12:8" },
                },
                early = {},
            }
        end,
    }
    t.set_engine_module(stronger)
    for _, key in ipairs({ "c", "b", "o", "d", "h", "o", "i" }) do
        proc.processor.func(make_key(key), env)
    end
    check("truncated with visible consensus still commits",
          commits[1] == "不知")
    check("tail keeps unconsumed keys", env.engine.context.input == "hoi")
end

proc._test.reset()

if failures > 0 then
    print(("FAILED %d checks"):format(failures))
    os.exit(1)
end
print("all checks passed")
