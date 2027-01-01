-- HUD Improved for Hades II (tested game build 25481925).
-- Release seed. The in-game panel persists subsequent player choices.
local defaultPreset = "16:9"
local testProfile = nil -- Private playtest packaging supplies its own seed.
-- Development diagnostics are opt-in. The shipped entry point uses only
-- one startup confirmation and actionable warnings.
local diagnostics = testProfile ~= nil or ULTRAWIDE_HUD_DIAGNOSTICS == true
-- Set each group independently. The native preset and menus override all switches.
local groups = {
    Life = true,
    Magick = true,
    DeathDefiance = true,
    Hex = true,
    WeaponIndicators = true,
    PrimaryBoons = false,
    Currency = false,
    Keepsakes = false,
    ActiveBoons = false,
    Counters = false,
    Objectives = false,
}

local game = rom.game
local preset = defaultPreset
local installed = false
local disabled = false
local state
local menuTransition
local revival
local panel, combat
local refreshRequested = false
local lastAppliedSettings
local autoHideDepth = 0
local layoutDirty = false
local combatDisabled = false
local setupSettings

local aspectRatios = {
    ["16:9"] = 16 / 9,
    ["21:9"] = 21 / 9,
}

local leftComponents = {
    Life = {
        "HealthBack", "HealthFalloff", "HealthFill", "HealthReserve",
        "HealthBuffer", "HealthHighIndicator", "HealthLowIndicator",
    },
    Magick = { "ManaMeterBack", "ManaMeterFill", "ManaMeterReserve" },
    PrimaryBoons = {
        "AttackSlotIcon", "SpecialSlotIcon", "CastSlotIcon",
        "DashSlotIcon", "ManaSlotIcon",
    },
    Counters = {
        "TraitCount", "MetaUpgradeCount", "ShrinePointCount",
        "BountyActive", "DreamActive", "BountyReadyConfirm",
    },
}

local weaponFamilies = {
    Ammo = { "AmmoIndicatorUI" },
    Axe = { "AxeUI", "AxeUIChargeAmount" },
    Lob = { "LobUI", "LobUIChargeAmount" },
    Dagger = { "DaggerUI", "DaggerUIChargeAmount" },
    Suit = { "SuitUI", "SuitUIChargeAmount" },
}

local function groupInset(group, inset)
    return groups[group] and inset or 0
end

local currencyComponents = {
    MoneyIcon = "MoneyDelta",
    RerollIcon = "RerollDelta",
}

local primarySlots = {
    Melee = true, Secondary = true, Ranged = true, Rush = true, Mana = true,
}

local function calculateInset(width, height, selectedPreset)
    local ratio = aspectRatios[selectedPreset]
    if not ratio or type(width) ~= "number" or type(height) ~= "number"
        or width <= 0 or height <= 0 then
        return 0
    end
    return math.max(0, (width - height * ratio) / 2)
end

local function desiredInset()
    -- Keep the native layout through the entire open/close call, even before
    -- the screen is registered or after it is removed from ActiveScreens.
    if (menuTransition and menuTransition.anchors == game.ScreenAnchors)
        or (game.ActiveScreens and next(game.ActiveScreens)) then
        return 0
    end
    -- The game sets this flag when its configured aspect ratio is 16:9.
    if game.ScreenState and game.ScreenState.NativeAspetRatio then
        return 0
    end
    return calculateInset(game.ScreenWidth, game.ScreenHeight, preset)
end

local function currentState()
    -- ScreenAnchors is replaced before the next HUDScreen is created.
    -- Old IDs can be invalid, or reused by the new room.
    if state and state.hud == game.HUDScreen and state.anchors == game.ScreenAnchors then
        return state
    end
end

local function captureComponent(component)
    if not component or not component.Id or type(component.X) ~= "number"
        or type(component.Y) ~= "number" then
        return nil
    end
    return {
        id = component.Id,
        nativeX = component.X,
        nativeY = component.Y,
        currentX = component.X,
        nativeData = component.Data,
    }
end

local function staticRecord(current, name)
    local component = current.hud.Components[name]
    local record = current.static[name]
    if component and (not record or record.component ~= component or record.id ~= component.Id) then
        record = captureComponent(component)
        if record then
            record.component = component
        end
        current.static[name] = record
    end
    return component and record
end

local function place(record, targetX, component, updateCursor, dynamicOffset, replaceMove)
    if targetX == record.currentX then
        return
    end

    -- Only move the original root. Engine attachments and text follow it.
    local position = { Id = record.id, OffsetX = targetX + (dynamicOffset or 0), OffsetY = record.nativeY }
    if replaceMove then
        position.Duration = 0
        game.Move(position)
    else
        game.Teleport(position)
    end
    record.currentX = targetX
    if component then
        component.X = targetX
        if record.nativeData and targetX == record.nativeX then
            component.Data = record.nativeData
        elseif component.Data then
            -- The vanilla component.Data aliases HUDScreen.ComponentData.
            -- Keep its native definitions intact for subsequent creations.
            if component.Data == record.nativeData then
                local data = {}
                for key, value in pairs(component.Data) do
                    data[key] = value
                end
                component.Data = data
            end
            component.Data.X = targetX
        end
        if updateCursor then
            component.OffsetX = targetX
        end
    end
end

local function applyCurrency(current, name, deltaName, inset)
    local record = staticRecord(current, name)
    if not record then
        return
    end
    local targetX = record.nativeX - inset
    local deltaId = current.anchors[deltaName]
    local previous = current.currency[name]
    -- A replacement floating delta starts at the current icon's live X.
    -- Only a surviving delta carries the previous icon's displacement.
    local previousX = previous and previous.deltaId == deltaId and previous.x or record.currentX
    local displacement = targetX - previousX

    -- Vanilla creates the floating delta from the live icon's Data.X.
    -- An existing delta is a separate root, so move it by the change in
    -- its owner's absolute target. This retains its original digit spacing.
    if deltaId and displacement ~= 0 then
        game.Move({
            Id = deltaId, Distance = math.abs(displacement),
            Angle = displacement > 0 and 0 or 180, Duration = 0, Additive = true,
        })
    end
    place(record, targetX, record.component)
    current.currency[name] = {deltaId=deltaId,x=targetX}
