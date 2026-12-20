# BATTLETECH Ultrawide Fix v1.0.0

Play BATTLETECH (2018) at 32:9 with the original vertical field of view, a centred combat HUD and proportional movies and menu artwork. The installer works offline and can restore the original game assembly. No mod loader or Steam launch options are required.

**Supported game** · Steam AppID 637090, build **20387569**, game **1.9.1-686R**. The installer checks the complete assembly against known Linux and Windows hashes. Other builds and storefronts are unverified.

| Download | Requirements | Verified on |
| --- | --- | --- |
| `battletech-ultrawide-v1.0.0.tar.gz` | Linux, Python 3.10+ and Tkinter for the GUI. The CLI needs only Python. | Native Linux gameplay and the Windows game under Proton/DXVK at 5120×1440 |
| `battletech-ultrawide-v1.0.0.zip` | Windows x64, writable game directory. Standalone GUI with Python and Tk included. | Windows 11 installer on local NTFS. **Native Windows gameplay remains unverified.** |

> **First launch under Proton**
>
> In graphics settings, leave **Enable Unsupported Resolutions** off. Select a different resolution and apply it. Then select your native resolution in fullscreen and apply again, even if the game already showed that size. The first patched launch in testing still rendered at 2560×1440 despite a 5120×1440 selection. Reapplying enabled native rendering and Feathered Blur. Both persisted after restart.

## What changes

- **32:9 resolutions.** Allows exact 32:9 modes in Unity's list, including 5120×1440 and 3840×1080. Adds the current desktop size once if valid and missing. A 5120×1440 desktop does not automatically add 3840×1080. The original minimum dimensions, supported ratios, camera, field of view, UI layout and input handling remain intact.
- **Terrain recovery.** Rebuilds the terrain sky visibility texture if Unity loses it during a resolution change. Healthy textures are reused.
- **Cinematics.** Removes 130 pixels of encoded black bars at each vertical edge of 16 verified movies. Fits the full 1920×820 picture proportionally against black. Other movies keep their full frame. Playback, audio, subtitles and skipping use the original player.
- **Main menu.** On displays wider than 43:18, fits the full standard animation in the centre. Feathered Blur fills the sides with a dark, softened version of the same video and blends the edges. Controls stay in place. The CLI also offers Fit with black margins.

## Check the download

Download the external `SHA256SUMS` from a trusted source alongside the archive. Compare the digest for your exact filename before extracting. Stop on any mismatch. Each extracted folder also contains its own `SHA256SUMS` for the individual files.

On Linux, in the download directory with just the Linux archive and external manifest, run

```bash
sha256sum --check --ignore-missing SHA256SUMS &&
tar -xzf battletech-ultrawide-v1.0.0.tar.gz &&
cd battletech-ultrawide-v1.0.0 &&
sha256sum --check SHA256SUMS
```

Check that the Linux archive itself reported `OK` before extracting.

On Windows, run this in the download folder in PowerShell and compare the result with the external manifest.

```powershell
Get-FileHash -Algorithm SHA256 .\battletech-ultrawide-v1.0.0.zip
```

Use **Extract All**. The executable is **unsigned**. Windows may show an unknown publisher or SmartScreen warning. In the extracted folder check the exact executable before running it.

```powershell
$expected = '4b75d9b698ab1c320f5ae71deda08982ace21266f49cd348f358011bfe7471ae'
$actual = (Get-FileHash -Algorithm SHA256 .\BATTLETECH-Ultrawide.exe).Hash
if ($actual -ne $expected) { throw 'Checksum mismatch. Do not run this file.' }
'Executable SHA-256 matches v1.0.0.'
```

A matching hash identifies the file relative to the trusted digest. It does not authenticate the publisher.

## Install, update or restore

1. Close BATTLETECH. Extract the package outside the game folder. Keep the installer files together and run as your usual user.
2. On Windows, open `BATTLETECH-Ultrawide.exe`. On Linux, run `python3 -B gui.py` from the extracted folder. On Fedora the Tkinter package is `python3-tkinter`.
3. Check the detected folder. If necessary use **Browse** to choose the BATTLETECH folder containing `BattleTech_Data`. Use Steam's **Manage → Browse local files** to locate it. On Linux the same installer can patch either supported game assembly. Choose the installation you actually launch.
4. Select **Install** to apply all four fixes with Feathered Blur. **Update** replaces a recognised older or custom selection with that same set after confirmation. **Installed** means the recommended set is already present. **Refresh** repeats the checks after a folder or file change.
5. Launch through Steam and select your native fullscreen resolution. **Under Proton, apply another resolution first, then reapply native fullscreen.** Steam's video cache was needed for animated menu playback in our Proton test.
6. To remove the fix, close the game and use **Restore Original**. This returns the DLL to its verified original bytes and keeps the backup. Deleting the installer alone leaves the game patched.

