# Development and regression checks

The shared engine generates pinned assemblies in memory. Keep all proprietary inputs, outputs, executable builds and fixture copies outside the repository. Never run these tests against a live game.

From this directory on Linux set `BT_GAME_DIR` to a disposable native Linux tree with the stock Managed files listed in `MANAGED.SHA256SUMS` and the bundled Mono library. Set `BT_WINDOWS_DIR` to a separate private Windows tree with the stock assembly and UnityEngine.CoreModule, UI, UIModule and VideoModule DLLs in `BattleTech_Data/Managed`. Set both variables before running the suites to avoid Steam discovery and skipped tests.

```bash
: "${BT_GAME_DIR:?Set the Linux fixture}" "${BT_WINDOWS_DIR:?Set the Windows fixture}"
python3 -B -m unittest -v test_install test_profiles
python3 -B -m unittest -v test_gui
```

The Tk tests require a graphical session. The Mono probes simulate Unity calls. The PE and metadata reader checks method scope, branch targets, section layout and relocation. The suites cover 32 configurations per platform including legacy Blur. Renderer, mod and display-driver behaviour still need gameplay tests.

On native Windows x64, the verified build used CPython 3.14.11, Tk 9.0.5 and PyInstaller 6.22.3. In a separate build environment run `python -B build_windows.py onedir <new-output-folder>`, test the bundle on disposable copies, then use `onefile` with a different new output folder. Keep build outputs outside this source tree. Rebuilds can differ and require their own checksums and regression run.

## Runtime mod conflict checks

Compare any runtime patches against these existing methods when diagnosing a conflict.

| Area | Target methods |
| --- | --- |
| Display | `AdvancedGraphicsSettings.IsResolutionSupported`, `AdvancedGraphicsSettings.GetSupportedResolutions`, `AdvancedGraphicsSettings.GetResolutionFromString`, `VideoSettingsModule.GetSupportedResolutionStrings` |
| Terrain | `TerrainTextures.CalculateTerrainSky` |
| Video | `BinkMediaPlayer.Play`, `BinkMediaPlayer.get_MediaTexture`, `BinkMediaPlayer.CleanupPlayer` |
| Menu | `MainMenu.SetBGVideo`, `MainMenu.OnPooled`, `MenuCamera.Update`, `MenuCamera.OnDisable` |