end

local function applyPrimaryTrait(current, component, inset)
    if not component.TraitData or not primarySlots[component.TraitData.Slot] then
        return
    end
    local record = current.traits[component]
    if not record or record.id ~= component.Id then
        record = captureComponent(component)
        current.traits[component] = record
    end
    if record then
        place(record, record.nativeX + inset, component, true)
    end
end

local function activeGroup(component)
    local slot = component.TraitData.Slot
    if slot == "Spell" or slot == "Assist" then
        return "Hex"
    elseif slot == "Keepsake" then
        return "Keepsakes"
    end
    return "ActiveBoons"
end

local function applyActiveTraits(current, inset)
    local tray = game.ScreenData.TraitTrayScreen
    local startX, spacing = tray.TraitStartX, tray.TraitSpacingX
    local centred, native = {}, {}
    local nativeEnd = startX
    for _, component in pairs(current.hud.ActiveTraitComponents or {}) do
        local index = component.ActiveOffsetIndex
        if type(index) == "number" and type(component.TraitData) == "table" then
            local record = current.activeTraits[component]
            local nativeX = startX + index * spacing
            if not record or record.id ~= component.Id then
                record = captureComponent(component)
                if record then record.currentX = nativeX end
                current.activeTraits[component] = record
            end
            if record then
                record.nativeX = nativeX
                if groupInset(activeGroup(component), inset) ~= 0 then
                    table.insert(centred, { component = component, record = record, index = index })
                else
                    table.insert(native, { component = component, record = record })
                    nativeEnd = math.max(nativeEnd, nativeX + spacing)
                end
            end
        end
    end
    -- Keep native items at their original slots. Pack the centred items together,
    -- using the next free slot if a narrow inset would intersect the native row.
    table.sort(centred, function(a, b)
        if a.index == b.index then return a.record.id < b.record.id end
        return a.index < b.index
    end)
    local centredStart = math.max(startX + inset, nativeEnd)
    local function placeActive(entry, x)
        local record = entry.record
        place(record, x, entry.component, true, nil, record.nativeMove)
    end
    for index, entry in ipairs(centred) do
        placeActive(entry, centredStart + (index - 1) * spacing)
    end
    for _, entry in ipairs(native) do
        placeActive(entry, entry.record.nativeX)
    end
    current.activeManaged = #centred > 0
end

local function anchorRecord(records, key, id, x, y)
    local record = records[key]
    if not id then
        records[key] = nil
        return nil
    end
    if not record or record.id ~= id then
        record = { id = id, nativeX = x, nativeY = y, currentX = x }
        records[key] = record
    end
    return record
end

local function applyWeaponIndicators(current, inset)
    local x = current.hud.AmmoX
    local y = game.ScreenHeight - current.hud.AmmoBottomOffset
    for _, names in pairs(weaponFamilies) do
        for _, name in ipairs(names) do
            local previous = current.weapons[name]
            local record = anchorRecord(current.weapons, name, current.anchors[name], x, y)
            if record then
                place(record, record.nativeX + inset)
                if diagnostics and record ~= previous then
                    rom.log.info("HUD Improved: weapon " .. name .. " X="
                        .. tostring(record.currentX) .. ", native X=" .. tostring(record.nativeX))
                end
            end
        end
    end
end

local function placeObjective(record, targetX)
    if record.currentX == targetX then return end
    record.adjusted = true
    if record.presenting then
        game.Teleport({ Id = record.id, OffsetX = targetX + 320, OffsetY = record.nativeY })
    elseif record.sliding then
        -- Replace a pending vanilla slide endpoint if the layout changes.
        game.Move({ Id = record.id, OffsetX = targetX, OffsetY = record.nativeY, Duration = 0 })
    else
        game.Teleport({ Id = record.id, OffsetX = targetX, OffsetY = record.nativeY })
    end
    record.currentX = targetX
end

local function applyObjectives(current, inset)
    local anchors = current.anchors.Objectives
    if not anchors then
        current.objectives = {}
        return
    end
    local room = game.CurrentHubRoom or (game.CurrentRun and game.CurrentRun.CurrentRoom)
    local objectiveSet = game.ObjectiveSetData and game.GameState
        and game.ObjectiveSetData[game.GameState.ActiveObjectiveSet]
    if not room or not objectiveSet then return end
    local x = room.ObjectiveStartX or current.hud.ObjectiveStartX
    local y = objectiveSet.StartY or room.ObjectiveStartY or current.hud.ObjectiveStartY
    local keys = {}
    for key in pairs(anchors) do table.insert(keys, key) end
    table.sort(keys)
    for index, key in ipairs(keys) do
        local record = anchorRecord(current.objectives, key, anchors[key], x,
            y + index * current.hud.ObjectiveSpacingY)
        placeObjective(record, record.nativeX + inset)
    end
    for key in pairs(current.objectives) do
        if not anchors[key] then current.objectives[key] = nil end
    end
end

local function applyLayout()
    local current = currentState()
    if not current then
        return
    end
    local inset = desiredInset()
    layoutDirty = false

    for group, names in pairs(leftComponents) do
        for _, name in ipairs(names) do
            local record = staticRecord(current, name)
            if record then
                local dynamicOffset
                if name == "BountyActive" or name == "DreamActive" then
                    dynamicOffset = record.component.OffsetX
                end
                place(record, record.nativeX + groupInset(group, inset), record.component, false, dynamicOffset, group == "Counters")
            end
        end
    end
    for name, deltaName in pairs(currencyComponents) do
        applyCurrency(current, name, deltaName, groupInset("Currency", inset))
    end
    for _, component in pairs(current.hud.SlottedTraitComponents or {}) do
        applyPrimaryTrait(current, component, groupInset("PrimaryBoons", inset))
    end
    applyActiveTraits(current, inset)
    applyWeaponIndicators(current, groupInset("WeaponIndicators", inset))
    applyObjectives(current, groupInset("Objectives", inset))

    if current.pipList == current.anchors.LifePipIds then
        for _, record in pairs(current.pips) do
            place(record, record.nativeX + groupInset("DeathDefiance", inset))
        end
    end
