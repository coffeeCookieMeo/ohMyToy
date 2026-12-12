-- Run from the repository root. Optionally pass a generated training mod to test its bundle.
local tick, toggle, opened, closed
local hero = { Id = "private-id", Vitality = 90.6, VitalityLimit = 100,
               InPlay = true, IsValid = function() return true end }
function FindFirstOf(name)
    assert(name == "TrainingHero")
    return hero
end
Key = { F9 = 120 }
function RegisterKeyBind(key, fn) assert(key == Key.F9); toggle = fn end
function LoopInGameThreadWithDelay(ms, fn) assert(ms == 100); tick = fn end

local rows = {}
local output = print
print = function() end
os.getenv = function(key) assert(key == "TEMP"); return "mock" end
os.date = function(fmt) assert(fmt == "!%Y%m%d-%H%M%S"); return "20261212-100618" end
io.open = function(path, mode)
    if mode == "r" then return nil end
    assert(mode == "w")
    opened = path
    return {
        write = function(_, row) rows[#rows + 1] = row; return true end,
        flush = function() return true end,
        close = function() closed = true end,
    }
end

if arg[1] then
    dofile(arg[1])
else
    local ue = dofile("telemetry/ue.lua")
    local adapter = dofile("tests/fixtures/training.lua")
    local record = dofile("telemetry/recorder.lua")
    record("training", "TRAININGHealthTrace", adapter, ue)
end
toggle()
assert(opened:match("^mock/training%-health%-%d+%-%d+%-1%.jsonl$"), opened)
tick()
hero.Vitality = 75
tick()
hero.Vitality = 0/0
tick()
hero.Vitality = 45
tick()
hero.Id = "other"
tick()
hero.InPlay = false
tick()
hero.InPlay = "true"
tick()
hero.InPlay, hero.Id = true, {}
tick()
hero.Id = "other"
hero.IsValid = function() error("stale reference") end
tick()
hero.IsValid = function() return true end
tick()
toggle()
assert(closed and #rows == 6)
assert(rows[1]:find('"life":"training-1","seq":1,"hp":91', 1, true))
assert(rows[3]:find('"life":"training-2","seq":4', 1, true))
assert(rows[4]:find('"life":"training-3","seq":5', 1, true))
assert(rows[5]:find('"active":false', 1, true))
assert(rows[6]:find('"life":"training-4","seq":10', 1, true))
assert(not table.concat(rows):find("private-id", 1, true))
for _, row in ipairs(rows) do output(row:sub(1, -2)) end
