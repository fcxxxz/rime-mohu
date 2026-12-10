package.path = "./lua/?.lua;" .. package.path

local override = require("mohu_candidate_override")
local subject = override._test

local function candidate(text, cand_type)
    local cand = { text = text, type = cand_type or "phrase", comment = "" }
    function cand:get_genuine()
        return self
    end
    return cand
end

local function texts(entries)
    local result = {}
    for _, entry in ipairs(entries) do
        table.insert(result, entry.cand.text)
    end
    return table.concat(result, ",")
end

local records = {
    A = { hidden = false, rank = 1, tick = 10 },
    B = { hidden = false, rank = 0, tick = 11 },
    C = { hidden = true, rank = -1, tick = 12 },
}
local candidates = {
    candidate("PIN", "pinned"),
    candidate("A"),
    candidate("B"),
    candidate("C"),
    candidate("D"),
}

local normal = subject.order_entries(candidates, records, false)
assert(texts(normal) == "PIN,B,A,D", texts(normal))
assert(normal[2].reordered == true)
assert(normal[4].reordered == false)

local management = subject.order_entries(candidates, records, true)
assert(texts(management) == "PIN,B,A,C,D", texts(management))
assert(management[4].hidden == true)

local capture = subject.order_entries(
    { candidate("加词 zzqa：链接", "mohu_capture_status"), candidate("PIN", "pinned"), candidate("A") },
    records,
    false
)
assert(texts(capture) == "加词 zzqa：链接,PIN,A", texts(capture))

local hidden_pin = subject.order_entries(
    { candidate("PIN", "pinned"), candidate("A") },
    { PIN = { hidden = true, rank = -1, tick = 13 } },
    false
)
assert(texts(hidden_pin) == "A", texts(hidden_pin))

local duplicates = subject.order_entries(
    { candidate("A", "phrase"), candidate("A", "table"), candidate("B") },
    {
        A = { hidden = false, rank = 1, tick = 14 },
        B = { hidden = false, rank = 0, tick = 15 },
    },
    false
)
assert(texts(duplicates) == "B,A", texts(duplicates))

local parsed = subject.parse_record("v=1 h=1 r=3 t=42")
assert(parsed.hidden == true)
assert(parsed.rank == 3)
assert(parsed.tick == 42)
assert(parsed.origin == -1)
local parsed_with_origin = subject.parse_record("v=1 h=0 r=1 o=0 t=43")
assert(parsed_with_origin.origin == 0)
assert(subject.parse_record("v=2 h=1 r=3 t=42") == nil)

local dormant_records = {
    A = { hidden = false, rank = 0, tick = 10 },
    H = { hidden = true, rank = 1, tick = 11 },
    Z = { hidden = false, rank = 2, tick = 12 },
}
local merged = subject.merge_visible_order({ "A", "B" }, dormant_records)
assert(table.concat(merged, ",") == "A,B,H,Z", table.concat(merged, ","))
subject.swap_texts(merged, "A", "B")
assert(table.concat(merged, ",") == "B,A,H,Z", table.concat(merged, ","))

local hidden_first = subject.merge_visible_order(
    { "B", "C" },
    {
        A = { hidden = true, rank = 0, tick = 10 },
        B = { hidden = false, rank = 1, tick = 11 },
    }
)
subject.swap_texts(hidden_first, "B", "C")
assert(table.concat(hidden_first, ",") == "A,C,B", table.concat(hidden_first, ","))

local equal_rank = subject.merge_visible_order(
    { "B", "A", "C" },
    {
        A = { hidden = false, rank = 0, tick = 1 },
        B = { hidden = false, rank = 0, tick = 1 },
    }
)
assert(table.concat(equal_rank, ",") == "B,A,C", table.concat(equal_rank, ","))

