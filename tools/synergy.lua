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
		local off, name, n = s:match("^(%-?)([%w]+)=?(%w*)$")
		if was[name] == nil then was[name] = { config.input[name] } end
		if off == "-" then config.input[name] = nil else config.input[name] = n == "max" and 999 or tonumber(n) or true end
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
	local list = groups[first(x[1])].gemList local k, was = #list + 1, nil
	if (x[2] or "") ~= "" then for n = 2, #list do if list[n].nameSpec == x[2] then k, was = n, list[n] end end if not was then error(x[1] .. " has no " .. x[2]) end end
	if (x[3] or "") ~= "" then list[k] = gem(support(x[3]) or error("no support is called " .. x[3])) else list[k] = gem(was.gemData) list[k].enabled = false end
	return function() list[k] = was end
end

-- The numbers of the character as it is, for a skill and a set of switches.
local bases = {}
local function base(skill, on)
	local key = skill .. "|" .. table.concat(on or {}, ",")
	if not bases[key] then local undo = switches(on) local a, b, o = H.count(first(skill)) local all, dot = split(o) bases[key] = { a, b, H.facts(o), dot, o.SpiritReserved or 0 } undo() end
	return bases[key]
end
-- What came out, against that: damage, survival, then the part that hits and the part over time, both in percent of the damage of today.
local function told(was, o)
	local all, dot = split(o) local r = H.apart(was[3], o)
	r.gain = H.against(all, H.lasts(o), was[1], was[2]) r.gain[3] = was[1] > 0 and ((all - dot) - (was[1] - was[4])) / was[1] or 0 r.gain[4] = was[1] > 0 and (dot - was[4]) / was[1] or 0
	r.dot, r.spirit = dot, (o.SpiritReserved or 0) - was[5]
	return r
end

-- Several changes at once. { skill, on = {switches true before and after}, with = {switches only after}, gems = {{skill, out, in}}, skills = {{name, level}}, add = {passives}, off = {passives}, lines = "stat lines" }
local function change(s)
	local undo = {}
	for _, x in ipairs(s.gems or {}) do undo[#undo + 1] = put(x) end
	for _, x in ipairs(s.skills or {}) do
		local gd for _, g in pairs(build.data.gems) do if g.name == x[1] and not g.grantedEffect.support then gd = g break end end
		local group = { enabled = true, includeInFullDPS = false, gemList = { gem(gd or error("no skill is called " .. x[1]), x[2]) }, label = "", mainActiveSkill = 1, mainActiveSkillCalcs = 1 }
		groups[#groups + 1] = group build.skillsTab:ProcessSocketGroup(group) undo[#undo + 1] = function() table.remove(groups) end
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
	for k = 2, #groups[i].gemList do worn[#worn + 1] = groups[i].gemList[k].nameSpec end
	return { types = names(sk.skillTypes, SkillType), minion_types = minion and names(minion.skillTypes, SkillType) or nil, average = sk.skillData.showAverage and true or false, weapon = (e.player.weaponData1 or {}).type, damage = all, dot = dot,
		numbers = numbers(o), minion = o.Minion and numbers(o.Minion) or nil, supports = worn, level = groups[i].gemList[1].level }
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
	for _, m in ipairs(sk.skillModList) do if type(m) == "table" and m.name and tostring(m.source) == "Skill:" .. id then pcall(H.weigh, m, sk.skillModList, { sk.skillCfg or {}, sk.weapon1Cfg, sk.weapon2Cfg }, r) end end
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
function T.supports(name, y)
	local s = json.decode(y) local i, res = first(name), { now = {}, new = {} } local was, list = base(name, s.on), groups[i].gemList
	local back = switches(s.on) H.count(i)
	local sk, mine, only, skip = env().player.mainSkill, {}, nil, {}
	for _, n in ipairs(s.only or {}) do only = only or {} only[n] = true end
	for _, n in ipairs(s.skip or {}) do skip[n] = true end
	for k = 2, #list do if list[k].gemData then
		local n = list[k].nameSpec mine[n] = true
		local undo = put({ name, n }) local more = switches((s.alone or {})[n])
		local _, _, o = H.count(i) local r = told(was, o) more() undo()
		res.now[#res.now + 1] = { name = n, k = k, seen = r }
	end end
	table.sort(res.now, function(a, b) return a.seen.gain[1] > b.seen.gain[1] end)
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
				local ok, r = pcall(function() local _, _, o = H.count(i) local r = told(was, o) r.open = open_of(env().player.mainSkill, ge.id) r.numbers = numbers(o) return r end)
				list[slot] = old more()
				if ok then
					local lv, types = ge.levels and ge.levels[1] or {}, {}
					for _, t in ipairs(ge.addSkillTypes or {}) do types[t] = true end
					res.new[#res.new + 1] = { name = gd.name, seen = r, over = old and old.nameSpec, family = clash and true or nil, lineage = ge.isLineage and true or nil, needs = { gd.reqStr or 0, gd.reqDex or 0, gd.reqInt or 0 }, level = lv.levelRequirement or 0,
						cooldown = types[SkillType.Cooldown] and lv.cooldown or nil, usage = types[SkillType.HasUsageCondition] or nil, full = full(gd.name) }
				end
			end
		end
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
return T
