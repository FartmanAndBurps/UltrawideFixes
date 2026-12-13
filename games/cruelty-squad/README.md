# Cruelty Squad Ultrawide Fix v1.1.0

Adds 5120×1440 and 3840×1080 presets, fixes fullscreen startup and window size restoration, and preserves menu, HUD and border proportions on ultrawide displays. Resolution and other game settings save when returning from Settings or quitting from the main menu.

Gameplay was tested at **16:9**, **21:9** and **32:9** on Linux with Proton. Installation, checksum validation and exact stock restoration were verified on native Windows. **Native Windows gameplay remains untested.**

If v1.0.0 already works for you on Linux, there is no need to upgrade. Both versions generate the same supplemental PCK.

## Requirements

- Cruelty Squad on Steam for Windows or Linux with Proton. Supports Windows Steam build **13357464**, App ID **1388770**.
- Python **3.10 or later** and write access to the game directory. The installer uses the Python standard library and runs without administrator privileges.
- On Windows, a game folder on a local NTFS volume.
- On Linux, an initialized Proton prefix. If needed, launch the game once through Steam to create it, then quit.

## Install

Download the ZIP or tar.gz and its `SHA256SUMS` from the [v1.1.0 release](https://github.com/FartmanAndBurps/UltrawideFixes/releases/tag/cruelty-squad-v1.1.0). Both archives contain the same files. Verify your download, extract the archive, and keep the extracted files together. On Windows, `windows_support.py` must stay beside `install.py` and `build_presets.py`.

In Steam, use **Manage → Browse local files** to locate `crueltysquad.exe` and `crueltysquad.pck`. Close the game. Run the installer from the extracted directory and substitute your actual Steam library path in the commands below.

### Windows

In PowerShell, compare the SHA-256 printed for your download with the matching line in the external `SHA256SUMS`. Substitute the tar.gz filename if you downloaded that archive.

```powershell
$archive = 'cruelty-squad-ultrawide-v1.1.0.zip'
Get-FileHash -Algorithm SHA256 $archive
Select-String -Path .\SHA256SUMS -SimpleMatch $archive
```

After extracting, enter the extracted folder to verify its internal `SHA256SUMS`.

```powershell
Get-Content .\SHA256SUMS | ForEach-Object {
    $expected, $file = $_ -split '  ', 2
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $expected) {
        throw "Checksum mismatch for $file"
    }
}
```

Run the installer as your regular user. Use `python` in place of `py -3` if Python is on your path and the launcher is unavailable.

```powershell
$game = 'D:\SteamLibrary\steamapps\common\Cruelty Squad'
py -3 install.py install "$game"
```

### Linux with Proton

Before extracting, verify the downloaded archive with `sha256sum --ignore-missing -c SHA256SUMS`. From the extracted folder, run `sha256sum -c SHA256SUMS` to verify its files.

```sh
game="/path/to/SteamLibrary/steamapps/common/Cruelty Squad"
python3 install.py install "$game"
```

If the Proton prefix is stored in another library or a custom location, pass its `pfx` directory.

```sh
python3 install.py install "$game" --prefix "/path/to/compatdata/1388770/pfx"
```

The installer verifies the stock executable and main PCK, then builds the supplemental PCK locally. It uses the native game path on Windows and the Wine drive mapping on Linux. It refuses to overwrite existing overrides, recognized loader files or files from another install.

**Upgrading from v1.0.0 or RC2.** With the game closed, use the v1.1.0 uninstall command below, then install v1.1.0. The uninstaller recognizes both versions and verifies their remaining files before removing them. For older test installs without a manifest, move the known test sidecars aside after verifying their ownership. These are `override.cfg`, `uwf_presets_bootstrap.gd` and `uwf_presets.pck`.

Launch through Steam as usual. Let the intro finish and press a key to reveal the menu. In Settings, highlight a preset and press **Enter** to apply it. The fix uses the normal campaign profile and existing Steam launch options.

## Uninstall

Close the game and run:

```powershell
py -3 install.py uninstall "$game"
```

On Linux with Proton, use the same path you used to install.

```sh
python3 install.py uninstall "$game"
```

The uninstaller removes the files tracked by its ownership manifest. If an installed file has been edited or replaced, it stops and names the file. Back it up and move it out of the game directory if you want to continue uninstalling. The installer keeps the original executable, main PCK and game data in place throughout, so stock restoration requires no backup or file replacement.

### Recover from an interrupted install on Windows

Close the game and verify that the installer and its Python pack builder have exited. If `.uwf-cruelty-squad.lock` remains in the game folder, move the stale lock outside that folder. Move any leftover `uwf-cruelty-squad-*.tmp` staging files out of the game folder. An interrupted older Windows development build may have left a `uwf-cruelty-squad-*` staging directory beside the game. Current builds use a staging directory with that prefix in `%TEMP%`. Move only staging directories you have identified as belonging to the interrupted run.

If `.uwf-cruelty-squad.json` exists, run uninstall before retrying. It can remove a partial install with missing sidecars and verifies any files that remain. If it reports a checksum mismatch, inspect and back up the named files before continuing. Leave `crueltysquad.exe` and `crueltysquad.pck` in place.

### Settings and Steam Cloud

Uninstall leaves the last saved resolution and fullscreen state in `settings.save`. If the game still opens normally with the fix installed, you can select **1280×720**, turn off fullscreen and return from Settings before uninstalling to leave a stock-compatible configuration.

Cruelty Squad supports Steam Cloud. Steam may synchronize game data around launch and exit. Let sync finish and back up the local save folder before changing settings or resolving a Cloud conflict. If a sync restores earlier display settings, check which copy Steam kept before repeating the recovery steps. The installer and uninstaller leave Steam Cloud settings alone. [Steam store listing](https://store.steampowered.com/app/1388770/Cruelty_Squad/) · [Steam Cloud documentation](https://partner.steamgames.com/doc/features/cloud)

### Recover a clipped stock window

1. Close the game and let Steam finish syncing.
2. Back up `settings.save` from the normal game profile. On Windows, use `%APPDATA%\Godot\app_userdata\Cruelty Squad\settings.save`. The default Proton path is shown below. For a custom prefix, start at its `pfx` directory.
3. In `settings.save`, set `"full_screen":false` and `"resolution":[1280,720]`. Preserve the other JSON values and leave `savegame.save` alone.
4. Launch through Steam. Once the stock menu is visible, you can select a supported resolution. In the stock game, pressing **Start** to open level selection writes settings to disk.

```text
<SteamLibrary>/steamapps/compatdata/1388770/pfx/drive_c/users/steamuser/AppData/Roaming/Godot/app_userdata/Cruelty Squad/settings.save
```

## Known limitations

- The fix targets Windows Steam build **13357464**. After a game update, uninstall and use a release for the new build. The bootstrap checks the main PCK size at launch, so it cannot detect a same-size update. The installer verifies the full hashes.
- A render preset narrower than the monitor has side bars in fullscreen. Terrorsuit can still stretch, and the reticle’s radius limits can retain their initial size after a live viewport-height change.
- The installer detects common conflicts but cannot identify every external loader or launch option. Remove incompatible loaders and custom `--main-pack` options before installing. Native Linux exports and non-Steam builds are outside the tested setup.

The archive includes original code and patch data. Generate the supplemental pack from your own game installation and keep that generated file local. The [MIT licence](../../LICENSE) covers this project’s original code and patch data.