end

-- The plugin environment exposes this for explicit event-driven preset changes.
-- The settings panel owns persistent configuration; these calls are session-local.
function SetPreset(selectedPreset)
    if disabled or (selectedPreset ~= "native" and not aspectRatios[selectedPreset]) then
        return false
    end
    preset = selectedPreset
    applyLayout()
    return true
end

function SetGroup(group, enabled)
    if disabled or groups[group] == nil or type(enabled) ~= "boolean" then
        return false
    end
    groups[group] = enabled
    applyLayout()
    return true
end

local settingGroups = {
    moveLife = "Life", moveMagick = "Magick", moveDefiance = "DeathDefiance",
    moveHex = "Hex", moveWeapon = "WeaponIndicators", moveBoons = "PrimaryBoons",
    moveCurrency = "Currency", moveKeepsakes = "Keepsakes", moveActiveBoons = "ActiveBoons",
    moveCounters = "Counters", moveObjectives = "Objectives",
}

-- These two player freezes are part of combat: Wolf Howl in flight and the
-- Zeus Magick pickup. Dialogue, interactions and menus use other flags.
local combatFreezes = { SpellLeap = true, ZeusManaPickup = true }

-- Explicit panel previews are independent of idle AutoHide and peaceful
-- BlockCombat rooms. Menus, dialogue, transitions and death still suppress them.
local function visualBlockReason(manual)
    if not currentState() then return "HUD unavailable" end
    local hero = game.CurrentRun and game.CurrentRun.Hero
    if not hero or not hero.ObjectId then return "hero unavailable" end
    if hero.IsDead or type(hero.Health) ~= "number" or hero.Health <= 0 then return "hero dead" end
    if not manual and (type(hero.MaxHealth) ~= "number" or type(hero.MaxMana) ~= "number"
        or type(hero.Mana) ~= "number") then return "hero stats unavailable" end
    if not game.ConfigOptionCache or not game.ConfigOptionCache.ShowUIAnimations then return "UI animations disabled" end
    local session, map = game.SessionMapState, game.MapState
    if session and session.IsPaused then return "game paused" end
    if session and session.HandlingDeath then return "death presentation" end
    local room = game.CurrentRun and game.CurrentRun.CurrentRoom
    local roomData = (room and game.RoomData and game.RoomData[room.Name]) or game.CurrentHubRoom
    local peaceful = manual and roomData and roomData.BlockCombat == true
    if session and session.WeaponsDisabled and not peaceful then return "weapons disabled" end
    for flag in pairs(session and session.PlayerMoveBlocks or {}) do
        if not combatFreezes[flag] then return "player movement blocked: " .. tostring(flag) end
    end
    if revival and revival.anchors == game.ScreenAnchors then return "revival presentation" end
    if game.ScreenState and game.ScreenState.InTransition then return "screen transition" end
    if game.ActiveScreens and next(game.ActiveScreens) then return "game menu: " .. tostring(next(game.ActiveScreens)) end
    if menuTransition and menuTransition.anchors == game.ScreenAnchors then return "menu transition" end
    local hide = map and map.CombatUIHide
    local idle = hide and hide.AutoHide ~= nil
    if hide then
        for flag in pairs(hide) do
            if not manual or flag ~= "AutoHide" then
                return "combat HUD hidden: " .. tostring(flag)
            end
        end
    end
    if game.ShowingCombatUI ~= true and not (manual and (idle or peaceful)) then return "combat HUD unavailable" end
    return nil
end

local function safeVisual(callback, ...)
    if disabled or not combat or combatDisabled or not callback then return end
    local ok, err = pcall(callback, combat, ...)
    if not ok then
        combatDisabled = true
        pcall(function() combat:suspend() end)
        rom.log.warning("HUD Improved combat visuals disabled: " .. tostring(err))
    else
        return err
    end
end

local function consumeSettings(allowPreview, deferLayout, reason)
    if not panel or not refreshRequested then return nil end
    refreshRequested = false
    local selection, sample = panel:take(allowPreview, reason)
    if not selection then return nil end
    local changed = not lastAppliedSettings
    for key, value in pairs(selection) do
        if not lastAppliedSettings or lastAppliedSettings[key] ~= value then changed = true break end
    end
    -- A preview-only request or closing the panel must not move existing
    -- gameplay roots or unnecessarily cancel a running sample.
    if changed then
        lastAppliedSettings = selection
        preset = selection.preset
        for key, group in pairs(settingGroups) do groups[group] = selection[key] end
        layoutDirty = true
        safeVisual(combat and combat.configure, selection)
        if not deferLayout then applyLayout() end
    end
    return sample
end

local function previewBlockReason(open)
    if not open then return "settings panel or overlay closed" end
    if combatDisabled or not combat then return "combat visuals unavailable" end
    return visualBlockReason(true)
end

local function refreshCombat()
    if not combat or combatDisabled then return end
    combat.needsBars = true
    local open = panel and panel:isOpen()
    local blocked, previewBlocked = visualBlockReason(false), previewBlockReason(open)
    safeVisual(combat.tick, blocked == nil, open, nil, previewBlocked == nil, blocked, previewBlocked)
end

local function suppressCombat(reason)
    reason = reason or "gameplay UI hidden"
    if panel then consumeSettings(false, true, reason) end
    if combat then safeVisual(combat.suspend, reason) end
