# Cooldown catalogue

HUD Improved 1.0.0, tested game build 25481925. The catalogue distinguishes native player recharge events, short proc gates and conditional engine clip recovery. Automatic pulses are enabled by default. The master switch disables all automatic alerts, and a saved opt-out remains in effect on restart. Rapid proc and weapon clip categories default to disabled. Divine Vengeance and Light Smite also default to disabled inside the enabled per-enemy category.

## Supported catalogue

### Timed global and rolling-window recharges (11)

| Ability | Native trait / key | Evidence and readiness |
| --- | --- | --- |
| Volcanic Strike | `HephaestusWeaponBoon` / `MassiveAttack` | `CheckMassiveAttack`, `OnEnemyDamagedAction.Args.Cooldown`, Olympian multiplier |
| Volcanic Flourish | `HephaestusSpecialBoon` / `MassiveSpecial` | Same native Blast contract, independent Special key |
| Smithy Rush | `HephaestusSprintBoon` / `HephSprint` | `FireHephaestusSprintProjectile` invokes `CheckMassiveAttack` for a nearby valid foe; processed `OnBlinkEndAction.FunctionArgs.Cooldown` and Olympian multiplier |
| Phalanx Shot | `AthenaProjectileBoon` / `AthenaProjectile` | `CheckAthenaProjectile`, processed duration and Olympian multiplier |
| Defensive Posture | `RetaliateInvulnerabilityBoon` / `AthenaInvulnerability<hero ID>` | `AthenaRetaliate`, native hero-scoped key and Olympian multiplier |
| Unseen Ire | `HadesInvisibilityRetaliateBoon` / `HadesRetaliate` | `HadesRetaliate`, `OnSelfDamagedFunction.FunctionArgs.Cooldown` |
| Turning to a Simple Form | `ExPolymorphBoon` / `CircePolymorph` | `EventLogic.CircePolymorph`, actual positive start after native chance/validity checks |
| Mental Block | `InvulnerabilityCastBoon` / `AthenaCooldown` | `AthenaDeflect` and the cast's processed cooldown |
| Flood Gain | `PoseidonManaBoon` | `PoseidonIntermittentClearCast` with `Cooldown = true` completes and sets `PoseidonManaActive`; setup-only calls are skipped |
| Perfect Image | `PerfectDamageBonusBoon` | `ThreadedPerfectDamageReset` finishes with `DeactivatePerfectDamageBonus` cleared; native extensions of the wait are respected |
| Static Shock | `FocusLightningBoon` / `ZeusProjectile` | `CheckZeusProjectile` consumes a rolling `WindowCount`/`WindowDuration` gate. The installed default is three accepted entries per 0.75 seconds. A flash follows actual saturation and recovery of a slot; additional mana and hit conditions still govern the next proc. |

Timed trait data and functions come from `TraitData_Hephaestus.lua`, `TraitData_Athena.lua`, `TraitData_Hades.lua`, `TraitData_Circe.lua`, `TraitData_Poseidon.lua`, `TraitData_Apollo.lua`, `TraitData_Zeus.lua`, `PowersLogic.lua`, `EventLogic.lua`, `HUDLogic.lua` and `UtilityLogic.lua`. `CheckCooldown` chooses `_worldTime` or `_worldTimeUnmodified` via its third argument; the observer records the actual argument at each start rather than assuming a uniform clock.

### Per-enemy recharges (6)

| Ability | Native trait | Native key |
| --- | --- | --- |
| Divine Vengeance (off by default) | `BoltRetaliateBoon` | `ZeusRetaliate<enemy ID>` |
| Light Smite (off by default) | `ApolloRetaliateBoon` | `ApolloRetaliate<enemy ID>` |
| Heinous Affront | `AutoRevengeBoon` | `<enemy ID>AutoRevengeCooldown` |
| Fire Away | `BurnSprintBoon` | `HestiaDefense<enemy ID>` |
| Counter Barrage | `SuitSpecialBlockTrait` | `SuitRetaliate<enemy ID>` |
| The Swift Runner (Arcana) | `SprintShieldMetaUpgrade` | `<enemy ID>SprintFreeze` |

