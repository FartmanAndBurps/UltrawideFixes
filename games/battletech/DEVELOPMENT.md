# Building BATTLETECH Ultrawide Fix

## HBS mod v1.1.0

Players can use the [universal ZIP](README.md) directly. To build the mod, use the six files in [mod/](mod/). The Python installer in this directory belongs to the legacy release.

Build on Linux with Bash, GNU coreutils, the Mono C# compiler and Python 3. The release used Mono C# compiler 6.14.1.0 and Python 3.14.11. Set `MCS` to the compiler path if `mcs` is outside your search path.

From `games/battletech`, point `MANAGED` at a local copy of the original Linux or Windows `BattleTech_Data/Managed` directory for Steam build 20387569. The build checks the [original assembly hash](MIGRATION.md) and references the game's own libraries, including Harmony 1.2.0.1. Keep game files and build outputs outside the repository.

```bash
MANAGED='/path/to/BATTLETECH/BattleTech_Data/Managed'
WORK=$(mktemp -d)
bash mod/build.sh "$MANAGED" "$WORK/BattletechUltrawide"
python3 -B mod/pack.py "$WORK/BattletechUltrawide" "$WORK/battletech-ultrawide-v1.1.0.zip"
sha256sum "$WORK/BattletechUltrawide/BattletechUltrawide.dll"
```

The packer checks the manifest, writes only `BattletechUltrawide/mod.json` and `BattletechUltrawide/BattletechUltrawide.dll`, then reads both entries back. It requires a new output path. Compare the ZIP with [the release checksum](https://github.com/FartmanAndBurps/UltrawideFixes/releases/download/battletech-v1.1.0/SHA256SUMS) and the DLL with [the installed hash](README.md#install). Both sets of game references produced the same release bytes with the versions above. Other toolchains can produce different bytes.

### Regression checks

Use a backed-up, disposable profile and a career that does not depend on other mods. On each platform, verify the installed hash before starting. Check the current HBS log for 13 methods owned by `UltrawideFixes.Battletech` when enabled. Record the selected Video row and the actual fullscreen size separately.

1. Apply 5120×1440 in fullscreen, save a disposable career and restart. Check the resolution, load the save and verify the menu and cinematics. Check terrain after a resolution change in a skirmish.
2. Turn global Mods off, confirm and exit normally. Restart, verify that the mod is inactive and load the disposable save. Make a new save.
3. With Mods off, apply the widest supported stock mode, even if already selected. Enable Mods, confirm and exit normally. Restart and check the selection before applying any Video changes. It should retain the lower mode even if the viewport stayed at 5120×1440. Check the save made with Mods off.
4. Repeat the switch from 5120×1440, this time applying 1920×1080 while Mods are off. Check that both the selected mode and the viewport remain 1920×1080 after re-enabling.

## Legacy v1.0.0 installer

These checks apply only to the [original installer](https://github.com/FartmanAndBurps/UltrawideFixes/tree/battletech-v1.0.0/games/battletech). Keep its assembly patches separate from the HBS mod.

The shared engine generates pinned assemblies in memory. Keep all proprietary inputs, outputs, executable builds and fixture copies outside the repository. Never run these tests against a live game.

From this directory on Linux set `BT_GAME_DIR` to a disposable native Linux tree with the stock Managed files listed in `MANAGED.SHA256SUMS` and the bundled Mono library. Set `BT_WINDOWS_DIR` to a separate private Windows tree with the stock assembly and UnityEngine.CoreModule, UI, UIModule and VideoModule DLLs in `BattleTech_Data/Managed`. Set both variables before running the suites to avoid Steam discovery and skipped tests.

```bash
: "${BT_GAME_DIR:?Set the Linux fixture}" "${BT_WINDOWS_DIR:?Set the Windows fixture}"
python3 -B -m unittest -v test_install test_profiles
python3 -B -m unittest -v test_gui
```

The Tk tests require a graphical session. The Mono probes simulate Unity calls. The PE and metadata reader checks method scope, branch targets, section layout and relocation. The suites cover 32 configurations per platform including legacy Blur. Renderer, mod and display-driver behaviour still need gameplay tests.

On native Windows x64, the verified build used CPython 3.14.11, Tk 9.0.5 and PyInstaller 6.22.3. In a separate build environment run `python -B build_windows.py onedir <new-output-folder>`, test the bundle on disposable copies, then use `onefile` with a different new output folder. Keep build outputs outside this source tree. Rebuilds can differ and require their own checksums and regression run.

### Legacy runtime mod conflict checks

Compare any runtime patches against these existing methods when diagnosing a conflict.

| Area | Target methods |
| --- | --- |
| Display | `AdvancedGraphicsSettings.IsResolutionSupported`, `AdvancedGraphicsSettings.GetSupportedResolutions`, `AdvancedGraphicsSettings.GetResolutionFromString`, `VideoSettingsModule.GetSupportedResolutionStrings` |
| Terrain | `TerrainTextures.CalculateTerrainSky` |
| Video | `BinkMediaPlayer.Play`, `BinkMediaPlayer.get_MediaTexture`, `BinkMediaPlayer.CleanupPlayer` |
| Menu | `MainMenu.SetBGVideo`, `MainMenu.OnPooled`, `MenuCamera.Update`, `MenuCamera.OnDisable` |