assert(subject.record_applies(candidate("A", "phrase")) == true)
assert(subject.record_applies(candidate("A", "user_phrase")) == true)
assert(subject.record_applies(candidate("加词 zzqa：链接", "mohu_capture_status")) == false)
override.mark_user_deleted("x x", "Transient", 2)
assert(override.is_user_deleted("xx", "Transient", 2))
assert(not override.is_user_deleted("xx", "Transient", 3))
local deleted_properties = {}
local deleted_options = {}
local property_context = {
    get_property = function(_, name) return deleted_properties[name] or "" end,
    set_property = function(_, name, value) deleted_properties[name] = value end,
    get_option = function(_, name) return deleted_options[name] or false end,
    set_option = function(_, name, value) deleted_options[name] = value end,
}
override.mark_context_user_deleted(property_context, "y y", "Shared", 4)
assert(override.is_context_user_deleted(property_context, "yy", "Shared", 4))
deleted_properties = {}
assert(override.is_context_user_deleted(property_context, "yy", "Shared", 4))
assert(not override.is_context_user_deleted(property_context, "yy", "Shared", 5))

local phrase_memory = {
    user_entries = {
        { text = "Built", custom_code = "a a", commit_count = 2 },
        { text = "Made", custom_code = "b b", commit_count = 1 },
        { text = "AuxMade", custom_code = "bb;xx cc;yy", commit_count = 1 },
    },
    dict_entries = {
        ["a a"] = { { text = "Built" } },
        ["b b"] = {},
        ["bb;xx cc;yy"] = {},
    },
}
function phrase_memory:user_lookup()
    return true
end
function phrase_memory:iter_user()
    local index = 0
    return function()
        index = index + 1
        return self.user_entries[index]
    end
end
function phrase_memory:dictiter_lookup(code)
    local entries = self.dict_entries[code] or {}
    return {
        iter = function()
            local index = 0
            return function()
                index = index + 1
                return entries[index]
            end
        end,
    }
end
phrase_memory.update_calls = {}
function phrase_memory:update_userdict(entry, commits, prefix)
    table.insert(self.update_calls, { entry.text, entry.custom_code, commits, prefix })
    return true
end

assert(subject.is_user_created(phrase_memory, candidate("Made", "user_phrase"), "bb"))
assert(subject.is_user_created(phrase_memory, candidate("AuxMade", "user_phrase"), "bbcc"))
assert(not subject.is_user_created(phrase_memory, candidate("Built", "user_phrase"), "aa"))
-- native/普通候选不再有 user_phrase 类型门：能按 (码, 词) 命中 userdb
-- 自造词条即可（含输入侧带辅码的前缀匹配）。
assert(subject.is_user_created(phrase_memory, candidate("Made", "mohu_zrm"), "bb"))
assert(subject.is_user_created(phrase_memory, candidate("AuxMade", "mohu_zrm"), "bbccdd"))

local fresh_user_phrase = candidate("Fresh", "user_phrase")
fresh_user_phrase.entry = { text = "Fresh", custom_code = "c c" }
local pending_memory = {
    user_lookup = function() return false end,
    dictiter_lookup = function()
        return { iter = function() return function() return nil end end }
    end,
}
assert(subject.is_user_created(pending_memory, fresh_user_phrase, "cc"))

local function deletion_context(selected, management)
    local segment = {
        _start = 0,
        _end = 2,
        selected_index = 0,
        menu = {
            prepare = function() return 0 end,
            get_candidate_at = function() return nil end,
        },
        get_selected_candidate = function()
            return selected
        end,
    }
    local context = {
        input = "bb",
        delete_count = 0,
        refresh_count = 0,
    }
    context.composition = {
        empty = function() return false end,
        back = function() return segment end,
    }
    function context:get_option()
        return management == true
    end
    function context:delete_current_selection()
        self.delete_count = self.delete_count + 1
        return true
    end
    function context:refresh_non_confirmed_composition()
        self.refresh_count = self.refresh_count + 1
    end
    return context, segment
end