`PowersLogic.ZeusRetaliate` supplies Divine Vengeance's 0.15-second per-enemy cooldown; it is a separate gate for each attacker, so one recovering target can flash while another is cooling. `ApolloRetaliate`, `CheckAutoRevenge`, `HestiaBlockSpend`, `CheckSprintPhasingCollision` and `WeaponLogic.BlockLaunchMissile` establish the other keys. These record timed gate availability for an eligible surviving enemy. Other gameplay prerequisites, including chance, blocking, qualifying hits and immunity, continue to be evaluated by the game. Heinous Affront uses the Olympian multiplier. The Swift Runner tracks the timed per-enemy phasing gate; the native sprint and effect prerequisites still apply.

### Rapid proc recovery (13, opt-in)

| Ability | Native trait | Timed native gate |
| --- | --- | --- |
| Power Surge | `ZeusManaBoltBoon` | `ZeusManaBolt` |
| Thunder Rush | `ZeusSprintBoon` | `ZeusSprintZap` |
| Heat Rush | `HestiaSprintBoon` | `Interval` (the sprint flame function) |
| Wave Strike | `PoseidonWeaponBoon` | `PoseidonSplash`, scoped by `CooldownName = PoseidonPrimary` |
| Wave Flourish | `PoseidonSpecialBoon` | `PoseidonSplash`, scoped by `CooldownName = PoseidonSpecial` |
| Breaker Rush | `PoseidonSprintBoon` | `PoseidonFrontSprint` |
| Nexus Rush | `HeraSprintBoon` | `HeraSprintSuction` |
| Visceral Impact | `BloodDropRevengeBoon` | `AresAutoBlood` |
| Harm for the Afflicted | `NewStatusDamage` | `MedeaStatusDamage` |
| Paralyzing curse | `ChaosStunCurse` | `ChaosStun` |
| Explosive Intent | `OmegaExplodeBoon` | `IcarusBlast` (timed multihit cases) |
| Cardio Gain | `HestiaManaBoon` | `HestiaMana` (timed multihit cases) |
| Evade Evade Evade | `DiminishingDodgeBoon` | `DiminishingDodge` (decay gate) |

These are true native timed restrictions with positive timestamps when invoked. They describe the native gate recovery, including where the restricted action is a passive effect or curse. For short hit throttles the player still needs the applicable weapon, target, distance, resource, effect or other native condition. The Poseidon wrapper scopes the actual shared key to the consuming Attack or Special invocation, without modifying its shared gameplay behavior. Icarus and Poseidon have additional projectile-specific rolling conditions; only their observed timed keys are included here. Those conditions do not establish an independent recharging player ability.

### Hexes (9)

| Hex | Trait |
| --- | --- |
| Dark Side | `SpellTransformTrait` |
| Twilight Curse | `SpellPolymorphTrait` |
| Lunar Ray | `SpellLaserTrait` |
| Total Eclipse | `SpellMeteorTrait` |
| Night Bloom | `SpellSummonTrait` |
| Phase Shift | `SpellTimeSlowTrait` |
| Moon Water | `SpellPotionTrait` |
| Wolf Howl | `SpellLeapTrait` |
| Sky Fall | `SpellMoonBeamTrait` |

The native `SpellLogic.ChargeSpell` is inspected before and after each actual charge contribution. An alert requires a crossing from below to at least `GetManaSpendCost(GetWeaponData(hero, weapon))`, remaining uses, the required summon for Night Bloom, and the absence of hostile polymorph. Where the engine exposes the native weapon Enabled value, a false value suppresses the event. An already charged Hex, partial charge, exhausted uses, room initialization or a zero-to-positive independent bar change creates no alert. These are native Magick-charge thresholds, with separate physical weapon clip recovery available where observable.

### Gear and familiar recharges (7)

