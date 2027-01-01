# HUD Improved

**Version 1.0.0** for Hades II (Steam AppID 1145350, build 25481925). Requires [Hell2Modding 1.0.125](https://thunderstore.io/c/hades-ii/p/Hell2Modding/Hell2Modding/).

Bring selected combat HUD elements closer to the centre while keeping the native game viewport. Optional Life and Magick bars follow Melinoë, and optional cooldown alerts flash beneath her when an observed ability is ready.

The mod was previously shown as Ultrawide HUD. Its package, folder and settings file keep their original `UltrawideHUD` names, so existing installations update in place and keep their settings.

**Windows is untested.** Live testing was done on Fedora Linux with Proton.

## Installation

Exit Hades II before installing, updating or removing this mod. Keep a backup of your current saves and mod configuration. Use the same Hell2Modding profile for updates to retain its settings.

### Mod manager (recommended)

1. Set up Hell2Modding using the Hades II community guide for [Windows](https://sgg-modding.github.io/Hades2ModWiki/docs/installing-mods/getting-started) or [Linux and Steam Deck](https://sgg-modding.github.io/Hades2ModWiki/docs/installing-mods/steam-deck).
2. Install the tested loader version in the selected profile. Import the release ZIP as a local package if your manager supports local package import. Alternatively, use the manual profile installation below.
3. Start the game using the manager's modded launch. The mod appears in the Hell2Modding overlay as **HUD Improved** (Insert by default).

The release ZIP contains the plugin and its manifest, including the loader dependency. For local manual copying, install the dependency separately. Manager-generated launch options are specific to your selected profile; use those rather than borrowing paths from another installation.

### Manual profile installation

Use Steam's **Browse local files** to locate Hades II. Download Hell2Modding from its [official distribution](https://thunderstore.io/c/hades-ii/p/Hell2Modding/Hell2Modding/) and follow the loader's install instructions. For a manual Steam install with the tested version, the loader needs its own `d3d12.dll` next to `Ship/Hades2.exe`. Back up any pre-existing DLL before applying the loader's instructions.

Choose a profile root containing the `ReturnOfModding` folder. With the tested loader, `--rom_modding_root_folder` takes the **parent** of `ReturnOfModding`. This avoids inadvertently nesting the directories twice.

For example, with `Hades II/Ship` as the profile root, extract the ZIP contents into a directory named exactly `UltrawideFixes-HadesIIUltrawideHUD`:

```text
Hades II/
  Ship/
    Hades2.exe
    d3d12.dll
    ReturnOfModding/
      plugins/
        UltrawideFixes-HadesIIUltrawideHUD/
          manifest.json
          main.lua
          HUDSettings.lua
          CombatHUD.lua
          README.md
          icon.png
          COOLDOWNS.md
          CHANGELOG.md
          LICENSE
```

The archive files are at its root for local package import. Create the named plugin folder before manually extracting them. Keep one installed copy of this plugin in the active loader profile.

- **Windows (untested):** If specifying a manual root, append `--rom_modding_root_folder "<full path to Hades II/Ship>"` to the existing game launch arguments.
- **Proton/Linux:** The tested manual launch pattern is `WINEDLLOVERRIDES="d3d12=n,b" %command% --rom_modding_root_folder "<full path to Hades II/Ship>"`. Substitute your actual path. Preserve existing launch wrappers and other DLL overrides. The community [Linux installation guide](https://sgg-modding.github.io/Hades2ModWiki/docs/installing-mods/steam-deck) explains manager-specific launch arguments.

Verify the loader log shows the intended profile and the `UltrawideFixes-HadesIIUltrawideHUD` plugin loading. Launching with a different manager profile may use a different installation and configuration.

## Configuration

Open the Hell2Modding overlay and select **HUD Improved**. Settings apply in-game and persist in the active loader profile under `ReturnOfModding/config/UltrawideFixes-HadesIIUltrawideHUD/UltrawideHUD.cfg`.

### HUD

Choose **16:9** (default), **21:9**, or **native**. Only selected original HUD groups move. Equal or narrower display ratios use zero movement. Near-player bars and enabled alerts continue to work in native mode and on standard displays.

| Original HUD group | Default |
| --- | --- |
| Life and armour | On |
| Magick and reserve | On |
| Death Defiance | On |
| Hex and readiness | On |
| Ammo and charge | On |
| Primary boons, frames and overlays | Off |
| Gold and rerolls | Off |
| Passive keepsakes | Off |
| Other active boons | Off |
| Top-left counters | Off |
| Objectives | Off |

Centred layout restores native positioning during menus and the boon inventory. Camera, world and cinematic presentation use their native viewport.

### Life & Magick

The default is Split (Life left, Magick right), both meters enabled at all resource levels. Full usable Magick includes the primed reserve segment. Select Off to disable the near-player meters, or choose Top, Bottom, Left, Right or Split. The individual Life/Magick switches and two hide-at-full options are independent. Swap bar positions changes their order. The bars follow the native HUD during the Engraved Pin countdown, showing 0 Life, and stay visible during Wolf Howl and the Zeus Magick pickup.

| Setting | Default | Range |
| --- | ---: | --- |
| Length | 88 | 64–192 |
| Thickness | 12 | 8–24 |
| Distance | 8 | 8–84 |
| Bar gap | 5 | 2–20 |
| Opacity | 95% | 25–100% |

The values are in game logical units. Preview bars displays temporary sample resources. Bar gap applies to adjacent, enabled bars in the grouped layouts.

### Boon pulse

Automatic cooldown readiness flashes are enabled by default through **Boon ready pulse**. Uncheck it to disable all automatic alerts. Saved opt-outs persist across upgrades and restarts. The Boon pulse tab reset and Reset all restore the enabled default. Test pulse and Test pair display samples even with the master switch off. Test cooldown waits two game seconds, then displays a sample flash. Samples appear during eligible gameplay or peaceful hub presentation while the panel is open.

| Setting | Default | Range |
| --- | ---: | --- |
| Icon size | 64 | 32–112 |
| Below feet | 72 | 40–196 |
| Horizontal offset | 0 | -200–200 |
| Duration | 1500 ms | 250–3000 ms, 50 ms steps |
| Peak opacity | 95% | 20–100% |

The default alert fades in for 100 ms, holds for 1100 ms, and fades out for 300 ms. Shorter durations below 800 ms scale both fades proportionally, preserving half the time at peak opacity. Additional alerts arrange in pairs, moving further down if required to avoid the selected bar layout.

### Cooldowns

The panel lists equipped supported abilities and their observed status. Every supported ability has its own switch. With the master enabled, timed global, per-enemy, Hex, and gear/familiar categories start enabled. Within the per-enemy category, Divine Vengeance and Light Smite start off because they react to every hit taken. Rapid proc recovery and weapon clip recovery are separate optional categories, disabled by default. The 17 weapon clip options are marked experimental: they depend on engine counters that still need confirmation in live play. The [cooldown catalogue](COOLDOWNS.md) explains the 63 switches, exact readiness sources and known limits.

Reset tab restores that tab's release defaults. Reset all requires confirmation and restores all release defaults. Valid saved choices, including shorter pulse durations and previous defaults, persist when upgrading. Edit the config with the game closed if using a text editor. If storage is unavailable or a write fails, the panel reports the problem and offers a retry.

## Update or rollback

To update, exit the game, back up the plugin folder and its config, and replace the old plugin folder with the new complete package under the same name. Start a fresh game process. Existing valid preferences take precedence, and missing keys receive the current defaults. Versions 0.3.4 to 0.3.7 saved every ability switch as enabled, so Divine Vengeance and Light Smite stay on after an update until you uncheck them or use Reset tab.

For a plugin-only rollback, close the game and move the plugin folder outside `ReturnOfModding/plugins`. Restore the previous version to that exact folder if desired. Keep the saved config, or restore your backed-up config if you need to reset preferences to a previous version. The next launch recreates the native HUD or the prior plugin's layout.

For full vanilla rollback, use the mod manager's vanilla launch option. If you manually installed the loader, move the added loader DLL and its generated `ReturnOfModdingFirstEnabledReason.txt` marker out of the game directory if they were absent before installation. Restore any replaced DLL from its backup, restore your original launch arguments, and keep the mod profile outside the active loader root. Save files and original game scripts require no restoration for this plugin. Follow the loader's own uninstall instructions for any additional changes made by it or other mods.

## Compatibility and status

| Environment | Status |
| --- | --- |
| Fedora KDE Wayland, Proton Experimental, AMD RX 7900 XTX, 5120×1440 | Live gameplay tested with v0.3.8: Life and Magick bars, cooldown alerts during boss combat, and HUD position after changing regions |
| Windows | **Untested** |
| Other display resolutions | Simulated only, from 4:3 to 32:9 and up to 7680×2160 |
| Weapon clip options | Experimental, not confirmed in live play |

Version 1.0.0 differs from v0.3.8 only in how it recovers from an error during a Death Defiance revival. Installation, settings upgrades, rollback and HUD behaviour were also tested offline using the installed game scripts with a simulated engine. Not every supported ability has been seen alerting in live play.

Known limits include engine-managed timers and a gap in some native active icon rows when Hex is centred. Other mods that replace the same HUD, trait, or cooldown functions may conflict. A game update may change the Lua contracts; the tested build and loader combination is the compatibility target. Restart the game after changing versions. If the loader reports a mod-disabled or settings-storage warning, preserve its log and return to the last working package or remove this mod before a new launch.

The package includes the original mod Lua and documentation under the repository's MIT licence. Hell2Modding and game assets are obtained separately.
