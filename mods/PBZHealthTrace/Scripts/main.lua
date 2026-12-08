-- Optional UE4SS health recorder. Its only output is a bounded local JSONL trace.
local UE = require("UEHelpers")
local currentTrace
local seq, life, previousPawn, previousHealth = 0, 0, nil, nil
local maxSamples = 6000

local function valid(object)
    return object ~= nil and object:IsValid()
end

local function unwrap(value)
    if type(value) == "userdata" and type(value.get) == "function" then
        return value:get()
    end
    return value
end

local function numberAttribute(attributes, name)
    local ok, value = pcall(function() return attributes[name] end)
    if not ok or value == nil then return nil end
    value = unwrap(value)
    if type(value) == "number" then return value end
    return tonumber(value.CurrentValue)
end

local function sampleHealth()
    local controller = UE:GetPlayerController()
    if not valid(controller) then return nil end
    local pawn = controller.Pawn
    if not valid(pawn) then return nil end
    local gameplay = StaticFindObject("/Script/Engine.Default__GameplayStatics")
    if not valid(gameplay) then return nil end
    local paused = gameplay:IsGamePaused(pawn)
    if type(paused) ~= "boolean" then return nil end
    local ability = pawn.AbilitySystemComponent
    if not valid(ability) then
        local abilityClass = StaticFindObject("/Script/GameplayAbilities.AbilitySystemComponent")
        if not valid(abilityClass) then return nil end
        ability = pawn:GetComponentByClass(abilityClass)
    end
    if not valid(ability) then return nil end
    local sets = ability.SpawnedAttributes
    if not sets then return nil end
    for index = 1, #sets do
        local attributes = unwrap(sets[index])
        if valid(attributes) then
            local hp = numberAttribute(attributes, "Health")
            local cap = numberAttribute(attributes, "Health_Max")
            if hp and cap and hp >= 0 and hp <= cap and cap > 0 and cap < 1e9 then
                return pawn, math.floor(hp + 0.5), math.max(1, math.floor(cap + 0.5)), not paused
            end
        end
    end
end

local function stop()
    if currentTrace then currentTrace:close() end
    currentTrace = nil
    previousPawn, previousHealth = nil, nil
end

local function record()
    if not currentTrace then return end
    seq = seq + 1
    local ok, pawn, hp, cap, active = pcall(sampleHealth)
    if ok and pawn then
        if pawn ~= previousPawn or (previousHealth == 0 and hp > 0) then
            life = life + 1
        end
        previousPawn, previousHealth = pawn, hp
        local row = string.format(
            '{"life":"pbz-%d","seq":%d,"hp":%d,"max_hp":%d,"active":%s}\n',
            life, seq, hp, cap, tostring(active))
        if not currentTrace:write(row) then
            print("[PBZHealthTrace] trace write failed")
            stop()
            return
        end
        currentTrace:flush()
    else
        -- Missing samples advance the sequence and force a new baseline.
        previousPawn, previousHealth = nil, nil
    end
    if seq >= maxSamples then stop() end
end

local function toggle()
    if currentTrace then
        stop()
        print("[PBZHealthTrace] stopped")
        return
    end
    local root = os.getenv("TEMP")
    if not root or root == "" then return end
    local stamp = os.date("!%Y%m%d-%H%M%S")
    for suffix = 1, 100 do
        local path = root .. "/pbz-health-" .. stamp .. "-" .. suffix .. ".jsonl"
        local existing = io.open(path, "r")
        if existing then
            existing:close()
        else
            currentTrace = io.open(path, "w")
            if currentTrace then
                seq, life = 0, 0
                print("[PBZHealthTrace] recording " .. path)
            end
            return
        end
    end
end

if type(LoopInGameThreadWithDelay) == "function" and type(RegisterKeyBind) == "function" then
    RegisterKeyBind(Key.F9, toggle)
    LoopInGameThreadWithDelay(100, record)
else
    print("[PBZHealthTrace] compatible UE4SS timer/keybind API is unavailable")
end
