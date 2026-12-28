#@ SimpleGraphic
-- Starts Path of Building exactly as usual, from its own folder, and adds one thing: a timer that downloads the character every few
-- minutes while the page is open. No file of Path of Building is changed. It uses its own login and its own rate limits, and the answer
-- lands in poe_api_response.json as it does after a click on the import button.
--
-- WRAECLASTR_AUTO is the folder for the two text files below. With WRAECLASTR_HIDDEN=1 nobody sees it (display/hidden.py): then it loads
-- no pictures, never saves anything but a renewed login, and closes when the page asks or has been gone for five minutes.
--
-- want.txt    written by the page:    alive, every, character, request, characters, login, quit  (one key=value per line)
-- status.txt  written by this script: beat, state, busy, note, and when it last tried and did an import, a list, a login
-- login.txt   written by this script: the address where the player logs in. sync.py takes it away at once and opens it in their browser
--
-- Windows hands this file to Path of Building as an argument. On Linux it stands as Launch.lua in a folder of links to the real one,
-- where the real Launch.lua is called Launch_pob.lua (display/hidden.py makes that folder).

local WINDOWS = jit.os == "Windows"
local HIDDEN = os.getenv("WRAECLASTR_HIDDEN") == "1"
local AUTO = assert(os.getenv("WRAECLASTR_AUTO"), "WRAECLASTR_AUTO is not set") .. "/"
if HIDDEN then
	-- Nobody looks at it, so no picture has to reach the graphics card.
	local image = {}
	image.__index = image
	function NewImageHandle() return setmetatable({}, image) end
	function image:Load() self.valid = true end
	function image:Unload() self.valid = false end
	function image:IsValid() return self.valid end
	function image:SetLoadingPriority() end
	function image:ImageSize() return 1, 1 end
	DrawImage, DrawImageQuad = function() end, function() end

	-- The login. Path of Building waits for the answer of the website in a script of its own and opens the browser itself. From here nobody
	-- would see that browser, so the address goes to the page or to setup, and nothing about it into the clipboard or a log.
	function OpenURL(url)
		if not url:find("^https://www%.pathofexile%.com/oauth/authorize%?") then return end
		local f = io.open(AUTO .. "login.txt", "w")
		if f then f:write(url, "\n") f:close() end
	end
	function Copy() end
	function SetForeground() end
	local print = ConPrintf
	function ConPrintf(fmt, ...)
		local ok, text = pcall(string.format, fmt, ...)
		if ok and not text:lower():find("oauth") then print("%s", text) end
	end
	local launchSub = LaunchSubScript
	function LaunchSubScript(text, ...)
		-- One minute is short for somebody who has to find a password first.
		if text:find("OAuth", 1, true) and text:find("socket", 1, true) then text = text:gsub("os%.time%(%) %+ 60", "os.time() + 300", 1) end
		return launchSub(text, ...)
	end
end

if WINDOWS then
	local pobFolder = GetRuntimePath()
	-- Path of Building finds its settings and builds next to its own Launch.lua, so it must not see this folder.
	GetScriptPath = GetRuntimePath
	local realLaunchSubScript = LaunchSubScript
	function LaunchSubScript(text, functions, ...)
		if type(functions) == "string" and functions:find("GetScriptPath", 1, true) then
			-- The "#@" header is only legal on the first line, so it has to go before anything is put in front.
			text = "GetScriptPath = GetRuntimePath " .. text:gsub("^#[^\n]*", "", 1)
		end
		return realLaunchSubScript(text, functions, ...)
	end
	-- Its loaders always look next to the starting script, so hand them the full path instead.
	for _, name in ipairs({ "LoadModule", "PLoadModule" }) do
		local real = _G[name]
		_G[name] = function(file, ...)
			if not file:match("^%a:") then file = pobFolder .. "/" .. file end
			return real(file, ...)
		end
	end
	SetWorkDir(pobFolder)
end
-- The first line of Path of Building starts with "#", which newer versions of LuaJIT do not skip by themselves.
local start = assert(io.open(WINDOWS and "Launch.lua" or "Launch_pob.lua", "rb"))
local source = start:read("*a"):gsub("^#[^\n]*", "")
start:close()
assert(loadstring(source, "@Launch.lua"))()
if HIDDEN then
	function launch:CanExit() return true end
	function launch:OnExit() end
	function launch:CheckForUpdate() end -- updates are for when the player has it open