| Ability | Native evidence |
| --- | --- |
| Sister Blades, Aspect of Artemis parry | `DaggerBlockAspect` / `DaggerBlockShield` in `CombatLogic` and `CheckDaggerBlock` |
| Argent Skull ammo | `AmmoLogic.UpdateWeaponAmmo` crosses empty to positive after a native pickup; further nonempty pickups are ignored |
| Argent Skull, Aspect of Persephone | `ChargeSkullImpulse` crosses the actual trait `MaxCharge` |
| Black Coat, Aspect of Shiva | `ShivaAttackBoostApply` (base Aspect) or `BlockSelfBuff` (Hammer block) crosses the actual processed `SelfEffectMaxStacks`. Nested calls report one crossing |
| Hecuba bark | `FamiliarHoundBark` via `TriggerCooldown`, followed by the familiar's randomly selected `BarkCooldown` |
| Hecuba Magick dig | `FamiliarHoundDig`, actual `DigCooldown` and remaining native dig quota |
| Gale guard | `PolecatFamiliarBurrowCooldown` native coroutine completion with remaining blocks |

Hecuba encounter initialization explicitly seeds cooldown stamps through `HoundFamiliarStartEncounter`; those seeds are excluded. Unequipping the familiar or exhausting its dig quota invalidates tracking. Gale's charge limit and native wait are retained. Gear charge alerts use actual trait state before and after the corresponding native function.

### Native clip recovery (17, opt-in, experimental)

`CombatLogic.OnWeaponClipEmpty` and `CheckPlayerOnFirePowers` identify an observed player action. `ResetClipRegenTriggerLock` covers the explicit delayed recovery imposed by aspects (including Morrigan and Nergal). The game demonstrably reads `GetWeaponProperty(..., "ClipShotsRemaining")` in `SpellPresentation.lua`, sets that property and `NextClipRegenTime` in `WeaponLogic.lua`, and adjusts `ClipRegenInterval` for Hermes and weapon changes. An alert requires an actual empty clip and a positive `ClipRegenInterval`, followed by the live `ClipShotsRemaining` becoming positive. Missing or invalid engine values fail closed. An equipped weapon's basic attack cooldown property describes a configuration interval and cannot alone establish when it is fireable.

| Switch | Player weapon names inspected |
| --- | --- |
| Witch's Staff Attack | `WeaponStaffSwing`, `WeaponStaffSwing2`, `WeaponStaffSwing3`, `WeaponStaffSwing5`, `WeaponStaffDash`, `WeaponStaffBolt`, `WeaponStaffBoltCharged` |
| Witch's Staff Special | `WeaponStaffBall`, `WeaponStaffBall2` |
| Sister Blades Attack | `WeaponDagger`, `WeaponDagger2`, `WeaponDaggerDouble`, `WeaponDaggerMultiStab`, `WeaponDagger5`, `WeaponDaggerDash`, `WeaponDaggerBlink` |
| Sister Blades Special | `WeaponDaggerThrow` |
| Moonstone Axe Attack | `WeaponAxe`, `WeaponAxe2`, `WeaponAxe3`, `WeaponAxe4`, `WeaponAxe5`, `WeaponAxeDash`, `WeaponAxeSpin` |
| Moonstone Axe Special | `WeaponAxeSpecial`, `WeaponAxeSpecialSwing`, `WeaponAxeBlock2` |
| Umbral Flames Attack | `WeaponTorch` |
| Umbral Flames Special | `WeaponTorchSpecial` |
| Argent Skull Attack | `WeaponLob`, `WeaponLobGun`, `WeaponLobPulse`, `WeaponLobChargedPulse` |
| Argent Skull Special | `WeaponLobSpecial`, `WeaponSkullImpulse` |
| Black Coat Attack | `WeaponSuit`, `WeaponSuit2`, `WeaponSuit3`, `WeaponSuitDouble`, `WeaponSuitDash`, `WeaponSuitCharged` |
| Black Coat Special | `WeaponSuitRanged` |
| Dash | `WeaponBlink` |
| Cast | `WeaponCast`, `WeaponCastProjectile`, `WeaponCastProjectileHades`, `WeaponCastLob`, `WeaponAnywhereCast`, `WeaponCastArm`, `WeaponCastVacuum` |
| Sprint | `WeaponSprint`, `WeaponSprintEx` |
| Dark Side Attack | `WeaponTransformAttack` |
| Dark Side Special | `WeaponTransformSpecial` |

