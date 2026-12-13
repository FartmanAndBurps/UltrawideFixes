# Dark Souls Remastered camera distance presets v1.1.0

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

- Dark Souls Remastered on native Windows or on Linux with Steam Proton, App ID **570940**, Steam build **10943698**.
- Python **3.10 or later** and write access to the game directory from your normal account. The selector uses the Python standard library.
- On Linux, install `pgrep` from procps and use a filesystem that supports hard links for the backup and atomic file replacement for the archive.
- On Windows, use a local NTFS Steam library writable by your normal account. A folder used for a new backup must also be on local NTFS. The selector checks that the staged file has the same discretionary access control list (DACL) as the installed archive before it commits a backup or replacement. Custom per-file ACLs or different inherited permissions can cause a refusal. Administrator privileges are unnecessary.
- The checksum-matched stock `GameParam.parambnd.dcx`. An existing verified stock backup also works.

## Download and verify

Download either release archive and the external checksum manifest. Compare the download's SHA-256 with its entry in `SHA256SUMS`. On Fedora, run `sha256sum --ignore-missing -c SHA256SUMS` in the download folder. In PowerShell, run `Get-FileHash -Algorithm SHA256 <downloaded-archive>` and compare the reported hash with the corresponding entry. [ZIP](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/dark-souls-remastered-camera-v1.1.0/dark-souls-remastered-camera-presets-v1.1.0.zip) · [tar.gz](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/dark-souls-remastered-camera-v1.1.0/dark-souls-remastered-camera-presets-v1.1.0.tar.gz) · [External SHA256SUMS](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/dark-souls-remastered-camera-v1.1.0/SHA256SUMS)

Keep the extracted `dark-souls-remastered-camera-presets-v1.1.0` folder together. It contains an internal `SHA256SUMS` for the extracted files. On Fedora, run `sha256sum -c SHA256SUMS` from that folder. In PowerShell, use `Get-FileHash -Algorithm SHA256` for each listed file and compare the results with the manifest.

## Install

Keep the selector folder outside the game directory. On Windows, [`windows_support.py`](windows_support.py) must be beside [`camera_presets.py`](camera_presets.py). In Steam, open **Manage → Browse local files** to find the game directory. Close the game and run the commands below from the selector folder with your normal account. Set the path to the directory Steam opened.

### Linux

```sh
game="/path/to/SteamLibrary/steamapps/common/DARK SOULS REMASTERED"
python3 camera_presets.py "$game" status
python3 camera_presets.py "$game" +50
```

### Windows PowerShell

```powershell
$game = 'D:\SteamLibrary\steamapps\common\DARK SOULS REMASTERED'
python .\camera_presets.py "$game" status
python .\camera_presets.py "$game" +50
```

The first change saves the verified stock archive beside the installed one as `param/GameParam/GameParam.parambnd.dcx.camera-stock`. The selector checks its SHA-256, verifies that the repacked data differ only in the selected distance field, and checks the installed file after the swap. A new backup and preset changes retain the installed archive's access and modification times. It generates modified presets from your own game files. Different Python or zlib builds can produce different SHA-256 hashes for the compressed modified archive while the decoded parameters match.

## Change or check the preset

Close the game before switching. Pass a preset from the table or use `status` to display the installed distance and SHA-256.

On Windows, the selector uses a persistent `.uwf-dsr-camera.lock` file beside the archive. Status checks can share the lock, while preset changes need exclusive access. If the lock is busy, wait for the other selector process to finish and retry. The first status check can create the lock file. Windows releases the lock when the process closes its handle, and the empty file stays in place for later runs. On Linux, the selector uses a shared or exclusive lock on the directory itself.

```sh
python3 camera_presets.py "$game" +75
python3 camera_presets.py "$game" status
```

If you already have a separate stock backup, pass `--backup` with its path on each command. You can also give the selector a new backup path in an existing folder on the first change from stock.

```sh
python3 camera_presets.py "$game" +50 --backup "/path/to/stock/GameParam.parambnd.dcx"
```

## Clean up after an interrupted run

An interrupted run can leave a staged file starting with `.GameParam.parambnd.dcx.` in the archive directory. Backup staging uses the same pattern with the backup's name, for example `.GameParam.parambnd.dcx.camera-stock.` in the backup directory. Close all selector processes and the game. Run `status` with the same backup option, if used, and confirm the installed archive and any existing backup pass verification. You can then remove the abandoned staged files. Keep the installed archive, the verified stock backup, and the Windows lock file.

## Compatibility

Native Windows installer functionality, including preset selection and byte-exact stock restoration, was verified on Windows 11 under a non-elevated token. **Native Windows gameplay remains untested.**

The +50% and +75% presets passed manual gameplay testing at **5120×1440** on Linux with Steam Proton, offline at **120 FPS**. The tested stack used Nexus Ultrawide UI Fixer v1.0, Dark Souls Remastered Stutter Fix v1.0.0 and DS1 FPS Unlock v3.3.0 with `StartOffline=true`, `SkipIntro=false`, `FixNetworkTimers=true` and `MaxFPS=120`. These mods are optional. [Ultrawide UI Fixer](https://www.nexusmods.com/darksoulsremastered/mods/1135) · [Stutter Fix](https://github.com/FartmanAndBurps/DSR-StutterFix) · [FPS Unlock v3.3.0](https://github.com/zofrea1/DS1-FPS-Unlock-PTDE-Remastered/releases/tag/v3.3.0)

The selector modifies `param/GameParam/GameParam.parambnd.dcx` and keeps a separate stock backup. It rejects unrecognised builds, invalid backups and existing archive changes outside the preset field. This protects the data used by mods that also edit `GameParam`.

## Remove

Close the game, then select stock and verify the result. Add `--backup` to both commands if you used a separate stock backup.

```sh
python3 camera_presets.py "$game" stock
python3 camera_presets.py "$game" status
```

On Windows, run the same commands with `python .\camera_presets.py` in place of `python3 camera_presets.py`.

The selector restores the original archive byte for byte and copies the backup's access and modification times. Once `status` reports `Stock (4.0 m)`, you can remove the selector files. Keep the verified stock backup if you plan to use the presets again.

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

## Run the regression tests

Set `DSR_TEST_STOCK` to the absolute path of a verified stock `GameParam.parambnd.dcx`, then run `python3 -B -m unittest -v` on Linux or `python -B -m unittest -v` in PowerShell from the selector folder. The suite copies the archive into temporary directories and skips checks specific to the other operating system. The release includes the tests. Supply your own stock archive.
