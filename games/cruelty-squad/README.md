# Cruelty Squad Ultrawide Fix

Adds 5120×1440 and 3840×1080 presets, fixes fullscreen startup and window size restoration, and preserves menu, HUD and border proportions on ultrawide displays. Resolution and other game settings save when returning from Settings or quitting from the main menu.

Tested at **16:9**, **21:9** and **32:9** on Linux with Proton.

## Requirements

- Cruelty Squad on Steam for Windows or Linux with Proton. Supports Windows Steam build **13357464**, App ID **1388770**.
- Python **3.10 or later** and write access to the game directory. The installer uses the Python standard library.
- On Linux, an initialized Proton prefix. If needed, launch the game once through Steam to create it, then quit.

## Install

In Steam, use **Manage → Browse local files** to find the directory containing `crueltysquad.exe` and `crueltysquad.pck`. Close the game and run the installer from this source directory. If you have an archive, verify its accompanying checksum before extracting it. Substitute your actual Steam library path in the commands below.

### Windows

In PowerShell, run the installer as your regular user. The Steam game folder must be writable by that account.

```powershell
$game = 'D:\SteamLibrary\steamapps\common\Cruelty Squad'
py -3 install.py install "$game"
```

### Linux with Proton

```sh
game="/path/to/SteamLibrary/steamapps/common/Cruelty Squad"
python3 install.py install "$game"
```

If the Proton prefix is stored in another library or a custom location, pass its `pfx` directory.

```sh
python3 install.py install "$game" --prefix "/path/to/compatdata/1388770/pfx"
```

The installer verifies the stock executable and main PCK, then builds the supplemental PCK locally. It uses the native game path on Windows and the Wine drive mapping on Linux. It refuses to overwrite existing overrides, recognized loader files or files from another install.

**Upgrading from RC2:** With the game closed, run the v1.0.0 uninstaller command below, then install v1.0.0. It recognizes an RC2 ownership manifest and verifies all remaining owned files before removing them. For older test installs without a manifest, move the known test sidecars aside after verifying their ownership. These are `override.cfg`, `uwf_presets_bootstrap.gd` and `uwf_presets.pck`.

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

The archive includes original code and patch data. Generate the supplemental pack from your own game installation and keep that generated file local. The [MIT licence](https://github.com/FartmanAndBurps/UltrawideFixes/blob/cruelty-squad-v1.0.0/LICENSE) covers this project’s original code and patch data.