local permanent_hidden_calls = {}
local permanent_context, permanent_segment = deletion_context(candidate("Made", "user_phrase"))
local permanent_env = {
    override_store = {
        query = function()
            return { Made = { hidden = true, rank = -1, tick = 1 } }
        end,
        set_hidden = function(_, code, text, value)
            table.insert(permanent_hidden_calls, { code, text, value })
            return true
        end,
        set_user_deleted = function(_, code, text, commit_count)
            table.insert(permanent_hidden_calls, { code, text, commit_count })
            return true
        end,
    },
    override_memory = phrase_memory,
    override_management_option = "candidate_override_management",
    override_max_candidates = 50,
}
-- 第一按：清空学习权重（Made 提交计数 1），词条保留、不隐藏。
local first_result = subject.delete_or_restore(permanent_context, permanent_segment, "bb", permanent_env)
assert(first_result == 1)
assert(permanent_context.delete_count == 0)
assert(#permanent_hidden_calls == 0)
assert(#phrase_memory.update_calls == 1)
assert(phrase_memory.update_calls[1][1] == "Made" and phrase_memory.update_calls[1][3] == -1)
assert(permanent_env.override_weight_cleared ~= nil)
assert(permanent_env.override_weight_cleared.text == "Made")
-- 两秒内第二按：永久删除（隐藏记录清理 + 删除标记 + userdb 扣减）。
-- 不调用 delete_current_selection（会连带反学习同码顶上的内置词）。
-- user_phrase 类型不补写隐藏记录（smart 自造词靠墓碑拦截，不堵复活路）。
local second_result = subject.delete_or_restore(permanent_context, permanent_segment, "bb", permanent_env)
assert(second_result == 1)
assert(permanent_context.delete_count == 0, "must not call delete_current_selection")
-- permanent_hidden_calls: [1]=was_hidden 清理(false), [2]=删除标记(d=1)
assert(#permanent_hidden_calls == 2, "#permanent_hidden_calls=" .. #permanent_hidden_calls)
assert(permanent_hidden_calls[1][3] == false, "first must clear was_hidden")
assert(permanent_hidden_calls[2][1] == "bb" and permanent_hidden_calls[2][3] == 1,
    "second must be set_user_deleted")
assert(#phrase_memory.update_calls == 2)
assert(phrase_memory.update_calls[2][1] == "Made" and phrase_memory.update_calls[2][3] == -1)
assert(permanent_env.override_weight_cleared == nil)

-- native 候选（类型 mohu_zrm，个人词层在引擎内）+ 带辅码的存储码：
-- 两段式删除同样生效，这正是 budelc→不得聊 场景的回归线。
local native_memory = {
    user_entries = {
        { text = "不得聊", custom_code = "bu;cb de;wf lc;qb", commit_count = 3 },
    },
    dict_entries = {},
}
function native_memory:user_lookup()
    return true
end
function native_memory:iter_user()
    local index = 0
    return function()
        index = index + 1
        return self.user_entries[index]
    end
end
function native_memory:dictiter_lookup(code)
    local entries = self.dict_entries[code] or {}
    return {
        iter = function()
            local index = 0
            return function()
                index = index + 1
                return entries[index]
            end
        end,
    }
end
native_memory.update_calls = {}
function native_memory:update_userdict(entry, commits, prefix)
    table.insert(self.update_calls, { entry.text, entry.custom_code, commits, prefix })
    return true
end
local native_delete_calls = {}
local native_context, native_segment = deletion_context(candidate("不得聊", "mohu_zrm"))
local native_env = {
    override_store = {
        query = function()
            return {}
        end,
        set_user_deleted = function(_, code, text, commit_count)
            table.insert(native_delete_calls, { code, text, commit_count })
            return true
        end,
        set_hidden = function()
            return true
        end,
    },
    override_memory = native_memory,
    override_management_option = "candidate_override_management",
    override_max_candidates = 50,
}
local native_first = subject.delete_or_restore(native_context, native_segment, "budelc", native_env)
assert(native_first == 1)
assert(native_context.delete_count == 0)
assert(#native_memory.update_calls == 1 and native_memory.update_calls[1][3] == -3)
assert(native_env.override_weight_cleared ~= nil)
assert(native_env.override_weight_cleared.entry_code == "budelc")
local native_second = subject.delete_or_restore(native_context, native_segment, "budelc", native_env)
assert(native_second == 1)
assert(native_context.delete_count == 0, "must not call delete_current_selection")
assert(#native_delete_calls == 1 and native_delete_calls[1][1] == "budelc"
    and native_delete_calls[1][3] == 3)
assert(#native_memory.update_calls == 2 and native_memory.update_calls[2][3] == -1)
assert(native_env.override_weight_cleared == nil)

-- 反学习恰好一次：第一按按提交计数扣减用户层 trigram 并刷新个人词层，
-- armed 第二按不得重复扣减（修复前两按各扣一次，2× 过度扣减）。
local forget_calls = {}
local personal_refreshes = 0
package.loaded["mohu_tiger_sentence"] = {
    forget_user_model_text = function(text, count)
        if type(text) == "string" and type(count) == "number" and count >= 1 then
            forget_calls[#forget_calls + 1] = { text, count }
        end
        return true
    end,
    refresh_personal_now = function()
        personal_refreshes = personal_refreshes + 1
    end,
}
local once_memory = {
    user_entries = {
        { text = "统一个", custom_code = "ts yi ge", commit_count = 6 },
    },
    dict_entries = {},
}
function once_memory:user_lookup()
    return true
end
function once_memory:iter_user()
    local index = 0
    return function()
        index = index + 1
        return self.user_entries[index]
    end
end
function once_memory:dictiter_lookup(code)
    local entries = self.dict_entries[code] or {}
    return {
        iter = function()
            local index = 0
            return function()
                index = index + 1
                return entries[index]
            end
        end,
    }
end
function once_memory:update_userdict()
    return true
end
local once_context, once_segment = deletion_context(candidate("统一个", "mohu_zrm"))
local once_env = {
    override_store = {
        query = function()
            return {}
        end,
        set_user_deleted = function()
            return true
        end,
        set_hidden = function()
            return true
        end,
    },
    override_memory = once_memory,
    override_management_option = "candidate_override_management",
    override_max_candidates = 50,
}
assert(subject.delete_or_restore(once_context, once_segment, "tsyige", once_env) == 1)
assert(#forget_calls == 1 and forget_calls[1][1] == "统一个" and forget_calls[1][2] == 6,
    "the first press must reverse-learn exactly once at the commit count")
assert(subject.delete_or_restore(once_context, once_segment, "tsyige", once_env) == 1)
assert(#forget_calls == 1,
    "the armed second press must not subtract the trigram counts again")
assert(personal_refreshes >= 2,
    "both presses must refresh the native personal layer")
package.loaded["mohu_tiger_sentence"] = nil

local builtin_hidden_calls = {}
local builtin_context, builtin_segment = deletion_context(candidate("Built", "user_phrase"))
local builtin_env = {
    override_store = {
        query = function()
            return {}
        end,
        set_hidden = function(_, code, text, value)
            table.insert(builtin_hidden_calls, { code, text, value })
            return true
        end,
    },
    override_memory = phrase_memory,
    override_management_option = "candidate_override_management",
    override_max_candidates = 50,
}
-- 无 userdb 词条的隐藏同样两段式（2026-09-20 统一）：第一按只进入
-- 待隐藏状态，不写记录。
local builtin_first = subject.delete_or_restore(builtin_context, builtin_segment, "aa", builtin_env)
assert(builtin_first == 1)
assert(builtin_context.delete_count == 0)
assert(#builtin_hidden_calls == 0, "first press must arm, not hide")
assert(builtin_env.override_weight_cleared ~= nil
    and builtin_env.override_weight_cleared.action == "hide")
-- 两秒内第二按：执行隐藏。
local builtin_second = subject.delete_or_restore(builtin_context, builtin_segment, "aa", builtin_env)
assert(builtin_second == 1)
assert(builtin_context.delete_count == 0)
assert(#builtin_hidden_calls == 1 and builtin_hidden_calls[1][3] == true)
assert(builtin_env.override_weight_cleared == nil)

-- pin 库词条（置顶/万灵药/自由加词）不在 userdb：Shift+Delete 直接触发
-- 去 pin，不再掉进兜底隐藏分支写遮挡记录。
local pin_memory = {
    user_lookup = function() return false end,
    dictiter_lookup = function()
        return { iter = function() return function() return nil end end }
    end,
}
local pin_store_calls = {}
local pin_context, pin_segment = deletion_context(candidate("3D打印机", "pinned"))
local pin_env = {
    override_store = {
        query = function()
            return {}
        end,
        set_hidden = function(_, code, text, value)
            table.insert(pin_store_calls, { "hidden", code, text, value })
            return true
        end,
    },
    override_pin_store = {
        remove = function(code, text)
            table.insert(pin_store_calls, { "remove", code, text })
            return true
        end,
        query_and_unpack_as_list = function(code)
            return { { code = code, phrase = "3D打印机", source = "freestyle" } }
        end,
    },
    override_memory = pin_memory,
    override_management_option = "candidate_override_management",
    override_max_candidates = 50,
    override_pin_indicator = "📌",
}
assert(subject.delete_or_restore(pin_context, pin_segment, "sdd", pin_env) == 1)
assert(pin_context.refresh_count == 1)
assert(pin_context.delete_count == 0)
assert(#pin_store_calls == 1 and pin_store_calls[1][1] == "remove"
    and pin_store_calls[1][2] == "sdd" and pin_store_calls[1][3] == "3D打印机",
    "pin candidates must be removed from the pin store, not hidden")

-- 被 ShadowCandidate 之类包装的 pin 真身同样按去 pin 处理。
local wrapped_pin = {
    text = "3D打印机",
    type = "mohu_hidden",
    comment = "📌 已包装",
    get_genuine = function()
        return candidate("3D打印机", "pinned")
    end,
}
assert(subject.is_pin_candidate(wrapped_pin, "📌") == true)
assert(subject.is_pin_candidate(candidate("普通词", "phrase"), "📌") == false)

-- 管理模式下已隐藏的 pin 词仍优先恢复，不被去 pin 抢先。
local pin_mgmt_calls = {}
local pin_mgmt_context, pin_mgmt_segment = deletion_context(candidate("PIN", "pinned"), true)
assert(subject.delete_or_restore(pin_mgmt_context, pin_mgmt_segment, "sdd", {
    override_store = {
        query = function()
            return { PIN = { hidden = true, rank = -1, tick = 9 } }
        end,
        set_hidden = function(_, code, text, value)
            table.insert(pin_mgmt_calls, { code, text, value })
            return true
        end,
    },
    override_pin_store = {
        remove = function(code, text)
            table.insert(pin_mgmt_calls, { "remove", code, text })
            return true
        end,
    },
    override_memory = pin_memory,
    override_management_option = "candidate_override_management",
    override_max_candidates = 50,
    override_pin_indicator = "📌",
}) == 1)
assert(#pin_mgmt_calls == 1 and pin_mgmt_calls[1][3] == false,
    "management mode must restore hidden pin words instead of unpinning")

-- pin 库不可用时保持旧行为：隐藏（可经 Ctrl+Shift+M 恢复）——同样
-- 两段式，第二按才写隐藏记录。
local pin_fallback_hidden = {}
local pin_fallback_context, pin_fallback_segment = deletion_context(candidate("3D打印机", "pinned"))
local pin_fallback_env = {
    override_store = {
        query = function()
            return {}
        end,
        set_hidden = function(_, code, text, value)
            table.insert(pin_fallback_hidden, { code, text, value })
            return true
        end,
    },
    override_memory = pin_memory,
    override_management_option = "candidate_override_management",
    override_max_candidates = 50,
}
assert(subject.delete_or_restore(pin_fallback_context, pin_fallback_segment, "sdd", pin_fallback_env) == 1)
assert(#pin_fallback_hidden == 0, "first press must arm, not hide")
assert(subject.delete_or_restore(pin_fallback_context, pin_fallback_segment, "sdd", pin_fallback_env) == 1)
assert(#pin_fallback_hidden == 1 and pin_fallback_hidden[1][3] == true)

local learned_builtin = candidate("Built", "phrase")
local reset_context, reset_segment = deletion_context(learned_builtin)
local update_count_before_reset = #phrase_memory.update_calls
local reset_result = subject.reset_learned_weight(reset_context, reset_segment, "a", {
    override_memory = phrase_memory,
})
assert(reset_result == 1)
assert(reset_context.delete_count == 1)
assert(reset_context.refresh_count == 1, reset_context.refresh_count)
assert(#phrase_memory.update_calls == update_count_before_reset)

local created_context, created_segment = deletion_context(candidate("Made", "user_phrase"))
local created_result = subject.reset_learned_weight(created_context, created_segment, "b", {
    override_memory = phrase_memory,
})
assert(created_result == 1)
assert(created_context.delete_count == 0)
assert(created_context.refresh_count == 0)
assert(#phrase_memory.update_calls == update_count_before_reset)

local query_db = { is_loaded = false }
function query_db:loaded()
    return self.is_loaded
end
function query_db:open()
    self.is_loaded = true
end
function query_db:query()
    return {
        iter = function()
            error("query failed")
        end,
    }
end
function query_db:close()
    self.is_loaded = false
end

local original_level_db = LevelDb
LevelDb = function()
    return query_db
end
local failing_store = subject.acquire_store("mohu_candidate_override_test_query_failure")
assert(failing_store:query("lmjx") == nil)
assert(failing_store:available() == false)
failing_store:release()
LevelDb = original_level_db

local update_db = {
    data = {
        ["lmjx \tA"] = "v=1 h=0 r=0 t=1",
    },
    is_loaded = false,
    update_count = 0,
}
function update_db:loaded()
    return self.is_loaded
end
function update_db:open()
    self.is_loaded = true
end
function update_db:query(prefix)
    local entries = {}
    for key, value in pairs(self.data) do
        if key:sub(1, #prefix) == prefix then
            table.insert(entries, { key, value })
        end
    end
    return {
        iter = function()
            local index = 0
            return function()
                index = index + 1
                local entry = entries[index]
                if entry == nil then return nil end
                return entry[1], entry[2]
            end
        end,
    }
end
function update_db:update(key, value)
    self.update_count = self.update_count + 1
    if self.update_count == 2 then
        return false
    end
    self.data[key] = value
    return true
end
function update_db:close()
    self.is_loaded = false
end

LevelDb = function()
    return update_db
end
local rollback_store = subject.acquire_store("mohu_candidate_override_test_update_failure")
assert(rollback_store:write_order("lmjx", { "B", "A" }) == false)
assert(update_db.data["lmjx \tB"] == "v=1 h=0 r=-1 o=-1 t=0")
assert(update_db.data["lmjx \tA"] == "v=1 h=0 r=0 t=1")
assert(rollback_store:available() == false)
rollback_store:release()
LevelDb = original_level_db

local all_db = {
    data = {
        ["aa \tAlpha"] = "v=1 h=1 r=-1 t=11",
        ["bb \tBeta"] = "v=1 h=0 r=0 t=12",
        ["cc \tCleared"] = "v=1 h=0 r=-1 t=13",
        ["dd \tBroken"] = "not-a-record",
    },
    is_loaded = false,
}
function all_db:loaded()
    return self.is_loaded
end
function all_db:open()
    self.is_loaded = true
end
function all_db:query(prefix)
    local entries = {}
    for key, value in pairs(self.data) do
        if key:sub(1, #prefix) == prefix then
            table.insert(entries, { key, value })
        end
    end
    table.sort(entries, function(a, b) return a[1] < b[1] end)
    return {
        iter = function()
            local index = 0
            return function()
                index = index + 1
                local entry = entries[index]
                if entry == nil then return nil end
                return entry[1], entry[2]
            end
        end,
    }
end
function all_db:update(key, value)
    self.data[key] = value
    return true
end
function all_db:close()
    self.is_loaded = false
end

LevelDb = function()
    return all_db
end
local all_store = subject.acquire_store("mohu_candidate_override_test_all")
local all_records = all_store:list_all()
assert(#all_records == 2, #all_records)
assert(all_records[1].code == "aa" and all_records[1].text == "Alpha")
assert(all_records[2].code == "bb" and all_records[2].rank == 0)
assert(all_store:clear_rank("bb", "Beta") == true)
assert(all_db.data["bb \tBeta"]:find("h=0 r=-1", 1, true))
assert(all_store:set_hidden("aa", "Alpha", false) == true)
assert(all_db.data["aa \tAlpha"]:find("h=0 r=-1", 1, true))
assert(all_store:set_user_deleted("ff", "Transient", 2) == true)
assert(all_store:is_user_deleted("ff", "Transient", 2))
assert(not all_store:is_user_deleted("ff", "Transient", 3))

assert(all_store:write_order("ee", { "B", "A" }, { "A", "B" }) == true)
assert(all_db.data["ee \tA"]:find("r=1 o=0", 1, true))
assert(all_db.data["ee \tB"]:find("r=0 o=1", 1, true))
assert(all_store:write_order("ee", { "A", "B" }, { "B", "A" }) == true)
assert(all_db.data["ee \tA"]:find("r=-1 o=-1", 1, true))
assert(all_db.data["ee \tB"]:find("r=-1 o=-1", 1, true))
all_store:release()
LevelDb = original_level_db

-- strip_commit_tail
assert(subject.strip_commit_tail("连接") == "连接", subject.strip_commit_tail("连接"))
assert(subject.strip_commit_tail("连接。") == "连接", subject.strip_commit_tail("连接。"))
assert(subject.strip_commit_tail("连接，") == "连接", subject.strip_commit_tail("连接，"))
assert(subject.strip_commit_tail("你好！") == "你好", subject.strip_commit_tail("你好！"))
assert(subject.strip_commit_tail("") == "", "empty")
assert(subject.strip_commit_tail("。") == "", "lone punct")
assert(subject.strip_commit_tail("连接…—") == "连接", subject.strip_commit_tail("连接…—"))

-- unhide_text：只清 h=1 的隐藏记录，h=0 的不动
local unhide_db_data = {
    ["aa \tAlpha"] = "v=1 h=1 r=-1 o=-1 t=100",
    ["bb \tAlpha"] = "v=1 h=1 r=-1 o=-1 t=101",  -- 同词不同码
    ["cc \tBeta"]  = "v=1 h=0 r=-1 o=-1 t=102",  -- h=0，不应被动
}
local unhide_db = {
    is_loaded = false,
    updates = {},
}
function unhide_db:loaded() return self.is_loaded end
function unhide_db:open() self.is_loaded = true end
function unhide_db:close() self.is_loaded = false end
function unhide_db:query(prefix)
    local entries = {}
    for key, value in pairs(unhide_db_data) do
        if key:sub(1, #prefix) == prefix then
            table.insert(entries, { key, value })
        end
    end
    table.sort(entries, function(a, b) return a[1] < b[1] end)
    return {
        iter = function()
            local index = 0
            return function()
                index = index + 1
                local e = entries[index]
                if e == nil then return nil end
                return e[1], e[2]
            end
        end,
    }
end
function unhide_db:update(key, value)
    unhide_db_data[key] = value
    table.insert(self.updates, key)
    return true
end
LevelDb = function() return unhide_db end
local unhide_store = subject.acquire_store("unhide_test")
local released = subject.unhide_text(unhide_store, "Alpha")
assert(released == 2, "both Alpha records should be released, got " .. released)
assert(unhide_db_data["aa \tAlpha"]:find("h=0", 1, true), "aa Alpha must be unhidden")
assert(unhide_db_data["bb \tAlpha"]:find("h=0", 1, true), "bb Alpha must be unhidden")
assert(unhide_db_data["cc \tBeta"]:find("h=0", 1, true), "cc Beta must stay h=0")
assert(#unhide_db.updates == 2, "only 2 updates expected")
-- 不匹配的词不动
local released2 = subject.unhide_text(unhide_store, "Gamma")
assert(released2 == 0, "no records for Gamma")
unhide_store:release()
LevelDb = original_level_db

-- release_hidden_on_commit：从 context 拿提交文本、剥标点、调 unhide_text
local commit_unhide_data = {
    ["xx \t链接"] = "v=1 h=1 r=-1 o=-1 t=50",
}
local commit_unhide_db = {
    is_loaded = false,
}
function commit_unhide_db:loaded() return self.is_loaded end
function commit_unhide_db:open() self.is_loaded = true end
function commit_unhide_db:close() self.is_loaded = false end
function commit_unhide_db:query(prefix)
    local entries = {}
    for key, value in pairs(commit_unhide_data) do
        if key:sub(1, #prefix) == prefix then
            table.insert(entries, { key, value })
        end
    end
    return {
        iter = function()
            local index = 0
            return function()
                index = index + 1
                local e = entries[index]
                if e == nil then return nil end
                return e[1], e[2]
            end
        end,
    }
end
function commit_unhide_db:update(key, value)
    commit_unhide_data[key] = value
    return true
end
LevelDb = function() return commit_unhide_db end
local commit_store = subject.acquire_store("commit_unhide_test")
-- 上屏"链接。"→剥标点→"链接"→命中隐藏记录
local commit_ctx = {
    get_commit_text = function() return "链接。" end,
}
local n = subject.release_hidden_on_commit(commit_ctx, { override_store = commit_store })
assert(n == 1, "release_hidden_on_commit should release 1 record, got " .. n)
assert(commit_unhide_data["xx \t链接"]:find("h=0", 1, true), "链接 must be unhidden")
-- 上屏不匹配的词不放行
local commit_ctx2 = {
    get_commit_text = function() return "连接" end,
}
local n2 = subject.release_hidden_on_commit(commit_ctx2, { override_store = commit_store })
assert(n2 == 0, "no match for 连接")
-- store 为 nil 不崩溃
local n3 = subject.release_hidden_on_commit(commit_ctx, { override_store = nil })
assert(n3 == 0, "nil store must return 0")
commit_store:release()
LevelDb = original_level_db

-- 回归：processor.init 注册的提交钩子必须真能调到 release_hidden_on_commit。
-- 2026-12-10 实测：把它定义在 init 之后时，钩子处解析成未定义的全局，真机
-- 一上屏就报 "attempt to call a nil value"，自动放行整条失效；而直接调导出
-- 函数的用例照样全绿。
local hook_data = { ["lmjx \t链接"] = "v=1 h=1 r=-1 o=-1 t=60" }
local hook_db = { is_loaded = false }
function hook_db:loaded() return self.is_loaded end
function hook_db:open() self.is_loaded = true end
function hook_db:close() self.is_loaded = false end
function hook_db:query(prefix)
    local entries = {}
    for key, value in pairs(hook_data) do
        if key:sub(1, #prefix) == prefix then
            table.insert(entries, { key, value })
        end
    end
    return {
        iter = function()
            local index = 0
            return function()
                index = index + 1
                local e = entries[index]
                if e == nil then return nil end
                return e[1], e[2]
            end
        end,
    }
end
function hook_db:update(key, value)
    hook_data[key] = value
    return true
end
LevelDb = function() return hook_db end
local hook_env
hook_env = {
    engine = {
        schema = {
            config = {
                get_bool = function() return true end,
                get_int = function() return nil end,
                get_string = function(_, path)
                    if path == "mohu/candidate_override/db_name" then
                        return "commit_hook_test"
                    end
                    return nil
                end,
            },
        },
        context = {
            commit_notifier = {
                connect = function(_, func)
                    hook_env.commit_hook = func
                    return { disconnect = function() end }
                end,
            },
            update_notifier = {
                connect = function() return { disconnect = function() end } end,
            },
        },
    },
}
override.override_processor.init(hook_env)
assert(type(hook_env.commit_hook) == "function", "init must register the commit hook")
hook_env.commit_hook({
    get_commit_text = function() return "链接" end,
    get_option = function() return false end,
    set_option = function() end,
})
assert(hook_data["lmjx \t链接"]:find("h=0", 1, true), "commit hook must release the hidden word")
override.override_processor.fini(hook_env)
LevelDb = original_level_db

local function key(repr, keycode, shifted)
    return {
        keycode = keycode or 0,
        repr = function() return repr end,
        ctrl = function() return true end,
        shift = function() return shifted or false end,
    }
end

assert(subject.reorder_direction(key("Control+minus", 0x2d)) == -1)
assert(subject.reorder_direction(key("Control+equal", 0x3d)) == 1)
assert(subject.reorder_direction(key("Control+plus", 0x2b)) == 1)
assert(subject.reorder_direction(key("Shift+Control+plus", 0x2b, true)) == 1)
assert(subject.reorder_direction(key("Control+KP_Subtract", 0xffad)) == -1)
assert(subject.reorder_direction(key("Control+KP_Add", 0xffab)) == 1)
assert(subject.reorder_direction(key("Control+Up", 0xff52)) == nil)
assert(subject.reorder_direction(key("Control+Left", 0xff51)) == nil)
assert(subject.reorder_direction(key("Control+Down", 0xff54)) == nil)
assert(subject.reorder_direction(key("Control+Right", 0xff53)) == nil)
assert(subject.reorder_direction(key("Control+Alt+Up", 0xff52)) == nil)

print("candidate override logic: ok")