## Linux CLI

Run from the extracted folder with the game closed. Append a quoted path to the folder containing `BattleTech_Data` to override Steam discovery.

```bash
python3 -B install.py status
python3 -B install.py install
python3 -B install.py status
```

Use `python3 -B install.py restore` to restore stock. `uninstall` is an alias.
Each installation command selects the **entire** configuration without prompting. Repeating the same selection leaves the files alone.

**Change from development builds.** `install` now installs all four fixes with Feathered Blur, equivalent to `install-all-blur`. Use `install-ultrawide` for the former ultrawide-only behaviour.

| Desired selection | Action after `install.py` |
| --- | --- |
| All four with Fit | `install-all-fit` |
| Resolution, terrain and cinematics with stock menu | `install-all` |
| Resolution and terrain | `install-both` |
| Resolution and cinematics | `install-ultrawide-cinematics` |
| Terrain and cinematics | `install-terrain-cinematics` |
| One fix | `install-ultrawide`, `install-terrain`, `install-cinematics`, `install-menu-fit` or `install-menu-blur` |

For resolution plus menu use `install-fit` or `install-blur`. Other combinations accept the same menu suffixes on the existing base actions, such as `install-both-blur`. The legacy unfeathered mode uses `-blur-original`. Run `python3 -B install.py --help` for every action.

## Backups and recovery

The only patched game file is `BattleTech_Data/Managed/Assembly-CSharp.dll`. The installer verifies the original, stages and verifies a separate backup, and checks both files again before replacing the DLL. It never overwrites an existing backup. Keep `Assembly-CSharp.dll.uwf-stock-20387569.bak` beside the DLL. Updates reuse this backup.

If a check fails, close the game and preserve private copies of both files and any mods outside the game folder. Use **Refresh** or CLI `status` after each step.

- **Access denied or busy.** Check write access, exit other installers and close programs using the files. If the filesystem lacks both hard links and atomic no-overwrite rename on Linux, installation stops safely.
- **Verified stock DLL.** A missing backup is normal. If an invalid backup exists, move it intact to a unique private location outside the game. Confirm stock status again. The next install creates a new verified backup.
- **Recognised patched DLL.** For a missing or damaged backup, recover an exact original for the same platform and build. Preserve the damaged file separately. If no verified original is available, use Steam's **Properties → Installed Files → Verify integrity of game files**. This can replace modded files or update the game. Recheck the live DLL before following the stock procedure.
- **Unknown assembly.** Stop and check the folder, game build and other mods. Never overwrite an unknown version with an older backup or rename a patched DLL or staging file as the original.

| Original assembly | SHA-256 |
| --- | --- |
| Linux | `6daa8365d6729bca4e4a5adc6072ffbdd9f29fa4a5e3a81b0885ecd4df0ecbc8` |
| Windows | `9eaa1b3a4dfd80ac03abd47097541e9883a4fa4d4021d877b9b8faa2d23c8b2d` |

## Mod compatibility and limits

Other tools that rewrite the same DLL can block installation, updating or restoration. Avoid stacking assembly modifications. Preserve your mods and use their documented rollback first. The installer cannot merge changes. ModTek, the built-in loader and Harmony combinations have not been tested. Runtime mods may conflict even if the installer reports **Compatible**, particularly hooks into resolution selection, terrain sky generation, Bink playback and menu video setup or cleanup.

Use one installer at a time. Recheck compatibility after Steam updates. If switching between Linux and Windows game builds, back up your saves and settings first. A separate Proton prefix can still share Steam userdata. This installer does not change saves, Steam settings, the native game executable or video assets.

## Licence

The fix is distributed under the [MIT licence](../../LICENSE). The Windows ZIP includes third-party notices for its bundled runtime. No game files are supplied. Keep game assemblies and backups private.
