-- Fictional game for offline tests. Vitals are plain properties, with no GAS.
return function(ue)
    local hero = FindFirstOf("TrainingHero")
    if not ue.valid(hero) then return nil, "waiting for hero" end
    return hero.Id, hero.Vitality, hero.VitalityLimit, hero.InPlay
end
