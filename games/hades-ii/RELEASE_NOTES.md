# HUD Improved v1.0.0 for Hades II

Keep combat information close at hand on ultrawide displays, or add compact resource meters and ability-readiness alerts on any supported display size.

HUD Improved offers three original HUD positioning presets (16:9 centred, 21:9 centred and native), independent controls for combat HUD groups, configurable Life and Magick meters beside Melinoë, and cooldown readiness flashes for observed player abilities. The game's world viewport, camera and original menu layout remain native. No original game files need to be replaced.

## Features

- Select which HUD groups move, keeping boons, gold and rerolls at their native anchors by default.
- Five near-player meter layouts, with independent Life/Magick visibility, size, spacing and opacity controls. Primed Magick and full-resource visibility are supported.
- Automatic cooldown alerts are enabled for new profiles. Customize duration, size, opacity, position, categories and individual abilities. Rapid proc recovery is opt-in. Weapon clip recovery is experimental and also opt-in.
- The in-game **HUD Improved** settings panel includes previews, tracked ability status and persistent settings. Updates retain valid saved preferences and existing opt-outs.
- Revival presentation, including Death Defiance and Engraved Pin, restores the normal bars and alerts after the native transition.

## Download and installation

Download **UltrawideFixes-HadesIIUltrawideHUD-1.0.0.zip** from the release assets. Requires [Hell2Modding 1.0.125](https://thunderstore.io/c/hades-ii/p/Hell2Modding/Hell2Modding/). Install through a compatible mod manager or follow the [installation and configuration guide](https://github.com/FartmanAndBurps/UltrawideFixes/blob/hades-ii-hud-improved-v1.0.0/games/hades-ii/README.md).

The archive and checksum asset are the verified release package. SHA-256 `c759a3e0772ea3e7075253504ac31e0d9c413000907dd84bdc48a6d10e7eb827`.

## Compatibility

- Live-tested on Fedora KDE Wayland, Proton Experimental, AMD RX 7900 XTX at 5120×1440 (32:9), Hades II Steam build 25481925.
- **Windows is untested.** Other resolutions from 4:3 to 32:9, through 7680×2160, were verified in simulated-engine tests.
- The 17 weapon clip alert options are experimental. Additional supported cooldowns are script-audited and regression-tested; live visibility has been confirmed for a subset of abilities.
- Engine-managed timers and a few other original HUD families retain native placement. A gap may remain in an active icon row when Hex is centred. Mods hooking the same Lua HUD or cooldown functions may conflict.

The public and in-game name is HUD Improved. The package ID (`UltrawideFixes-HadesIIUltrawideHUD`) and `UltrawideHUD.cfg` remain compatible with earlier versions. See the included `CHANGELOG.md` and `COOLDOWNS.md` for release changes and detailed alert coverage.

## Credits and licence

HUD Improved was developed under the MIT licence with player-directed requirements and live testing, using OpenAI Codex to generate and revise Lua code, regression tests and documentation, and to create the original geometric package icon programmatically. The screenshots are genuine gameplay captures. Hades II is by [Supergiant Games](https://www.supergiantgames.com/games/hades-ii/). Thanks to the [Hell2Modding and Hades II modding community](https://sgg-modding.github.io/Hades2ModWiki/) for the loader and documentation.
