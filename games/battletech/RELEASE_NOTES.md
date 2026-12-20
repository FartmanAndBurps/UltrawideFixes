# BATTLETECH Ultrawide Fix v1.0.0

Initial release for the Linux and Windows editions of BATTLETECH on Steam, build **20387569** (1.9.1-686R).

- Enables exact 32:9 modes and adds the validated desktop resolution when Unity omits it.
- Recovers a lost terrain sky visibility texture after resolution changes.
- Fits cinematics proportionally while removing encoded bars only from verified movies.
- Preserves the full menu animation with Feathered Blur at 32:9.

The GUI installs all four fixes. Existing development users should note that CLI `install` now selects the same set. Use `install-ultrawide` for resolution alone. **Update** replaces custom selections. **Restore Original** returns to the verified original DLL.

**Proton first launch** · Apply a different resolution, then reapply native fullscreen with unsupported resolutions disabled. The game can initially display the right selection while rendering at a lower size.

Gameplay was tested at 5120×1440 on native Linux and under Proton/DXVK. The unsigned standalone Windows installer was tested on Windows 11. **Native Windows gameplay remains unverified.** Other assembly rewrites are unsupported and runtime mods may conflict.

See [the installation guide](README.md) for download checks, backup recovery and known limitations.
