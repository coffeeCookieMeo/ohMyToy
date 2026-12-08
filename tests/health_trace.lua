-- Run from the repository root with Lua 5.3+ or Fengari.
local tick, toggle
local valid = function() return true end
local attributes = { IsValid = valid, Health = { CurrentValue = 100 }, Health_Max = 100 }
local ability = { IsValid = valid, SpawnedAttributes = { attributes } }
local pawn = { IsValid = valid, AbilitySystemComponent = ability }
local controller = { IsValid = valid, Pawn = pawn }
package.preload.UEHelpers = function()
    return { GetPlayerController = function() return controller end }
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
print = function() end
os.getenv = function() return "mock-temp" end
io.open = function(_, mode)
    if mode == "r" then return nil end
    assert(mode == "w")
    return {
        write = function(_, row) rows[#rows + 1] = row; return true end,
        flush = function() end,
        close = function() closed = true end,
    }
end
dofile("mods/PBZHealthTrace/Scripts/main.lua")
tick()
assert(#rows == 0)
toggle()
tick()
attributes.Health.CurrentValue = 83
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
realPrint("PBZHealthTrace: mock recorder passed")
