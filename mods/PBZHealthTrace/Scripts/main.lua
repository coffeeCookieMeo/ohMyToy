-- Optional UE4SS health recorder. Its only output is a bounded local JSONL trace.
local currentTrace
local lastStatus
local seq, life, previousPawn, previousHealth = 0, 0, nil, nil
local maxSamples = 6000

local function valid(object)
    return object ~= nil and object:IsValid()
end

local function unwrap(value)
    if value == nil or type(value) == "number" then return value end
    local ok, inner = pcall(function() return value:get() end)
    if ok and inner ~= nil then return inner end
    return value
end

local function numberAttribute(attributes, name)
    local ok, value = pcall(function() return attributes:GetPropertyValue(name) end)
    if not ok or value == nil then
        ok, value = pcall(function() return attributes[name] end)
    end
    if not ok or value == nil then return nil end
    value = unwrap(value)
    if type(value) == "number" then return value end
    if value then return tonumber(value.CurrentValue) end
end

local function sampleHealth()
    local engine = FindFirstOf("GameEngine")
    if not valid(engine) then return nil, "waiting for engine" end
    local instance = engine.GameInstance
    if not valid(instance) then return nil, "waiting for game instance" end
    local players = instance.LocalPlayers
    if not players or #players == 0 then return nil, "waiting for local player" end
    local player = unwrap(players[1])
    if not valid(player) then return nil, "invalid local player" end
    local controller = player.PlayerController
    if not valid(controller) then return nil, "waiting for controller" end
    local pawn = controller.Pawn
    if not valid(pawn) then return nil, "waiting for pawn" end
    local gameplay = StaticFindObject("/Script/Engine.Default__GameplayStatics")
    if not valid(gameplay) then return nil, "missing GameplayStatics" end
    local paused = gameplay:IsGamePaused(controller)
    if type(paused) ~= "boolean" then return nil, "unknown pause state" end
    local ability = pawn.AbilitySystemComponent
    if not valid(ability) then
        local abilityClass = StaticFindObject("/Script/GameplayAbilities.AbilitySystemComponent")
        if not valid(abilityClass) then return nil, "missing ability class" end
        ability = pawn:GetComponentByClass(abilityClass)
    end
    if not valid(ability) then return nil, "waiting for ability system" end
    local sets = ability.SpawnedAttributes
    if not sets then return nil, "missing attribute sets" end
    for index = 1, #sets do
        local attributes = unwrap(sets[index])
        if valid(attributes) then
            local hp = numberAttribute(attributes, "Health")
            local cap = numberAttribute(attributes, "Health_Max")
            if hp and cap and hp >= 0 and hp <= cap and cap > 0 and cap < 1e9 then
                return pawn:GetAddress(), math.floor(hp + 0.5), math.max(1, math.floor(cap + 0.5)), not paused
            end
        end
    end
    return nil, "no health in " .. #sets .. " attribute sets"
end

local function stop()
    if currentTrace then currentTrace:close() end
    currentTrace = nil
    lastStatus = nil
    previousPawn, previousHealth = nil, nil
end

local function record()
    if not currentTrace then return end
    seq = seq + 1
    local ok, pawn, hp, cap, active = pcall(sampleHealth)
    local status = ok and (pawn and "sampling" or hp) or tostring(pawn)
    if status ~= lastStatus then
        print("[PBZHealthTrace] " .. status .. "\n")
        lastStatus = status
    end
    if ok and pawn then
        if pawn ~= previousPawn or (previousHealth == 0 and hp > 0) then
            life = life + 1
        end
        previousPawn, previousHealth = pawn, hp
        local row = string.format(
            '{"life":"pbz-%d","seq":%d,"hp":%d,"max_hp":%d,"active":%s}\n',
            life, seq, hp, cap, tostring(active))
        if not currentTrace:write(row) or not currentTrace:flush() then
            print("[PBZHealthTrace] trace write failed\n")
            stop()
            return
        end
    else
        -- Missing samples advance the sequence and force a new baseline.
        previousPawn, previousHealth = nil, nil
    end
    if seq >= maxSamples then
        stop()
        print("[PBZHealthTrace] stopped at sample limit\n")
    end
end

local function toggle()
    if currentTrace then
        stop()
        print("[PBZHealthTrace] stopped\n")
        return
    end
    local root = os.getenv("TEMP")
    if not root or root == "" then
        print("[PBZHealthTrace] TEMP is not set\n")
        return
    end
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
                print("[PBZHealthTrace] recording " .. path .. "\n")
            else
                print("[PBZHealthTrace] cannot create " .. path .. "\n")
            end
            return
        end
    end
    print("[PBZHealthTrace] no available trace filename\n")
end

if type(LoopInGameThreadWithDelay) == "function" and type(RegisterKeyBind) == "function" then
    RegisterKeyBind(Key.F9, toggle)
    LoopInGameThreadWithDelay(100, record)
else
    print("[PBZHealthTrace] compatible UE4SS timer/keybind API is unavailable\n")
end
