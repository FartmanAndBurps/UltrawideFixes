# Cruelty Squad Ultrawide Fix v1.1.0

The installer now runs on native Windows for Steam build **13357464**. It supports a writable game folder on local NTFS and uses Python 3.10 or later without administrator privileges. The Linux Proton workflow is preserved.

## Upgrade and verification

- If v1.0.0 already works for you on Linux, keep using it. v1.1.0 generates the same supplemental PCK and leaves the stock executable and main PCK in place.
- To upgrade from v1.0.0 or RC2, use the v1.1.0 uninstaller to remove the existing fix, then run the v1.1.0 installer. It checks the hashes of the files it owns before removing them.
- The ZIP and tar.gz contain the same files and ship with an internal checksum manifest. The external `SHA256SUMS` verifies the downloads. The installation guide includes instructions for both platforms and recovery after an interrupted install.

Installation, checksum checks, migration and exact stock restoration were verified with genuine stock files on Fedora and on native Windows under a non-elevated token. **Native Windows gameplay remains untested.**
