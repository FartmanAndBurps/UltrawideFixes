# Dark Souls II SotFS Ultrawide Fix v1.1.0

![Majula in corrected ultrawide with +50% camera distance](screenshots/04-ultrawide-camera-plus-50.webp)

*Majula in corrected ultrawide with +50% camera distance.*

Enables native fullscreen Hor+ rendering at 21:9 and 32:9, with 16:9 preserved. The fix centres menus, keeps the gameplay HUD at the screen edges, and restores full-width dialogue vignettes. Optional roaming camera presets increase distance while retaining the stock 44° vertical FOV.

**This fix modifies `DarkSoulsII.exe`. Multiplayer compatibility is unverified. Offline play is recommended.**

## Requirements

- Dark Souls II: Scholar of the First Sin on Steam, App ID **335300**, Steam build **9527516**, game version **1.03**, regulations **2.02**. The installer supports Linux with Proton and native Windows.
- Python **3.10 or later** and write access to the game directory. Linux requires a filesystem that supports hard links and atomic replacement. Windows requires a local NTFS library writable by your normal account. The installer uses the Python standard library.
- Close the game before installing, changing camera distance or uninstalling. Keep it closed until the command finishes.

## Install

The ZIP and tar.gz contain the same installer. Verify your download against its entry in the release `SHA256SUMS`, then extract it. Each archive contains a second `SHA256SUMS` for the extracted files. Use these commands from the extracted directory on Linux.

```sh
sha256sum -c SHA256SUMS
python3 install.py install
```

On Windows, run the installer in PowerShell with your normal user account. Use `Get-FileHash -Algorithm SHA256` to verify the downloaded archive and the extracted files against their corresponding checksum manifests. Run `py -3 install.py install` from the extracted directory.

The installer discovers native and Flatpak Steam libraries on Linux and uses Steam’s registry entries and standard installation path on Windows. The Steam manifest identifies the executable in each library. If there are multiple installations, the installer offers a selection in an interactive terminal. To select a path manually, use **Manage → Browse local files** in Steam and pass that directory or its `Game` subdirectory.

```sh
game="/path/to/SteamLibrary/steamapps/common/Dark Souls II Scholar of the First Sin"
python3 install.py install "$game"
```

On Windows, for example, run `py -3 install.py install "D:\Steam Library\steamapps\common\Dark Souls II Scholar of the First Sin"`. Use `py -3` in place of `python3` in the remaining examples.

Press Enter at the camera selection prompt to use the recommended **+50%** preset. Installation without a terminal also defaults to +50%. Pass `--distance 0` for stock camera distance while keeping the ultrawide fixes.

The installer verifies the complete executable SHA-256, creates a verified stock backup beside the executable, and checks the patched image before replacing the live file. An unknown executable or invalid backup stops the operation. Executable checksum verification does not detect separately loaded DLL mods. Saves, configuration files and Steam launch options stay in place. Launch through Steam as usual.

### Adopt a frozen development build

If `status` recognises the installed preset and reports the installer backup is absent, give the installer a separately retained original executable. It checks the original against the stock hash before creating its backup. The installer keeps the recognised camera preset and leaves the executable in place. Add `--distance` only if you want to switch presets during adoption.

```sh
python3 install.py install "$game" --stock-backup "/path/to/original-stock.exe"
```

## Change camera distance

```sh
python3 install.py status
python3 install.py change-camera --distance 25
```

Each command accepts the optional game directory after the action. In a terminal, `change-camera` without `--distance` opens the selection prompt with your current setting preselected.

| Installer value | Camera distance | Eligible 3.60-unit profile |
| --- | --- | --- |
| `0` | Stock | 3.60 units |
| `25` | +25% | 4.50 units |
| `50` | +50% (recommended) | 5.40 units |
| `75` | +75% | 6.30 units |

The increase applies during eligible unlocked area-default exploration. Collision can pull the camera closer. The existing lock-on distance, forced profiles, aiming and cinematic cameras use their normal paths.

## Uninstall