end

local function gameRefresh()
    local open = panel:isOpen()
    if not refreshRequested and not layoutDirty
        and (not combat or combatDisabled or not combat:needsTick()) and not open then return end
    local blocked, previewBlocked = visualBlockReason(false), previewBlockReason(open)
    local sample = consumeSettings(previewBlocked == nil, false, previewBlocked)
    if layoutDirty and currentState() then applyLayout() end
    if combat then
        safeVisual(combat.tick, blocked == nil, open, sample, previewBlocked == nil, blocked, previewBlocked)
        if open then panel:setTracked(safeVisual(combat.trackedStatus) or {}) end
    end
end

local function loadModule(filename)
    local path = rom.path.combine(_PLUGIN.plugins_mod_folder_path, filename)
    local environment = _ENV or (getfenv and getfenv(1))
    local chunk = assert(loadfile(path, "t", environment))
    if setfenv then setfenv(chunk, environment) end
    return chunk()
end

setupSettings = function()
    if panel or not _PLUGIN then return end
    local ok, err = pcall(function()
        local HUDSettings = loadModule("HUDSettings.lua")
        local CombatHUD = loadModule("CombatHUD.lua")
        local defaults = { preset = defaultPreset }
        for key, group in pairs(settingGroups) do defaults[key] = groups[group] end
        local options = {
            defaults = defaults, testProfile = testProfile,
            requestRefresh = function() refreshRequested = true end,
            info = diagnostics and function(message) rom.log.info("HUD Improved: " .. message) end or nil,
            warn = function(message) rom.log.warning("HUD Improved: " .. message) end,
        }
        panel = HUDSettings.attach(rom, _PLUGIN, options)
        combat = CombatHUD.new(game, HUDSettings.geometry, HUDSettings.preview,
            diagnostics and function(message) rom.log.info(message) end or nil, HUDSettings.cooldowns)
        refreshRequested = true
        consumeSettings(false, true, "initialization")
    end)
    if not ok then
        rom.log.warning("HUD Improved settings initialization failed: " .. tostring(err))
    end
end

local function onHudCreated(screen, componentData)
    if not screen or screen ~= game.HUDScreen or componentData ~= screen.ComponentData or not game.ScreenAnchors then
        return
    end
    local newHud = not currentState()
    if newHud then
        state = {
            hud = screen, anchors = game.ScreenAnchors,
            static = {}, currency = {},
            traits = setmetatable({}, { __mode = "k" }), pips = {},
            activeTraits = setmetatable({}, { __mode = "k" }),
            weapons = {}, objectives = {},
        }
    end
    consumeSettings(false, true, "HUD recreated")
    applyLayout()
    if combat then safeVisual(combat.owner) end
    if diagnostics and newHud then
        local components = screen.Components
        local function x(name)
            return tostring(components[name] and components[name].X)
        end
        -- These are the game's component coordinates, not a renderer readback.
        -- Log once for each HUD instance, including in native mode.
        rom.log.info("HUD Improved: viewport=" .. tostring(game.ScreenWidth) .. "x" ..
            tostring(game.ScreenHeight) .. ", preset=" .. preset .. ", inset=" ..
            tostring(desiredInset()) .. ", Life=" .. x("HealthBack") .. ", fill=" ..
            x("HealthFill") .. ", Magick=" .. x("ManaMeterBack") .. ", boon backing=" ..
            x("AttackSlotIcon") .. ", gold=" .. x("MoneyIcon"))
    end
end

