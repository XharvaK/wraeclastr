-- Path of Building without a screen, for engine.py. Files can only be read, and the one with the login not even that.
-- REQUEST comes from Python: character (JSON text), penalty and ahead (what an act takes off the resistances, now and where gear is
-- judged for), skills, fight, never (switches the player ruled out), want, facts, tests, items, more (the Lua code of further tests), lua (folder of the Lua libraries).
-- The answer is a table: stats, first, strange (switches it cannot use), assumed (what counts in a fight by itself, see facts.assumed), gains, seen (what else moved with a test, see facts.py), now (those facts today), left (the
-- lines of an item it cannot read), trouble.
local open, preload = io.open, package.preload
function io.open(name, mode)
	if (mode or "r"):find("[wa+]") or tostring(name):lower():find("settings%.xml") then return nil, name .. ": No such file or directory" end
	return open(name, mode)
end
local each = io.lines
function io.lines(name, ...)
	if name and tostring(name):lower():find("settings%.xml") then error(name .. ": No such file or directory") end
	return each(name, ...)
end
package.loadlib = nil
os.remove = function() end  os.rename = os.remove  os.execute = os.remove  io.popen = os.remove

-- The part of lua-utf8 that Path of Building uses, in plain Lua. So no library has to be compiled for any system.
preload["lua-utf8"] = function()
	local U, letter = {}, "[%z\1-\127\194-\244][\128-\191]*"
	for k, v in pairs(string) do U[k] = v end
	local function inside(s, i) local b = s:byte(i) return b and b >= 128 and b < 192 end
	function U.reverse(s) local t = {} for c in s:gmatch(letter) do t[#t + 1] = c end for i = 1, math.floor(#t / 2) do t[i], t[#t - i + 1] = t[#t - i + 1], t[i] end return table.concat(t) end
	function U.next(s, i, n)
		i, n = i or 1, n or 1
		if n < 0 then i = i - 1 while i > 1 and inside(s, i) do i = i - 1 end else i = i + 1 while inside(s, i) do i = i + 1 end end
		return i
	end
	return U
end

local cb, mainObject = {}, nil
function SetCallback(n, f) cb[n] = f end
function GetCallback(n) return cb[n] end
function SetMainObject(o) mainObject = o end
local function run(n, ...) if cb[n] then return cb[n](...) elseif mainObject and mainObject[n] then return mainObject[n](mainObject, ...) end end
local image = {} image.__index = image
function NewImageHandle() return setmetatable({}, image) end
function image:Load() self.valid = true end function image:Unload() self.valid = false end function image:IsValid() return self.valid end
function image:SetLoadingPriority() end function image:ImageSize() return 1, 1 end
for _, n in ipairs{"RenderInit","SetClearColor","SetDrawLayer","SetViewport","SetBlendMode","SetDrawColor","DrawImage","DrawImageQuad","DrawString","SetWindowTitle","SetCursorPos","ShowCursor","Copy","ConExecute","ConClear","ConPrintTable","SpawnProcess","OpenURL","SetProfiling","Restart","Exit","TakeScreenshot","LaunchSubScript","AbortSubScript","SetForeground","SetDPIScaleOverridePercent","SetWorkDir","RemoveDir","ConPrintf","NewFileSearch","IsKeyDown","Paste","IsSubScriptRunning","GetCloudProvider"} do _G[n] = function() end end
function MakeDir() return true end
function GetScreenSize() return 1920, 1080 end function GetScreenScale() return 1 end function GetDPIScaleOverridePercent() return 0 end
function GetDrawColor() return 1, 1, 1, 1 end function GetDrawLayer() return 0, 0 end function GetCursorPos() return 0, 0 end function GetAsyncCount() return 0 end
function DrawStringWidth() return 1 end function DrawStringCursorIndex() return 0 end
function StripEscapes(t) return (t:gsub("%^%d", ""):gsub("%^x%x%x%x%x%x%x", "")) end
function Deflate() return "" end function Inflate() return "" end
function GetTime() return os.clock() * 1000 end
function GetScriptPath() return "." end function GetRuntimePath() return "." end function GetWorkDir() return "" end
function GetUserPath() return "nowhere" end
local function lua(n) return n:match("%.lua") and n or n .. ".lua" end
function PCall(f, ...) local r = {pcall(f, ...)} if r[1] then table.remove(r, 1) return nil, unpack(r) end return r[2] end
function LoadModule(n, ...) return assert(loadfile(lua(n)))(...) end
function PLoadModule(n, ...) return PCall(assert(loadfile(lua(n))), ...) end
local req = require
function require(n) if n:match("^lcurl") or n:match("^socket") then return end return req(n) end
package.path = REQUEST.lua .. "/?.lua;" .. REQUEST.lua .. "/?/init.lua;./?.lua"
package.cpath = ""
arg = {}

local function well() if mainObject.promptMsg then error("Path of Building says: " .. tostring(mainObject.promptMsg)) end end
local text = assert(open("Launch.lua")):read("*a"):gsub("^#[^\n]*", "")
assert(loadstring(text, "@Launch.lua"))()
launch.CheckForUpdate = function() end
run("OnInit") run("OnFrame") well()
local main = mainObject.main
main:SetMode("BUILD", false, "coach") run("OnFrame") well()
local build, json = main.modes["BUILD"], require("dkjson")
local d = json.decode(REQUEST.character)
d = d.character or d
build.importTab:ImportItemsAndSkills(d)
build.importTab:ImportPassiveTreeAndJewels(d)
build.characterLevel = d.level
local config = build.configTab
config.input.resistancePenalty = REQUEST.penalty
config.input.enemyIsBoss = "None"
local answer = { stats = {}, strange = {}, assumed = {}, gains = {}, left = {}, trouble = {}, seen = {} }
local OPTIONS, option = LoadModule("Modules/ConfigOptions"), {}
for _, v in ipairs(OPTIONS) do if v.var then option[v.var] = option[v.var] or v end end
-- What the player wrote behind a switch, as Path of Building wants it. nil when the word means nothing there: a guess would count something that is not so.
local WORDS = { yes = true, ["true"] = true, on = true, ["1"] = true, no = false, ["false"] = false, off = false, ["0"] = false }
local function meant(v, text)
	if v.type == "check" then if not text then return true end return WORDS[text:lower()] end
	if not text then return nil end
	if v.type == "list" then for _, x in ipairs(type(v.list) == "table" and v.list or {}) do if tostring(x.val):lower() == text:lower() then return x.val end end return nil end
	return text == "max" and 999 or tonumber(text)
end
local said = {}  -- what the player decided about a fight, for or against, is never changed here
for _, k in ipairs(REQUEST.never or {}) do said[k] = true end
for _, k in ipairs(REQUEST.fight) do  -- "usePowerCharges", or with a value: "multiplierRage=10", "multiplierRage=max", "enemyIsBoss=Boss"
	local name, text = tostring(k):match("^%s*(%w+)%s*=%s*(.-)%s*$")
	name = name or k
	local to if option[name] and config.varControls[name] then to = meant(option[name], text) end
	if to == nil then answer.strange[#answer.strange + 1] = k else config.input[name], said[name] = to, true end
end
local ENEMY = config.input.enemyIsBoss
config:BuildModList()
build.buildFlag = true
run("OnFrame") well()

-- Damage in a second: the player's, and the minions' when the skill has some. For some skills Path of Building counts one average hit instead,
-- without the time it takes and without the damage over time. Then nothing that makes them faster would seem to help.
-- Culling Strike is worth what it takes off the enemies somebody has to fight for. Path of Building takes 35% off a normal one, and that made +40%
-- damage out of an anoint for 5 Divine Orbs (Dec 28, 2026). A normal enemy is dead after a hit or two anyway, a rare one is culled at 10%.
local function cull(o)
	local as = math.max(o.CullMultiplier or 1, 1)
	if as == 1 or build.calcsTab.mainEnv.enemyDB:Flag(nil, "Condition:RareOrUnique") then return as end
	return 1 / (1 - (1 - 1 / as) * data.gameConstants.CullingStrikeRareThreshold / data.gameConstants.CullingStrikeNormalThreshold)
end
local function second(o, skill)
	if not (skill and skill.skillData and skill.skillData.showAverage) then return (o.CombinedDPS or 0) / math.max(o.CullMultiplier or 1, 1) * cull(o) end
	local speed = o.HitSpeed or o.Speed or 0
	if speed <= 0 or speed == math.huge then return o.CombinedAvg or o.CombinedDPS or 0 end
	return ((o.TotalDPS or 0) + (o.ImpaleDPS or 0) * speed + (o.TotalDotDPS or 0)) * cull(o) * (o.ReservationDpsMultiplier or 1)
end
-- Path of Building works out what an Ancestral Boost adds, and then leaves it out of the damage of a weapon: the factor stands in the output of
-- the character, the damage is made with the one of the hand, and that one stays 1. The day it is put right there, both are the same.
local BOOSTS = { "FistOfWarDamageEffect", "AncestralCallDamageEffect", "AncestralEmpowermentDamageEffect", "AncestralEmpowermentCombinedDamageEffect" }
local function boosted(o)
	local hand, r = o.MainHand, 1
	for _, k in ipairs(hand and hand.allMult and BOOSTS or {}) do if o[k] and hand[k] and hand[k] > 0 then r = r * o[k] / hand[k] end end
	return r
end
local function damage(o)
	local env = build.calcsTab.mainEnv
	return second(o, env.player.mainSkill) * boosted(o) + (o.Minion and second(o.Minion, env.minion and env.minion.mainSkill) or 0) * math.max(o.ActiveMinionLimit or 1, 1)
end
local IMMUNE = 1e9  -- the hit somebody survives who is immune to that kind of damage: endless, and nobody can count with that (facts.IMMUNE)
-- Everything facts.py wants to know, and what of it a change moved: { name = { from, to } }
local function facts(o)
	local r = {}
	for k, v in pairs(REQUEST.facts) do
		local minion = v:match("^Minion%.(.*)")
		local n = tonumber(minion and (o.Minion or {})[minion] or not minion and o[v]) or 0
		r[k] = n == n and math.min(n, IMMUNE) or 0
	end
	for _, e in ipairs{ "fire", "cold", "lightning", "chaos" } do if r[e] >= IMMUNE then r[e .. "_res"], r[e .. "_over"] = 0, 0 end end  -- more of it does nothing then
	r.land = 100 * (1 - math.min(o.AverageNotHitChance or o.EvadeChance or 0, 95) / 100) * (1 - math.min(o.EffectiveAverageBlockChance or 0, 95) / 100)
	return r
end
local function apart(was, o)
	local now, r = facts(o), {}
	for k, n in pairs(now) do if k ~= "land" and math.abs(n - was[k]) > .001 then r[k] = { was[k], n } end end
	return { moved = r, land = { was.land, now.land } }
end
-- Survival: the hits a character survives, how often one lands at all, and how much Block and Deflect take off. Path of Building's own
-- total (TotalEHP) counts whole hits and jumps by 5% for nothing. Armour, resistances, Life and Energy Shield are in the first part already.
local function lasts(o)
	local n = function(k) return math.min(math.max(o[k] or 1, 1), IMMUNE) end
	local elements = (n("FireMaximumHitTaken") * n("ColdMaximumHitTaken") * n("LightningMaximumHitTaken")) ^ (1 / 3)
	local hit = 1 - math.min(o.AverageNotHitChance or o.EvadeChance or 0, 95) / 100
	local block = 1 - math.min(o.EffectiveAverageBlockChance or 0, 95) / 100 * (o.BlockEffect or 100) / 100
	local deflect = (o.DeflectChance or 0) < 100 and 1 - (o.DeflectChance or 0) * (o.DeflectEffect or 0) / 10000 or 1  -- at 100% the hits above have it
	local physical, chaos = n("PhysicalMaximumHitTaken"), n("ChaosMaximumHitTaken")
	if chaos >= IMMUNE then chaos = 2 * math.max(physical, elements) end  -- worth a lot, and still a number that grows with the others
	return physical ^ .4 * elements ^ .4 * chaos ^ .2 / hit / math.max(block, .05) / deflect
end

local out = build.calcsTab.mainOutput
local groups = build.skillsTab.socketGroupList
-- A skill is known by its group, never by its place in the list. Path of Building takes the skill an item grants out of the list together with the
-- item and puts it back at the end, as a new group. So one belt taken off moves every skill behind it up by one.
local function same(a, b)
	if a == b then return true end
	local x, y = a and a.gemList[1], b and b.gemList[1]
	return x and y and a.source and a.source == b.source and x.nameSpec == y.nameSpec and a.slot == b.slot or false
end
local function place(group)
	for i, g in ipairs(groups) do if g == group then return i end end
	for i, g in ipairs(groups) do if same(g, group) then return i end end
	local name = group.source and group.gemList[1] and group.gemList[1].nameSpec  -- the new item brings the same skill
	for i, g in ipairs(groups) do if name and g.source and g.gemList[1] and g.gemList[1].nameSpec == name then return i end end
end
local function groupOf(name)
	for _, g in ipairs(groups) do if g.gemList[1] and g.gemList[1].nameSpec == name then return g, g.gemList[1] end end
end
local function itemOf(name)
	for slot, s in pairs(build.itemsTab.slots) do
		if s.selItemId and s.selItemId ~= 0 and not slot:find("Swap") and not slot:find(" 2$") then
			local item = build.itemsTab.items[s.selItemId]
			if item and (item.name or ""):find(name, 1, true) then return item end
		end
	end
	for _, item in pairs(build.itemsTab.items) do if (item.name or ""):find(name, 1, true) then return item end end
end
-- Path of Building counts everything three times over: for its totals, for the page with the calculations, and to be ready for a click in the
-- tree. Here nobody looks at the page, and the last one is made when a passive is asked for. Nor does the window have to be drawn each time.
do local calcs, last = build.calcsTab.calcs, nil
	local whole, ready = calcs.buildOutput, calcs.getMiscCalculator
	calcs.buildOutput = function(b, mode, ...) if mode == "CALCS" and last then return last end last = whole(b, mode, ...) return last end
	calcs.getMiscCalculator = function(b)
		local real
		return function(...) real = real or ready(b) return real(...) end, last and last.player.output
	end
end
-- An enemy is blinded for as long as something of the character keeps doing it, a skill of an item above all. So this is asked again with every
-- count: the moment a belt that blinds comes off, the blind is gone too. Path of Building has the chance for each skill, only not the answer.
local BLIND, EFFECT, LASTS, rates = "conditionEnemyBlinded", "overrideBuffBlinded", 4, {}  -- LASTS: seconds. rates: hits in a second of the main skills
local blind = {}  -- by whom, how often, with what effect, and whether it needs a hit on the player first
local function blinds()
	local env, r = build.calcsTab.mainEnv, { often = 0, effect = 100 }
	if not (env and env.player and env.player.activeSkillList) then return r end
	local strongest = 0
	for _, s in ipairs(env.player.activeSkillList) do
		local g, struck = s.activeEffect.grantedEffect, false
		for _, set in ipairs(g.statSets or {}) do for _, c in ipairs(set.constantStats or {}) do if c[1] == "cast_when_hit_%" and c[2] >= 100 then struck = true end end end
		local chance = math.min(s.skillModList:Sum("BASE", s.skillCfg, "BlindChance"), 100) / 100
		local n = (rates[g.name] or 0) * LASTS
		local often = chance <= 0 and 0 or struck and (s.skillData.cooldown or 0) < LASTS and chance or n > 0 and n < 1e6 and 1 - (1 - chance) ^ n or 0
		if often >= .5 then
			local more = 0
			for _, b in ipairs(s.buffList or {}) do for _, m in ipairs(b.modList or {}) do if m.name == "BlindEffect" and type(m.value) == "number" then more = more + m.value end end end
			if often > r.often then r.often, r.by, r.struck = often, g.name, struck end
			strongest = math.max(strongest, more)
		end
	end
	-- What makes a blind stronger: that of the one skill that blinds, and what counts for all of them. Path of Building adds a support twice
	for _, m in ipairs(env.enemyDB:Tabulate("INC", nil, "BlindEffect")) do if not tostring(m.mod.source):find("^Skill:") then strongest = strongest + m.value end end
	r.effect = 100 + strongest
	return r
end
local first, bases = groups[1], {}
local function counted()
	wipeGlobalCache()
	build.outputRevision, build.buildFlag = build.outputRevision + 1, false
	build.calcsTab:BuildOutput()
end
local function count(group)
	group = group or first
	for _ = 1, 2 do  -- once more when the skill only came back with its item while this was counted
		local there = place(group)
		build.mainSocketGroup = there or 1
		counted()
		if config.varControls[BLIND] then
			blind = blinds()
			local on, effect = blind.often >= .5 or nil, nil
			if said[BLIND] then on, blind.by = config.input[BLIND], nil end  -- the player knows better
			if on and not said[EFFECT] then effect = blind.effect end
			if config.input[BLIND] ~= on or config.input[EFFECT] ~= effect then config.input[BLIND], config.input[EFFECT] = on, effect config:BuildModList() counted() end
		end
		if there or not place(group) then break end
	end
	local o = build.calcsTab.mainOutput
	return (not group or place(group)) and damage(o) or 0, lasts(o), o  -- a skill that went with its item does nothing any more
end
-- Damage is measured on the first of the skills that does any.
for _, name in ipairs(REQUEST.skills) do
	local i = groupOf(name)
	if i and count(i) > 0 then first = i answer.first = name break end
end
if not answer.first then
	local best = 0
	for _, g in ipairs({ unpack(groups) }) do if g.gemList[1] then local dps = count(g) if dps > best then best, first, answer.first = dps, g, g.gemList[1].nameSpec end end end
end
-- What was worn before is back on: { slot = item }. The skills of an item only come back when something is counted, so nobody looks for them before that.
local function dress(was)
	local slots, changed = build.itemsTab.slots, false
	for name, id in pairs(was) do if slots[name].selItemId ~= id then slots[name]:SetSelItemId(id) changed = true end end
	if changed then build.itemsTab:PopulateSlots() count() end
end
local function base(group)
	local k = group or 0
	if not bases[k] then local a, b, o = count(group) bases[k] = { a, b, o, facts(o) } end
	return bases[k][1], bases[k][2], bases[k][3], bases[k][4]
end
-- What a fight brings by itself, so that nobody has to know a switch for it: Energy Shield for who has it, and the ailments that the hits of the main
-- skills keep on an enemy at least half of the time. A Freeze or Electrocution has to be built up first, that is no answer from here.
do local function assume(name, by, often)
		if said[name] or config.input[name] ~= nil or not config.varControls[name] then return end
		config.input[name] = true
		answer.assumed[#answer.assumed + 1] = { switch = name, by = by, often = often }
	end
	if (out.EnergyShield or 0) > .1 * (out.Life or 0) then assume("conditionHaveEnergyShield", "", 1) end
	local mine, best = { answer.first }, {}
	for _, name in ipairs(REQUEST.skills) do if name ~= answer.first then mine[#mine + 1] = name end end
	for _, name in ipairs(mine) do
		local i, o = groupOf(name), nil
		if i then local ok, _, _, now = pcall(count, i) o = ok and now end
		if o then for _, who in ipairs{ o, o.Minion or {} } do
			local hits = (who.HitSpeed or who.Speed or 0) * (who.HitChance or 100) / 100 * (who == o and 1 or math.max(o.ActiveMinionLimit or 1, 1))
			if who == o then rates[name] = hits end
			for _, a in ipairs{ "Shock", "Chill", "Ignite", "Bleed", "Poison" } do
				local chance, n = math.min(who[a .. "Chance"] or 0, 100) / 100, hits * (who[a .. "Duration"] or 0)
				local often = chance > 0 and n > 0 and n < 1e6 and 1 - (1 - chance) ^ n or 0  -- did one of the hits of the last seconds bring it?
				if often > (best[a] or { 0 })[1] then best[a] = { often, name } end
			end
		end end
	end
	for a, var in pairs{ Shock = "Shocked", Chill = "Chilled", Ignite = "Ignited", Bleed = "Bleeding", Poison = "Poisoned" } do
		if best[a] and best[a][1] >= .5 then assume("conditionEnemy" .. var, best[a][2], best[a][1]) end
	end
	table.sort(answer.assumed, function(a, b) return a.switch < b.switch end)
	if answer.assumed[1] then config:BuildModList() end
	count()
	if blind.by then answer.assumed[#answer.assumed + 1] = { switch = BLIND, by = blind.by, often = blind.often, struck = blind.struck and 1 or 0, effect = blind.effect } end
	out = build.calcsTab.mainOutput
end
local function against(a, b, dps, ehp) return { dps > 0 and a / dps - 1 or 0, ehp > 0 and b / ehp - 1 or 0 } end
do local dps, ehp, o = base() answer.stats.damage, answer.stats.survival = dps, ehp
	for _, k in ipairs{"ActiveMinionLimit", "AverageNotHitChance", "EffectiveAverageBlockChance", "DeflectChance"} do answer.stats[k] = tonumber(o[k]) or 0 end
	answer.stats.minions = o.Minion and (o.Minion.CombinedDPS or 0) > 0 and 1 or 0 end
for k, v in pairs(REQUEST.want) do answer.stats[k] = math.min(tonumber(out[v]) or 0, IMMUNE) end
-- What is shown is the character of today. What changes are worth is counted with the resistances of the act that comes next.
if REQUEST.ahead ~= REQUEST.penalty then
	config.input.resistancePenalty = REQUEST.ahead config:BuildModList() bases = {} count()
end
do local _, _, o, now = base() out, answer.now = o, now end

-- The other skills that deal damage or have minions, to be sure before a line is called useless.
local hurting
local function others()
	if not hurting then
		hurting = {}
		for _, g in ipairs({ unpack(groups) }) do
			if not same(g, first) and g.enabled ~= false and g.gemList[1] then local ok, dps, _, o, now = pcall(base, g) if ok and (dps > 0 or o.Minion) then hurting[#hurting + 1] = { g, g.gemList[1].nameSpec, dps, now } end end
		end
		count()
	end
	return hurting
end

-- What Path of Building thinks of one stat line, for the skill it just counted: can it read it, what is it about, does it belong to another
-- kind of skill or weapon, and which of its conditions are switches of a fight that are off now.
local switch, theirs = {}, {}  -- every condition and number the player can set, about the character and about the enemy: the name of the switch
for _, k in ipairs{"ifCond", "ifMult", "ifEnemyCond", "ifEnemyMult", "var", "implyCond"} do for _, v in ipairs(OPTIONS) do if v.var then
	local list, enemy = v[k], k:find("Enemy") or v.var:find("Enemy")
	if k == "var" then list = v.type == "check" and v.var:gsub("^conditionEnemy", ""):gsub("^condition", "") end  -- some say it only in their name
	for _, name in ipairs(type(list) == "table" and list or { list or nil }) do local map = enemy and theirs or switch map[name] = map[name] or v.var end
end end end
for _, k in ipairs{"Power", "Frenzy", "Endurance"} do switch[k .. "Charge"] = "use" .. k .. "Charges" end
-- What the build decides by itself: weapons, items, the kind of skill. Everything else that is off may be true in a fight
local DECIDED = { "^Using", "^Dual", "^Unarmed", "HandAttack$", "HigherThan", "Highest", "^ConnectedTo", "^Wielding", "IsEmpty$", "^GemCorrupted", "JewelIn$", "^SupportedBy", "Skill$", "^SelfCast", "^HaveIronReflexes", "^HaveAvatar", "^HaveResolute", "^Unencumbered", "^NoRunicWard", "^HaveEnergyShield" }
local ABOUT = { SkillType = 1, SkillName = 1, SkillId = 1, SkillPart = 1, GemTag = 1, BaseFlag = 1, ModFlagOr = 1, KeywordFlagAnd = 1, SocketedIn = 1, ItemCondition = 1, MonsterTag = 1, PerStat = 1, PercentStat = 1, StatThreshold = 1 }
local function named(t, n) for k, v in pairs(t) do if v == n then return k end end end
local function words(tag)
	if tag.type == "SkillType" then return named(SkillType, tag.skillType or (tag.skillTypeList or {})[1]) end
	local v = tag.var or tag.varList or tag.skillName or tag.skillNameList or tag.stat or tag.statList or tag.gemTag or tag.baseFlag or tag.itemSlot or tag.type
	return type(v) == "table" and table.concat(v, " or ") or tostring(v)
end
local function off(names, enemy)  -- the switch, or false when there is none, for a condition that a fight can switch on or off. nil when the character decides it
	if not enemy then for _, n in ipairs(names) do
		if n == "FullLife" and out.ChaosInoculation or n == "HaveEnergyShield" and (out.EnergyShield or 0) == 0 then return nil end
	end end
	for _, n in ipairs(names) do local s = (enemy and theirs or switch)[n] if s then return s end end
	for _, n in ipairs(names) do for _, p in ipairs(DECIDED) do if n:find(p) then return nil end end end
	return false
end
local function weigh(m, db, cfgs, r, of)  -- one modifier against one actor
	r.names[#r.names + 1] = (of or "") .. m.name
	local fits, open, kind, given
	for _, cfg in ipairs(cfgs) do
		if AND64(cfg.flags or 0, m.flags or 0) ~= (m.flags or 0) then for k, v in pairs(ModFlag) do if AND64(m.flags, v) == v and AND64(cfg.flags or 0, v) ~= v and not k:find("Mask") then kind = k end end
		elseif not MatchKeywordFlags(cfg.keywordFlags or 0, m.keywordFlags or 0) then for k, v in pairs(KeywordFlag) do if AND64(m.keywordFlags, v) == v and AND64(cfg.keywordFlags or 0, v) ~= v and not k:find("Match") then kind = k end end
		else
			fits, given = true, {}
			for _, tag in ipairs(m) do if tag.type ~= "SlotName" and tag.type ~= "Limit" and tag.type ~= "GlobalEffect" then
				local one = { name = m.name, type = "BASE", value = 1, flags = m.flags, keywordFlags = m.keywordFlags, copyTable(tag) }
				local ok, v = pcall(db.EvalMod, db, one, cfg)
				local enemy, names, s = tag.actor == "enemy", tag.varList or { tag.var }, nil
				if not ABOUT[tag.type] then s = off(names, enemy) end
				if ok and v and v ~= 0 then  -- "while not on Full Life" is true for as long as nobody says anything about it
					if tag.neg and s ~= nil and not said[s or ""] then given[#given + 1] = { words(tag), tag.type, enemy, true, s or "" } end
				else
					if s ~= nil then
						open = open or {} open[#open + 1] = { words(tag), tag.type, enemy, tag.neg and true or false, s or "" }
					else kind = (tag.neg and "not " or "") .. words(tag) end
				end
			end end
			if not kind then break end
		end
	end
	if kind then r.kind[#r.kind + 1] = kind end
	for _, o in ipairs(open or {}) do r.open[#r.open + 1] = o end
	if not kind then for _, o in ipairs(given or {}) do r.given[#r.given + 1] = o end end
end
local function look(line)
	local env = build.calcsTab.mainEnv
	local skill, r = env.player.mainSkill, { read = 0, names = {}, open = {}, kind = {}, given = {} }
	local mods, extra = modLib.parseMod(line)
	if not mods or not mods[1] or extra then return r end
	r.read = 1
	for _, m in ipairs(mods) do
		local inner = type(m.value) == "table" and m.value.mod
		if m.name == "MinionModifier" and inner then
			local s = env.minion and env.minion.mainSkill
			if s then weigh(inner, s.skillModList or env.minion.modDB, { s.skillCfg or {} }, r, "Minion.") else r.names[#r.names + 1] = "Minion." .. inner.name r.kind[#r.kind + 1] = "Minion" end
		elseif inner then r.names[#r.names + 1] = m.name  -- for an enemy, an ally or an aura: that needs a look of its own
		else weigh(m, skill.skillModList, { skill.skillCfg or {}, skill.weapon1Cfg, skill.weapon2Cfg }, r) end
	end
	return r
end

-- Each gives back: did it work, the skill to look at, and how to undo it.
local change
change = {
	gemlevel = function(name, by) local i, g = groupOf(name) if g then local was = g.level base(i) g.level = was + by return true, i, function() g.level = was end end end,
	gemquality = function(name, to) local i, g = groupOf(name) if g then local was = g.quality base(i) g.quality = to return true, i, function() g.quality = was end end end,
	itemquality = function(name, to) local it = itemOf(name) if it then local was = it.quality base() it.quality = to it:BuildAndParseRaw() return true, nil, function() it.quality = was it:BuildAndParseRaw() end end end,
	rune = function(name, new) local it = itemOf(name) local old, to = new:match("^(.-)|(.*)$")
		if it and it.runes then for k, r in ipairs(it.runes) do if r == old then base() it.runes[k] = to it:UpdateRunes() it:BuildAndParseRaw()
			return true, nil, function() it.runes[k] = old it:UpdateRunes() it:BuildAndParseRaw() end end end end end,
	-- One stat line more, as if it stood on a ring: what is "+30 to maximum Life" worth?
	line = function(words)
		local list = config.configSets[config.activeConfigSetId].customModsList
		if not list then return end
		base()
		if not list[1] then list[1] = { title = "Default", enabled = true, text = "" } end
		local was = list[1].text
		list[1].text = words config:BuildModList()
		return true, nil, function() list[1].text = was config:BuildModList() end
	end,
	stat = function(words) return change.line(words) end,
	-- Without what is worn in that slot.
	off = function(slot) local s = build.itemsTab.slots[slot] if s and s.selItemId ~= 0 then base() local was = s.selItemId s:SetSelItemId(0) build.itemsTab:PopulateSlots() return true, nil, function() dress({ [slot] = was }) end end end,
}

-- Penetration does nothing against an enemy without resistances, and that is the enemy of all the other tests. So those lines are counted
-- against Path of Building's ordinary boss as well: what they bring there, for the first skill that has something from it.
local function pierced(words)
	local list, was, gain, undo = { { first } }, {}, 0
	for _, s in ipairs(others()) do list[#list + 1] = s end
	local ok, err = pcall(function()
		config.input.enemyIsBoss = "Boss" config:BuildModList()
		for i, s in ipairs(list) do was[i] = count(s[1]) end
		_, _, undo = change.line(words)
		for i, s in ipairs(list) do local n = count(s[1]) if was[i] > 0 and n / was[i] - 1 > .0005 then gain = { n / was[i] - 1, s[2] or "" } break end end
	end)
	config.input.enemyIsBoss = ENEMY
	if undo then undo() else config:BuildModList() end
	if not ok then error(err, 0) end
	return gain ~= 0 and gain or nil
end

-- Another item in the place of what is worn: damage and survival against now, each hit survived against now, then Life and Energy Shield, 1 when it was dressed up
local HITS, start = { "PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken", "LightningMaximumHitTaken", "ChaosMaximumHitTaken" }, {}
local function hit(o, k) return math.min(math.max(o[k] or 1, 1), IMMUNE) end
for _, k in ipairs(HITS) do start[k] = hit(out, k) end
local finds = REQUEST.items and json.decode(REQUEST.items) or {}
-- The skills an item brings: what each of them is worth here, in damage and survival, and what it deals alone (own, a share of the first skill). Nothing at all means that no number has it, and somebody has to say so.
local function brought(slot)
	local list, dps, ehp = {}, count()
	for _, g in ipairs({ unpack(groups) }) do
		local gem = g.gemList[1]
		if gem and g.source and tostring(g.source):find("^Item:") and g.enabled ~= false and (not slot or slot[g.slot or ""]) and not same(g, first) then
			g.enabled = false
			local ok, a, b = pcall(count)
			g.enabled = true
			local fine, alone, _, o = pcall(count, g)  -- and what it deals when nothing else is used
			local own = fine and dps > 0 and (alone > 0 or (tonumber(o.AverageDamage) or 0) > 0) and alone / dps or nil
			local ge = gem.grantedEffect or gem.gemData and gem.gemData.grantedEffect or {}
			if ok then list[#list + 1] = { name = gem.nameSpec, slot = g.slot or "", damage = a > 0 and dps / a - 1 or 0, survival = b > 0 and ehp / b - 1 or 0, own = own, than = answer.first, does = ge.description or "" } end
		end
	end
	return list
end
local owned  -- the same for what is worn today, asked once
-- every: also what it does for each of the other main skills, a weapon is there for all of them
local function wear(n, key, every)
	local dps, ehp = base()
	local mine = {}
	for _, name in ipairs(every and REQUEST.skills or {}) do local i = groupOf(name) if i and i.enabled ~= false then
		local ok, d, _, _, now = pcall(base, i)
		if ok and d > 0 then mine[#mine + 1] = { i, name, d, now } end
	end end
	if not owned then owned = brought() count() end
	local slots, was, on = build.itemsTab.slots, {}, false
	for name, s in pairs(slots) do was[name] = s.selItemId end
	local ok, r = pcall(function()
		for _, it in ipairs(finds[n][1] and finds[n] or { finds[n] }) do build.importTab:ImportItem(it) end  -- several at once: a find, and what was changed elsewhere to make room for it
		local left = {}
		for name, s in pairs(slots) do if s.selItemId ~= was[name] then
			for k, list in pairs(build.itemsTab.items[s.selItemId] or {}) do if type(list) == "table" and tostring(k):match("ModLines$") then
				for _, l in ipairs(list) do if l.extra and l.line then left[#left + 1] = l.line end end
			end end
		end end
		if left[1] then answer.left[key] = left end
		-- Fair: a new weapon or armour gets the quality and the runes of the old one where it has less, the player would do that anyway
		local dressed = 0
		for name, s in pairs(slots) do if s.selItemId ~= was[name] then
			on = true
			local new, old = build.itemsTab.items[s.selItemId], build.itemsTab.items[was[name]]
			if new and old and new.base and (new.base.weapon or new.base.armour) then
				if not new.corrupted and (new.quality or 0) < (old.quality or 0) then new.quality = old.quality dressed = 1 end
				if new.runes then
					for k = 1, new.itemSocketCount or 0 do
						local mine = (old.runes or {})[k] or (old.runes or {})[1]
						if mine and mine ~= "None" and (not new.runes[k] or new.runes[k] == "None") then new.runes[k] = mine dressed = 1 end
					end
				end
				if dressed == 1 then new:UpdateRunes() new:BuildAndParseRaw() end
			end
		end end
		if not on then error("Path of Building does not know this item") end
		local a, b, o = count()
		answer.seen[key] = apart(answer.now, o)
		local r = against(a, b, dps, ehp)
		for _, k in ipairs(HITS) do r[#r + 1] = hit(o, k) / start[k] - 1 end
		r[#r + 1] = o.Life or 0  r[#r + 1] = o.EnergyShield or 0  r[#r + 1] = dressed
		if every then
			local list = {}
			for k, s in ipairs(mine) do local d, _, x = count(s[1]) list[k] = { name = s[2], gain = d / s[3] - 1, was = s[4], now = facts(x) } end
			answer.seen[key].skills = list
		end
		local there, gone = {}, {}
		for name, s in pairs(slots) do if s.selItemId ~= was[name] then there[name] = true end end
		for _, g in ipairs(owned) do if there[g.slot] then gone[#gone + 1] = g end end
		answer.seen[key].brought, answer.seen[key].gone = brought(there), gone
		return r
	end)
	dress(was)
	if not ok then error(r, 0) end
	return r
end

-- The synergy map has tests of its own (synergy.lua). What they find goes into answer.map, in any shape.
answer.map = {}
local more = REQUEST.more and assert(loadstring(REQUEST.more, "@synergy.lua"))({ build = build, config = config, groups = groups, first = first, count = count, base = base, damage = damage, lasts = lasts,
	facts = facts, apart = apart, against = against, groupOf = groupOf, place = place, same = same, weigh = weigh, change = change, switch = switch }) or {}
local ready = false  -- is the character as it is counted, for the skill that all is measured on? Then the next passives need no new start
for _, t in ipairs(REQUEST.tests) do
	local key, kind, x, y = t[1], t[2], t[3], t[4]
	if kind ~= "nodes" then ready = false end
	local ok, r = pcall(function()
		if more[kind] then answer.map[key] = more[kind](x, y) return end
		if kind == "wear" then return wear(tonumber(x), key, y) end
		if kind == "save" then  -- the whole build as Path of Building writes it, without what it knows about the account
			build.savers.Import = nil  build.importLink = nil
			count()
			answer.xml = assert(build:SaveDB("code"))
			return
		end
		if kind == "skill" then local i = groupOf(x) if not i then return end local dps, _, o = base(i) return { dps, o.Minion and (o.Minion.CombinedDPS or 0) > 0 and 1 or 0 } end
		if kind == "reads" then  -- for each line of a passive: 1 when Path of Building understands it, 0 when it counts for nothing
			local n, r = build.spec.nodes[tonumber(x)], {}
			for i = 1, #n.sd do local m = n.mods[i] r[i] = m and m.list and not m.extra and 1 or 0 end
			return r
		end
		if kind == "nodes" then
			local dps, ehp, _, now = base()
			if not ready then count() ready = true end
			local add = {}
			for id in tostring(y):gmatch("%d+") do local n = build.spec.nodes[tonumber(id)] if n then add[n] = true end end
			local o = build.calcsTab:GetMiscCalculator()({ addNodes = add })
			answer.seen[key] = apart(now, o)
			return against(damage(o), lasts(o), dps, ehp)
		end
		local done, group, undo = change[kind](x, y)
		if not done then return end
		local fine, res = pcall(function()
			local dps, ehp, _, now = base(group)
			local a, b, o = count(group)
			local seen = apart(now, o)
			if kind == "stat" then
				seen.line = look(x)
				if seen.line.read == 1 and not seen.line.open[1] and math.abs(a - dps) <= dps * .0005 and not next(seen.moved) then
					undo() undo = nil others()
					if table.concat(seen.line.names, " "):find("Penetration") then seen.line.pierce = pierced(x) end
					local _, _, back = change.line(x)
					undo = back
					for _, s in ipairs(others()) do  -- nothing for the first skill: for any other one?
						local n, _, o = count(s[1])
						if math.abs(n - s[3]) > s[3] * .0005 or next(apart(s[4], o).moved) then seen.line.other = { s[2], s[3] > 0 and n / s[3] - 1 or 0 } break end
					end
				end
			end
			answer.seen[key] = seen
			return against(a, b, dps, ehp)
		end)
		if undo then undo() end
		if not fine then error(res, 0) end
		return res
	end)
	if ok and r then answer.gains[key] = r elseif not ok then answer.trouble[key] = tostring(r) end
end
return answer
