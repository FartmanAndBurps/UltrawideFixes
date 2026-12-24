# BATTLETECH Ultrawide Fix v1.1.0

[Download the universal ZIP](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/battletech-v1.1.0/battletech-ultrawide-v1.1.0.zip) · [SHA256SUMS](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/battletech-v1.1.0/SHA256SUMS) · [Release notes](RELEASE_NOTES.md)

For **BATTLETECH 1.9.1-686R** (Steam build **20387569**). Use the same ZIP on native Linux, Proton and Windows. The game loads the fix through its built-in HBS **Mods** menu using the bundled Harmony 1.2.0.1. No installer, extra Harmony DLL or Steam launch options are required. The mod leaves the installed game assemblies untouched.

Gameplay was verified at 5120×1440 on native Linux and under Proton 11 with DXVK. **Native Windows gameplay remains unverified.**

**Upgrading from v1.0.0?** [Restore and verify the original game DLL](MIGRATION.md) before enabling this mod. Keep the old installer and its stock backup. All four fixes run together in v1.1.0. The [legacy v1.0.0 release](https://github.com/FartmanAndBurps/UltrawideFixes/releases/tag/battletech-v1.0.0) still offers individual fixes and the Fit menu option.

## Install

1. Exit the game. Back up your saves, settings, mods and HBS caches. Use a disposable career for your first test. A separate Proton prefix can still share Steam Cloud saves.
2. Download [`battletech-ultrawide-v1.1.0.zip`](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/battletech-v1.1.0/battletech-ultrawide-v1.1.0.zip) and [`SHA256SUMS`](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/battletech-v1.1.0/SHA256SUMS) from the release assets. GitHub’s automatic source archives lack the compiled DLL. In the directory containing both files, run `sha256sum -c SHA256SUMS` on Linux. In PowerShell run `Get-FileHash -Algorithm SHA256 .\battletech-ultrawide-v1.1.0.zip` and compare the result with the manifest. Stop if the checksum differs.
3. Move any older copy or prototype outside all folders scanned for mods. Leave HBS caches intact. If you previously ran a prototype, check [mod history](#compatibility-and-diagnostics) before loading a career.
4. Extract the ZIP directly into the appropriate mods root below. Check for a single `BattletechUltrawide` folder containing `mod.json` and `BattletechUltrawide.dll`. Avoid an extra ZIP-name folder. Do not add `systemMod.json` or another copy of Harmony.
5. In **Mods**, enable the global switch and the **BattletechUltrawide** entry. Save, confirm and fully restart the game. Check for failed entries, then [set your resolution](#set-the-resolution).

| Runtime | Mods root |
| --- | --- |
| Native Linux | `~/My Games/BattleTech/mods/` |
| Proton | `<SteamLibrary>/steamapps/compatdata/637090/pfx/drive_c/users/steamuser/Documents/My Games/BattleTech/mods/` |
| Native Windows | `Documents\My Games\BattleTech\mods\` under your Windows profile |

Use the actual Documents folder if redirected. Proton users with a custom prefix should start from that prefix's `drive_c`.

To check the installed DLL from the mods root, run `sha256sum BattletechUltrawide/BattletechUltrawide.dll` or `Get-FileHash -Algorithm SHA256 .\BattletechUltrawide\BattletechUltrawide.dll`. Expect

```text
e1b5a7c48a39507ae473752ae86eb52e67e62507dfece66a217f316ff9c7749e
```

## Set the resolution

**Apply your preferred resolution once after installation or migration.** On first launch the game can fill a 5120×1440 screen while saving 3440×1440 in Video. The mod remembers your 32:9 fullscreen choice once you apply it.

1. Open **Settings → Video** and leave **Enable Unsupported Resolutions** off.
2. Select your preferred fullscreen resolution, such as **5120×1440**, and apply it.
3. Exit normally, restart and check the selected resolution again.

Under Proton, the presented image can temporarily differ from the game's rendering size. Recheck after a restart. If applying a row already selected has no effect, apply a different supported mode first and then the desired one. Steam's video cache may be needed for animated menu playback.

The mod accepts exact 32:9 modes at or above 1280×720, including 3840×1080 and 5120×1440. The game filters Unity's list. If the current mode is supported but missing, the mod adds it once. Under Proton, this can be the active fullscreen mode. Available smaller modes depend on the monitor and Unity.

## Switch mods or remove the fix

- **Changing global Mods** affects every mod. Save the change and exit normally. Start again before judging the result. When the global switch is off at exit, the running fix clears its own remembered fullscreen choice. A lower resolution you select while Mods are off should then survive re-enabling Mods. After any session without a working fix, reapply 32:9 if you still want it.
- **Disabling only Ultrawide** lets other mods stay active. Disable the individual entry, save and restart. To uninstall, close the game and move only the `BattletechUltrawide` folder outside the scanned directories. If you want a stock mode, apply it before disabling. Preferences and HBS history may remain.
- The manifest declares `IsSaveAffecting: false`. Keep any mods required by your saves enabled. Test a disposable save, make a new save and reopen it after a restart. Never use global Mods off to load a career that needs other mods.

## What changes

- A fullscreen 32:9 selection is remembered with its monitor. Startup recovery requires a matching fullscreen viewport, a previously successful load and the exact fallback produced by the stock list. It only changes the in-memory setting. HBS handles persistence. It never forces a resize or restores a windowed mode.
- The game regenerates a lost terrain sky texture using its own rendering path.
- Cinematics keep their proportions. The fix trims encoded top and bottom bars only for 16 recognised 1920×1080 clips. Other movies fit in full. The 640×480 placeholder is exempt.
- Above 43:18 the menu centres sharp artwork over darkened, feathered blur. If the shader is unavailable the side areas stay black.

## Compatibility and diagnostics

**Mod history.** If both `HBS/Cache/mod_status.json` and `HBS/Cache/system_mod_status.json` exist under the mods root, check for duplicate IDs such as `UltrawideStartupExperiment`. If the same ID appears in both files, stop and back up the profile. Duplicate entries can break saving even after an old mod folder is gone.

**Checking activation.** An enabled entry alone does not confirm that the patches loaded. With global Mods on, check the current launch’s `HBS/harmony_summary.log` under the mods root. A successful load lists `UltrawideFixes.Battletech` for 13 methods.

**ModTek and HarmonyX are untested.** Duplicate detection and detection of earlier resolution patches rely on the shared patch registry in Harmony 1.2.0.1. Another loader's compatibility layer may hide patches from this registry. Do not rely on either safeguard across Harmony stacks. When an earlier owner is visible on validation or enumeration, the fix skips startup resolution recovery. Other hooks can still conflict.

The startup check fingerprints the IL instruction bytes of 13 game methods. It detects the tested v1.0.0 installer changes. It cannot verify the entire game assembly or every runtime modification. Check current behaviour as well as the HBS entry.

If writable, the mod folder can contain `BattletechUltrawide.last-error.log`. Check its UTC timestamp. A successful run leaves an older report in place.

- **Unsupported game methods** means the build or a patch failed the startup check. Follow [migration and recovery](MIGRATION.md).
- **Resolution recovery failed** means the hooks remain active. Check that the game can write to its settings folder and verify the next launch. HBS may also fail a later write without reporting it to the mod.
- **Could not clear the fullscreen marker** means the old choice may remain. Check Video settings on re-enable and explicitly apply your preferred mode.
- **Initialisation failed** gives the original error first. If rollback was incomplete or unverifiable, exit completely before retrying. A hook can remain live even when HBS lists a failed mod.

Forced termination, external preference edits and manual changes that match a stock fallback can leave ambiguous display choices. Multiple physical monitors, live Steam Cloud synchronisation and arbitrary mod packs have not been verified.

## Source and legacy installer

The [v1.1.0 source](mod/) and [build instructions](DEVELOPMENT.md) are available under the [MIT licence](../../LICENSE). The Python installer files in this directory belong to [v1.0.0](https://github.com/FartmanAndBurps/UltrawideFixes/blob/battletech-v1.0.0/games/battletech/README.md). Use that installer only for the legacy release or to restore the original assembly during migration.
