-- What the synergy map asks Path of Building (synergy.py), on top of engine.lua: what a skill is, which stat lines it asks for, which supports
-- fit it, and what several changes are worth together.
local H = ...
local build, config, groups = H.build, H.config, H.groups
local json = require("dkjson")
local T = {}

local function env() return build.calcsTab.mainEnv end
local function names(t, of) local r = {} for k, id in pairs(of) do if t and t[id] then r[#r + 1] = k end end table.sort(r) return r end
local function first(name) local i = H.groupOf(name) if not i then error("the character has no skill called " .. tostring(name)) end return i end
-- Damage a second, and how much of it only comes over time. That part needs an enemy that lives long enough.
local function split(o)
	local all, n = H.damage(o), math.max(o.ActiveMinionLimit or 1, 1)
	return all, math.min((o.TotalDotDPS or 0) + (o.Minion and o.Minion.TotalDotDPS or 0) * n, all)
end

-- Switches of a fight for one test: { "conditionEnemyBleeding", "multiplierRage=max", "-usePowerCharges" }. Gives back how to undo them.
local function switches(list)
	if not list or not list[1] then return function() end end
	local was = {}
	for _, s in ipairs(list) do
		local off, name, n = s:match("^(%-?)([%w]+)=?(.*)$")
		if name and name ~= "" then
			if was[name] == nil then was[name] = { config.input[name] } end
			if off == "-" then config.input[name] = nil else config.input[name] = n == "max" and 999 or tonumber(n) or true end
		end
	end
	config:BuildModList()
	return function() for k, v in pairs(was) do config.input[k] = v[1] end config:BuildModList() end
end

local supports  -- every support gem of the game: { name = gem data }
local function support(name)
	if not supports then
		supports = {}
		for _, gd in pairs(build.data.gems) do local ge = gd.grantedEffect if ge.support and not ge.fromItem and not ge.fromTree and not ge.legacy and not supports[gd.name] then supports[gd.name] = gd end end
	end
	return supports[name]
end
local function gem(gd, level) return { level = level or 1, quality = 0, count = 1, enabled = true, enableGlobal1 = true, enableGlobal2 = true, gemId = gd.id, nameSpec = gd.name, skillId = gd.grantedEffectId, gemData = gd } end
local function family(a, b) for _, x in ipairs(a.gemFamily or {}) do for _, y in ipairs(b.gemFamily or {}) do if x == y then return true end end end return false end
-- { skill, out, in }: a support out, another in. Without "out" it goes into a free socket.
local function put(x)
	local list = first(x[1]).gemList local k, was = #list + 1, nil
	if (x[2] or "") ~= "" then for n = 2, #list do if list[n].nameSpec == x[2] then k, was = n, list[n] end end if not was then error(x[1] .. " has no " .. x[2]) end end
	if (x[3] or "") ~= "" then list[k] = gem(support(x[3]) or error("no support is called " .. x[3])) else list[k] = gem(was.gemData) list[k].enabled = false end
	return function() list[k] = was end
end

-- All that the skills reserve. "SpiritReserved" stops at what the character has, so with 4 left every support seemed to cost 4.
local function reserves(o) return (o.Spirit or 0) - (o.SpiritUnreserved or o.Spirit or 0) end

-- The numbers of the character as it is, for a skill and a set of switches.
local bases = {}
local function base(skill, on)
	local key = skill .. "|" .. table.concat(on or {}, ",")
	if not bases[key] then local undo = switches(on) local a, b, o = H.count(first(skill)) local all, dot = split(o) bases[key] = { a, b, H.facts(o), dot, reserves(o) } undo() end
	return bases[key]
end
-- What came out, against that: damage, survival, then the part that hits and the part over time, both in percent of the damage of today.
local function told(was, o)
	local all, dot = split(o) local r = H.apart(was[3], o)
	r.gain = H.against(all, H.lasts(o), was[1], was[2]) r.gain[3] = was[1] > 0 and ((all - dot) - (was[1] - was[4])) / was[1] or 0 r.gain[4] = was[1] > 0 and (dot - was[4]) / was[1] or 0
	r.dot, r.spirit = dot, reserves(o) - was[5]
	return r
end

-- Several changes at once. { skill, on = {switches true before and after}, with = {switches only after}, gems = {{skill, out, in}}, skills = {{name, level}}, add = {passives}, off = {passives}, lines = "stat lines" }
local function change(s)
	local undo = {}
	for _, x in ipairs(s.gems or {}) do undo[#undo + 1] = put(x) end
	for _, x in ipairs(s.skills or {}) do
		local gd for _, g in pairs(build.data.gems) do if g.name == x[1] and not g.grantedEffect.support then gd = g break end end
		local group = { enabled = true, includeInFullDPS = false, gemList = { gem(gd or error("no skill is called " .. x[1]), x[2]) }, label = "", mainActiveSkill = 1, mainActiveSkillCalcs = 1 }
		groups[#groups + 1] = group build.skillsTab:ProcessSocketGroup(group) undo[#undo + 1] = function() table.remove(groups, H.place(group)) end
	end
	if s.lines then local _, _, u = H.change.line(s.lines) undo[#undo + 1] = u end
	return function() for k = #undo, 1, -1 do undo[k]() end end
end
local function nodes(ids) local r = {} for _, id in ipairs(ids or {}) do local n = build.spec.nodes[tonumber(id)] if n then r[n] = true end end return r end
function T.trial(_, y)
	local s = json.decode(y)
	local on = s.on or {} local was, all = base(s.skill, on), {}
	for _, x in ipairs(on) do all[#all + 1] = x end for _, x in ipairs(s.with or {}) do all[#all + 1] = x end
	local back = switches(all) local undo = change(s)
	local ok, r = pcall(function()
		local _, _, o = H.count(first(s.skill))
		if s.add or s.off then o = build.calcsTab:GetMiscCalculator()({ addNodes = nodes(s.add), removeNodes = nodes(s.off) }) end
		return told(was, o)
	end)
	undo() back()
	return ok and r or error(r, 0)
end

-- Many passives, each by itself against the character of today: { skill, on, ways = { name = {ids} }, off = true to take them out }
function T.passives(_, y)
	local s = json.decode(y) local was, r = base(s.skill, s.on), {}
	local back = switches(s.on) H.count(first(s.skill))
	local try = build.calcsTab:GetMiscCalculator()
	for key, ids in pairs(s.ways) do local ok, o = pcall(try, s.off and { removeNodes = nodes(ids) } or { addNodes = nodes(ids) }) if ok then r[key] = told(was, o) end end
	back()
	return r
end

-- 1. What a skill is. Path of Building knows all of it once it has counted.
local NUMBERS = { "Speed", "HitSpeed", "Cooldown", "CritChance", "ManaCost", "ManaPerSecondCost", "TotalDPS", "TotalDotDPS", "BleedDPS", "IgniteDPS", "PoisonDPS", "BleedDuration", "IgniteDuration", "PoisonDuration", "ShockDuration", "ChillDuration", "BleedChance", "PoisonChance", "IgniteChance", "ShockChance",
	"ChillChance", "FreezeChance", "ElectrocuteChance", "EnemyStunDuration", "ProjectileCount", "AreaOfEffectMod", "Duration", "PhysicalHitAverage", "FireHitAverage", "ColdHitAverage", "LightningHitAverage", "ChaosHitAverage", "BleedStacksMax", "ActiveMinionLimit", "HitChance", "Rage", "PowerCharges", "FrenzyCharges", "EnduranceCharges" }
local function numbers(o)
	local r = {}
	for _, k in ipairs(NUMBERS) do local v = o[k] for _, hand in ipairs{ "MainHand", "OffHand" } do if (v == nil or v == 0) and type(o[hand]) == "table" then v = o[hand][k] end end if type(v) == "number" and v == v and v ~= 0 and math.abs(v) < 1e12 then r[k] = v end end
	return r
end
function T.what(name)
	local i = first(name) local _, _, o = H.count(i) local e = env() local sk = e.player.mainSkill local minion = e.minion and e.minion.mainSkill
	local all, dot = split(o) local worn = {}
	for k = 2, #i.gemList do worn[#worn + 1] = i.gemList[k].nameSpec end
	return { types = names(sk.skillTypes, SkillType), minion_types = minion and names(minion.skillTypes, SkillType) or nil, average = sk.skillData.showAverage and true or false, weapon = (e.player.weaponData1 or {}).type, damage = all, dot = dot,
		numbers = numbers(o), minion = o.Minion and numbers(o.Minion) or nil, supports = worn, level = i.gemList[1].level }
end

-- 2. Does a stat line matter to this skill? The names Path of Building asks for while it counts are written down once, then every line is held against them.
local STORES = { "SumInternal", "MoreInternal", "FlagInternal", "OverrideInternal", "ListInternal", "TabulateInternal", "SumInternalMulti", "MoreInternalMulti", "FlagInternalMulti", "OverrideInternalMulti", "ListInternalMulti", "TabulateInternalMulti", "SumPositiveValuesInternal", "HasModInternal", "MaxInternal", "MinInternal" }
local function asks(i)
	local asked, undo = {}, {}
	for _, cn in ipairs{ "ModDB", "ModList", "ModStore" } do local c = common.classes[cn]
		for _, fn in ipairs(STORES) do local was = rawget(c, fn)
			if was then
				c[fn] = function(self, context, ...)
					for k = 1, select("#", ...) do local v = select(k, ...) if type(v) == "string" then asked[v] = true elseif type(v) == "table" and type(v[1]) == "string" then for _, x in ipairs(v) do asked[x] = true end end end
					return was(self, context, ...)
				end
				undo[#undo + 1] = function() c[fn] = was end
			end
		end
	end
	local ok, why = pcall(H.count, i)
	for _, u in ipairs(undo) do u() end
	if not ok then error(why, 0) end
	return asked
end
local BEST = { counts = 4, needs = 3, kind = 2, nobody = 1 }
-- "counts", "needs" (with the conditions that are off), "kind" (for another kind of skill or weapon), "nobody" (nothing asks for it), "unread"
local function judge(mods, asked)
	local e = env() local sk, minion, r = e.player.mainSkill, e.minion and e.minion.mainSkill, nil
	for _, m in ipairs(mods) do
		local inner, one, w = type(m.value) == "table" and m.value.mod, { names = {}, open = {}, kind = {} }, nil
		if inner and m.name == "MinionModifier" then
			if not minion then w = { "kind", "Minion" } elseif not asked[inner.name] then w = { "nobody", inner.name } else H.weigh(inner, minion.skillModList or e.minion.modDB, { minion.skillCfg or {} }, one) end
		elseif inner and m.name == "EnemyModifier" then
			if not asked[inner.name] then w = { "nobody", inner.name } else H.weigh(inner, e.enemy.modDB, { {} }, one) H.weigh(m, sk.skillModList, { sk.skillCfg or {} }, one) end
		elseif m.name == "ExtraSkill" or inner then w = { "counts" }
		elseif not asked[m.name] then w = { "nobody", m.name }
		else H.weigh(m, sk.skillModList, { sk.skillCfg or {}, sk.weapon1Cfg, sk.weapon2Cfg }, one) end
		if not w then w = one.kind[1] and { "kind", one.kind[1] } or one.open[1] and { "needs", unpack(one.open) } or { "counts" } end
		if not r or BEST[w[1]] > BEST[r[1]] then r = w end
	end
	return r
end
function T.lines(name, y)
	local asked, r = asks(first(name)), {}
	for _, line in ipairs(json.decode(y)) do
		local ok, mods, extra = pcall(modLib.parseMod, line)
		if not ok or not mods or not mods[1] or extra then r[line] = { "unread" } else local fine, w = pcall(judge, mods, asked) r[line] = fine and w or { "unread", tostring(w) } end
	end
	return r
end

-- 4. Every support that fits, in the free socket, or in place of its own family, or of the one that does least.
-- { skill, on, part, parts, only = {names}, skip = {names}, free = true, alone = { support = {switches that end with it} } }
local function open_of(sk, id)  -- the conditions a support waits for that are off now
	local r = { names = {}, open = {}, kind = {} }
	for _, m in ipairs(sk.baseSkillModList) do if type(m) == "table" and m.name and tostring(m.source) == "Skill:" .. id then pcall(H.weigh, m, sk.skillModList, { sk.skillCfg or {}, sk.weapon1Cfg, sk.weapon2Cfg }, r) end end
	return r.open
end
local grows  -- what Path of Building counts as built up already: { support = { switch, number } }
local function full(name)
	if not grows then
		grows = {}
		for _, v in ipairs(LoadModule("Modules/ConfigOptions")) do local n = tonumber(v.defaultState) or tonumber(v.defaultPlaceholderState)
			if n and n > 0 and v.ifSkill then for _, s in ipairs(type(v.ifSkill) == "table" and v.ifSkill or { v.ifSkill }) do grows[s] = { v.var, n } grows[(s:gsub(" [IV]+$", ""))] = { v.var, n } end end
		end
	end
	return grows[name]
end
local counters  -- what the player builds up in a fight, and which switch says how much of it there is: { multiplier = { switch, name } }
-- { switch, name, most, now } of the first thing that support counts: when the switches count it as there, or when the support itself says how
-- much of it there can be. Such a one brings it along, so a character without any of it today is no reason to call it useless.
local function built(sk, id)
	if not counters then
		counters = {}
		for _, v in ipairs(LoadModule("Modules/ConfigOptions")) do
			if v.ifMult and v.label and tostring(v.type):find("^count") then for _, m in ipairs(type(v.ifMult) == "table" and v.ifMult or { v.ifMult }) do counters[m] = { v.var, (v.label:gsub("%^x%x%x%x%x%x%x", ""):gsub("%^%d", ""):gsub("^# of ", ""):gsub(" %(.*", ""):gsub(":%s*$", "")) } end end
		end
	end
	for _, m in ipairs(sk.baseSkillModList) do if type(m) == "table" and tostring(m.source) == "Skill:" .. id then
		for _, tag in ipairs(m) do
			local c = tag.type == "Multiplier" and counters[tag.var]
			if c then
				local now, most = tonumber(config.input[c[1]]) or 0, tag.limitVar and sk.skillModList:Sum("BASE", sk.skillCfg, "Multiplier:" .. tag.limitVar) or tag.limit
				if now > 0 and (most and most > 0 or now < 999) then return { c[1], c[2], math.min(most and most > 0 and most or now, now), now } end
				if now <= 0 and tag.limitVar and most and most > 0 then return { c[1], c[2], most, 0 } end
			end
		end
	end end
end
-- The same change with nothing built up, and with two fifths of it: nobody walks into a fight with all of it. count() gives the numbers with
-- the change, plain(on) those without it.
local function steps(b, on, count, plain)
	local r, whole, seen, list = {}, nil, {}, {}
	for _, n in ipairs({ 0, math.floor(b[3] * .4 + .5), b[4] <= 0 and b[3] or nil }) do
		if (n < b[3] or b[4] <= 0) and not seen[n] then seen[n] = true list[#list + 1] = n end
	end
	for _, n in ipairs(list) do
		local with = { n > 0 and b[1] .. "=" .. n or "-" .. b[1] } local all = {}
		for _, x in ipairs(on or {}) do all[#all + 1] = x end all[#all + 1] = with[1]
		local was = plain(all) local back = switches(with) local ok, o = pcall(count) back()
		if ok and n == b[3] then whole = told(was, o) elseif ok then r[#r + 1] = { n = n, seen = told(was, o) } end
	end
	return { what = b[2], most = b[3], at = r, all = whole and whole.gain[1], full = whole }
end
local function blank(r)  -- nothing moved but the cost: Path of Building does not count what that support does
	if math.abs(r.gain[1]) > .0005 or math.abs(r.gain[2]) > .0005 or math.abs(r.spirit or 0) > .5 then return nil end
	for k in pairs(r.moved or {}) do if k ~= "cost" then return nil end end
	return true
end
function T.supports(name, y)
	local s = json.decode(y) local i, res = first(name), { now = {}, new = {} } local was, list = base(name, s.on), i.gemList
	local back = switches(s.on) H.count(i)
	local sk, mine, only, skip = env().player.mainSkill, {}, nil, {}
	for _, n in ipairs(s.only or {}) do only = only or {} only[n] = true end
	for _, n in ipairs(s.skip or {}) do skip[n] = true end
	for k = 2, #list do if list[k].gemData then
		local n = list[k].nameSpec mine[n] = true
		local undo = put({ name, n }) local more = switches((s.alone or {})[n])
		local _, _, o = H.count(i) local r = told(was, o) local b, grown = built(sk, list[k] and list[k].gemData.grantedEffectId or ""), nil
		if b then grown = steps(b, s.on, function() local _, _, o = H.count(i) return o end, function(on) undo() local x = base(name, on) undo = put({ name, n }) return x end) end
		more() undo()
		local mute = not grown and blank(r)
		res.now[#res.now + 1] = { name = n, k = k, seen = r, blank = mute, side = not mute and not grown and math.abs(r.gain[1]) < .005 or nil, grown = grown }
	end end
	local function last(x) return x.blank and 2 or x.side and 1 or 0 end  -- there for something else than damage, or not counted at all: no damage is no reason to take it out
	local function eff(x)
		if math.abs(x.seen.gain[1]) < .0005 and x.grown and x.grown.at and x.grown.at[#x.grown.at] then return x.grown.at[#x.grown.at].seen.gain[1] end
		return x.seen.gain[1]
	end
	table.sort(res.now, function(a, b) if last(a) ~= last(b) then return last(a) < last(b) end return eff(a) > eff(b) end)
	local ids, c = {}, 0
	for id in pairs(build.data.gems) do ids[#ids + 1] = id end table.sort(ids)
	for _, id in ipairs(ids) do local gd = build.data.gems[id] local ge = gd.grantedEffect
		if ge.support and support(gd.name) == gd and not mine[gd.name] and not skip[gd.name] and (not only or only[gd.name]) and calcLib.canGrantedEffectSupportActiveSkill(ge, sk) then
			c = c + 1
			if (c - 1) % (s.parts or 1) == (s.part or 0) then
				local slot, clash = not s.free and res.now[1] and res.now[1].k or #list + 1, nil
				for _, x in ipairs(res.now) do if family(list[x.k].gemData.grantedEffect, ge) then slot, clash = x.k, x.name end end
				local old = list[slot] local more = old and switches((s.alone or {})[old.nameSpec]) or function() end
				list[slot] = gem(gd)
				local ok, r = pcall(function() local _, _, o = H.count(i) local r = told(was, o) r.open = open_of(env().player.mainSkill, ge.id) r.numbers = numbers(o)
					local b = built(env().player.mainSkill, ge.id)
					if b then for k = #r.open, 1, -1 do if r.open[k][5] == b[1] then table.remove(r.open, k) end end end  -- the steps tell that part
					if b then r.grown = steps(b, s.on, function() local _, _, o = H.count(i) return o end, function(on) list[slot] = old local x = base(name, on) list[slot] = gem(gd) return x end) end
					return r end)
				list[slot] = old more()
				if ok then
					local lv, types = ge.levels and ge.levels[1] or {}, {}
					for _, t in ipairs(ge.addSkillTypes or {}) do types[t] = true end
					res.new[#res.new + 1] = { name = gd.name, seen = r, over = old and old.nameSpec, family = clash and true or nil, lineage = ge.isLineage and true or nil, needs = { gd.reqStr or 0, gd.reqDex or 0, gd.reqInt or 0 }, level = lv.levelRequirement or 0,
						cooldown = types[SkillType.Cooldown] and lv.cooldown or nil, usage = types[SkillType.HasUsageCondition] or nil, full = full(gd.name), grown = r.grown }
					r.grown = nil
				end
			end
		end
	end
	-- What one more socket would be worth: the best of these once more, next to all that is in there.
	if s.grow then
		local function rank(x)
			local clean = (not x.usage and not x.cooldown and not (x.seen.open and x.seen.open[1])) and 1 or 0
			return clean, math.max(x.seen.gain[1], x.grown and x.grown.all or -99)
		end
		table.sort(res.new, function(a, b)
			local ca, ba = rank(a); local cb, bb = rank(b)
			if ca ~= cb then return ca > cb end
			return ba > bb
		end)
		res.more = {}
		for _, x in ipairs(res.new) do if #res.more < 10 and not x.family and not x.lineage then
			local gd = support(x.name); local ge = gd.grantedEffect
			list[#list + 1] = gem(gd)
			local ok, r = pcall(function()
				local _, _, o = H.count(i); local r = told(was, o)
				r.open = open_of(env().player.mainSkill, ge.id)
				local b = built(env().player.mainSkill, ge.id)
				if b then
					for k = #r.open, 1, -1 do if r.open[k][5] == b[1] then table.remove(r.open, k) end end
					r.grown = steps(b, s.on, function() local _, _, o = H.count(i) return o end, function(on) local saved = list[#list]; list[#list] = nil; local y = base(name, on); list[#list] = saved; return y end)
				end
				return r
			end)
			list[#list] = nil
			if ok then
				local grown = r.grown; r.grown = nil
				res.more[#res.more + 1] = { name = x.name, seen = r, needs = x.needs, usage = x.usage, cooldown = x.cooldown, full = x.full, grown = grown }
			end
		end end
	end
	back()
	return res
end

-- Other skills that could help this one from the side: buffs, curses, marks, warcries. { skill, on, level = the highest gem level, char = level of the character, skip }
local SIDE = { "Buff", "Aura", "AppliesCurse", "Mark", "Herald", "Warcry", "Banner", "Offering", "Persistent" }
function T.skills(name, y)
	local s = json.decode(y) local i, was, r, mine = first(name), base(name, s.on), {}, {}
	for _, g in ipairs(groups) do if g.gemList[1] then mine[g.gemList[1].nameSpec] = true end end
	for _, n in ipairs(s.skip or {}) do mine[n] = true end
	local back, seen = switches(s.on), {}
	for _, gd in pairs(build.data.gems) do local ge = gd.grantedEffect
		local side = false for _, k in ipairs(SIDE) do if SkillType[k] and (ge.skillTypes or {})[SkillType[k]] then side = true end end
		if side and not ge.support and not ge.fromItem and not ge.fromTree and not ge.legacy and not mine[gd.name] and not seen[gd.name] and not (ge.skillTypes or {})[SkillType.Minion] then
			seen[gd.name] = true
			local level = 0 for k, l in ipairs(ge.levels or {}) do if (l.levelRequirement or 0) <= s.char and k <= s.level then level = k end end
			if level > 0 then
				local ok, x = pcall(function() local undo = change({ skills = { { gd.name, level } } }) local fine, o = pcall(function() local _, _, o = H.count(i) return o end) undo() return fine and told(was, o) or error(o, 0) end)
				if ok then r[#r + 1] = { name = gd.name, seen = x, level = level, types = names(ge.skillTypes, SkillType), needs = { gd.reqStr or 0, gd.reqDex or 0, gd.reqInt or 0 } } end
			end
		end
	end
	back()
	return r
end
-- 5. Comparing a skill gem at its level now against another level: exact stat lines from Path of Building, plus measured damage and defence.
local function describe_effect(gd, ge, level, quality)
	local inst = { level = level, quality = quality or 0, count = 1, enabled = true, gemData = gd }
	local lv = ge.levels and ge.levels[level] or {}
	local meta = { levelReq = lv.levelRequirement or 0, spirit = lv.spiritReservationFlat or 0, spiritPct = lv.spiritReservationPercent or 0,
		mana = lv.cost and lv.cost.Mana or 0, cooldown = lv.cooldown or 0, baseMultiplier = lv.baseMultiplier, critChance = lv.critChance }
	local lines, raw = {}, {}
	local incAlt = build.calcsTab.mainEnv and build.calcsTab.mainEnv.modDB and build.calcsTab.mainEnv.modDB:Flag(nil, "GemlingQuality") or false
	for _, ss in ipairs(ge.statSets or {}) do
		local sslv = ss.levels and (ss.levels[level] or ss.levels[1]) or {}
		if not meta.baseMultiplier and sslv.baseMultiplier then meta.baseMultiplier = sslv.baseMultiplier end
		if not meta.critChance and sslv.critChance then meta.critChance = sslv.critChance end
		local stats = calcLib.buildSkillInstanceStats(inst, ge, ss, incAlt)
		for k, v in pairs(stats or {}) do if type(v) == "number" and raw[k] == nil then raw[k] = v end end
		if build.data.describeStats then
			local descs = build.data.describeStats(stats, ss.statDescriptionScope)
			local prefix = (ss.label and ss.label ~= "" and #(ge.statSets or {}) > 1) and (ss.label .. ": ") or ""
			for _, desc in ipairs(descs or {}) do
				for part in (desc .. "\n"):gmatch("([^\n]*)\n") do
					if part ~= "" then lines[#lines + 1] = prefix .. part end
				end
			end
		end
	end
	return { name = ge.name or gd.name, level = level, meta = meta, lines = lines, raw = raw }
end
function T.gem(name, y)
	local s = json.decode(y)
	local i, g = H.groupOf(name)
	if not i or not g then error("the character has no skill called " .. tostring(name)) end
	local gd = g.gemData
	if not gd then
		for _, cand in pairs(build.data.gems) do if cand.name == name and not cand.grantedEffect.support then gd = cand break end end
	end
	if not gd then error("Path of Building has no gem data for " .. tostring(name)) end
	local ge = gd.grantedEffect
	local now_lv, target = g.level or 1, tonumber(s.level) or g.level or 1
	local quality = g.quality or 0
	local main_now = describe_effect(gd, ge, now_lv, quality)
	local main_target = describe_effect(gd, ge, target, quality)
	local extra_now, extra_target
	if gd.additionalGrantedEffectId1 and build.data.skills[gd.additionalGrantedEffectId1] then
		local ge2 = build.data.skills[gd.additionalGrantedEffectId1]
		extra_now = describe_effect(gd, ge2, now_lv, quality)
		extra_target = describe_effect(gd, ge2, target, quality)
	end
	local lv_now = ge.levels and ge.levels[now_lv] or {}
	local lv_target = ge.levels and ge.levels[target] or {}
	local is_spirit = ((lv_now.spiritReservationFlat or 0) > 0 or (lv_now.spiritReservationPercent or 0) > 0 or (lv_target.spiritReservationFlat or 0) > 0 or (lv_target.spiritReservationPercent or 0) > 0) and true or false
	local is_buff = is_spirit and (gd.gemType == "Buff" or (ge.skillTypes and ge.skillTypes[SkillType.Buff] and ge.skillTypes[SkillType.Persistent])) and true or false
	local was_dps, was_ehp, was_o = H.count(H.first)
	local was_facts, was_spirit = H.facts(was_o), reserves(was_o)
	local own_was = 0
	if not H.same(i, H.first) then local ok, d = pcall(H.count, i) own_was = ok and d or 0 end
	local ok, res = pcall(function()
		g.level = target
		local after_dps, after_ehp, after_o = H.count(H.first)
		local seen = H.apart(was_facts, after_o)
		seen.gain = H.against(after_dps, after_ehp, was_dps, was_ehp)
		local spirit_delta = reserves(after_o) - was_spirit
		local own_after = after_dps
		if not H.same(i, H.first) then local fine, d = pcall(H.count, i) own_after = fine and d or 0 end
		return { main_seen = seen, spirit_delta = spirit_delta, own_was = H.same(i, H.first) and was_dps or own_was, own_after = own_after,
			own_gain = (H.same(i, H.first) and was_dps or own_was) > 0 and own_after / (H.same(i, H.first) and was_dps or own_was) - 1 or 0 }
	end)
	g.level = now_lv
	H.count(H.first)
	if not ok then error(res, 0) end
	local first_name = H.first and H.first.gemList[1] and H.first.gemList[1].nameSpec or ""
	return { skill = name, now_level = now_lv, target_level = target, corrupted = g.corrupted and true or false, is_spirit = is_spirit, is_buff = is_buff,
		reqs = { gd.reqStr or 0, gd.reqDex or 0, gd.reqInt or 0 }, main_now = main_now, main_target = main_target, extra_now = extra_now, extra_target = extra_target,
		main_seen = res.main_seen, own_was = res.own_was, own_after = res.own_after, own_gain = res.own_gain, spirit_delta = res.spirit_delta, first = first_name }
end
return T