Actual property exposure and event ordering need live confirmation on the installed engine. The offline suite simulates these property reads and executes the installed trigger-lock routine. Weapon-family flashes use known existing icon artwork; alternate weapon, familiar and Arcana icon projection/size require live calibration.

## Audit boundaries and outstanding limitations

The installed audit searched the complete script tree for timed starts, readiness predicates, direct triggers and resets, window counters, generic trait cooldown fields, charge increments, explicit reload/clip events, timer threads and relevant trait definitions. It included all 480 scripts, the god/NPC/duo/weapon/aspect/Spell/Arcana/Talent/Keepsake/Familiar data and the English trait text. The 164 initial `CheckCooldown`/`CheckCooldownNoTrigger`/`ResetCooldown` call-site matches included many unrelated game systems; further searches identified the direct-trigger, window, coroutine, gear and clip mechanisms. The following boundaries are deliberate to keep automatic alerts tied to observable player recovery.

| Family reviewed | Findings and coverage boundaries |
| --- | --- |
| Hephaestus, Zeus, Apollo, Athena, Hades, Circe, Poseidon | The discrete recharges in the first table are supported. Zeus per-enemy Vengeance and Static Shock's rolling hit gate have separate native contracts. |
| Ares, Hestia, Hera, Medea, Icarus, Chaos, Echo | Applicable timed global/per-target and rapid gates listed above. Remaining periodic applications, end-of-effect timers, damage/health conditions, setup actions and resource grants lack a distinct player recharge edge. |
| Aphrodite, Demeter, Dionysus, Artemis, Hermes, Narcissus, Arachne and other non-listed boons/duos | Passive/proc and effect durations, grants, per-hit or per-projectile bookkeeping, enemy status immunity, random periodic threads and modifiers were reviewed. Hermes' Dash clip modifier is naturally included in native clip observation. Artemis's Support Fire computes a local duration but calls `CheckCooldown("SupportFire", window)` with no supplied local `window`; it also uses projectile-dependent hit-count checks. A reliable stock timed player rearm is unavailable for that path. No speculative alerts for these effects. |
| Other global keys | `ApolloBlindStrike`, `HeraRetaliate`, `HeraSprintMana` and related helper functions have no matching currently equipped trait caller found in the stock definitions. Cast burn's key is specific to both victim and projectile. The shared sprint/cast presentation throttles, UI animations, enemy cooldowns, trap collisions, sound/voice, conversation, gathering and shop/input cooldowns are excluded. |
| Weapons/aspects | Real parry, Skull availability, Persephone and Shiva thresholds, known clip families and trigger locks are supported. Ordinary engine weapon fire cooldowns, forced engine cooldowns (including the Aspect of Hel clip penalty), movement/charge windups, temporary effects, and special perfect-charge windows lack a verified general live readiness accessor. Native clip support is conditional on observable counters, never an estimated timer based solely on static cooldown duration. |
| Arcana/talents, familiars | Swift Runner's per-enemy timed restriction, Hex charging, Hecuba and Gale are included. Arcana speed/charge modifiers and room/biome limited uses are native prerequisites. Frinos, Toula and Raki use autonomous AI movement, attack loops, idle waits or periodic actions rather than an exposed player rearm state; Frinos's leap recovery wait also runs on a no-leap idle path. Their actual readiness flashes remain unimplemented pending a reliable combat action/recovery signal. |
| Keepsakes | All top-level keepsake definitions, including the common base definitions, were reviewed. Timed buff expiry, consumable or limited charges, room/biome resets, stat thresholds, passive bonuses and one-time effects are present. The generic `PutTraitOnCooldown`, `WaitAndReactivate`, `IsTraitActive` and `IncrementTraitCooldown` routines exist, but no installed stock trait definition assigns `RoomCooldown`, `TimeCooldown` or `CurrentCooldown`. There is consequently no confirmed stock keepsake timed-to-ready event to alert for in this build. Reload/setup resets are excluded. |

Future engine properties, modded abilities and game builds need a new audit rather than a blanket global cooldown listener. Live gameplay testing on Fedora/Proton at 5120×1440 used v0.3.8, which has the same cooldown alerts as 1.0.0. Windows is untested. Engine clip property reads, other resolutions and some ability families have not been confirmed in live play.

