-- tiger_progress_hint 单元测试：空窗进度兜底的门控。
package.path = "./lua/?.lua;" .. package.path

local hint = dofile("lua/tiger_progress_hint.lua")
local t = hint._test

-- librime-lua 环境全局（普通 lua 下打桩）。
Candidate = function(type_, start, finish, text, comment)
    return { type = type_, start = start, _end = finish,
             text = text, comment = comment, preedit = nil }
end

local failures = 0
local function check(name, ok)
    if ok then
        print("ok - " .. name)
    else
        failures = failures + 1
        print("FAIL - " .. name)
    end
end

local function make_env(input)
    local segment = { start = 0, _end = #(input or "") }
    return {
        engine = {
            schema = { config = {} },
            context = {
                input = input or "",
                get_option = function() return true end,
                composition = { back = function() return segment end },
            },
        },
    }
end

local function make_translation(cands)
    local index = 0
    return {
        iter = function()
            return function()
                index = index + 1
                return cands[index]
            end
        end,
    }
end

local function run_filter(input, cands)
    local yielded = {}
    local translation = make_translation(cands)
    yield = function(cand) yielded[#yielded + 1] = cand end
    hint.filter.func(translation, make_env(input))
    yield = nil
    return yielded
end

t.reset()

-- 非空窗：原样透传，不调引擎。
do
    local out = run_filter("shs", { { text = "说" } })
    check("non-empty window passes through", #out == 1 and out[1].text == "说")
end

-- 非字母/超长输入：透传不缓存（此处空表＝透传空）。
do
    local out = run_filter("`ho", { { text = "火" } })
    check("prefixed input passes through", #out == 1 and out[1].text == "火")
end
do
    local out = run_filter("shsa", {})
    check("4-key empty window asks engine (none here → stays empty)", #out == 0)
end

-- 空窗 + 引擎就绪：先联想预判（raw+字母终态），再进度候选。
do
    t.set_engine_module({
        native_ready = function() return true end,
        decode_with_early = function(raw)
            if raw == "shs" then
                return {
                    truncated = false, early_truncated = false,
                    early = {
                        { text = "说", segmented = "sh",
                          raw_lengths = { [3] = 2 } },
                        { text = "说", segmented = "sh",
                          raw_lengths = { [3] = 2 } },  -- 重复文本应去重
                        { text = "驶", segmented = "sh",
                          raw_lengths = { [3] = 2 } },
                    },
                    items = {},
                }
            end
            -- 预判探针：仅两个后继字母有终态
            if raw == "shsa" then
                return { truncated = false, early = {},
                    items = { { text = "说话", segmented = "sh sa", confidence = -5 } } }
            end
            if raw == "shsm" then
                return { truncated = false, early = {},
                    items = { { text = "说出", segmented = "sh sm", confidence = -7 } } }
            end
            return { truncated = false, early = {}, items = {} }
        end,
    })
    local out = run_filter("shs", {})
    check("predictions precede progress candidates",
          #out == 4 and out[1].text == "说话" and out[2].text == "说出"
          and out[3].text == "说" and out[4].text == "驶")
    check("preedit stays the real input (never the predicted code)",
          out[1].preedit == "shs" and out[3].preedit == "shs")
    check("prediction comment hints the saved key, progress uses ellipsis",
          out[1].comment == "+a" and out[2].comment == "+m"
          and out[3].comment == "…")
    check("progress span covers only consumed keys (tail stays editable)",
          out[3].start == 0 and out[3]._end == 2)
end

-- 截断的 early 行不补（beam 不完整时宁空勿误）。
do
    t.set_engine_module({
        native_ready = function() return true end,
        decode_with_early = function()
            return { truncated = true, early = {
                { text = "说", segmented = "sh" } } }
        end,
    })
    local out = run_filter("shs", {})
    check("truncated early rows suppressed", #out == 0)
end

-- 引擎不可用：空窗不介入（与上游行为一致）。
do
    t.set_engine_module({ native_ready = function() return false end })
    local out = run_filter("shs", {})
    check("offline engine keeps window empty", #out == 0)
end

t.reset()

if failures > 0 then
    print(("FAILED %d checks"):format(failures))
    os.exit(1)
end
print("all checks passed")
