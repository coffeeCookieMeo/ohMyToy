-- Run from the repository root with Lua 5.3+ or Fengari.
local tick, toggle
local valid = function() return true end
local function wrap(value)
    return { get = function() return value end }
end
local health = { CurrentValue = 100 }
local attributes = { IsValid = valid, Health_Max = 100 }
function attributes:GetPropertyValue(name)
    if name == "Health" then return wrap(health) end
end
local ability = { IsValid = valid, SpawnedAttributes = { wrap(attributes) } }
local pawn = { IsValid = valid, AbilitySystemComponent = ability, GetAddress = function() return 101 end }
local controller = { IsValid = valid, Pawn = pawn }
local player = { IsValid = valid, PlayerController = controller }
local instance = { IsValid = valid, LocalPlayers = { wrap(player) } }
function FindFirstOf(class)
    assert(class == "GameEngine")
    return { IsValid = valid, GameInstance = instance }
end
local paused = false
function StaticFindObject()
    return { IsValid = valid, IsGamePaused = function() return paused end }
end
Key = { F9 = 120 }
function RegisterKeyBind(key, callback)
    assert(key == Key.F9)
    toggle = callback
end
function LoopInGameThreadWithDelay(ms, callback)
    assert(ms == 100)
    tick = callback
end

local realPrint, rows, closed = print, {}, false
local flushOK = true
print = function() end
os.getenv = function() return "mock-temp" end
io.open = function(_, mode)
    if mode == "r" then return nil end
    assert(mode == "w")
    return {
        write = function(_, row) rows[#rows + 1] = row; return true end,
        flush = function() return flushOK end,
        close = function() closed = true end,
    }
end
dofile("mods/PBZHealthTrace/Scripts/main.lua")
tick()
assert(#rows == 0)
toggle()
tick()
health.CurrentValue = 83
tick()
controller.Pawn = nil
tick()
controller.Pawn = pawn
paused = true
tick()
toggle()
tick()
assert(closed and #rows == 3)
assert(rows[1]:find('"seq":1,"hp":100', 1, true))
assert(rows[2]:find('"seq":2,"hp":83', 1, true))
assert(rows[3]:find('"life":"pbz-2","seq":4,"hp":83,"max_hp":100,"active":false', 1, true))
closed, paused = false, false
toggle()
health.CurrentValue = 0
tick()
health.CurrentValue = 100
tick()
assert(rows[4]:find('"life":"pbz-1","seq":1,"hp":0', 1, true))
assert(rows[5]:find('"life":"pbz-2","seq":2,"hp":100', 1, true))
flushOK = false
tick()
tick()
assert(closed and #rows == 6)
closed, flushOK = false, true
toggle()
for i = 1, 6001 do tick() end
assert(closed and #rows == 6006)
realPrint("PBZHealthTrace: mock recorder passed")