end
local startedAt = os.time()

local MIN_GAP = 20 -- seconds between two downloads, whoever asks
local nextTick, nextBeat = 0, 0
local lastTry, lastOk, renewFails = 0, 0, 0
local lastList, lastListOk, lastSign, lastSignOk = 0, 0, 0, 0
local heard = { request = startedAt - 1, characters = startedAt - 1, login = startedAt - 1 } -- the last wish of each kind that was taken up
local busySince, signing
local state, note = "starting", ""

local lastWant = {} -- Python swaps the file while this reads it. A look that fails once is no wish to stop
local function readWant()
	local want = {}
	local f = io.open(AUTO .. "want.txt", "r")
	if not f then return lastWant end
	if f then
		for line in f:lines() do
			local k, v = line:match("^(%w+)=(.-)%s*$")
			if k then want[k] = tonumber(v) or v end
		end
		f:close()
	end
	lastWant = want
	return want
end

local function tell(newState, newNote)
	state, note = newState or state, newNote or (newState and "" or note)
	local f = io.open(AUTO .. "status.txt", "w")
	if f then
		f:write(string.format("beat=%d\nstate=%s\nbusy=%d\nnote=%s\nlast_try=%d\nlast_ok=%d\nlast_list=%d\nlast_list_ok=%d\nlast_sign=%d\nlast_sign_ok=%d\n",
			os.time(), state, busySince and 1 or 0, (note:gsub("[\r\n]+", " ")), lastTry, lastOk, lastList, lastListOk, lastSign, lastSignOk))
		f:close()
	end
	nextBeat = GetTime() + 5000
end

-- As after a click on its own button: Path of Building writes the login into its own settings.
local function keepLogin(main)
	main.lastToken, main.lastRefreshToken, main.tokenExpiry = main.api.authToken, main.api.refreshToken, main.api.tokenExpiry
	main:SaveSettings()
end

local function ready()
	local main = launch.main
	if not main.api then
		main.api = new("PoEAPI"):PoEAPI(main.lastToken, main.lastRefreshToken, main.tokenExpiry)
	end
	return main, main.api.authToken and main.api.refreshToken
end

-- download(callback) asks the server of the game for a character or for the list of them, done() notes the time when that worked.
local function fetch(download, done)
	local main, login = ready()
	if not login then
		return tell("login", "Path of Building needs you to log in once")
	end
	busySince = os.time()
	local function answer(body, errMsg, updateSettings)
		busySince = nil
		if updateSettings then keepLogin(main) end
		if errMsg == main.api.ERROR_NO_AUTH then
			tell("login", "Path of Building needs you to log in again")
		elseif errMsg then
			tell("error", tostring(errMsg))
		else
			done()
			tell("ok")
		end
	end
	-- Renew an old login first. Its own download forgets the login when this fails, even if only the internet was down.
	main.api:ValidateAuth(function(valid, renewed)
		if not valid then
			busySince, renewFails = nil, renewFails + 1
			if renewFails >= 3 then
				return tell("login", "Path of Building could not renew its login")
			end
			return tell("error", "could not renew the login, trying again")
		end
		renewFails = 0
		if renewed then keepLogin(main) end
		download(main.api, answer)
	end)
end

local function import(name)
	lastTry = os.time()
	fetch(function(api, answer) api:DownloadCharacter("poe2", name, answer) end, function() lastOk = os.time() end)
end

local function list()
	lastList = os.time()
	fetch(function(api, answer) api:DownloadCharacterList("poe2", answer) end, function() lastListOk = os.time() end)
end

-- The player signs in on the website of the game. Path of Building forgets its old login when that fails, so a good one is left alone.
local function signIn()
	local main = ready()
	lastSign = os.time()
	signing = os.time()
	tell("signing", "waiting for the login on the website of the game")
	main.api:FetchAuthToken(function(_, errMsg)
		signing = nil
		if main.api.authToken and main.api.refreshToken then
			keepLogin(main)
			lastSignOk, renewFails = os.time(), 0
			tell("ok")
		else
			tell("login", "the login did not work" .. (errMsg and errMsg ~= main.api.ERROR_NO_AUTH and ": " .. tostring(errMsg) or ""))
		end
	end)
