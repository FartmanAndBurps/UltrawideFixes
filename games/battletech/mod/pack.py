"""Package only the two HBS files. Pass a fresh output path to avoid replacing builds."""
from hashlib import sha256
from json import loads
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def package(stage, output):
    name = "BattletechUltrawide"
    files = {f"{name}/{leaf}": (stage / leaf).read_bytes()
             for leaf in ("mod.json", name + ".dll")}
    metadata = loads(files[name + "/mod.json"])
    if (metadata["Name"] != name or metadata["Version"] != "1.1.0" or
            metadata["DLL"] != name + ".dll" or
            metadata["DLLEntryPoint"] != name + ".Entry.Init" or
            metadata["Enabled"] is not True or metadata["IsSaveAffecting"] is not False):
        raise ValueError("Unexpected mod manifest")
    with ZipFile(output, "x") as archive:
        for path, data in files.items():
            info = ZipInfo(path, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(output) as archive:
        if (archive.namelist() != list(files) or archive.testzip() or
                any(archive.read(k) != v for k, v in files.items())):
            raise ValueError("Archive verification failed")
    print(sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == "__main__":
    package(Path(sys.argv[1]), Path(sys.argv[2]))
