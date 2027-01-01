-- Game-side presentation only. All objects belong to this controller, and the
-- engine's world-UI attachment projects them with the hero and camera.
local M = {}
local HUD = {}
HUD.__index = HUD

local sampleIcons = {"Boon_Hephaestus_27", "Boon_Hephaestus_30"}
local colours = {
    backing = { 20, 15, 25, 255 },
    Life = { 235, 53, 67, 255 },
    Magick = { 71, 183, 244, 255 },
    primed = { 157, 83, 223, 255 },
    armour = { 245, 196, 81, 255 },
}
-- Source dimensions in the 1080p package manifests. Vanilla uses the
-- 480x270 rectangle at scale 4 for a 1920x1080 backdrop.
local rectangleWidth, rectangleHeight, iconWidth = 480, 270, 150

function M.new(game, geometry, preview, log, catalog)
    local entries, timed, dynamic, blastKeys, clips, order, hexes = {}, {}, {}, {}, {}, {}, {}
    for index, entry in ipairs(catalog) do
        entries[entry.id] = entry
        order[entry.id] = index
        if entry.mode == "hex" then hexes[#hexes+1] = entry end
        if entry.blast then blastKeys[entry.name] = entry.id end
        for _, weapon in ipairs(entry.clip or {}) do clips[weapon] = entry end
        if not entry.mode then
            if entry.heroSuffix or entry.targetPrefix or entry.targetSuffix then dynamic[#dynamic+1] = entry
            else timed[entry.id] = entry end
        end
    end
    return setmetatable({
        catalog=catalog, entries=entries, timed=timed, dynamic=dynamic, blastKeys=blastKeys, clips=clips,
        order=order, hexes=hexes,
        poseidonGates=setmetatable({}, {__mode="k"}),
        game = game, geometry = geometry, previewData = preview, log = log,
        objects = {}, cooldowns = {}, pendingPulses = {}, pulses = {}, crossings = {},
        needsBars = true, suspended = true,
    }, HUD)
end

function HUD:owner()
    local game = self.game
    local hero = game.CurrentRun and game.CurrentRun.Hero
    local heroId = hero and hero.ObjectId
    local room = game.CurrentRun and game.CurrentRun.CurrentRoom
    if self.anchors ~= game.ScreenAnchors or self.hero ~= hero or self.heroId ~= heroId or self.room ~= room then
        -- A room change destroys the old engine objects. Numeric IDs can be
        -- reused, so never issue a Destroy for a previous ScreenAnchors table.
        if self.anchors == game.ScreenAnchors and self.anchors and self.room == room then
            self:clearObjects()
        else
            self.objects = {}
        end
        if self.log and self.sample then self.log("HUD Improved: preview ended " .. self.sample.request .. ": room or hero changed") end
        if self.log and (next(self.pulses) or next(self.pendingPulses) or next(self.cooldowns)) then
            self.log("HUD Improved: cooldown tracking and pulses cleared: room or hero changed")
        end
        self.anchors, self.hero, self.heroId, self.room = game.ScreenAnchors, hero, heroId, room
        self.ownerGeneration = (self.ownerGeneration or 0) + 1
        self.cooldowns, self.pendingPulses, self.pulses = {}, {}, {}
        self.sample, self.needsBars, self.suspended = nil, true, true
        self.statusAt = nil
    end
    return heroId ~= nil and self.anchors ~= nil
end

function HUD:remove(key)
    local object = self.objects[key]
    if object then
        self.objects[key] = nil
        self.game.Destroy({ Id = object.id })
    end
end

function HUD:clearObjects()
    local ids = {}
    for _, object in pairs(self.objects) do table.insert(ids, object.id) end
    self.objects = {}
    if #ids > 0 then self.game.Destroy({ Ids = ids }) end
end

function HUD:clearPrefix(prefix)
    for key in pairs(self.objects) do
        if key:sub(1, #prefix) == prefix then self:remove(key) end
    end
end

function HUD:suspendGameplay(reason)
    self:owner()
    if self.log and (next(self.pendingPulses) or next(self.pulses)) then
        self.log("HUD Improved: real pulses suppressed: " .. tostring(reason or "gameplay unavailable"))
    end
    self:clearPrefix("bar:")
    self:clearPrefix("pulse:")
    self.pendingPulses, self.pulses = {}, {}
    self.needsBars, self.suspended = true, true
    -- A cooldown that remains cooling on resume can still complete normally.
    -- A ready state reached while suspended is discarded on resume.
end

function HUD:suspend(reason)
    self:owner()
    self:suspendGameplay(reason)
    self:clearSample(reason or "gameplay unavailable")
end

function HUD:configure(settings)
    self:owner()
    local previous = self.settings
    self.settings = settings
    local _, geometry = self.geometry(settings)
    self.pulseGeometry = geometry
    self.statusAt = nil
    self.needsBars = true
    if not settings.pulse then
        if self.log and (next(self.cooldowns) or next(self.pendingPulses) or next(self.pulses)) then
            self.log("HUD Improved: automatic pulse disabled by settings; cleared cooldown tracking")
        end
        self.cooldowns, self.pendingPulses, self.pulses = {}, {}, {}
        self:clearPrefix("pulse:")
    end
    for key, record in pairs(self.cooldowns) do
        if not self:enabled(record.entry) then self:cooldownReset(key,"ability or category disabled") end
    end
    for id, record in pairs(self.pendingPulses) do
        if not self:enabled(record.entry) then self.pendingPulses[id] = nil end
    end
    for id, pulse in pairs(self.pulses) do
        if not self:enabled(pulse.record.entry) then self.pulses[id] = nil; self:remove("pulse:"..id) end
    end
    if previous and self.sample then self:clearSample("settings changed") end
end

function HUD:object(key, graphic, colour, x, y, w, h, alpha, icon)
    local game = self.game
    local object = self.objects[key]
    if not object then
        local id = game.SpawnObstacle({
            Name = "BlankObstacleWorldGUI", Group = "Combat_UI_World",
            DestinationId = self.heroId, Attach = true, OffsetX = x, OffsetY = y,
            TriggerOnSpawn = false,
        })
        assert(id and id ~= 0, "could not create hero UI obstacle")
        object = { id = id, x = x, y = y }
        self.objects[key] = object
        game.UseableOff({ Id = id })
        game.SetAlpha({ Id = id, Fraction = 0, Duration = 0 })
        game.SetAnimation({ DestinationId = id, Name = graphic })
        game.SetColor({ Id = id, Color = colour, Duration = 0 })
    end
    if object.x ~= x or object.y ~= y then
        game.Attach({ Id = object.id, DestinationId = self.heroId, OffsetX = x, OffsetY = y })
        object.x, object.y = x, y
    end
    if object.w ~= w then
        game.SetScaleX({ Id = object.id, Fraction = w / (icon and iconWidth or rectangleWidth), Duration = 0 })
        object.w = w
    end
    if object.h ~= h then
        game.SetScaleY({ Id = object.id, Fraction = h / (icon and iconWidth or rectangleHeight), Duration = 0 })
        object.h = h
    end
    if object.alpha ~= alpha then
        game.SetAlpha({ Id = object.id, Fraction = alpha, Duration = 0 })
        object.alpha = alpha
    end
    return object
end

function HUD:rectangle(key, colour, x, y, w, h, alpha)
    if w <= 0 or h <= 0 then
        self:remove(key)
        return
    end
    self:object(key, "Backgrounds/rectangle_01", colour, x, y, w, h, alpha, false)
end

function HUD:bar(prefix, kind, bar)
    local key = prefix .. kind .. ":"
    if not bar then self:clearPrefix(key) return end
    local alpha = bar.visible and bar.alpha or 0
    self:rectangle(key .. "back", colours.backing, bar.x, bar.y, bar.w, bar.h, alpha)
    local function segment(name, colour, fraction, farEnd)
        local x, y, w, h = bar.x, bar.y, bar.w, bar.h
        if bar.vertical then
            h = h * fraction
            y = farEnd and (y - bar.h/2 + h/2) or (y + bar.h/2 - h/2)
        else
            w = w * fraction
            x = farEnd and (x + bar.w/2 - w/2) or (x - bar.w/2 + w/2)
        end
        self:rectangle(key .. name, colour, x, y, w, h, alpha)
    end
    segment("fill", colours[kind], bar.fill, false)
    segment("primed", colours.primed, bar.primed, true)
    -- Armour occupies a thin gold strip inside the Life bar, with its own
    -- fraction; it never inflates health or changes the full-Life predicate.
    if kind == "Life" and bar.armour > 0 then
        if bar.vertical then
            self:rectangle(key .. "armour", colours.armour,
                bar.x - bar.w/2 + 1.5, bar.y + bar.h/2 - bar.h*bar.armour/2,
                3, bar.h*bar.armour, alpha)
        else
            self:rectangle(key .. "armour", colours.armour,
                bar.x - bar.w/2 + bar.w*bar.armour/2, bar.y + bar.h/2 - 1.5,
                bar.w*bar.armour, 3, alpha)
        end
    else
        self:remove(key .. "armour")
    end
end

function HUD:stats()
    local game, hero = self.game, self.hero
    local usable = game.GetHeroMaxAvailableMana()
    local maxMana = hero.MaxMana
    -- This function returns available Magick after reservations. Subtract
    -- once from the native MaxMana to get the purple portion.
    local primed = type(maxMana) == "number" and type(usable) == "number"
        and math.max(0, maxMana - usable) or 0
    local life, maxLife = hero.Health, game.GetHeroMaxAvailableHealth()
    -- The native bar shows 0 during the Engraved Pin countdown, while the
    -- hero keeps 1 Health. Match what the player sees.
    if hero.InvulnerableFlags and hero.InvulnerableFlags.BlockDeath then life = 0 end
    if game.IsHealthHidden and game.IsHealthHidden() then life = nil end
    return { life = life, maxLife = maxLife, magick = hero.Mana, usable = usable, primed = primed,
        armour = hero.HealthBuffer }
end

function HUD:refreshBars()
    self.needsBars = false
    if self.settings.layout == "Off" or not (self.settings.showLife or self.settings.showMagick)
        or (self.sample and self.sample.bars) then
        self:clearPrefix("bar:")
        return
    end
    local bars = self.geometry(self.settings, self:stats())
    self:bar("bar:", "Life", bars.Life)
    self:bar("bar:", "Magick", bars.Magick)
end

function HUD:time()
    return self.game._worldTimeUnmodified or 0
end

function HUD:showSample(request)
    self:clearSample("replaced by " .. request)
    self.sample = self.previewData(self.settings, request)
    if not self.sample then
        if self.log then self.log("HUD Improved: preview suppressed: unknown sample " .. tostring(request)) end
        return
    end
    self.sample.start, self.sample.request = self:time(), request
    self.statusAt = nil
    if self.log then
        self.log("HUD Improved: preview started " .. request .. ", hero=" .. tostring(self.heroId)
            .. ", duration=" .. tostring(self.sample.duration))
    end
    if self.sample.bars then
        self:clearPrefix("bar:")
        for _, name in ipairs({ "Life", "Magick" }) do
            local bar = self.sample.bars[name]
            self:bar("sample:", name, bar)
            local object = self.objects["sample:" .. name .. ":back"]
            if object and bar then
                if self.log then
                    self.log(string.format("HUD Improved: preview bar render %s id=%s x=%g y=%g w=%g h=%g alpha=%g",
                        name, tostring(object.id), bar.x, bar.y, bar.w, bar.h, object.alpha))
                end
            end
        end
    end
end

function HUD:clearSample(reason)
    if self.sample then
        if self.log then self.log("HUD Improved: preview ended " .. self.sample.request .. ": " .. tostring(reason or "cleared")) end
        self.sample = nil
        self.statusAt = nil
        self:clearPrefix("sample:")
        self.needsBars = true
    end
end

function HUD:icon(key, graphic, x, pulse, age, y)
    y = y or pulse.y
    -- All phases concern only this private object; the base boon animation,
    -- cooldown overlay, sound, text and gameplay remain untouched.
    -- Linear fades share the same timing for real and synthetic alerts.
    local intensity = math.max(0, math.min(1, age/pulse.fadeIn,
        (pulse.duration-age)/pulse.fadeOut))
    local alpha = pulse.alpha * intensity
    local new = not self.objects[key]
    local object = self:object(key, graphic, {255,255,255,255}, x, y, pulse.size, pulse.size, alpha, true)
    if new then
        if self.log then
            self.log(string.format("HUD Improved: pulse render %s id=%s graphic=%s hero=%s x=%g y=%g size=%g alpha=%g duration=%gs",
                key, tostring(object.id), tostring(graphic), tostring(self.heroId), x, y, pulse.size, alpha, pulse.duration))
        end
    end
end

function HUD:cooldownStamp(key)
    local session = self.game.SessionState
    return session and session.GlobalCooldowns and session.GlobalCooldowns[key]
end

function HUD:enabled(entry)
    return self.settings and self.settings.pulse and self.settings["alertCategory"..entry.category]
        and self.settings["alert"..entry.id]
end

function HUD:equipped(entry)
    if entry.weapon then
        if self.hero and self.hero.Weapons and self.hero.Weapons[entry.weapon] then return self.hero end
        local equipped = self.game.MapState and self.game.MapState.EquippedWeapons
        for _, weapon in ipairs(entry.clip or {}) do
            if equipped and equipped[weapon] then return self.hero end
        end
        return
    end
    local trait = self.hero and self.hero.TraitDictionary and self.game.GetHeroTrait(entry.name)
    if trait and (not entry.slot or trait.Slot == entry.slot) then return trait end
end

function HUD:mayTrack(key)
    if type(key) ~= "string" then return false end
    if self.timed[key] or key == "PoseidonSplash" and self.poseidonGates[coroutine.running() or "main"] then return true end
    for _, entry in ipairs(self.dynamic) do
        if (entry.heroSuffix or entry.targetPrefix) and key:sub(1,#entry.id) == entry.id
            or entry.targetSuffix and key:sub(-#entry.id) == entry.id then return true end
    end
    return false
end

function HUD:matchCooldown(key)
    if type(key) ~= "string" then return end
    local entry = self.timed[key]
    local scoped = key == "PoseidonSplash" and self.poseidonGates[coroutine.running() or "main"]
    if scoped then return self.entries[scoped] end
    if entry then return entry end
    for _, candidate in ipairs(self.dynamic) do
        local id
        if candidate.heroSuffix then
            if self.heroId and key == candidate.id..self.heroId then return candidate end
        elseif candidate.targetPrefix and key:sub(1,#candidate.id) == candidate.id then
            id = tonumber(key:sub(#candidate.id+1))
        elseif candidate.targetSuffix and key:sub(-#candidate.id) == candidate.id then
            id = tonumber(key:sub(1,-#candidate.id-1))
        end
        if id then
            local target = self.game.ActiveEnemies and self.game.ActiveEnemies[id]
            if target and not target.IsDead then return candidate, target, id end
        end
    end
end

-- Callers only record a use while gameplay is allowed, so a suspension that
-- the next tick has not cleared yet is already over. Resuming first also drops
-- anything that became ready while suspended.
function HUD:record(entry, key, target, targetId)
    if self.suspended then self:resume() end
    local trait = self:equipped(entry)
    if not trait then return end
    return {entry=entry, key=key, trait=trait, generation=self.ownerGeneration,
        target=target, targetId=targetId, mode=entry.mode == "poseidonGate" and "time" or entry.mode or "time"}
end

function HUD:validPulseRecord(record)
    if not record or record.generation ~= self.ownerGeneration
        or not self:enabled(record.entry) or self:equipped(record.entry) ~= record.trait then return false end
    if record.familiar and (not self.game.MapState or self.game.MapState.FamiliarUnit ~= record.familiar) then return false end
    if record.entry.id == "FamiliarHoundDig" and record.familiar and (type(record.familiar.ManaDigCount) ~= "number" or type(record.familiar.MaxManaDigsPerEncounter) ~= "number"
        or record.familiar.ManaDigCount >= record.familiar.MaxManaDigsPerEncounter) then return false end
    if record.mode == "gale" and record.trait.RemainingBlocks and record.trait.RemainingBlocks <= 0 then return false end
    if record.target then
        return self.game.ActiveEnemies and self.game.ActiveEnemies[record.targetId] == record.target
            and not record.target.IsDead
    end
    return true
end

function HUD:validCooldown(record)
    return self:validPulseRecord(record)
        and ((record.mode ~= "time" and record.mode ~= "hound") or self:cooldownStamp(record.key) == record.stamp)
        and (record.mode ~= "window" or self.game.SessionState and self.game.SessionState.GlobalCounts
            and self.game.SessionState.GlobalCounts[record.key] == record.windowTable)
end

function HUD:duration(record)
    local entry = record.entry
    if record.mode == "hound" then
        local value = record.familiar and record.familiar[entry.familiarDuration]
        if type(value) == "number" and value > 0 then return value end
        return nil
    end
    if not entry.args then return record.duration end
    local args = record.trait
    for _, part in ipairs(entry.args) do args = args and args[part] end
    if not args or type(args.Cooldown) ~= "number" or (entry.blast and args.Name ~= entry.id) then return end
    local duration = args.Cooldown
    if entry.multiplier then
        duration = duration * self.game.GetTotalHeroTraitValue("OlympianRechargeMultiplier", { IsMultiplier = true })
    end
    return duration
end

-- Static Shock uses the native rolling count, not GlobalCooldowns. Inspect
-- the most recent threshold hits without inserting or pruning native data.
function HUD:windowReady(record)
    local session = self.game.SessionState
    local stamps = session and session.GlobalCounts and session.GlobalCounts[record.key]
    local oldest = stamps and stamps[#stamps - record.threshold + 1]
    return not oldest or oldest + record.duration <= self.game._worldTime
end

function HUD:ready(record)
    if record.mode == "window" then return self:windowReady(record),record.duration end
    if record.mode == "clip" then
        local shots = self:clipShots(record.clipWeapon)
        if shots == nil then return false end
        return shots > 0,record.duration
    end
    if record.mode ~= "time" and record.mode ~= "hound" then return false,record.duration end
    local duration = self:duration(record)
    if not duration then return false end
    return self.game.CheckCooldownNoTrigger(record.key, duration, record.unmodified), duration
end

function HUD:emit(record, allowed, source, reason)
    local id = record.entry.id
    local label = record.entry.blast and "blast" or "cooldown"
    if self.log then
        self.log(string.format("HUD Improved: %s ready transition %s source=%s stamp=%g cooldown=%g",
            label,id,source,record.stamp or 0,record.duration or 0))
    end
    if not allowed or self.suspended or not self:validPulseRecord(record) then
        if self.log then
            self.log("HUD Improved: "..label.." pulse suppressed "..id..": "..
                tostring(reason or (self.suspended and "gameplay suspended") or "disabled or owner changed"))
        end
        return
    end
    -- One active flash per ability even if multiple enemies recover together.
    -- An immediate rearm cannot erase or restart the existing flash.
    local previous = self.pulses[id]
    if previous and self:time()-previous.start >= self.settings.duration/1000 then
        self.pulses[id] = nil
        self:remove("pulse:"..id)
        if self.log then self.log("HUD Improved: pulse expired "..id) end
    end
    -- A previous target or trait can disappear before this new valid ready
    -- edge is rendered. Discard its invalid root instead of coalescing away
    -- the replacement event.
    local active = self.pulses[id]
    if active and not self:validPulseRecord(active.record) then
        self.pulses[id] = nil
        self:remove("pulse:"..id)
    end
    if self.pendingPulses[id] and not self:validPulseRecord(self.pendingPulses[id]) then
        self.pendingPulses[id] = nil
    end
    if self.pendingPulses[id] or self.pulses[id] then
        if self.log then self.log("HUD Improved: cooldown pulse coalesced "..id..": existing flash") end
        return
    end
    self.pendingPulses[id] = record
    self.statusAt = nil
end

function HUD:cooldownStarted(key, duration, allowed, reason, unmodified)
    if type(duration) ~= "number" or not (duration > 0) or duration >= math.huge then return end
    if not self:owner() then return end
    local entry,target,targetId = self:matchCooldown(key)
    if not entry then return end
    local label = entry.blast and "blast" or "cooldown"
    if not self:enabled(entry) or not allowed then
        self.cooldowns[key] = nil
        if entry.blast or self:enabled(entry) then
            if self.log then
                self.log("HUD Improved: "..label.." cooling "..key.." duration="..duration.." suppressed: "..
                    tostring(not self.settings.pulse and "automatic pulses disabled" or reason or "ability disabled"))
            end
        end
        return
    end
    local record = self:record(entry,key,target,targetId)
    local stamp = self:cooldownStamp(key)
    if not record or type(stamp) ~= "number" then return end
    record.stamp,record.duration,record.unmodified = stamp,duration,unmodified == true
    if self.cooldowns[key] and self.cooldowns[key].stamp == stamp then return end
    self.cooldowns[key] = record
    self.statusAt = nil
    if self.log then
        self.log(string.format("HUD Improved: %s cooling %s trait=%s slot=%s stamp=%g duration=%g",
            label,key,entry.name or entry.weapon,tostring(record.trait.Slot),stamp,duration))
    end
end

function HUD:cooldownReset(key, reason)
    if type(key) ~= "string" then return end
    self:owner()
    local record = self.cooldowns[key]
    self.cooldowns[key] = nil
    for id, pending in pairs(self.pendingPulses) do
        if pending.key == key then self.pendingPulses[id] = nil; record = pending end
    end
    for id, pulse in pairs(self.pulses) do
        if pulse.record.key == key then self.pulses[id] = nil; self:remove("pulse:"..id); record = pulse.record end
    end
    if self.log and record then self.log("HUD Improved: cooldown cleared "..key..": "..tostring(reason)) end
end

function HUD:traitRemoved(trait)
    if not trait then return end
    -- A removal can arrive after a room change, when the old object IDs may
    -- already belong to native objects. This drops them without destroying.
    self:owner()
    for key, record in pairs(self.cooldowns) do
        if record.trait == trait then self:cooldownReset(key,"trait removed") end
    end
    for id, record in pairs(self.pendingPulses) do
        if record.trait == trait then self.pendingPulses[id] = nil end
    end
    for id, pulse in pairs(self.pulses) do
        if pulse.record.trait == trait then self.pulses[id] = nil; self:remove("pulse:"..id) end
    end
end

function HUD:observeReadiness(key, allowed, source, reason)
    if not self:owner() then return end
    local record = self.cooldowns[key]
    if not record then
        if self.log and source == "presentation" then self.log("HUD Improved: cooldown readiness ignored "..key..": no matching cooling record") end
        return
    end
    if not self:validCooldown(record) then
        self.cooldowns[key] = nil
        if self.log then self.log("HUD Improved: cooldown readiness ignored "..key..": stale cooldown, owner, target or trait") end
        return
    end
    local ready, duration = self:ready(record)
    if not duration then
        self.cooldowns[key] = nil
        if self.log then self.log("HUD Improved: cooldown readiness ignored "..key..": native readiness unavailable") end
        return
    end
    record.duration = duration
    if not ready then
        if self.log and source == "presentation" then self.log("HUD Improved: cooldown readiness ignored "..key..": early presentation") end
        return
    end
    self.cooldowns[key] = nil
    self:emit(record,allowed,source,reason)
end

function HUD:cooldownBeforeRearm(key, allowed, reason)
    if self.cooldowns[key] then self:observeReadiness(key,allowed,"before-rearm",reason) end
end

function HUD:cooldownPresentation(name, allowed, reason)
    local key = self.blastKeys[name]
    if key then self:observeReadiness(key,allowed,"presentation",reason) end
end

function HUD:cooldownTraitsChanged()
    self:owner()
    self.statusAt = nil
    for key, record in pairs(self.cooldowns) do
        if not self:validCooldown(record) then self.cooldowns[key] = nil
        elseif record.mode == "time" then
            local duration = self:duration(record)
            if duration then record.duration = duration else self.cooldowns[key] = nil end
        end
    end
end

-- Hecuba's native TriggerCooldown writes the stamp immediately before
-- the AI selects a new random duration. Read that field when observing
-- readiness, and disregard encounter-initialization triggers entirely.
function HUD:houndTriggered(key, allowed)
    if not allowed or not self:owner() then return end
    local entry = self.entries[key]
    local familiar = self.game.MapState and self.game.MapState.FamiliarUnit
    if not entry or not self:enabled(entry) or not familiar or familiar.Name ~= "HoundFamiliar" then return end
    local record = self:record(entry,key)
    if not record then return end
    record.familiar,record.stamp,record.duration = familiar,self:cooldownStamp(key),0
    if type(record.stamp) ~= "number" or not self:validPulseRecord(record) then return end
    self.cooldowns[key] = record
    self.statusAt = nil
    if self.log then self.log("HUD Improved: cooldown cooling "..key.." (native familiar use)") end
end

function HUD:windowTriggered(key, duration, threshold, allowed)
    if not self:owner() or not allowed or type(duration) ~= "number" or duration <= 0
        or type(threshold) ~= "number" or threshold < 1 or threshold % 1 ~= 0 then return end
    local entry = self.entries[key]
    if not entry or entry.mode ~= "window" or not self:enabled(entry) then return end
    local record = self:record(entry,key)
    if not record then return end
    record.duration,record.threshold,record.stamp = duration,threshold,self.game._worldTime
    record.windowTable = self.game.SessionState.GlobalCounts and self.game.SessionState.GlobalCounts[key]
    if record.windowTable and not self:windowReady(record) and not self.cooldowns[key] then
        self.cooldowns[key] = record
        self.statusAt = nil
        if self.log then self.log("HUD Improved: cooldown cooling "..key.." (hit window saturated)") end
    end
end

-- Native coroutine recharges have an actual completion edge. Never infer
-- readiness from a guessed deadline or from a loaded already-ready state.
function HUD:beginState(id, duration, allowed)
    if not allowed or not self:owner() then return end
    local entry = self.entries[id]
    if not self:enabled(entry) then return end
    local record = self:record(entry,id)
    if not record then return end
    record.stamp,record.duration = self.game._worldTime,duration or 0
    self.cooldowns[id] = record
    self.statusAt = nil
    if self.log then self.log("HUD Improved: cooldown cooling "..id.." (native recharge started)") end
    return record
end

function HUD:completeState(record, ready, allowed)
    if not record then return end
    if not self:owner() or self.cooldowns[record.key] ~= record then
        if self.log then self.log("HUD Improved: cooldown completion ignored "..record.key..": stale or cancelled recharge") end
        return
    end
    self.cooldowns[record.key] = nil
    if ready then self:emit(record,allowed,"native-completion") end
end

function HUD:hexSnapshot()
    if not self:owner() then return end
    local game = self.game
    for _, entry in ipairs(self.hexes) do
        if self:enabled(entry) then
            local record = self:record(entry,entry.id)
            local trait = record and record.trait
            local weapon = trait and trait.PreEquipWeapons and trait.PreEquipWeapons[1]
            if weapon and (not trait.RemainingUses or trait.RemainingUses > 0) then
                local cost = game.GetManaSpendCost(game.GetWeaponData(self.hero,weapon))
                local charge = game.CurrentRun.SpellCharge
                if type(cost) == "number" and cost > 0 and type(charge) == "number" and charge < cost then
                    record.cost,record.charge = cost,charge
                    return record
                end
            end
        end
    end
end

function HUD:hexCharged(record, allowed)
    if not record or not self:owner() or not self:validPulseRecord(record) then return end
    local game,trait = self.game,record.trait
    local charge = game.CurrentRun.SpellCharge
    if type(charge) ~= "number" or charge < record.cost or charge <= record.charge
        or (trait.RemainingUses and trait.RemainingUses <= 0)
        or (trait.Name == "SpellSummonTrait" and not game.CurrentRun.CurrentRoom.SummonEnemyName)
        or (game.MapState and game.MapState.HostilePolymorph) then return end
    if game.GetWeaponDataValue then
        local ok, enabled = pcall(game.GetWeaponDataValue,{Id=self.heroId,WeaponName=trait.PreEquipWeapons[1],Property="Enabled"})
        if ok and enabled == false then return end
    end
    if self.log then self.log("HUD Improved: cooldown cooling "..record.key.." (Magick threshold crossed)") end
    self:emit(record,allowed,"native-charge")
end

function HUD:ammoSnapshot(weapon, delta)
    if weapon ~= "WeaponLob" or type(delta) ~= "number" or delta <= 0 or not self:owner() then return end
    local entry = self.entries.SkullAmmo
    if not self:enabled(entry) or self.game.GetCurrentAmmo(weapon) > 0 then return end
    return self:record(entry,entry.id)
end

function HUD:ammoRestored(record, allowed)
    if not record or not self:owner() or not self:validPulseRecord(record) then return end
    if self.game.GetCurrentAmmo(record.entry.weapon) <= 0 then return end
    if self.log then self.log("HUD Improved: cooldown cooling SkullAmmo (ammo restored from empty)") end
    self:emit(record,allowed,"native-ammo")
end

function HUD:clipShots(weapon)
    local ok, value = pcall(self.game.GetWeaponProperty,{Id=self.heroId,WeaponName=weapon,Property="ClipShotsRemaining"})
    if ok and type(value) == "number" and value >= 0 then return value end
end

function HUD:clipFired(weapon, allowed)
    if not allowed or not self:owner() then return end
    local entry = self.clips[weapon]
    if not entry or not self:enabled(entry) or not self:equipped(entry) then return end
    local game = self.game
    local ok, interval = pcall(game.GetWeaponDataValue,{Id=self.heroId,WeaponName=weapon,Property="ClipRegenInterval"})
    if not ok or type(interval) ~= "number" or interval <= 0 or self:clipShots(weapon) ~= 0 then return end
    local key = "clip:"..weapon
    if self.cooldowns[key] then return end
    local record = self:record(entry,key)
    if not record then return end
    record.clipWeapon,record.duration,record.stamp = weapon,interval,game._worldTime
    self.cooldowns[key] = record
    self.statusAt = nil
    if self.log then self.log("HUD Improved: cooldown cooling "..key.." (native clip empty)") end
end

function HUD:thresholdSnapshot(id, args)
    if not self:owner() then return end
    local entry = self.entries[id]
    if not self:enabled(entry) then return end
    local record = self:record(entry,id)
    if not record then return end
    if id == "LobImpulse" then
        record.threshold,record.previous = args and args.MaxCharge,record.trait.Charge
    elseif id == "SuitCombo" then
        local data = record.trait.OnWeaponFiredFunctions and record.trait.OnWeaponFiredFunctions.FunctionArgs
        record.effect = data and data.EffectName
        record.threshold = data and data.SelfEffectMaxStacks
        record.previous = self.hero.ActiveEffects and self.hero.ActiveEffects[record.effect] or 0
    end
    if type(record.threshold) == "number" and type(record.previous) == "number" and record.previous < record.threshold then
        record.crossing = self.crossings[id]
        return record
    end
end

function HUD:thresholdReached(record, allowed)
    if not record or not self:owner() or not self:validPulseRecord(record) then return end
    local value = record.entry.id == "LobImpulse" and record.trait.Charge
        or (self.hero.ActiveEffects and self.hero.ActiveEffects[record.effect])
    if type(value) == "number" and value >= record.threshold then
        -- Native calls can nest. The innermost one that crosses reports it.
        local id = record.entry.id
        if self.crossings[id] ~= record.crossing then return end
        self.crossings[id] = (record.crossing or 0) + 1
        if self.log then self.log("HUD Improved: cooldown cooling "..record.key.." (charge threshold crossed)") end
        self:emit(record,allowed,"native-threshold")
    end
end

function HUD:resume()
    if not self.suspended then return end
    self.suspended = false
    for key, record in pairs(self.cooldowns) do
        if not self:validCooldown(record) then self.cooldowns[key] = nil
        else
            local ready, duration = self:ready(record)
            if ready or not duration then
                self.cooldowns[key] = nil
                if self.log then self.log("HUD Improved: cooldown pulse suppressed "..key..": ready while gameplay suspended or cooldown unavailable") end
            else record.duration = duration end
        end
    end
    self.needsBars = true
end

function HUD:trackedStatus()
    if not self:owner() or not self.settings then return {} end
    local now = self:time()
    if self.statusAt and now >= self.statusAt and now-self.statusAt < .2 then return self.statusLines end
    local lines, states = {}, {}
    for _, record in pairs(self.cooldowns) do
        if self:validCooldown(record) then states[record.entry.id] = "recharging" end
    end
    for id in pairs(self.pendingPulses) do states[id] = "ready" end
    for id in pairs(self.pulses) do states[id] = "ready (flash)" end
    for _, entry in ipairs(self.catalog) do
        if self:equipped(entry) then
            local status = not self:enabled(entry) and "disabled" or states[entry.id] or "awaiting observed use"
            lines[#lines+1] = entry.label.." - "..status
        end
    end
    if self.sample and self.sample.request == "cooldown" then
        lines[#lines+1] = "Test cooldown - "..(self:time()-self.sample.start < 2 and "recharging" or "ready (flash)")
    end
    self.statusAt,self.statusLines = now,lines
    return lines
end

function HUD:drawPulses()
    if not next(self.cooldowns) and not next(self.pendingPulses) and not next(self.pulses) then return end
    local now = self:time()
    for key, record in pairs(self.cooldowns) do
        if not self:validCooldown(record) then
            self.cooldowns[key] = nil
            if self.log then self.log("HUD Improved: cooldown cleared "..key..": stale stamp, owner, target or trait") end
        elseif record.mode == "window" then self:observeReadiness(key,true,"window")
        elseif record.mode == "clip" then self:observeReadiness(key,true,"native-clip")
        elseif record.mode == "hound" then self:observeReadiness(key,true,"native-familiar")
        elseif record.mode == "time" then
            local clock = record.unmodified and self.game._worldTimeUnmodified or self.game._worldTime
            if clock > record.stamp + record.duration then self:observeReadiness(key,true,"deadline") end
        end
    end
    for id, record in pairs(self.pendingPulses) do
        self.pendingPulses[id] = nil
        if self:validPulseRecord(record) and not self.pulses[id] then
            self.pulses[id] = { start=now,record=record }
            if self.log then self.log("HUD Improved: "..(record.entry.blast and "blast" or "cooldown").." ready pulse "..id.." confirmed for rendering") end
        end
    end
    if not next(self.pulses) then return end
    local geometry = self.pulseGeometry
    local active = {}
    for id, pulse in pairs(self.pulses) do
        if now-pulse.start >= geometry.duration then
            self.pulses[id] = nil; self:remove("pulse:"..id)
            if self.log then self.log("HUD Improved: pulse expired "..id) end
        elseif not self:validPulseRecord(pulse.record) then
            self.pulses[id] = nil; self:remove("pulse:"..id)
            if self.log then self.log("HUD Improved: pulse suppressed "..id..": trait/owner changed or disabled") end
        else active[#active+1] = id end
    end
    if #active > 1 then
        local order = self.order
        table.sort(active, function(a,b) return order[a] < order[b] end)
    end
    if self.sample and self.sample.pulse and now-self.sample.start >= (self.sample.recharge or 0) then
        for _, id in ipairs(active) do
            if not self.pulses[id].masked then
                if self.log then self.log("HUD Improved: pulse rendering held "..id..": manual pulse preview active") end
                self.pulses[id].masked = true
            end
        end
        self:clearPrefix("pulse:")
        return
    end
    for index,id in ipairs(active) do
        local row = math.floor((index-1)/2)
        local column = (index-1)%2
        local count = math.min(2,#active-row*2)
        local y = geometry.y + row*geometry.separation
        local x = geometry.x + (column-(count-1)/2)*geometry.separation
        local pulse = self.pulses[id]
        local graphic = pulse.record.entry.weapon and pulse.record.entry.icon or pulse.record.trait.Icon or pulse.record.entry.icon
        if graphic then self:icon("pulse:"..id,graphic,x,geometry,now-pulse.start,y) end
    end
end

function HUD:needsTick()
    return self.settings and ((self.settings.layout ~= "Off" and (self.settings.showLife or self.settings.showMagick))
        or self.sample ~= nil
        -- Without bars nothing else would notice that gameplay has resumed.
        or (self.suspended and self.settings.pulse)
        or next(self.objects) ~= nil or next(self.cooldowns) ~= nil
        or next(self.pendingPulses) ~= nil or next(self.pulses) ~= nil)
end

function HUD:tick(allowed, panelOpen, previewRequest, previewAllowed, gameplayReason, previewReason)
    if previewAllowed == nil then previewAllowed = allowed and panelOpen end
    if not self.settings or not self:owner() then
        if self.log and previewRequest then self.log("HUD Improved: preview suppressed: hero or settings unavailable") end
        return
    end
    if allowed then
        self:resume()
    elseif not self.suspended or next(self.pulses) or next(self.pendingPulses) then
        self:suspendGameplay(gameplayReason)
    end
    if not previewAllowed then
        self:clearSample(previewReason or "panel or gameplay unavailable")
        if previewRequest then
            if self.log then self.log("HUD Improved: preview suppressed: " .. tostring(previewReason)) end
        end
    elseif previewRequest then
        self:showSample(previewRequest)
    end
    if self.sample then
        local age = self:time() - self.sample.start
        if age >= self.sample.duration then
            self:clearSample("expired")
        elseif self.sample.pulse and age >= (self.sample.recharge or 0) then
            local pulse = self.sample.pulse
            if self.sample.recharge == 2 and not self.sample.readyReported then
                self.sample.readyReported = true
                if self.log then self.log("HUD Improved: test cooldown ready (manual preview)") end
            end
            age = age - (self.sample.recharge or 0)
            for index = 1, pulse.count do
                self:icon("sample:pulse:" .. index, sampleIcons[index],
                    pulse.x + (index - (pulse.count + 1)/2) * pulse.separation, pulse, age)
            end
        end
    end
    if allowed then
        if self.needsBars then self:refreshBars() end
        self:drawPulses()
    end
end

return M
