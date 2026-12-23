-- Path of Building without a screen, for engine.py. Files can only be read, and the one with the login not even that.
-- REQUEST comes from Python: character (JSON text), penalty and ahead (what an act takes off the resistances, now and where gear is
-- judged for), skills, fight, want, tests, items, lua (folder of the Lua libraries).
-- The answer is a table: stats, first, strange, gains, left (the lines of an item it cannot read), trouble.
local open, preload = io.open, package.preload
function io.open(name, mode)
	if (mode or "r"):find("[wa+]") or tostring(name):lower():find("settings%.xml") then return nil, name .. ": No such file or directory" end
	return open(name, mode)
end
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
local answer = { stats = {}, strange = {}, gains = {}, left = {}, trouble = {}, skills = {} }
for _, k in ipairs(REQUEST.fight) do
	if not config.varControls[k] then answer.strange[#answer.strange + 1] = k end
	config.input[k] = true
end
config:BuildModList()
build.buildFlag = true
run("OnFrame") well()

-- Damage: the player's, and the minions' when the skill has some.
local function damage(o)
	local mine = o.CombinedDPS or 0
	local theirs = o.Minion and o.Minion.CombinedDPS or 0
	return mine + theirs * math.max(o.ActiveMinionLimit or 1, 1)
end
-- Survival: the hits a character survives, how often one lands at all, and how much Block and Deflect take off. Path of Building's own
-- total (TotalEHP) counts whole hits and jumps by 5% for nothing. Armour, resistances, Life and Energy Shield are in the first part already.
local function lasts(o)
	local n = function(k) return math.max(o[k] or 1, 1) end
	local elements = (n("FireMaximumHitTaken") * n("ColdMaximumHitTaken") * n("LightningMaximumHitTaken")) ^ (1 / 3)
	local hit = 1 - math.min(o.AverageNotHitChance or o.EvadeChance or 0, 95) / 100
	local block = 1 - math.min(o.EffectiveAverageBlockChance or 0, 95) / 100 * (o.BlockEffect or 100) / 100
	local deflect = (o.DeflectChance or 0) < 100 and 1 - (o.DeflectChance or 0) * (o.DeflectEffect or 0) / 10000 or 1  -- at 100% the hits above have it
	return n("PhysicalMaximumHitTaken") ^ .4 * elements ^ .4 * n("ChaosMaximumHitTaken") ^ .2 / hit / math.max(block, .05) / deflect
end

local out = build.calcsTab.mainOutput
for k, v in pairs(REQUEST.want) do answer.stats[k] = tonumber(out[v]) or 0 end
local groups = build.skillsTab.socketGroupList
local function groupOf(name)
	for i, g in ipairs(groups) do if g.gemList[1] and g.gemList[1].nameSpec == name then return i, g.gemList[1] end end
end
local function itemOf(name)
	for _, item in pairs(build.itemsTab.items) do if (item.name or ""):find(name, 1, true) then return item end end
end
local first, bases = 1, {}
local function count(group)
	build.mainSocketGroup = group or first
	build.buildFlag = true
	run("OnFrame")
	local o = build.calcsTab.mainOutput
	return damage(o), lasts(o), o
end
-- Damage is measured on the first of the skills that does any.
for _, name in ipairs(REQUEST.skills) do
	local i = groupOf(name)
	if i and count(i) > 0 then first = i answer.first = name break end
end
if not answer.first then
	local best = 0
	for i, g in ipairs(groups) do if g.gemList[1] then local dps = count(i) if dps > best then best, first, answer.first = dps, i, g.gemList[1].nameSpec end end end
end
local function base(group)
	local k = group or 0
	if not bases[k] then bases[k] = { count(group) } end
	return bases[k][1], bases[k][2], bases[k][3]
end
local function against(a, b, dps, ehp) return { dps > 0 and a / dps - 1 or 0, ehp > 0 and b / ehp - 1 or 0 } end
do local dps, ehp, o = base() answer.stats.damage, answer.stats.survival = dps, ehp
	for _, k in ipairs{"ActiveMinionLimit", "AverageNotHitChance", "EffectiveAverageBlockChance", "DeflectChance"} do answer.stats[k] = tonumber(o[k]) or 0 end
	answer.stats.minions = o.Minion and (o.Minion.CombinedDPS or 0) > 0 and 1 or 0 end
-- What is shown is the character of today. What changes are worth is counted with the resistances of the act that comes next.
if REQUEST.ahead ~= REQUEST.penalty then
	config.input.resistancePenalty = REQUEST.ahead config:BuildModList() bases = {} count()
end
out = build.calcsTab.mainOutput

-- Each gives back: did it work, the skill to look at, and how to undo it.
local change = {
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
	-- Without what is worn in that slot.
	off = function(slot) local s = build.itemsTab.slots[slot] if s and s.selItemId ~= 0 then base() local was = s.selItemId s:SetSelItemId(0) build.itemsTab:PopulateSlots() return true, nil, function() s:SetSelItemId(was) build.itemsTab:PopulateSlots() end end end,
}

-- Another item in the place of what is worn: damage and survival against now, each hit survived against now, then Life and Energy Shield, 1 when it was dressed up
local HITS, start = { "PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken", "LightningMaximumHitTaken", "ChaosMaximumHitTaken" }, {}
for _, k in ipairs(HITS) do start[k] = math.max(out[k] or 1, 1) end
local finds = REQUEST.items and json.decode(REQUEST.items) or {}
local function wear(n, key)
	local dps, ehp = base()
	local slots, was, on = build.itemsTab.slots, {}, false
	for name, s in pairs(slots) do was[name] = s.selItemId end
	build.importTab:ImportItem(finds[n])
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
			for k = 1, new.itemSocketCount or 0 do
				local mine = (old.runes or {})[k] or (old.runes or {})[1]
				if mine and mine ~= "None" and (not new.runes[k] or new.runes[k] == "None") then new.runes[k] = mine dressed = 1 end
			end
			if dressed == 1 then new:UpdateRunes() new:BuildAndParseRaw() end
		end
	end end
	local a, b, o = count()
	local r = against(a, b, dps, ehp)
	for _, k in ipairs(HITS) do r[#r + 1] = math.max(o[k] or 1, 1) / start[k] - 1 end
	r[#r + 1] = o.Life or 0  r[#r + 1] = o.EnergyShield or 0  r[#r + 1] = dressed
	for name, s in pairs(slots) do if s.selItemId ~= was[name] then s:SetSelItemId(was[name]) end end
	if not on then error("Path of Building does not know this item") end
	return r
end

for _, t in ipairs(REQUEST.tests) do
	local key, kind, x, y = t[1], t[2], t[3], t[4]
	local ok, r = pcall(function()
		if kind == "wear" then return wear(tonumber(x), key) end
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
			local dps, ehp = base() count()
			local add = {}
			for id in tostring(y):gmatch("%d+") do local n = build.spec.nodes[tonumber(id)] if n then add[n] = true end end
			local o = build.calcsTab:GetMiscCalculator()({ addNodes = add })
			return against(damage(o), lasts(o), dps, ehp)
		end
		local done, group, undo = change[kind](x, y)
		if not done then return end
		local dps, ehp = base(group)
		local a, b = count(group)
		undo()
		return against(a, b, dps, ehp)
	end)
	if ok and r then answer.gains[key] = r elseif not ok then answer.trouble[key] = tostring(r) end
end
return answer