end

local function tick()
	local now = os.time()
	if busySince and now - busySince > 60 then
		busySince = nil
		tell("error", "no answer from the game server")
	end
	if signing and now - signing > 330 then
		signing = nil
		tell("login", "nobody logged in")
	end
	local want = readWant()
	local function wish(kind) return type(want[kind]) == "number" and want[kind] > heard[kind] end
	local name = want.character and want.character ~= "" and tostring(want.character)
	if HIDDEN and not busySince and not signing and ((tonumber(want.quit) or 0) > startedAt or now - math.max(tonumber(want.alive) or 0, startedAt) > 300) then
		tell("off", "closed")
		return Exit()
	end
	local every = tonumber(want.every) or 300
	-- On the clock (minute 0, 5, 10 and so on), so the coach can look exactly one minute later.
	local due = type(want.alive) == "number" and now - want.alive < 90 and math.floor(now / every) > math.floor(lastTry / every)
	if busySince or signing then
		if GetTime() >= nextBeat then tell() end
	elseif wish("login") then
		heard.login = want.login
		signIn()
	elseif wish("characters") then
		heard.characters = want.characters
		list()
	elseif name and (due or wish("request")) and now - lastTry >= MIN_GAP then
		if wish("request") then heard.request = want.request end
		import(name)
	elseif GetTime() >= nextBeat then
		tell()
	end
end

-- The engine skips every frame while its window has no focus and no background job is running, and this timer would sleep with it.
-- So one job is always there. It naps in short steps, because closing waits for the current one.
local awake
local function stayAwake()
	if awake and launch.subScripts[awake] then return end
	awake = LaunchSubScript([[
		jit.off()
		local ffi = require("ffi")
		if jit.os == "Windows" then ffi.cdef("void Sleep(unsigned long milliseconds);") else ffi.cdef("int poll(void* fds, unsigned long count, int milliseconds);") end
		for _ = 1, 240 do
			if jit.os == "Windows" then ffi.C.Sleep(250) else ffi.C.poll(nil, 0, 250) end
		end
	]], "", "")
	launch:RegisterSubScript(awake)
end

-- While another window is in front, draw once a second instead of flat out, so the game keeps the processor.
local inBackground, rest = function() return HIDDEN end, function() end
pcall(function()
	local ffi = require("ffi")
	if not WINDOWS then
		ffi.cdef("int poll(void* fds, unsigned long count, int milliseconds);")
		rest = function() ffi.C.poll(nil, 0, busySince and 100 or 1000) end
		return
	end
	ffi.cdef([[
		void* GetForegroundWindow(void);
		unsigned long GetWindowThreadProcessId(void* window, unsigned long* process);
		unsigned long GetCurrentProcessId(void);
		void Sleep(unsigned long milliseconds);
	]])
	local user32, me, owner = ffi.load("user32"), ffi.C.GetCurrentProcessId(), ffi.new("unsigned long[1]")
	inBackground = function()
		if HIDDEN then return true end -- on its own desktop it is always in front
		owner[0] = 0
		user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), owner)
		return owner[0] ~= me
	end
	rest = function() ffi.C.Sleep(busySince and 100 or 1000) end
end)

-- Nobody sees an error message on a hidden screen, so it goes into the status file.
local realError = launch.ShowErrMsg
function launch:ShowErrMsg(fmt, ...)
	local ok, text = pcall(string.format, fmt, ...)
	pcall(tell, "error", "Path of Building says: " .. (ok and text or tostring(fmt)))
	return realError(self, fmt, ...)
end

local realFrame = launch.OnFrame
function launch:OnFrame()
	realFrame(self)
	if inBackground() then rest() end
	if self.main and self.main.userPath then stayAwake() end
	if self.main and self.main.userPath and GetTime() >= nextTick then
		nextTick = GetTime() + 1000
		local ok, err = pcall(tick)
		if not ok then
			busySince, signing = nil, nil
			pcall(tell, "error", tostring(err))
		end
	end
end
