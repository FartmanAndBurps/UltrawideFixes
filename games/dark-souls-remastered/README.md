# Dark Souls Remastered camera distance presets

![Firelink Shrine in 32:9 with the +75% camera distance preset](screenshots/firelink-shrine-plus-75.webp)

*Firelink Shrine with +75% camera distance (7.0 m).*

Choose how far back the default gameplay camera sits. The selector changes `camDistTarget` in `LockCamParam` row `0` and preserves its stock **43° vertical FOV**. All other parameter data are preserved.

| Preset | Command value | Target distance |
| --- | --- | ---: |
| Stock | `stock` | 4.0 m |
| +25% | `+25` | 5.0 m |
| +50% (recommended) | `+50` | 6.0 m |
| +75% | `+75` | 7.0 m |

Walls and other obstructions can pull the camera closer. Areas and encounters with their own camera rows retain their stock parameters.

## Requirements

- Dark Souls Remastered on Linux Steam and Proton, App ID **570940**, Steam build **10943698**.
- Python **3.10 or later**, `pgrep` from procps, and write access to the game directory. The selector uses the Python standard library. Creating a backup requires a filesystem that supports hard links. Replacing the installed archive requires atomic file replacement in the game directory.
- The checksum-matched stock `GameParam.parambnd.dcx`. An existing verified stock backup also works.

## Install

Save [`camera_presets.py`](camera_presets.py) in a folder outside the game directory. In Steam, open **Manage → Browse local files** to find the game directory. Close the game, then run these commands from the folder containing the script. Set `game` to the directory Steam opened.

```sh
game="/path/to/SteamLibrary/steamapps/common/DARK SOULS REMASTERED"
python3 camera_presets.py "$game" status
python3 camera_presets.py "$game" +50
```

The first change saves the verified stock archive beside the installed one as `param/GameParam/GameParam.parambnd.dcx.camera-stock`. The selector checks its SHA-256, verifies that the repacked data differ only in the selected distance field, and checks the installed file after the swap. It generates modified presets from your own game files.

## Change or check the preset

Close the game before switching. Pass a preset from the table or use `status` to display the installed distance and SHA-256 without writing files.

```sh
python3 camera_presets.py "$game" +75
python3 camera_presets.py "$game" status
```

If you already have a separate stock backup, pass `--backup` with its path on each command. You can also give the selector a new backup path in an existing folder on the first change from stock.

```sh
python3 camera_presets.py "$game" +50 --backup "/path/to/stock/GameParam.parambnd.dcx"
```

## Compatibility

The +50% and +75% presets passed manual gameplay testing at **5120×1440** on Linux with Steam Proton, offline at **120 FPS**. The tested stack used Nexus Ultrawide UI Fixer v1.0, Dark Souls Remastered Stutter Fix v1.0.0 and DS1 FPS Unlock v3.3.0 with `StartOffline=true`, `SkipIntro=false`, `FixNetworkTimers=true` and `MaxFPS=120`. These mods are optional. [Ultrawide UI Fixer](https://www.nexusmods.com/darksoulsremastered/mods/1135) · [Stutter Fix](https://github.com/FartmanAndBurps/DSR-StutterFix) · [FPS Unlock v3.3.0](https://github.com/zofrea1/DS1-FPS-Unlock-PTDE-Remastered/releases/tag/v3.3.0)

The selector touches only `param/GameParam/GameParam.parambnd.dcx`. It rejects unrecognised builds, invalid backups and existing archive changes outside the preset field. This protects the data used by mods that also edit `GameParam`.

## Remove

Close the game, then select stock and verify the result. Add `--backup` to both commands if you used a separate stock backup.

```sh
python3 camera_presets.py "$game" stock
python3 camera_presets.py "$game" status
```

The selector restores the original archive byte for byte. Once `status` reports `Stock (4.0 m)`, you can remove the selector files. Keep the verified stock backup if you plan to use the presets again. Existing mods and Steam launch options stay in place.

## Camera comparison at 32:9

![Dark Souls Remastered with stock camera distance](screenshots/01-camera-stock.webp)

*Stock camera distance (4.0 m).*

![Dark Souls Remastered with the +25% camera distance preset](screenshots/02-camera-plus-25.png)

*+25% camera distance (5.0 m).*

![Dark Souls Remastered with the +50% camera distance preset](screenshots/03-camera-plus-50.webp)

*+50% camera distance (6.0 m).*

![Dark Souls Remastered with the +75% camera distance preset](screenshots/04-camera-plus-75.webp)

*+75% camera distance (7.0 m).*

## Licence

The selector and documentation are covered by the repository's [MIT licence](../../LICENSE). Game content shown in the captures belongs to Bandai Namco Entertainment Inc. and FromSoftware, Inc. [Game copyright notice](https://www.bandainamcoent.com/games/dark-souls-remastered)
