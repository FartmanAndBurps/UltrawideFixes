# Moving from BATTLETECH Ultrawide Fix v1.0.0 to v1.1.0

**Restore the original game assembly before enabling the HBS mod.** The v1.0.0 installer patches a game file. v1.1.0 loads through the game's built-in Mods menu. Removing the old installer from your downloads leaves its patch in place.

Keep v1.0.0 if you need individual fixes or the Fit menu option. The ZIP runs all four fixes together with Feathered Blur. It does not import installer choices.

## 1. Identify the installation and make a backup

Close BATTLETECH and wait for any save sync to finish. In Steam, use **Manage → Browse local files** for the installation you actually launch. These steps cover Steam build **20387569** (1.9.1-686R). Proton uses the Windows assembly.

Keep the [legacy v1.0.0 release](https://github.com/FartmanAndBurps/UltrawideFixes/releases/tag/battletech-v1.0.0) and its [installer guide](https://github.com/FartmanAndBurps/UltrawideFixes/blob/battletech-v1.0.0/games/battletech/README.md). Record the platform, installed selection and SHA-256 of the active DLL. Back up your saves, settings, mods including HBS caches, and both files below outside the installation. Verify the copies. A separate Proton prefix can still share Steam Cloud saves.

- `BattleTech_Data/Managed/Assembly-CSharp.dll`
- `BattleTech_Data/Managed/Assembly-CSharp.dll.uwf-stock-20387569.bak`, if present

| Original file for build 20387569 | SHA-256 |
| --- | --- |
| Native Linux | `6daa8365d6729bca4e4a5adc6072ffbdd9f29fa4a5e3a81b0885ecd4df0ecbc8` |
| Windows or Proton | `9eaa1b3a4dfd80ac03abd47097541e9883a4fa4d4021d877b9b8faa2d23c8b2d` |

## 2. Check and restore

Open the v1.0.0 GUI and verify the selected folder and status. On Windows use `BATTLETECH-Ultrawide.exe`. On Linux the old GUI runs with `python3 -B gui.py`. Linux users can also check either depot from the extracted v1.0.0 CLI directory. Replace the example path with the folder containing `BattleTech_Data`.

```bash
GAME='/path/to/BATTLETECH'
DLL="$GAME/BattleTech_Data/Managed/Assembly-CSharp.dll"
python3 -B install.py status "$GAME"
sha256sum "$DLL"
```

- If the active hash already matches the correct row, **skip restoration**. A backup is optional on a clean install. Verify any retained backup against the same row. Preserve an invalid backup separately before using the installer again.
- If v1.0.0 recognises its patch and verifies the backup, choose **Restore Original**, then **Refresh**. The backup stays beside the restored DLL. The equivalent Linux commands are below.
- **Stop and preserve the files** if the build is wrong, the DLL is unknown or a patched installation lacks a valid backup. Recover a verified original for that build and platform. Never force a restore, copy a backup between platforms or rename a patched file as stock. Steam verification may replace other mods or update the game. Check the build and hashes again afterwards.

```bash
python3 -B install.py restore "$GAME"
python3 -B install.py status "$GAME"
sha256sum "$DLL" "$DLL.uwf-stock-20387569.bak"
```

On Windows, open PowerShell in the game root and check the active file. Run the second command if the backup exists.

```powershell
Get-FileHash -Algorithm SHA256 '.\BattleTech_Data\Managed\Assembly-CSharp.dll'
Get-FileHash -Algorithm SHA256 '.\BattleTech_Data\Managed\Assembly-CSharp.dll.uwf-stock-20387569.bak'
```

After restoration both hashes must match the original for your platform. An enabled HBS entry cannot verify this. If the game still uses a tested installer patch, v1.1.0 will refuse to load.

## 3. Install and check v1.1.0

Follow the [installation guide](README.md). Move any previous prototype or duplicate folder out of the scanned directories before extracting the ZIP. Preserve the status caches. If an ID occurs in both status files, stop and investigate before making saves. Enable global Mods and the individual entry, confirm and restart fully. In [Settings → Video](README.md#set-the-resolution), explicitly apply your preferred fullscreen resolution once. A 5120×1440 window can still have 3440×1440 selected after migration. Exit normally and check again on the next launch. Use a disposable career to test saving and reloading. Keep all other required mods present.

## Returning to v1.0.0

1. If you want a stock display mode, apply it before disabling the mod. Exit completely and move only the `BattletechUltrawide` folder outside the scanned directories. Keep the folder for rollback.
2. Recheck the stock DLL and the retained original backup. Run the original installer with your recorded selection. The GUI and CLI `install` select all four fixes with Feathered Blur. For a custom selection use the [v1.0.0 CLI options](https://github.com/FartmanAndBurps/UltrawideFixes/blob/battletech-v1.0.0/games/battletech/README.md#linux-cli) and compare the result to the starting hash. The historical Linux validation-only image is restore-only.
3. Restart with any required mods present. Verify Video settings and reload a disposable save. Moving the mod folder leaves display preferences, HBS caches and the global Mods switch in place.
