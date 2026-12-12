-- Phantom Blade Zero, Steam Build 26936481.
return function(ue)
    local pawn, active = ue.localPawn()
    if not pawn then return nil, active end
    local hp, cap = ue.gasHealth(pawn, "Health", "Health_Max")
    if not hp then return nil, cap end
    return pawn:GetAddress(), hp, cap, active
end
