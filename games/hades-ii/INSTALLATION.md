# Install HUD Improved v1.0.0

For Hades II Steam build 25481925. Live-tested on Fedora with Proton. **Windows is untested.** The 17 weapon clip cooldown alerts are experimental, disabled by default.

## Recommended installation with a mod manager

1. Exit Hades II. Back up your game saves and any previous mod settings.
2. Follow the [community Hell2Modding installation guide](https://sgg-modding.github.io/Hades2ModWiki/docs/installing-mods/getting-started). For Linux or Steam Deck, use the [Proton guide](https://sgg-modding.github.io/Hades2ModWiki/docs/installing-mods/steam-deck).
3. In the intended manager profile, install Hell2Modding 1.0.125. Install the HUD Improved package through Thunderstore, or import the verified local ZIP if the manager supports that workflow. Manual copying requires installing the dependency separately.
4. Launch using the modded profile. Open the Hell2Modding overlay (normally Insert) and select **HUD Improved**.

## Manual installation

1. Exit the game. Use Steam's Browse local files action to open the Hades II installation folder. Follow the [official Hell2Modding instructions](https://thunderstore.io/c/hades-ii/p/Hell2Modding/Hell2Modding/) to place its `d3d12.dll` next to `Ship/Hades2.exe`. Preserve a backup of any previous DLL before changing it.
2. Choose a mod profile root. For example, choose the game's `Ship` directory. Hell2Modding appends `ReturnOfModding` to an explicit profile root. Create `ReturnOfModding/plugins/UltrawideFixes-HadesIIUltrawideHUD` inside that root.
3. Extract `UltrawideFixes-HadesIIUltrawideHUD-1.0.0.zip` into the named plugin folder. The ZIP has its files at the root and contains no enclosing plugin folder.

```text
Hades II/Ship/
  Hades2.exe
  d3d12.dll
  ReturnOfModding/
    plugins/
      UltrawideFixes-HadesIIUltrawideHUD/
        manifest.json
        main.lua
        HUDSettings.lua
        CombatHUD.lua
        README.md
        COOLDOWNS.md
        CHANGELOG.md
        icon.png
        LICENSE
```

4. If specifying the profile root manually, use the following launch arguments, substituting your actual path and preserving any existing wrappers or overrides.

   - **Linux/Proton:** `WINEDLLOVERRIDES="d3d12=n,b" %command% --rom_modding_root_folder "<full path to Hades II/Ship>"`
   - **Windows (untested):** append `--rom_modding_root_folder "<full Windows path to Hades II/Ship>"` to your existing Steam launch arguments.

   If a mod manager supplies launch arguments, use its selected profile's settings. Verify the loader log shows the intended root and the package `UltrawideFixes-HadesIIUltrawideHUD` loading.

## Configure the mod

Open the overlay and select **HUD Improved**. The four tabs are HUD, Life & Magick, Boon pulse, and Cooldowns. The defaults centre selected native combat groups within 16:9, use Split bars (Life left, Magick right), and enable automatic cooldown readiness alerts at a duration of 1500 ms. The rapid proc and weapon clip categories, Divine Vengeance and Light Smite default to disabled. Select native positioning to retain the original HUD locations while keeping any enabled near-player bars and alerts.

Preferences are stored under the active loader profile in `ReturnOfModding/config/UltrawideFixes-HadesIIUltrawideHUD/UltrawideHUD.cfg`. Existing valid settings override defaults. Use Reset tab for the current tab or Reset all to restore every default. The release's bundled `README.md` has every setting and its range, and `COOLDOWNS.md` has the entire supported ability catalogue and limitations.

## Update or uninstall

Close Hades II. Back up the existing plugin folder and its config, then replace the complete plugin folder with the new archive contents, keeping the same directory name. Existing preferences persist. To disable only HUD Improved, move the complete folder outside `ReturnOfModding/plugins`. Keep the config if you plan to reinstall.

For a fully vanilla launch use the mod manager's vanilla option. For a manually installed loader, move its added DLL and any generated marker out of the installation if they were absent before installation. Restore any replaced DLL from backup and the exact original Steam launch options. Keep the loader profile in a separate backup. The mod does not overwrite the original game scripts or save files. A new process recreates the native HUD.

## Verify the download

The canonical release ZIP has SHA-256 `c759a3e0772ea3e7075253504ac31e0d9c413000907dd84bdc48a6d10e7eb827`. The GitHub release includes a checksum file to compare before extracting.

- Linux: `sha256sum UltrawideFixes-HadesIIUltrawideHUD-1.0.0.zip`
- Windows PowerShell: `Get-FileHash .\UltrawideFixes-HadesIIUltrawideHUD-1.0.0.zip -Algorithm SHA256`

The original tested file can be obtained from the [GitHub release](https://github.com/FartmanAndBurps/UltrawideFixes/releases/tag/hades-ii-hud-improved-v1.0.0).
