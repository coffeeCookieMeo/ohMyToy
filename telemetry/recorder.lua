return function(game, modName, adapter, ue)
    local currentTrace
    local lastStatus
    local seq, life, previousIdentity, previousHealth = 0, 0, nil, nil
    local maxSamples = 6000

    local function sampleHealth()
        local id, hp, cap, active = adapter(ue)
        if not id then return nil, tostring(hp or "waiting for player") end
        -- Never keep a UE object alive between ticks or put an address in the trace.
        if not ((type(id) == "number" and id ~= 0 and math.abs(id) < math.huge)
                or (type(id) == "string" and id ~= "")) then
            return nil, "invalid player identity"
        end
        if type(active) ~= "boolean" or type(hp) ~= "number" or type(cap) ~= "number"
                or not (hp >= 0 and hp <= cap and cap > 0 and cap < 1e9) then
            return nil, "invalid health sample"
        end
        return id, math.floor(hp + 0.5), math.max(1, math.floor(cap + 0.5)), active
    end

    local function stop()
        if currentTrace then currentTrace:close() end
        currentTrace = nil
        lastStatus = nil
        previousIdentity, previousHealth = nil, nil
    end

    local function record()
        if not currentTrace then return end
        seq = seq + 1
        local ok, identity, hp, cap, active = pcall(sampleHealth)
        local status = ok and (identity and "sampling" or hp) or tostring(identity)
        if status ~= lastStatus then
            print("[" .. modName .. "] " .. status .. "\n")
            lastStatus = status
        end
        if ok and identity then
            if identity ~= previousIdentity or (previousHealth == 0 and hp > 0) then
                life = life + 1
            end
            previousIdentity, previousHealth = identity, hp
            local row = string.format(
                '{"life":"%s-%d","seq":%d,"hp":%d,"max_hp":%d,"active":%s}\n',
                game, life, seq, hp, cap, tostring(active))
            if not currentTrace:write(row) or not currentTrace:flush() then
                print("[" .. modName .. "] trace write failed\n")
                stop()
                return
            end
        else
            -- Missing samples advance the sequence and force a new baseline.
            previousIdentity, previousHealth = nil, nil
        end
        if seq >= maxSamples then
            stop()
            print("[" .. modName .. "] stopped at sample limit\n")
        end
    end

    local function toggle()
        if currentTrace then
            stop()
            print("[" .. modName .. "] stopped\n")
            return
        end
        local root = os.getenv("TEMP")
        if not root or root == "" then
            print("[" .. modName .. "] TEMP is not set\n")
            return
        end
        local stamp = os.date("!%Y%m%d-%H%M%S")
        for suffix = 1, 100 do
            local path = root .. "/" .. game .. "-health-" .. stamp .. "-" .. suffix .. ".jsonl"
            local existing = io.open(path, "r")
            if existing then
                existing:close()
            else
                currentTrace = io.open(path, "w")
                if currentTrace then
                    seq, life = 0, 0
                    print("[" .. modName .. "] recording " .. path .. "\n")
                else
                    print("[" .. modName .. "] cannot create " .. path .. "\n")
                end
                return
            end
        end
        print("[" .. modName .. "] no available trace filename\n")
    end

    if type(LoopInGameThreadWithDelay) == "function" and type(RegisterKeyBind) == "function" then
        RegisterKeyBind(Key.F9, toggle)
        LoopInGameThreadWithDelay(100, record)
    else
        print("[" .. modName .. "] compatible UE4SS timer/keybind API is unavailable\n")
    end
end
