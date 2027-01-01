# Changelog

## 1.0.0

First stable release.

Fixed:

- An error during a Death Defiance, Engraved Pin or infinite revival could leave the near-player bars and alerts hidden until the next room. They now recover in the same room.

Windows is untested. The 17 weapon clip options remain experimental.

## 0.3.8 release candidate

The mod is now called HUD Improved in the overlay and documentation. The package, folder, settings file and setting keys are unchanged.

Fixed:

- The near-player bars and alerts disappeared for the whole Engraved Pin countdown. They now stay visible and show 0 Life, like the native HUD.
- The near-player Life bar changed 0.4 seconds after the native one.
- Wolf Howl and the Zeus Magick pickup briefly hid the bars and could lose an alert.
- The Aspect of Shiva alert only worked with one Hammer upgrade. It now covers the base Aspect as well, with one alert per refill.
- Removing a boon just after a room change could delete an unrelated game object.
- An error while a menu opened or closed could leave the HUD in its menu layout until the next room.
- With both near-player bars off, Hex and other instant alerts could stop after a menu or cutscene.

Changed:

- Divine Vengeance and Light Smite alerts start off for new settings and resets. Saved choices are kept.
- The 17 weapon clip options are marked experimental.

## 0.3.7 release candidate

- Enable automatic cooldown alerts by default for new and missing settings, the Boon pulse reset and Reset all. Preserve saved opt-outs, the 1500 ms default, and the disabled-by-default rapid proc and clip categories.

## 0.3.6 release candidate

- Reduced routine diagnostics to a startup confirmation, retaining actionable warnings.
- Bypassed unrelated cooldown hooks when automatic alerts are disabled, and cached the pulse layout used by active flashes.
- Hardened replacement currency delta placement, incomplete active HUD components, stale room callbacks and recovering per-enemy pulse replacement.
- Expanded offline display, clean-install, configuration upgrade and rollback coverage. Packaged release defaults and documentation.

## 0.3.5

- Extended the default readiness flash to 1500 ms with 250–3000 ms duration adjustment and proportional fades for shorter alerts.

## 0.3.4

- Expanded readiness alerts, individual and category switches, tracked abilities and a two-second cooldown preview.

## 0.3.3

- Adopted the tested Split Life/Magick default dimensions and verified native/zero-inset presentation across the resolution matrix.
