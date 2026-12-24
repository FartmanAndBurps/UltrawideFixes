# BATTLETECH Ultrawide Fix v1.1.0

BATTLETECH 1.9.1-686R · Steam build **20387569**

This version runs through the game's built-in **Mods** menu. The same [universal ZIP](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/battletech-v1.1.0/battletech-ultrawide-v1.1.0.zip) works with the Linux and Windows game files. It contains one mod folder with a DLL and `mod.json`. The game supplies Harmony. The mod leaves the installed game assemblies untouched.

**Coming from v1.0.0?** Close the game and use **Restore Original** in the old installer before enabling v1.1.0. Verify the original DLL and keep the backup. See [migration and rollback](MIGRATION.md). The [legacy v1.0.0 release](https://github.com/FartmanAndBurps/UltrawideFixes/releases/tag/battletech-v1.0.0) remains available for individual fixes and alternative menu layouts.

## What changed

- All four fixes load together. They add exact 32:9 modes, restore terrain after resizing, fit cinematics proportionally and preserve the full menu animation with Feathered Blur.
- The fix remembers an explicitly applied fullscreen 32:9 choice. Switching global Mods off and quitting normally clears that marker, so a deliberate lower selection can survive re-enabling Mods. HBS handles settings persistence.
- The manifest sets `IsSaveAffecting` to `false`. Keep any other mods your saves require enabled.
- Startup checks detect the tested v1.0.0 patches and report conflicts or incomplete cleanup. Exit completely before retrying a failed load.

## Start playing

1. Back up your saves, settings and mods. Verify the [ZIP checksum](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/battletech-v1.1.0/SHA256SUMS) and extract the `BattletechUltrawide` folder into the [mods directory for your platform](README.md#install).
2. Enable global **Mods** and **BattletechUltrawide**, save, confirm and restart the game.
3. In **Settings → Video**, leave **Enable Unsupported Resolutions** off and apply your preferred fullscreen resolution. Exit normally and check it on the next launch. Reapply 32:9 after a disabled or failed session if needed.

**First launch after migration.** A 5120×1440 window can still have 3440×1440 selected. If applying the selected row has no effect, apply another supported mode first. Under Proton the displayed image can differ from the rendering size until restart. Menu animation may depend on Steam's video cache.

ZIP SHA-256

```text
420849043a4baba537d68fed0164821e6320bad7bc6eec96dbe56a1c95cdea54  battletech-ultrawide-v1.1.0.zip
```

## Compatibility

Gameplay was verified at 5120×1440 on native Linux and under Proton 11 with DXVK, using the built-in HBS loader and Harmony 1.2.0.1. The final ZIP also passed manual gameplay testing on native Linux.

After switching global Mods off and back on, the game kept the resolutions selected while Mods were off. These included 3440×1440 on Linux, 2560×1440 under Proton and 1920×1080 on both. Test careers saved and reloaded across the switch.

Native Windows gameplay, live Steam Cloud conflict handling and multiple monitors remain unverified. **ModTek and HarmonyX are untested.** Their compatibility layers may hide patches from Harmony's registry, limiting detection of duplicates and other resolution patches.

To remove the fix, close the game and move the `BattletechUltrawide` folder outside the mods directory. Keep other mods and HBS caches intact.