local function onLifePipCreated(index)
    local current = currentState()
    if not current then
        return
    end
    local ids = current.anchors.LifePipIds
    if not ids or not ids[#ids] then
        return
    end
    if current.pipList ~= ids then
        current.pipList = ids
        current.pips = {}
    end
    local id = ids[#ids]
    if not current.pips[id] then
        local nativeX = current.hud.LastStandX + index * current.hud.LastStandSpacingX
        current.pips[id] = {
            id = id, nativeX = nativeX, currentX = nativeX,
            nativeY = game.ScreenHeight - current.hud.LastStandBottomOffset,
        }
    end
    place(current.pips[id], current.pips[id].nativeX + groupInset("DeathDefiance", desiredInset()))
end

local function onHealthHidden()
    local current = currentState()
    if current then
        -- HideHealthUI destroys the IDs but does not clear LifePipIds.
        current.pips = {}
        current.pipList = nil
    end
end

local function onTraitAdded(trait)
    local current = currentState()
    if current and trait and trait.AnchorId and current.hud.SlottedTraitComponents then
        local component = current.hud.SlottedTraitComponents[trait.AnchorId]
        if component then
            applyPrimaryTrait(current, component, groupInset("PrimaryBoons", desiredInset()))
        elseif current.hud.ActiveTraitComponents and current.hud.ActiveTraitComponents[trait.AnchorId] then
            applyActiveTraits(current, desiredInset())
        end
    end
end

local unpackResults = table.unpack or unpack

local function packResults(...)
    return { n = select("#", ...), ... }
end

local function runCallback(name, callback, ...)
    if disabled then
        return
    end
    local ok, result = pcall(callback, ...)
    if not ok then
        -- Preserve the game's own calls even if a mod-specific operation fails.
        -- A partially positioned HUD should be examined and the game restarted.
        if combat then safeVisual(combat.suspend) end
        disabled = true
        rom.log.warning("HUD Improved disabled for this session in " .. name .. ": " .. tostring(result))
        return
    end
    return result
end

local function after(name, callback)
    local base = game[name]
    game[name] = function(...)
        local results = packResults(base(...))
        runCallback(name, callback, ...)
        return unpackResults(results, 1, results.n)
    end
end

local function before(name, callback)
    local base = game[name]
    game[name] = function(...)
        runCallback(name, callback, ...)
        return base(...)
    end
end

local function wrapActiveRemoval()
    local base = game.TraitUIRemove
    local baseMove = game.Move
    local removal
    game.Move = function(args, ...)
        if disabled or type(args) ~= "table" then return baseMove(args, ...) end
        -- Vanilla moves each row root and its attached IDs during compaction.
        -- For a managed split row, recalculate the root positions once instead.
        if removal and args.Ids and args.Additive
            and args.Angle == 180 and args.Duration == 0.3 and args.Distance == removal.spacing then
            for _, id in pairs(args.Ids) do
                if removal.roots[id] then return end
            end
        end
        -- ShowObjective has a relative slide after a wait. Use its current
        -- absolute layout endpoint if the mod has moved this objective.
        if args.Id and args.Distance == 320 and args.Angle == 180
            and args.Duration == 0.5 then
            local current = currentState()
            if current and current.anchors.Objectives then
                for key, record in pairs(current.objectives) do
                    if record.id == args.Id and current.anchors.Objectives[key] == args.Id
                        and record.presenting then
                        record.presenting, record.sliding = false, true
                        if record.adjusted then
                            local move = {}
                            for name, value in pairs(args) do move[name] = value end
                            move.Distance, move.Angle = nil, nil
                            move.OffsetX, move.OffsetY = record.currentX, record.nativeY
                            return baseMove(move, ...)
                        end
                        break
                    end
                end
            end
        end
        return baseMove(args, ...)
    end
    game.TraitUIRemove = function(trait, ...)
        local current = currentState()
        local active = current and trait and trait.AnchorId
            and current.hud.ActiveTraitComponents and current.hud.ActiveTraitComponents[trait.AnchorId]
        if disabled or not active then return base(trait, ...) end

        local previous = removal
        local managed = current.activeManaged
        if managed then
            removal = { roots = {}, spacing = game.ScreenData.TraitTrayScreen.TraitSpacingX }
            for id in pairs(current.hud.ActiveTraitComponents) do removal.roots[id] = true end
        end
        local results = packResults(pcall(base, trait, ...))
        removal = previous
        if not results[1] then error(results[2], 0) end
        runCallback("TraitUIRemove", function()
            if current ~= currentState() then return end
            if not managed then
                -- Native compaction already moved the surviving roots. Keep
                -- the tracking baseline in sync without another engine move.
                local tray = game.ScreenData.TraitTrayScreen
                for _, component in pairs(current.hud.ActiveTraitComponents) do
                    local record = current.activeTraits[component]
                    if record and type(component.ActiveOffsetIndex) == "number" then
                        local nativeX = tray.TraitStartX + component.ActiveOffsetIndex * tray.TraitSpacingX
                        if record.currentX ~= nativeX then
                            record.nativeMove = true
                            record.currentX = nativeX
                        end
                    end
                end
            end
            applyActiveTraits(current, desiredInset())
        end)
        return unpackResults(results, 2, results.n)
    end
end

local function beginMenuTransition(screen, opening)
    if not opening and (not screen or not game.ActiveScreens
        or game.ActiveScreens[screen.Name] ~= screen) then
        -- Duplicate or stale close notifications must not shift the HUD.
        return nil
    end
    if not menuTransition or menuTransition.anchors ~= game.ScreenAnchors then
        menuTransition = { anchors = game.ScreenAnchors, depth = 0 }
    end
    local transition = menuTransition
    transition.depth = transition.depth + 1
    suppressCombat("menu transition")
    applyLayout()
    return transition
end

local function finishMenuTransition(transition)
    if not transition or transition ~= menuTransition then
        return
    end
    transition.depth = transition.depth - 1
    if transition.depth == 0 then
        menuTransition = nil
        if transition.anchors == game.ScreenAnchors
            and (not game.ActiveScreens or not next(game.ActiveScreens)) then
            consumeSettings(false, true, "menu closing")
            applyLayout()
            refreshCombat()
        end
    end
end

local function wrapMenuTransition(name, opening)
    local base = game[name]
    game[name] = function(screen, ...)
        local transition = runCallback(name, beginMenuTransition, screen, opening)
        -- Always unwind, or a failed menu would leave the HUD native and the
        -- near-player visuals hidden until the next room.
        local results = packResults(pcall(base, screen, ...))
        runCallback(name, finishMenuTransition, transition)
        if not results[1] then error(results[2], 0) end
        return unpackResults(results, 2, results.n)
    end
end

-- Each revival owns a record, so a callback that waits cannot end a newer one.
local function endRevival(record)
    if revival ~= record then return end
    revival = nil
    refreshCombat()
end

local function wrapRevival(name, starting)
    local base = game[name]
    game[name] = function(...)
        if starting then
            revival = { anchors = game.ScreenAnchors }
            runCallback(name, suppressCombat, "revival presentation")
        end
        local current = revival
        local results = packResults(pcall(base, ...))
        if not starting or not results[1] then runCallback(name, endRevival, current) end
        if not results[1] then error(results[2], 0) end
        return unpackResults(results, 2, results.n)
    end
end

-- The native call heals and restores Magick between the two presentations. An
-- error there means the end presentation never runs, so release it here.
local function wrapLastStand()
    local base = game.CheckLastStand
    if type(base) ~= "function" then return end
    game.CheckLastStand = function(...)
        local previous = revival
        local results = packResults(pcall(base, ...))
        if not results[1] then
            if revival ~= previous then runCallback("CheckLastStand", endRevival, revival) end
            error(results[2], 0)
        end
        return unpackResults(results, 2, results.n)
    end
end

local function installCombatHooks()
    if not panel then return end
    -- All game operations happen in Lua game-side callbacks. The ImGui
    -- request callback merely sets refreshRequested, coalescing any edits.
    if type(game.DeferredUIScripts) ~= "function" then
        rom.log.warning("HUD Improved settings refresh unavailable: missing DeferredUIScripts")
        return
    end
    after("DeferredUIScripts", gameRefresh)
    if not combat then
        combatDisabled = true
        rom.log.warning("HUD Improved combat visuals unavailable: initialization incomplete")
        return
    end
    local required = {
        "SpawnObstacle", "Attach", "Destroy", "UseableOff", "SetAlpha", "SetAnimation", "SetColor",
        "SetScaleX", "SetScaleY", "GetHeroMaxAvailableHealth", "GetHeroMaxAvailableMana",
        "CheckCooldown", "CheckCooldownNoTrigger", "ResetCooldown", "GetHeroTrait",
        "GetTotalHeroTraitValue", "AddReadiedMassiveAttackPresentation",
    }
    for _, name in ipairs(required) do
        if type(game[name]) ~= "function" then
            combatDisabled = true
            rom.log.warning("HUD Improved combat visuals disabled: missing " .. name)
            return
        end
    end
    for _, name in ipairs({ "UpdateHealthUI", "UpdateManaMeterUIReal", "ShowCombatUI",
        "ShowHealthUI", "ShowManaMeter", "UnfreezePlayerUnit" }) do
        if type(game[name]) == "function" then after(name, refreshCombat) end
    end
    -- UpdateHealthUI moves the native fill, then waits for the falloff bar
    -- before returning. Redraw Life in this frame's deferred callback instead.
    if type(game.UpdateHealthUI) == "function" then
        before("UpdateHealthUI", function() combat.needsBars = true end)
    end
    if type(game.HideCombatUI) == "function" then
        local base = game.HideCombatUI
        game.HideCombatUI = function(flag, ...)
            local idle = flag == "AutoHide"
            if idle then
                runCallback("HideCombatUI", function() safeVisual(combat.suspendGameplay, "idle HUD auto-hide") end)
                autoHideDepth = autoHideDepth + 1
            else
                runCallback("HideCombatUI", function() suppressCombat("HUD hide: " .. tostring(flag)) end)
            end
            local results = packResults(pcall(base, flag, ...))
            if idle then autoHideDepth = autoHideDepth - 1 end
            if not results[1] then error(results[2], 0) end
            return unpackResults(results, 2, results.n)
        end
    end
    for _, name in ipairs({ "HideHealthUI", "HideManaMeter" }) do
        if type(game[name]) == "function" then
            before(name, function()
                if autoHideDepth == 0 then suppressCombat(name) end
            end)
        end
    end
    for _, name in ipairs({ "FreezePlayerUnit", "KillHero" }) do
        if type(game[name]) == "function" then
            local reason = name
            before(name, function(flag)
                if name == "KillHero" or not combatFreezes[flag] then suppressCombat(reason) end
            end)
        end
    end
    for _, family in ipairs({ "PlayerLastStand", "BlockDeathLastStand", "InfiniteLastStand" }) do
        local startName, endName = family .. "PresentationStart", family .. "PresentationEnd"
        if type(game[startName]) == "function" and type(game[endName]) == "function" then
            wrapRevival(startName, true)
            wrapRevival(endName, false)
        end
    end
    wrapLastStand()
    after("TraitUIAdd", function() safeVisual(combat.cooldownTraitsChanged) end)
    before("TraitUIRemove", function(trait) safeVisual(combat.traitRemoved, trait) end)
    after("TraitUIRemove", function() safeVisual(combat.cooldownTraitsChanged) end)
    local function alertsEnabled()
        return not disabled and not combatDisabled and combat.settings and combat.settings.pulse
    end
    local function allowed() return alertsEnabled() and visualBlockReason(false) == nil end
    local baseCooldown = game.CheckCooldown
    game.CheckCooldown = function(name, duration, unmodified, ...)
        -- Most game cooldown calls are unrelated to the player. When alerts
        -- are off, or this key is unrelated, preserve the native fast path.
        if not alertsEnabled() or (not combat.cooldowns[name] and not combat:mayTrack(name)) then
            return baseCooldown(name,duration,unmodified,...)
        end
        if combat.cooldowns[name] then
            runCallback("Cooldown before rearm", function()
                local blocked = visualBlockReason(false)
                safeVisual(combat.cooldownBeforeRearm,name,blocked == nil,blocked)
            end)
        end
        local results = packResults(baseCooldown(name,duration,unmodified,...))
        if results[1] and type(duration) == "number" and duration > 0
            and combat:mayTrack(name) then
            runCallback("Cooldown start", function()
                local blocked = visualBlockReason(false)
                safeVisual(combat.cooldownStarted,name,duration,blocked == nil,blocked,unmodified)
            end)
        end
        return unpackResults(results,1,results.n)
    end
    before("ResetCooldown", function(name)
        if alertsEnabled() then safeVisual(combat.cooldownReset,name,"native cooldown reset") end
    end)
    after("AddReadiedMassiveAttackPresentation", function(name)
        if not alertsEnabled() then return end
        local blocked = visualBlockReason(false)
        safeVisual(combat.cooldownPresentation,name,blocked == nil,blocked)
    end)
    if type(game.CheckCountInWindow) == "function" then
        local base = game.CheckCountInWindow
        game.CheckCountInWindow = function(name,duration,threshold,args,...)
            if name ~= "ZeusProjectile" or not alertsEnabled() or not combat:enabled(combat.entries.ZeusProjectile) then
                return base(name,duration,threshold,args,...)
            end
            if combat.cooldowns[name] then
                safeVisual(combat.cooldownBeforeRearm,name,allowed())
            end
            local results = packResults(base(name,duration,threshold,args,...))
            if args and args.TriggerOnly and not args.NoTrigger then
                safeVisual(combat.windowTriggered,name,duration,threshold,allowed())
            end
            return unpackResults(results,1,results.n)
        end
    end
    if type(game.TriggerCooldown) == "function" and type(game.HoundFamiliarStartEncounter) == "function" then
        local initializingHound = false
        local startEncounter = game.HoundFamiliarStartEncounter
        game.HoundFamiliarStartEncounter = function(...)
            if not alertsEnabled() then return startEncounter(...) end
            safeVisual(combat.cooldownReset,"FamiliarHoundBark","encounter initialization")
            safeVisual(combat.cooldownReset,"FamiliarHoundDig","encounter initialization")
            initializingHound = true
            local results = packResults(pcall(startEncounter,...))
            initializingHound = false
            if not results[1] then error(results[2],0) end
            return unpackResults(results,2,results.n)
        end
        local triggerCooldown = game.TriggerCooldown
        game.TriggerCooldown = function(name,...)
            if not alertsEnabled() or initializingHound or (name ~= "FamiliarHoundBark" and name ~= "FamiliarHoundDig")
                or not combat:enabled(combat.entries[name]) then return triggerCooldown(name,...) end
            safeVisual(combat.cooldownBeforeRearm,name,allowed())
            local results = packResults(triggerCooldown(name,...))
            safeVisual(combat.houndTriggered,name,allowed())
            return unpackResults(results,1,results.n)
        end
    end
    if type(game.CheckPoseidonSplash) == "function" then
        local base = game.CheckPoseidonSplash
        game.CheckPoseidonSplash = function(victim,args,...)
            if not alertsEnabled() or not combat.settings.alertCategoryProc then return base(victim,args,...) end
            local threadKey = coroutine.running() or "main"
            local previous = combat.poseidonGates[threadKey]
            combat.poseidonGates[threadKey] = args and (args.CooldownName == "PoseidonPrimary" and "PoseidonPrimaryGate"
                or args.CooldownName == "PoseidonSpecial" and "PoseidonSpecialGate") or nil
            local results = packResults(pcall(base,victim,args,...))
            combat.poseidonGates[threadKey] = previous
            if not results[1] then error(results[2],0) end
            return unpackResults(results,2,results.n)
        end
    end
    -- These functions yield inside their native recharge coroutine. Capture
    -- a record per invocation so a cancelled or old-room thread cannot
    -- complete a later use of the same ability.
    if type(game.PoseidonIntermittentClearCast) == "function" then
        local base = game.PoseidonIntermittentClearCast
        game.PoseidonIntermittentClearCast = function(weapon,args,trigger,...)
            local record
            if trigger and trigger.Cooldown and args and allowed() then
                record = safeVisual(combat.beginState,"PoseidonMana",args.Interval,true)
            end
            if not record then return base(weapon,args,trigger,...) end
            local results = packResults(base(weapon,args,trigger,...))
            safeVisual(combat.completeState,record,game.SessionMapState and game.SessionMapState.PoseidonManaActive == true,allowed())
            return unpackResults(results,1,results.n)
        end
    end
    if type(game.ThreadedPerfectDamageReset) == "function" then
        local base = game.ThreadedPerfectDamageReset
        game.ThreadedPerfectDamageReset = function(delay,...)
            local record = allowed() and safeVisual(combat.beginState,"PerfectDamage",delay,true)
            if not record then return base(delay,...) end
            local results = packResults(base(delay,...))
            safeVisual(combat.completeState,record,game.SessionMapState and not game.SessionMapState.DeactivatePerfectDamageBonus,allowed())
            return unpackResults(results,1,results.n)
        end
    end
    if type(game.PolecatFamiliarBurrowCooldown) == "function" then
        local base = game.PolecatFamiliarBurrowCooldown
        game.PolecatFamiliarBurrowCooldown = function(familiar,...)
            local record = familiar and allowed() and safeVisual(combat.beginState,"Gale",familiar.BurrowCooldown,true)
            if not record then return base(familiar,...) end
            local results = packResults(base(familiar,...))
            safeVisual(combat.completeState,record,true,allowed())
            return unpackResults(results,1,results.n)
        end
    end
    if type(game.ChargeSpell) == "function" and type(game.GetManaSpendCost) == "function"
        and type(game.GetWeaponData) == "function" then
        local base = game.ChargeSpell
        game.ChargeSpell = function(delta,args,...)
            local record
            if type(delta) == "number" and delta < 0 and allowed() then
                record = safeVisual(combat.hexSnapshot)
            end
            if not record then return base(delta,args,...) end
            local results = packResults(base(delta,args,...))
            safeVisual(combat.hexCharged,record,allowed())
            return unpackResults(results,1,results.n)
        end
    end
    if type(game.UpdateWeaponAmmo) == "function" and type(game.GetCurrentAmmo) == "function" then
        local base = game.UpdateWeaponAmmo
        game.UpdateWeaponAmmo = function(weapon,delta,...)
            local record
            if weapon == "WeaponLob" and allowed() then
                record = safeVisual(combat.ammoSnapshot,weapon,delta)
            end
            if not record then return base(weapon,delta,...) end
            local results = packResults(base(weapon,delta,...))
            safeVisual(combat.ammoRestored,record,allowed())
            return unpackResults(results,1,results.n)
        end
    end

    if type(game.GetWeaponProperty) == "function" and type(game.GetWeaponDataValue) == "function" then
        if type(game.OnWeaponClipEmpty) == "function" then
            game.OnWeaponClipEmpty({function(args)
                if alertsEnabled() and combat.settings.alertCategoryClip and args and args.OwnerTable
                    and game.CurrentRun and game.CurrentRun.Hero
                    and args.OwnerTable.ObjectId == game.CurrentRun.Hero.ObjectId then
                    safeVisual(combat.clipFired,args.name,allowed())
                end
            end})
        end
        if type(game.CheckPlayerOnFirePowers) == "function" then
            after("CheckPlayerOnFirePowers",function(args)
                if alertsEnabled() and combat.settings.alertCategoryClip and args and args.OwnerTable
                    and game.CurrentRun and game.CurrentRun.Hero
                    and args.OwnerTable.ObjectId == game.CurrentRun.Hero.ObjectId and args.name then
                    safeVisual(combat.clipFired,args.name,allowed())
                end
            end)
        end
        if type(game.ResetClipRegenTriggerLock) == "function" then
            after("ResetClipRegenTriggerLock",function(weapon,args)
                if alertsEnabled() and combat.settings.alertCategoryClip and weapon and args and args[weapon.Name] then
                    safeVisual(combat.clipFired,args[weapon.Name],allowed())
                end
            end)
        end
    end
    if type(game.ChargeSkullImpulse) == "function" then
        local base = game.ChargeSkullImpulse
        game.ChargeSkullImpulse = function(victim,args,...)
            local record = allowed() and safeVisual(combat.thresholdSnapshot,"LobImpulse",args)
            if not record then return base(victim,args,...) end
            local results = packResults(base(victim,args,...))
            safeVisual(combat.thresholdReached,record,allowed())
            return unpackResults(results,1,results.n)
        end
    end
    -- Shiva stacks come from the base Aspect through the effect callback, and
    -- from a Hammer block that applies the effect and then adds more stacks.
    for _, name in ipairs({ "ShivaAttackBoostApply", "BlockSelfBuff" }) do
        if type(game[name]) == "function" then
            local base = game[name]
            game[name] = function(...)
                local record = allowed() and safeVisual(combat.thresholdSnapshot,"SuitCombo")
                if not record then return base(...) end
                local results = packResults(base(...))
                safeVisual(combat.thresholdReached,record,allowed())
                return unpackResults(results,1,results.n)
            end
        end
    end

    -- The engine pause menu is separate from the Lua ActiveScreens stack and
    -- can stop update callbacks. Register one native notification per Lua state.
    if type(game.OnMenuOpened) == "function" then
        game.OnMenuOpened({ "PauseScreen", function()
            runCallback("PauseScreen opened", suppressCombat, "game paused")
        end })
    end
    if type(game.OnMenuCloseFinished) == "function" then
        game.OnMenuCloseFinished({ "PauseScreen", function()
            runCallback("PauseScreen closed", refreshCombat)
        end })
    end
end

local requiredFunctions = {
    "CreateScreenFromData", "CreateLifePip", "HideHealthUI", "TraitUIAdd",
    "ShowCombatUI", "OnScreenOpened", "OnScreenCloseFinished", "UpdateConfigOptionCache",
    "Teleport", "Move", "TraitUIRemove", "CreateObjectiveUI", "ShowObjective", "ClearObjectives",
    "ShowAmmoUI", "ShowAxeUI", "ShowLobUI", "ShowDaggerUI", "ShowSuitUI",
    "HideAmmoUI", "HideAxeUI", "HideLobUI", "HideDaggerUI", "HideSuitUI",
}

local function installHooks()
    if installed then
        return
    end
    for _, name in ipairs(requiredFunctions) do
        if type(game[name]) ~= "function" then
            rom.log.warning("HUD Improved disabled: missing game function " .. name)
            return
        end
    end
    setupSettings()
    if not SetPreset(panel and preset or (testProfile and testProfile.preset) or defaultPreset) then
        preset = "native"
        rom.log.warning("HUD Improved: invalid preset; using native layout")
    end

    after("CreateScreenFromData", onHudCreated)
    after("CreateLifePip", onLifePipCreated)
    after("HideHealthUI", onHealthHidden)
    after("TraitUIAdd", onTraitAdded)
    wrapActiveRemoval()
    for family, names in pairs(weaponFamilies) do
        after("Show" .. family .. "UI", function()
            local current = currentState()
            if current then applyWeaponIndicators(current, groupInset("WeaponIndicators", desiredInset())) end
        end)
        before("Hide" .. family .. "UI", function()
            local current = currentState()
            if current then
                for _, name in ipairs(names) do current.weapons[name] = nil end
            end
        end)
    end
    before("ShowObjective", function(_, id)
        local current = currentState()
        if current and current.anchors.Objectives then
            for key, anchor in pairs(current.anchors.Objectives) do
                if anchor == id then
                    applyObjectives(current, groupInset("Objectives", desiredInset()))
                    local record = current.objectives[key]
                    if record then record.presenting = true end
                    break
                end
            end
        end
    end)
    after("CreateObjectiveUI", function()
        local current = currentState()
        if current then applyObjectives(current, groupInset("Objectives", desiredInset())) end
    end)
    after("ClearObjectives", function()
        local current = currentState()
        if current then current.objectives = {} end
    end)
    before("ShowCombatUI", function() applyLayout() end)
    after("UpdateConfigOptionCache", function() applyLayout() end)

    -- The trait tray reuses the actual HUD icon IDs, adds input handlers,
    -- uses OffsetX for controller cursor placement, and aligns other icons
    -- with the original tray grid. Restore before any menu builds its UI.
    wrapMenuTransition("OnScreenOpened", true)
    wrapMenuTransition("OnScreenCloseFinished", false)

    installed = true
    local ok, err = pcall(installCombatHooks)
    if not ok then
        if combat then pcall(function() combat:suspend() end) end
        combatDisabled = true
        rom.log.warning("HUD Improved combat hook registration failed: " .. tostring(err))
    end
    if diagnostics then
        local enabled = {}
        for group, value in pairs(groups) do
            if value then table.insert(enabled, group) end
        end
        table.sort(enabled)
        rom.log.info("HUD Improved loaded (" .. preset .. "); centred groups=" .. table.concat(enabled, ","))
    else
        rom.log.info("HUD Improved loaded (" .. preset .. ")")
    end
end

-- Hell2Modding loads plugin entry points before vanilla imports. RoomLogic
-- imports all of the functions above, so wrap them after its import completes.
rom.on_import.post(function(fileName)
    local basename = fileName:match("[^/\\]+$")
    if basename and basename:lower() == "roomlogic.lua" then
        installHooks()
    end
end)
if diagnostics then rom.log.info("HUD Improved entry point loaded; waiting for RoomLogic.lua") end
