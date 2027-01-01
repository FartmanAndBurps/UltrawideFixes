-- Integrate inside UltrawideFixes-HadesIIUltrawideHUD. This module owns only
-- preferences, menu state and layout maths. The host owns rendering and gameplay.
local M = {}
local tabs = { "HUD", "Life & Magick", "Boon pulse", "Cooldowns" }
local presets = { "native", "16:9", "21:9" }
local layouts = { "Off", "Top", "Bottom", "Left", "Right", "Split" }
-- Tab, key, label, release default, options or minimum, maximum, increment
local fields = {
    {1, "preset", "HUD width", "16:9", presets},
    {1, "moveLife", "Life and armour", true},
    {1, "moveMagick", "Magick and reserve", true},
    {1, "moveDefiance", "Death Defiance", true},
    {1, "moveHex", "Hex and readiness", true},
    {1, "moveWeapon", "Ammo and charge", true},
    {1, "moveBoons", "Primary boons and overlays", false},
    {1, "moveCurrency", "Gold and rerolls", false},
    {1, "moveKeepsakes", "Passive keepsakes", false},
    {1, "moveActiveBoons", "Other active boons", false},
    {1, "moveCounters", "Top-left counters", false},
    {1, "moveObjectives", "Objectives", false},
    {2, "layout", "Bar layout", "Split", layouts},
    {2, "showLife", "Life", true},
    {2, "showMagick", "Magick", true},
    {2, "swap", "Swap bar positions", false},
    {2, "hideFull", "Hide full Life", false},
    {2, "hideMagick", "Hide full usable Magick", false},
    {2, "length", "Length", 88, 64, 192, 4},
    {2, "thick", "Thickness", 12, 8, 24, 2},
    {2, "gap", "Distance", 8, 8, 84, 2},
    {2, "spacing", "Bar gap", 5, 2, 20, 1},
    {2, "barAlpha", "Opacity (%)", 95, 25, 100, 5},
    {3, "pulse", "Boon ready pulse", true},
    {3, "size", "Icon size", 64, 32, 112, 4},
    {3, "down", "Below feet", 72, 40, 196, 2},
    {3, "offset", "Horizontal offset", 0, -200, 200, 4},
    {3, "duration", "Duration (ms)", 1500, 250, 3000, 50},
    {3, "opacity", "Peak opacity (%)", 95, 20, 100, 5}
}
-- Audited player-side recharge sources for game build 25481925. Proc gates
-- are separately configurable because they can recover many times per second.
-- default=false starts an ability off where its category is on.
local categories = {
    {"Recharge", "Timed global recharges", true},
    {"Target", "Per-enemy recharges", true},
    {"Proc", "Rapid proc recovery (optional)", false},
    {"Hex", "Hex recharges", true},
    {"Gear", "Gear and familiar recharges", true},
    {"Clip", "Weapon clip recovery (experimental)", false},
}
local cooldowns = {
    {id="MassiveAttack", name="HephaestusWeaponBoon", label="Volcanic Strike", icon="Boon_Hephaestus_27", category="Recharge", slot="Melee", blast=true, args={"OnEnemyDamagedAction","Args"}, multiplier=true},
    {id="MassiveSpecial", name="HephaestusSpecialBoon", label="Volcanic Flourish", icon="Boon_Hephaestus_30", category="Recharge", slot="Secondary", blast=true, args={"OnEnemyDamagedAction","Args"}, multiplier=true},
    {id="HephSprint", name="HephaestusSprintBoon", label="Smithy Rush", icon="Boon_Hephaestus_28", category="Recharge", slot="Rush", blast=true, args={"OnBlinkEndAction","FunctionArgs"}, multiplier=true},
    {id="AthenaProjectile", name="AthenaProjectileBoon", label="Phalanx Shot", icon="Boon_Athena_27", category="Recharge", args={"OnWeaponFiredFunctions","FunctionArgs"}, multiplier=true},
    {id="AthenaInvulnerability", name="RetaliateInvulnerabilityBoon", label="Defensive Posture", icon="Boon_Athena_32", category="Recharge", heroSuffix=true, args={"OnSelfDamagedFunction","FunctionArgs"}, multiplier=true},
    {id="HadesRetaliate", name="HadesInvisibilityRetaliateBoon", label="Unseen Ire", icon="Boon_Hades_04", category="Recharge", args={"OnSelfDamagedFunction","FunctionArgs"}},
    {id="CircePolymorph", name="ExPolymorphBoon", label="Turning to a Simple Form", icon="Boon_Circe_09", category="Recharge", args={"OnEnemyDamagedAction","Args"}},
    {id="AthenaCooldown", name="InvulnerabilityCastBoon", label="Mental Block", icon="Boon_Athena_30", category="Recharge", args={"OnWeaponChargeFunctions","FunctionArgs"}},
    {id="PoseidonMana", name="PoseidonManaBoon", label="Flood Gain", icon="Boon_Poseidon_31", category="Recharge", mode="poseidon"},
    {id="PerfectDamage", name="PerfectDamageBonusBoon", label="Perfect Image", icon="Boon_Apollo_36", category="Recharge", mode="perfect"},
    {id="ZeusRetaliate", name="BoltRetaliateBoon", label="Divine Vengeance (per foe)", icon="Boon_Zeus_33", category="Target", targetPrefix=true, default=false},
    {id="ApolloRetaliate", name="ApolloRetaliateBoon", label="Light Smite (per foe)", icon="Boon_Apollo_33", category="Target", targetPrefix=true, default=false},
    {id="AutoRevengeCooldown", name="AutoRevengeBoon", label="Heinous Affront (per foe)", icon="Boon_Ares_43", category="Target", targetSuffix=true, args={"OnEffectApplyFunction","FunctionArgs"}, multiplier=true},
    {id="HestiaDefense", name="BurnSprintBoon", label="Fire Away (per foe)", icon="Boon_Hestia_33", category="Target", targetPrefix=true},
    {id="SuitRetaliate", name="SuitSpecialBlockTrait", label="Counter Barrage (per foe)", icon="Hammer_Suit_13", category="Target", targetPrefix=true},
    {id="SprintFreeze", name="SprintShieldMetaUpgrade", label="The Swift Runner (per foe)", icon="CardArt_11", category="Target", targetSuffix=true},
    {id="ZeusProjectile", name="FocusLightningBoon", label="Static Shock (hit window)", icon="Boon_Zeus_32", category="Recharge", mode="window"},
    {id="ZeusManaBolt", name="ZeusManaBoltBoon", label="Power Surge", icon="Boon_Zeus_36", category="Proc"},
    {id="ZeusSprintZap", name="ZeusSprintBoon", label="Thunder Rush", icon="Boon_Zeus_28", category="Proc"},
    {id="Interval", name="HestiaSprintBoon", label="Heat Rush", icon="Boon_Hestia_28", category="Proc"},
    {id="PoseidonPrimaryGate", name="PoseidonWeaponBoon", label="Wave Strike (shared proc gate)", icon="Boon_Poseidon_27", category="Proc", mode="poseidonGate"},
    {id="PoseidonSpecialGate", name="PoseidonSpecialBoon", label="Wave Flourish (shared proc gate)", icon="Boon_Poseidon_30", category="Proc", mode="poseidonGate"},
    {id="PoseidonFrontSprint", name="PoseidonSprintBoon", label="Breaker Rush", icon="Boon_Poseidon_28", category="Proc"},
    {id="HeraSprintSuction", name="HeraSprintBoon", label="Nexus Rush", icon="Boon_Hera_28", category="Proc"},
    {id="AresAutoBlood", name="BloodDropRevengeBoon", label="Visceral Impact", icon="Boon_Ares_39", category="Proc"},
    {id="MedeaStatusDamage", name="NewStatusDamage", label="Harm for the Afflicted", icon="Boon_Medea_08", category="Proc"},
    {id="ChaosStun", name="ChaosStunCurse", label="Paralyzing curse", icon="Boon_Chaos_41", category="Proc"},
    {id="DaggerBlockShield", name="DaggerBlockAspect", label="Aspect of Artemis (parry)", icon="Hammer_Daggers_39", category="Gear", args={"OnWeaponChargeFunctions","FunctionArgs"}},
    {id="SkullAmmo", weapon="WeaponLob", label="Argent Skull (ammo available)", icon="WitchGrenadeIcon", category="Gear", mode="ammo"},
    {id="FamiliarHoundBark", name="DigFamiliar", label="Hecuba bark", icon="FamiliarIcon_Hound", category="Gear", mode="hound", familiarDuration="BarkCooldown"},
    {id="FamiliarHoundDig", name="DigFamiliar", label="Hecuba Magick dig", icon="FamiliarIcon_Hound", category="Gear", mode="hound", familiarDuration="DigCooldown"},
    {id="Gale", name="DodgeFamiliar", label="Gale (guard recovery)", icon="FamiliarIcon_Polecat", category="Gear", mode="gale"},
    {id="LobImpulse", name="LobImpulseAspect", label="Aspect of Persephone (full impulse)", icon="Hammer_Lob_15", category="Gear", mode="threshold"},
    {id="SuitCombo", name="SuitComboAspect", label="Aspect of Shiva (full stacks)", icon="Hammer_Suit_16", category="Gear", mode="threshold"},
    {id="IcarusBlast", name="OmegaExplodeBoon", label="Explosive Intent (proc)", icon="Boon_Icarus_06", category="Proc"},
    {id="HestiaMana", name="HestiaManaBoon", label="Cardio Gain (proc)", icon="Boon_Hestia_31", category="Proc"},
    {id="DiminishingDodge", name="DiminishingDodgeBoon", label="Evade Evade Evade (decay gate)", icon="Boon_Echo_01", category="Proc"},
    {id="StaffAttackClip", weapon="WeaponStaffSwing", label="Witch's Staff Attack clip", icon="Hammer_Staff_39", category="Clip", mode="clip", clip={"WeaponStaffSwing","WeaponStaffSwing2","WeaponStaffSwing3","WeaponStaffSwing5","WeaponStaffDash","WeaponStaffBolt","WeaponStaffBoltCharged"}},
    {id="StaffSpecialClip", weapon="WeaponStaffSwing", label="Witch's Staff Special clip", icon="Hammer_Staff_39", category="Clip", mode="clip", clip={"WeaponStaffBall","WeaponStaffBall2"}},
    {id="DaggerAttackClip", weapon="WeaponDagger", label="Sister Blades Attack clip", icon="Hammer_Daggers_38", category="Clip", mode="clip", clip={"WeaponDagger","WeaponDagger2","WeaponDaggerDouble","WeaponDaggerMultiStab","WeaponDagger5","WeaponDaggerDash","WeaponDaggerBlink"}},
    {id="DaggerSpecialClip", weapon="WeaponDagger", label="Sister Blades Special clip", icon="Hammer_Daggers_38", category="Clip", mode="clip", clip={"WeaponDaggerThrow"}},
    {id="AxeAttackClip", weapon="WeaponAxe", label="Moonstone Axe Attack clip", icon="Hammer_Axe_40", category="Clip", mode="clip", clip={"WeaponAxe","WeaponAxe2","WeaponAxe3","WeaponAxe4","WeaponAxe5","WeaponAxeDash","WeaponAxeSpin"}},
    {id="AxeSpecialClip", weapon="WeaponAxe", label="Moonstone Axe Special clip", icon="Hammer_Axe_40", category="Clip", mode="clip", clip={"WeaponAxeSpecial","WeaponAxeSpecialSwing","WeaponAxeBlock2"}},
    {id="TorchAttackClip", weapon="WeaponTorch", label="Umbral Flames Attack clip", icon="Hammer_Torch_39", category="Clip", mode="clip", clip={"WeaponTorch"}},
    {id="TorchSpecialClip", weapon="WeaponTorch", label="Umbral Flames Special clip", icon="Hammer_Torch_39", category="Clip", mode="clip", clip={"WeaponTorchSpecial"}},
    {id="SkullAttackClip", weapon="WeaponLob", label="Argent Skull Attack clip", icon="Hammer_Lob_13", category="Clip", mode="clip", clip={"WeaponLob","WeaponLobGun","WeaponLobPulse","WeaponLobChargedPulse"}},
    {id="SkullSpecialClip", weapon="WeaponLob", label="Argent Skull Special clip", icon="Hammer_Lob_13", category="Clip", mode="clip", clip={"WeaponLobSpecial","WeaponSkullImpulse"}},
    {id="SuitAttackClip", weapon="WeaponSuit", label="Black Coat Attack clip", icon="Hammer_Suit_01", category="Clip", mode="clip", clip={"WeaponSuit","WeaponSuit2","WeaponSuit3","WeaponSuitDouble","WeaponSuitDash","WeaponSuitCharged"}},
    {id="SuitSpecialClip", weapon="WeaponSuit", label="Black Coat Special clip", icon="Hammer_Suit_01", category="Clip", mode="clip", clip={"WeaponSuitRanged"}},
    {id="BlinkClip", weapon="WeaponBlink", label="Dash clip", icon="Boon_Hermes_28", category="Clip", mode="clip", clip={"WeaponBlink"}},
    {id="CastClip", weapon="WeaponCast", label="Cast clip", icon="Boon_Selene_28", category="Clip", mode="clip", clip={"WeaponCast","WeaponCastProjectile","WeaponCastProjectileHades","WeaponCastLob","WeaponAnywhereCast","WeaponCastArm","WeaponCastVacuum"}},
    {id="SprintClip", weapon="WeaponBlink", label="Sprint clip", icon="Boon_Hermes_28", category="Clip", mode="clip", clip={"WeaponSprint","WeaponSprintEx"}},
    {id="TransformAttackClip", name="SpellTransformTrait", label="Dark Side Attack clip", icon="Boon_Selene_34", category="Clip", mode="clip", clip={"WeaponTransformAttack"}},
    {id="TransformSpecialClip", name="SpellTransformTrait", label="Dark Side Special clip", icon="Boon_Selene_34", category="Clip", mode="clip", clip={"WeaponTransformSpecial"}},
    {id="SpellTransformTrait", name="SpellTransformTrait", label="Dark Side", icon="Boon_Selene_34", category="Hex", mode="hex"},
    {id="SpellPolymorphTrait", name="SpellPolymorphTrait", label="Twilight Curse", icon="Boon_Selene_28", category="Hex", mode="hex"},
    {id="SpellLaserTrait", name="SpellLaserTrait", label="Lunar Ray", icon="Boon_Selene_29", category="Hex", mode="hex"},
    {id="SpellMeteorTrait", name="SpellMeteorTrait", label="Total Eclipse", icon="Boon_Selene_33", category="Hex", mode="hex"},
    {id="SpellSummonTrait", name="SpellSummonTrait", label="Night Bloom", icon="Boon_Selene_32", category="Hex", mode="hex"},
    {id="SpellTimeSlowTrait", name="SpellTimeSlowTrait", label="Phase Shift", icon="Boon_Selene_27", category="Hex", mode="hex"},
    {id="SpellPotionTrait", name="SpellPotionTrait", label="Moon Water", icon="Boon_Selene_31", category="Hex", mode="hex"},
    {id="SpellLeapTrait", name="SpellLeapTrait", label="Wolf Howl", icon="Boon_Selene_30", category="Hex", mode="hex"},
    {id="SpellMoonBeamTrait", name="SpellMoonBeamTrait", label="Sky Fall", icon="Boon_Selene_110", category="Hex", mode="hex"},
}
M.cooldowns = cooldowns
for _, category in ipairs(categories) do
    category.field = {4, "alertCategory"..category[1], category[2], category[3]}
    fields[#fields+1] = category.field
end
for _, entry in ipairs(cooldowns) do
    -- Clip alerts depend on engine counters that are not yet confirmed live.
    if entry.mode == "clip" then entry.label = entry.label.." (experimental)" end
    entry.field = {4, "alert"..entry.id, entry.label, entry.default ~= false}
    fields[#fields+1] = entry.field
end

local function finite(n)
    return type(n) == "number" and n == n and math.abs(n) < math.huge
end
local function normal(f, v)
    if type(v) ~= type(f[4]) then return f[4] end
    if type(v) == "boolean" then return v end
    if type(v) == "string" then
        for _, name in ipairs(f[5]) do if v == name then return v end end
        return f[4]
    end
    if not finite(v) then return f[4] end
    local lo, hi, step = f[5], f[6], f[7]
    v = math.min(hi, math.max(lo, v))
    return lo + step * math.floor((v - lo) / step + 0.5)
end
function M.normalise(source, defaults)
    if type(source) ~= "table" then source = {} end
    local result = {}
    for _, f in ipairs(fields) do
        local value = source[f[2]]
        if value == nil and defaults then value = defaults[f[2]] end
        result[f[2]] = normal(f, value)
    end
    return result
end

-- Pass a previously normalised settings snapshot. Origin is the projected feet
-- in 1080-high logical units. "usable" excludes "primed" already.
function M.geometry(s, stats)
    stats = stats or {}
    local bars, radius = {}, math.ceil(s.size * 0.54) + 12
    local centre = math.max(s.down, radius)
    local function add(kind, x, y, vertical)
        local magic = kind == "Magick"
        local current, limit, reserve, autoHide
        if magic then
            current, limit, reserve, autoHide = stats.magick, stats.usable, stats.primed, s.hideMagick
        else
            current, limit, reserve, autoHide = stats.life, stats.maxLife, 0, s.hideFull
        end
        local valid = finite(current) and finite(limit) and limit >= 0
        reserve = finite(reserve) and math.max(0, reserve) or 0
        limit = valid and limit or 0
        local total = limit + reserve
        valid = valid and total > 0 and finite(total)
        local width, height = s.length, s.thick
        if vertical then width, height = height, width end
        bars[kind] = {
            x=x, y=y, w=width, h=height, vertical=vertical, alpha=s.barAlpha/100,
            visible=valid and not (autoHide and limit > 0 and current >= limit),
            fill=valid and math.max(0, math.min(current, limit))/total or 0,
            primed=valid and reserve/total or 0,
            armour=not magic and valid and finite(stats.armour)
                and math.max(0, math.min(1, stats.armour/total)) or 0
        }
        -- Reserve both icon slots even for one pulse and even when a bar is full.
        if math.abs(x - s.offset) < width/2 + s.size*1.19 + 12 then
            centre = math.max(centre, math.ceil(y + height/2 + radius))
        end
    end
    local first, second = "Life", "Magick"
    if s.swap then first, second = second, first end
    local function enabled(kind)
        return (kind == "Life" and s.showLife) or (kind == "Magick" and s.showMagick)
    end
    local d, step = s.gap + s.thick/2, s.thick + s.spacing
    if s.layout == "Split" then
        if enabled(first) then add(first, -46-d, -58, true) end
        if enabled(second) then add(second, 46+d, -58, true) end
    elseif s.layout ~= "Off" then
        if s.layout == "Bottom" then first, second = second, first end
        for _, kind in ipairs({first, second}) do
            if enabled(kind) then
                if s.layout == "Top" then add(kind, 0, -134-d, false)
                elseif s.layout == "Bottom" then add(kind, 0, d, false)
                elseif s.layout == "Left" then add(kind, -46-d, -58, true)
                elseif s.layout == "Right" then add(kind, 46+d, -58, true) end
                d = d + step
            end
        end
    end
    -- Below 800 ms, preserve the 1:3 fade ratio and reserve half the
    -- duration for peak opacity. Longer pulses extend the hold only.
    local fadeScale = math.min(1, s.duration/800)
    return bars, {enabled=s.pulse, x=s.offset, y=centre, size=s.size,
        separation=s.size*1.2, duration=s.duration/1000, alpha=s.opacity/100,
        fadeIn=0.1*fadeScale, fadeOut=0.3*fadeScale}
end

-- Supply synthetic presentation data only. The caller expires its preview
-- objects, never the active cooldown or the hero's real health.
function M.preview(settings, request)
    if request ~= "bars" and request ~= "one" and request ~= "two" and request ~= "cooldown" then return nil end
    local s = M.normalise(settings)
    if request == "bars" then
        if s.layout == "Off" then s.layout = "Split" end
        if not s.showLife and not s.showMagick then s.showLife, s.showMagick = true, true end
        local bars = M.geometry(s, {life=40, maxLife=100, magick=55, usable=80, primed=20})
        return {bars=bars, duration=2}
    end
    s.pulse = true
    local _, pulse = M.geometry(s)
    pulse.count = request == "two" and 2 or 1
    local recharge = request == "cooldown" and 2 or 0
    return {pulse=pulse, duration=recharge+pulse.duration, recharge=recharge}
end

local Panel = {}
Panel.__index = Panel

-- The host can consume all changes from a GUI frame in one safe game-side step.
-- Pass false while interaction is blocked. Test events are never queued for later.
function Panel:take(allowPreview, reason)
    if not self.pending then return nil end
    self.pending = false
    local sample = self.sample
    self.sample = nil
    if self.info and sample then
        self.info("preview request " .. sample .. (allowPreview and " accepted by game callback"
            or " suppressed: " .. tostring(reason or "preview unavailable")))
    end
    return M.normalise(self.s), allowPreview and sample or nil
end
function Panel:current() return M.normalise(self.s) end
function Panel:setTracked(lines) self.tracked = lines end
function Panel:isOpen() return self.open == true and self.wasOpen == true and self.gui.is_open() end

local function set(self, field, proposed)
    local key, cleaned = field[2], normal(field, proposed)
    if self.s[key] == cleaned then return end
    self.s[key], self.dirty[key], self.changed = cleaned, true, true
end
local function reset(self, tab)
    for _, f in ipairs(fields) do
        if not tab or f[1] == tab then set(self, f, self.defaults[f[2]]) end
    end
    if self.info and self.sample then self.info("preview request " .. self.sample .. " cancelled: settings reset") end
    self.sample, self.confirm = nil, false
    self.changed = true
end

-- RoM 1.0.125's config writer reports failures only in its log; set/get
-- alone cannot establish that the values actually reached disk.
local function readConfig(path)
    local file, err = io.open(path, "r")
    if not file then return nil, err end
    local config, section = {}, nil
    for line in file:lines() do
        section = line:match("^%s*%[([^%]]+)%]%s*$") or section
        local key, value = line:match("^%s*([^#%s][^=]-)%s*=%s*(.-)%s*$")
        if section and key then
            config[section] = config[section] or {}
            config[section][key] = value
        end
    end
    file:close()
    return config
end

local function decode(field, value)
    if value == nil then return nil end
    if type(field[4]) == "boolean" then
        if value == "true" then return true end
        if value == "false" then return false end
    elseif type(field[4]) == "number" then
        return tonumber(value)
    else
        return value
    end
end

local function verify(self)
    if not self.verifyDisk then return end
    local data, err = self.readConfig(self.path)
    assert(data, err or "Settings file cannot be read back")
    for _, f in ipairs(fields) do
        local k = f[2]
        local section = data[tabs[f[1]]]
        assert(section and decode(f, section[k]) == self.s[k], "Disk value differs for " .. k)
    end
end

local function bind(self, rom, owner, test)
    local path = rom.path.combine(owner.config_mod_folder_path,
        test and "UltrawideHUD-Playtest.cfg" or "UltrawideHUD.cfg")
    self.path = path
    local previous = self.verifyDisk and self.readConfig(path) or nil
    local cfg = assert(rom.config.config_file:new(path, true), "No config file")
    if self.info then
        local resolved, fullPath = pcall(function() return cfg.config_file_path end)
        self.info("settings config path=" .. tostring(resolved and fullPath or path)
            .. "; existing=" .. tostring(previous ~= nil))
    end
    local entries, loaded = {}, {}
    for _, f in ipairs(fields) do
        local k = f[2]
        local entry = assert(cfg:bind(tabs[f[1]], k, self.s[k], f[3]))
        local value = entry:get()
        local section = previous and previous[tabs[f[1]]]
        if section and section[k] ~= nil then
            -- The loader's numeric parser can silently convert invalid text
            -- to zero and its boolean parser treats all invalid text as false.
            value = decode(f, section[k])
        end
        entries[k], loaded[k] = entry, normal(f, value)
        if entry:get() ~= loaded[k] then self.dirty[k] = true end
    end
    self.file, self.entries, self.s = cfg, entries, loaded
    self:flush()
    local ok, err = pcall(verify, self)
    if not ok then
        self.saveError = tostring(err)
        for _, f in ipairs(fields) do self.dirty[f[2]] = true end
        self.warn("Settings readback failed: " .. self.saveError)
    elseif self.verifyDisk and self.info then
        self.info("settings disk readback verified")
    end
end

function Panel:flush()
    if not self.entries or not next(self.dirty) then return end
    -- config_entry:set persists a value. Commit only the final slider position.
    local ok, err = pcall(function()
        local wrote = false
        for key in pairs(self.dirty) do
            local entry, value = self.entries[key], self.s[key]
            if entry:get() ~= value then
                entry:set(value)
                wrote = true
            end
            assert(entry:get() == value, "Rejected setting " .. key)
        end
        -- A previous failed save may have updated only the in-memory entries.
        if not wrote and self.verifyDisk then self.file:save() end
        verify(self)
    end)
    if ok then
        self.dirty, self.saveError = {}, nil
    else
        self.saveError = tostring(err)
        self.warn("Settings write failed: " .. self.saveError)
    end
end

-- Always balance ImGui scopes if a widget raises a Lua error.
local function scoped(finish, body)
    local ok, err = pcall(body)
    finish()
    if not ok then error(err, 0) end
end
local function row(self, f)
    local ui, key, label = self.ui, f[2], f[3]
    local value = self.s[key]
    if type(value) == "boolean" then
        local v, changed = ui.Checkbox(label, value)
        if changed then set(self, f, v) end
    elseif type(value) == "number" then
        local v, changed = ui.SliderInt(label, value, f[5], f[6])
        if changed then set(self, f, v) end
        if ui.IsItemActive() then self.dragging = true end
    else
        for i, option in ipairs(f[5]) do
            if i ~= 1 and i ~= 4 then ui.SameLine() end
            if ui.RadioButton(option, value == option) then set(self, f, option) end
        end
        ui.Separator()
    end
end
local function queueSample(self, request)
    if self.info and self.sample then self.info("preview request " .. self.sample .. " replaced by " .. request) end
    self.sample, self.changed = request, true
    if self.info then self.info("preview requested: " .. request .. "; overlay=" .. tostring(self.gui.is_open())) end
end

local function page(self, tab)
    local ui = self.ui
    if tab == 4 then
        ui.TextUnformatted("Currently tracked abilities")
        if not self.tracked or #self.tracked == 0 then
            ui.TextWrapped("No observable recharge equipped or active.")
        else
            for _, line in ipairs(self.tracked) do ui.TextWrapped(line) end
        end
        if ui.Button("Test cooldown") then queueSample(self, "cooldown") end
        ui.Separator()
        for _, category in ipairs(categories) do
            row(self, category.field)
            for _, entry in ipairs(cooldowns) do
                if entry.category == category[1] then
                    row(self, entry.field)
                end
            end
            ui.Separator()
        end
    end
    for _, f in ipairs(fields) do
        if f[1] == tab and tab ~= 4 then
            if f[2] == "moveLife" then
                ui.TextUnformatted(self.s.preset == "native"
                    and "Saved for the next centred preset" or "Move with the selected HUD width")
            end
            if f[2] ~= "spacing" or (self.s.layout ~= "Split" and self.s.layout ~= "Off"
                and self.s.showLife and self.s.showMagick) then row(self, f) end
        end
    end
    ui.Separator()
    if tab == 2 or tab == 3 then
        ui.TextWrapped("Tests appear beside the hero while this panel is open, including idle HUD auto-hide and peaceful hub rooms.")
    end
    if tab == 2 then
        if ui.Button("Preview bars") then queueSample(self, "bars") end
        ui.SameLine()
    elseif tab == 3 then
        for _, line in ipairs(self.tracked or {}) do
            if line:find("Test cooldown - ",1,true) == 1 then ui.TextUnformatted(line) end
        end
        if ui.Button("Test pulse") then queueSample(self, "one") end
        ui.SameLine()
        if ui.Button("Test pair") then queueSample(self, "two") end
        ui.SameLine()
        if ui.Button("Test cooldown") then queueSample(self, "cooldown") end
        ui.SameLine()
    end
    if ui.Button("Reset tab") then reset(self, tab) end
end
local function contents(self)
    local ui = self.ui
    if ui.BeginTabBar("UltrawideHUDSections") then
        scoped(ui.EndTabBar, function()
            for i, name in ipairs(tabs) do
                if ui.BeginTabItem(name) then
                    scoped(ui.EndTabItem, function() page(self, i) end)
                end
            end
        end)
    end
    ui.Separator()
    if self.confirm then
        if ui.Button("Restore all defaults") then reset(self) end
        ui.SameLine()
        if ui.Button("Cancel") then self.confirm = false end
    elseif ui.Button("Reset all...") then self.confirm = true end
    ui.SameLine()
    if ui.Button("Close") then self.open = false end
    if not self.entries then
        ui.TextWrapped("Storage unavailable. Changes last for this session.")
    elseif self.saveError then
        ui.TextWrapped("Save failed. Your changes are still active.")
        if ui.Button("Retry save") then self.saveError = nil end
    else
        ui.TextUnformatted("Changes apply automatically.")
    end
end

local function publish(self)
    if self.changed then
        self.pending, self.changed = true, false
        if self.notify then
            local ok, err = pcall(self.notify)
            if not ok then self.warn("Refresh request failed: " .. tostring(err)) end
        end
    end
end
local function closed(self)
    if self.info and self.sample then self.info("preview request " .. self.sample .. " cancelled: panel or overlay closed") end
    self.sample, self.confirm, self.wasOpen = nil, false, false
    self.pending = true
    if self.notify then pcall(self.notify) end
    if not self.saveError then self:flush() end
end
local function frame(self)
    if not self.open or not self.gui.is_open() then
        if self.wasOpen then closed(self) end
        self.open = false
        return
    end
    if not self.wasOpen then
        self.pending = true
        if self.notify then pcall(self.notify) end
    end
    self.wasOpen, self.dragging = true, false
    if self.first then self.ui.SetNextWindowSize(470, 740) self.first = false end
    local visible = self.ui.Begin("HUD Improved")
    scoped(self.ui.End, function() if visible then contents(self) end end)
    if not self.open then closed(self)
    elseif not self.dragging and not self.saveError then self:flush() end
    publish(self)
end

-- Call once in the existing plugin environment. testProfile is for a private
-- playtest copy only. Omit it for normal play, including the release build.
function M.attach(rom, owner, options)
    options = options or {}
    local self = setmetatable({
        ui=assert(rom.ImGui), gui=assert(rom.gui), dirty={}, first=true,
        defaults=M.normalise(options.defaults),
        s=M.normalise(options.testProfile, options.defaults),
        pending=true, notify=options.requestRefresh,
        verifyDisk=options.verifyDisk ~= false, readConfig=options.readConfig or readConfig,
        info=options.info,
        warn=options.warn or function(message)
            if rom.log and rom.log.warning then rom.log.warning(message) end
        end
    }, Panel)
    local ok, err = pcall(bind, self, rom, owner, options.testProfile ~= nil)
    if not ok then self.warn("Settings unavailable: " .. tostring(err)) end
    self.gui.add_to_menu_bar(function()
        if self.ui.Button("HUD Improved") then self.open = true end
    end)
    self.gui.add_always_draw_imgui(function()
        -- No game objects, config writes or widget calls while the window is idle.
        if not self.open and not self.wasOpen then return end
        local drawn, message = pcall(frame, self)
        if not drawn then
            self.open = false
            closed(self)
            publish(self)
            self.warn("Settings window closed: " .. tostring(message))
        end
    end)
    return self
end
return M