Close the game, then run `python3 install.py uninstall`. Pass the game directory if needed. Uninstall verifies the installed preset and restores the original executable from `DarkSoulsII.exe.uwf-stock-9527516.bak`. It keeps the backup for later use. Both changes and uninstall require a matching stock backup. If Steam updates the executable, use a fix that supports the new build.

### Recover stock through Steam

If the verified backup is missing or the installed executable is unrecognised, close the game. In Steam, open the game's **Properties → Installed Files → Verify integrity of game files**. Steam can reacquire the original executable for the build it currently serves. Run installer `status` afterwards to check whether the restored build is supported. [Steam Support](https://help.steampowered.com/en/faqs/view/0C48-FCBD-DA71-93EB)

### Leftover installer files

After an interrupted run, `status` and installer actions report possible leftovers named `.uwf-ds2-*` in the game directory. The installer leaves existing files with that prefix in place. Review their paths before moving any confirmed leftovers.

On Windows, the installer keeps a small `.uwf-sotfs.lock` file so concurrent runs use the same lock. Windows releases the lock when the process exits, including after an interruption. The installer stops if Windows reports a sharing conflict or the staged file has a different discretionary access control list (DACL) from the live executable. Custom per-file ACLs or `CREATOR OWNER` inheritance for a file created by another account can cause this mismatch. The current executable stays intact on refusal.

## Tested configuration and known limitations

**Native Windows gameplay is untested.** On a Windows 11 NTFS VM, a non-elevated user verified installation, all four preset hashes, and byte-exact stock restoration using a copy of the supported Steam executable. The gameplay and ultrawide results below are from Linux with Proton.

The +50% preset passed offline regression testing at **2560×1440**, **2560×1080** and **5120×1440** on Fedora KDE Wayland with Steam and Proton. Testing covered gameplay rendering, UI proportions, camera collision in confined spaces and doorways, lock-on and release, bonfire travel, mouse and controller navigation, and save persistence after quitting and relaunching. All four camera presets passed visual gameplay testing at 5120×1440. The v1.0.0 release passed an offline gameplay launch after a fresh install. Testing used Fedora 44, KDE Plasma on Wayland, Steam with Proton, and an AMD Radeon RX 7900 XTX.

- The title logo, artwork and some text stretch on ultrawide. The background covers the screen.
- The bright seated bonfire effect can show vertical seams.
- Cutscene subtitles stretch horizontally. Cinematic bars cover the screen.
- Character name-entry text may stretch and overflow its field.
- A brief camera snap can occur after travelling to Majula.

## Screenshots at 5120×1440

![Unmodified game with black bars](screenshots/01-unmodified-black-bars.webp)

*Unmodified game with black bars.*

![Corrected ultrawide with Stock camera distance](screenshots/02-ultrawide-stock-camera.webp)

*Corrected ultrawide with Stock camera distance.*

![Corrected ultrawide with +25% camera distance](screenshots/03-ultrawide-camera-plus-25.webp)

*Corrected ultrawide with +25% camera distance.*

![Corrected ultrawide with +50% camera distance](screenshots/04-ultrawide-camera-plus-50.webp)

*Corrected ultrawide with +50% camera distance.*

![Corrected ultrawide with +75% camera distance](screenshots/05-ultrawide-camera-plus-75.webp)

*Corrected ultrawide with +75% camera distance.*

![Corrected inventory menu](screenshots/06-corrected-inventory.webp)

*Corrected inventory menu.*

![Corrected equipment menu](screenshots/07-corrected-equipment.webp)

*Corrected equipment menu.*

## Installer tests

Run `python3 -m unittest -v` on Linux or `py -3 -m unittest -v` on Windows from the directory containing `install.py` and `test_install.py`. The tests use temporary directories. To also verify all four frozen SHA-256s in a disposable install, supply the path to your own verified stock executable.

```sh
DS2_TEST_STOCK="/path/to/original-stock.exe" python3 -m unittest -v
```

On Windows, point `DS2_TEST_STOCK` at a private, checksum-verified stock copy.

```powershell
$env:DS2_TEST_STOCK = 'C:\path\to\original-stock.exe'
py -3 -m unittest -v
```

This archive contains original installer code, patch data and documentation under the MIT licence. The installer generates the patched executable from your local game files.
