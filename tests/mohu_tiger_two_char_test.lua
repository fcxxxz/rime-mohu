package.path = "./tiger_sentence_native/?.lua;./lua/?.lua;" .. package.path

-- 两字候选放行测试：带辅码的两音节输入（>4 键）应输出原生两字候选，
-- 没有个人词的裸双拼四键输入仍交给 smart 通道；已有个人词时允许
-- native 只补出个人候选，覆盖通过带辅码学习后裸双拼找不到词的路径；
-- native 候选上屏时按 preedit 分段码重建裸双拼写入用户词库。

local root = "/tmp/mohu-tiger-two-char-test"
os.execute("rm -rf " .. root)
os.execute("mkdir -p " .. root .. "/mohu/config")

rime_api = { get_user_data_dir = function() return root end }
log = { error = function() end }

local yielded = {}
Candidate = function(kind, start_pos, end_pos, text, comment)
  return { type = kind, start = start_pos, _end = end_pos, text = text, comment = comment }
end
yield = function(candidate) yielded[#yielded + 1] = candidate end

-- 杨娇/样娇/杨姣（两字）+ 一条单字与一条三字句；单字仍须被过滤。
local decode_output = table.concat({
  "0 0 0 0 4 0",
  "杨娇\tyhea jcbt\t-13.37\t-13.37\t1\t0:0,3:4,6:8",
  "杨姣\tyhea jcbt\t-20.00\t-20.00\t3\t0:0,3:4,6:8",
  "样娇\tyhea jcbt\t-20.71\t-20.71\t3\t0:0,3:4,6:8",
  "杨\tyheao\t-21.00\t-21.00\t1\t0:0,3:5",
  "",
}, "\n")

local personal_decode_output = table.concat({
  "0 0 0 0 1 0",
  "杨娇\tyh jcbt\t-13.37\t-13.37\t1\t0:0,3:4,6:8\t1",
  "",
}, "\n")

local function notifier()
  return {
    connections = {},
    connect = function(self, callback)
      local connection = { callback = callback, disconnected = false }
      function connection:disconnect() self.disconnected = true end
      self.connections[#self.connections + 1] = connection
      return connection
    end,
  }
end

-- Memory/DictEntry/ReverseLookup 桩：记录 update_userdict 写入，扫描路径安静跳过。
local userdb_writes = {}
local personal_adjusts = {}
local personal_code_present = false
Memory = function()
  return {
    update_userdict = function(_, entry, commits, prefix)
      userdb_writes[#userdb_writes + 1] =
        { text = entry.text, code = entry.custom_code, commits = commits, prefix = prefix }
      return true
    end,
    user_lookup = function() return false end,
    dictiter_lookup = function() return nil end,
    disconnect = function() end,
  }
end
DictEntry = function()
  return { text = "", custom_code = "" }
end
ReverseLookup = function()
  return {
    lookup = function(_, text)
      return ({ ["杨"] = "yh;ea", ["娇"] = "jc;bt", ["样"] = "yh;eg",
                ["姣"] = "jc;bt", ["简"] = "jm;ra", ["快"] = "ky;hn",
                ["符"] = "fu;rj" })[text] or ""
    end,
  }
end

local function make_env(config)
  local ctx = {
    input = "",
    properties = {},
    options = {},
    commit_notifier = notifier(),
    update_notifier = notifier(),
    _commit_text = "",
    composition = nil,
  }
  function ctx:get_commit_text() return self._commit_text end
  local engine = {
    context = ctx,
    schema = {
      config = {
        get_string = function(_, key) return config[key] end,
        get_int = function() return nil end,
      },
    },
  }
  return { engine = engine }, ctx
end

local function fresh()
  package.preload["mohu_tiger_reranker"] = function()
    return { init = function() end, fini = function() end, rerank = function() return nil end }
  end
  package.loadlib = function()
    return function()
      return {
        create = function() return 7 end,
        free = function() end,
        decode = function(_, raw)
          if raw == "yhjc" then return personal_decode_output, 0.1 end
          return decode_output, 0.1
        end,
        has_personal_code = function(_, code)
          return personal_code_present and code == "yhjc"
        end,
        adjust_personal = function(_, code, text, delta)
          personal_adjusts[#personal_adjusts + 1] = { code = code, text = text, delta = delta }
          if code == "yhjc" then personal_code_present = true end
          return 1
        end,
      }
    end
  end
  return dofile("tiger_sentence_native/mohu_tiger_sentence.lua")
end

local native = fresh()
local env, ctx = make_env({})
native.translator.init(env)

local function translate(raw)
  ctx.input = raw
  yielded = {}
  local segment = {
    start = 0,
    _end = #raw,
    has_tag = function(_, tag) return tag == "abc" end,
  }
  native.translator.func(raw, segment, env)
  return yielded
end

-- 带辅码的两音节输入：两字候选按原生顺序输出，杨娇居首；单字仍被过滤。
local candidates = translate("yheajcbt")
assert(#candidates == 3, "two-character finals must be yielded, single chars filtered")
assert(candidates[1].text == "杨娇" and candidates[2].text == "杨姣" and
  candidates[3].text == "样娇", "two-character candidates keep native order")
assert(candidates[1].quality == 50, "native candidates keep initial_quality")

-- 同样带辅码（首字一位辅码）的输入同样放行。
candidates = translate("yhejcb")
assert(#candidates == 3 and candidates[1].text == "杨娇",
  "partial-aux two-syllable input must also yield two-character candidates")

-- 尚未学习的裸双拼四键：不参与，交给 smart 通道。
candidates = translate("yhjc")
assert(#candidates == 0, "unlearned bare four-key input must stay with the smart translator")

-- native 候选上屏：按 preedit 每字一段重建裸双拼写入用户词库。
local committed = {
  type = "mohu_zrm",
  text = "杨娇",
  preedit = "yh jcbt",
}
ctx.composition = {
  toSegmentation = function()
    return {
      get_segments = function()
        return {
          { get_selected_candidate = function() return committed end },
        }
      end,
    }
  end,
}
ctx._commit_text = "杨娇"
for _, connection in ipairs(ctx.commit_notifier.connections) do
  if not connection.disconnected then connection.callback(ctx) end
end
assert(#userdb_writes == 1, "the native commit must write exactly one userdb entry")
assert(userdb_writes[1].text == "杨娇" and userdb_writes[1].code == "yh;ea jc;bt ",
  "the userdb key must use trailing-space syllabary codes from reverse lookup")
assert(userdb_writes[1].commits == 1 and userdb_writes[1].prefix == "",
  "automatic learning uses one commit and no new-entry prefix")
assert(#personal_adjusts == 1 and personal_adjusts[1].code == "yhjc" and
  personal_adjusts[1].text == "杨娇" and personal_adjusts[1].delta == 1,
  "native commit must update the native personal edge immediately")

candidates = translate("yhjc")
assert(#candidates == 1 and candidates[1].text == "杨娇",
  "bare four-key input must expose an existing native personal word")

-- Filters may wrap a native candidate in ShadowCandidate before commit.
-- The genuine native candidate must still be learned, including three-character words.
userdb_writes = {}
committed = {
  type = "mohu_reordered",
  text = "简快符",
  preedit = "jmr ky fu",
  get_genuine = function(self)
    return { type = "mohu_zrm", text = self.text, preedit = self.preedit }
  end,
}
ctx.composition = {
  toSegmentation = function()
    return {
      get_segments = function()
        return {
          { get_selected_candidate = function() return committed end },
        }
      end,
    }
  end,
}
ctx._commit_text = "简快符"
for _, connection in ipairs(ctx.commit_notifier.connections) do
  if not connection.disconnected then connection.callback(ctx) end
end
assert(#userdb_writes == 1 and userdb_writes[1].text == "简快符" and
  userdb_writes[1].code == "jm;ra ky;hn fu;rj ",
  "wrapped native three-character candidates must be learned")

-- A smart/user phrase is already persisted by Rime; it only needs an
-- immediate native-edge delta and must not be written to userdb twice.
userdb_writes = {}
personal_adjusts = {}
committed = { type = "user_phrase", text = "用户", preedit = "yh jc" }
ctx.composition = {
  toSegmentation = function()
    return {
      get_segments = function()
        return {
          { get_selected_candidate = function() return committed end },
        }
      end,
    }
  end,
}
ctx._commit_text = "用户"
for _, connection in ipairs(ctx.commit_notifier.connections) do
  if not connection.disconnected then connection.callback(ctx) end
end
assert(#userdb_writes == 0 and #personal_adjusts == 1 and
  personal_adjusts[1].code == "yhjc" and personal_adjusts[1].text == "用户",
  "smart user phrases must update native immediately without a duplicate userdb write")

-- 非 native 候选与超长句（音节数超上限）不写库。
userdb_writes = {}
committed = { type = "sentence", text = "样娇", preedit = "yh jcbt" }
for _, connection in ipairs(ctx.commit_notifier.connections) do
  if not connection.disconnected then connection.callback(ctx) end
end
committed = {
  type = "mohu_zrm",
  text = "一二三四五六七八九十一",
  preedit = "aa bb cc dd ee ff gg hh ii jj kk",
}
for _, connection in ipairs(ctx.commit_notifier.connections) do
  if not connection.disconnected then connection.callback(ctx) end
end
assert(#userdb_writes == 0,
  "foreign candidates and over-limit sentences must not touch the userdb")

-- 学过之后，带辅码形态回打也必须能命中个人词（engine 侧辅码词 trie
-- 命中后走正常解码路径输出 personal=1 候选，Lua 桥不因 personal_only
-- 或裸码守卫过滤辅码输入）。mock 的 decode 对辅码形态返回同一条
-- personal 候选。
local aux_decode_output = table.concat({
  "0 0 0 0 1 0",
  "杨娇\tyhe jcbt\t-13.37\t-13.37\t1\t0:0,3:5,6:9\t1",
  "",
}, "\n")

candidates = translate("yhejcb")
assert(#candidates >= 1 and candidates[1].text == "杨娇",
  "aux-code input after learning must yield the personal word first")

native.translator.fini(env)
print("Mohu two-char candidate tests passed")
