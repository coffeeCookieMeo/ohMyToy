-- Stateless UE helpers. Resolve the current pawn on every game-thread tick.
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

local function localPawn()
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
    return pawn, not paused
end

local function gasHealth(pawn, healthName, maxName)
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
            local hp = numberAttribute(attributes, healthName)
            local cap = numberAttribute(attributes, maxName)
            if hp and cap and hp >= 0 and hp <= cap and cap > 0 and cap < 1e9 then
                return hp, cap
            end
        end
    end
    return nil, "no health in " .. #sets .. " attribute sets"
end

return { localPawn = localPawn, gasHealth = gasHealth, numberAttribute = numberAttribute,
         unwrap = unwrap, valid = valid }
