"""Deterministic in-memory transformations of verified BATTLETECH assemblies."""
import hashlib
import struct

import cinematics
import menu
import menu_image
from profiles import BASES, LINUX, OPTIONS, PROFILES, STAGE2_HASH


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identify(checksum):
    if checksum == STAGE2_HASH:
        return LINUX, "stage2"
    for profile in PROFILES:
        for action, expected in profile.hashes.items():
            if checksum == expected:
                return profile, action
    raise ValueError(f"Unknown assembly SHA-256 {checksum}. Expected Steam build 20387569.")


def _validation(output, profile):
    start = profile.header(output, 0xE14E) + 12
    # Keep IL_0000..0019 (minimum dimensions and CalculateAspectRatio).
    # This build has exactly nine rows. Count down to free space for the
    # extra comparison without changing the method header or shared table.
    # Both mismatch branches in the copied row comparison still land on
    # the loop step immediately after it. A match still returns true.
    output[start + 26:start + 87] = (
        bytes.fromhex("1e 0b")                    # i = 8
        + output[start + 30:start + 66]             # original row comparison
        + bytes.fromhex(
            "07 17 59 25 0b 16 2f d4 "           # if (--i >= 0) goto IL_001c
            "06 16 94 1f 20 33 c1 "              # if ratio[0] != 32 goto false (IL_0010)
            "06 17 94 1f 09 fe 01 2a"            # return ratio[1] == 9
        )
    )


def build_stage2(stock):
    """Retained for the original Linux upgrade tests."""
    if len(stock) != LINUX.size or digest(stock) != LINUX.stock:
        raise ValueError("Stock assembly checksum mismatch.")
    output = bytearray(stock)
    _validation(output, LINUX)
    if digest(output) != STAGE2_HASH:
        raise ValueError("Stage 2 assembly checksum mismatch.")
    return output


class Desktop:
    def __init__(self, profile):
        self.current = profile.call(0x2F5F)
        self.width = profile.call(0x2167)
        self.height = profile.call(0x2168)
        self.validate = struct.pack("<BI", 0x28, 0x06000000 + profile.row(0xE14E))
        self.add = profile.virtual(0x2F52)
        self.raw_list = profile.call(0x2F4F) + b"\x0c" + profile.member_op(0x73, 0x2F50) + b"\x0b"

    def valid_mode(self, local):
        address = bytes((0x12, local))  # ldloca.s
        return address + self.width + address + self.height + self.validate

    def supported_modes(self, original):
        # E152. Keep the entire enumeration and the <= 2 supported modes fallback.
        # The original bgt.s skips the next two bytes if the filtered list wins.
        select = original[:97] + bytes.fromhex("08 0b")  # otherwise local1 = all
        # Compare dimensions only. Unity's 60 Hz table can already contain the
        # desktop size at a different refresh rate. Local0 is the raw array.
        element = bytes.fromhex("06 09 8f de 01 00 01")  # &raw[i]
        return (
            select + self.current + bytes.fromhex("13 04") + self.valid_mode(4)
            + bytes.fromhex("2c 40 16 0d 2b 2e")  # invalid -> return, i = 0, goto test
            + element + self.width + bytes.fromhex("12 04") + self.width
            + bytes.fromhex("33 15")               # different width -> increment
            + element + self.height + bytes.fromhex("12 04") + self.height
            + bytes.fromhex("2e 12")               # equal height -> return
            + bytes.fromhex("09 17 58 0d")         # ++i
            + bytes.fromhex("09 06 8e 69 32 cc")   # i < raw.Length -> compare
            + bytes.fromhex("07 11 04") + self.add      # append missing desktop
            + bytes.fromhex("07 2a")
        )

    def resolution_strings(self, original):
        # 1110C. The unsupported and short-list paths used a separate raw
        # Screen.resolutions loop. Feed their unfiltered rows plus the validated
        # desktop into the existing ConvertAll / Distinct / ToList at IL_0031.
        # Distinct removes duplicate width x height strings in encounter order.
        body = (
            original[:97]
            + self.raw_list  # raw, new list
            + bytes.fromhex("16 0d 2b 11")                         # i = 0, goto test
            + bytes.fromhex("07 08 09 a3 de 01 00 01") + self.add      # list.Add(raw[i])
            + bytes.fromhex("09 17 58 0d 09 08 8e 69 32 e9")      # ++i, test
            + self.current + bytes.fromhex("13 04") + self.valid_mode(4)
            + bytes.fromhex("2c 08 07 11 04") + self.add
        )
        return body + b"\x38" + struct.pack("<i", 49 - len(body) - 5)

    def parse_resolution(self, original):
        # E17B. Only a blank selection previously read the final raw Unity row.
        # Keep that fallback for invalid desktops and keep the saved text parser.
        desktop = self.current + b"\x0a" + self.valid_mode(0)
        return (original[:15] + bytes([22 + len(desktop) + 2]) + desktop
                + bytes.fromhex("2d 4b") + original[16:])  # valid -> ldloc.0, ret


def inject_desktop(output, profile):
    desktop = Desktop(profile)
    cursor, end = profile.padding, profile.text_end
    if any(output[cursor:end]):
        raise ValueError("Expected empty managed section padding.")
    for ref, rewrite in ((0xE152, desktop.supported_modes),
                         (0xE17B, desktop.parse_resolution),
                         (0x1110C, desktop.resolution_strings)):
        header = profile.header(output, ref)
        entry = None if ref == 0x1110C else profile.entry(ref)
        start = header + 12
        size = struct.unpack_from("<I", output, header + 4)[0]
        body = rewrite(output[start:start + size])
        if entry is None:
            if len(body) > size:
                raise ValueError("Dropdown method exceeds available space.")
            output[start:start + size] = body.ljust(size, b"\0")
            struct.pack_into("<I", output, header + 4, len(body))
        else:
            stop = cursor + 12 + len(body)
            if stop > end:
                raise ValueError("Managed section padding exhausted.")
            output[cursor:stop] = output[header:start] + body
            struct.pack_into("<I", output, cursor + 4, len(body))
            struct.pack_into("<I", output, entry, cursor - 0x200 + 0x2000)
            cursor = (stop + 3) & ~3
    struct.pack_into("<I", output, 0x180, cursor - 0x200)


def recover_terrain(output, profile):
    # TerrainTextures.CalculateTerrainSky (E4B2). Cache terrainSkyVisibilty in
    # the existing RenderTexture local (V_0), reused by stock after allocation.
    # This frees exactly eight bytes for the same IsCreated check as SetupTerrainFlowRT.
    # All failure branches go to stock IL_003F (destroy, create, blit, generate mips).
    start = profile.header(output, 0xE4B2) + 12
    code = output[start:start + 0x27]
    output[start:start + 0x27] = (
        code[:6] + b"\x25\x0a"      # dup, stloc.0
        + code[6:13] + b"\x2f"      # Unity null check, brtrue.s IL_003F
        + bytes.fromhex("06 6f ea 01 00 0a 2c 27")  # !V_0.IsCreated()
        + b"\x06" + code[0x14:0x20] + b"\x19"      # width != skySize
        + b"\x06"                    # V_0 for original height check at IL_0027
    )


def build_image(stock, target=None):
    """Select by pinned SHA-256. Every stage starts from verified input."""
    if target is None:
        profile, _ = identify(digest(stock))
        target = profile.hashes["install"]
    profile, action = identify(target)
    if action not in OPTIONS:
        raise ValueError("Unknown patch target.")
    if len(stock) != profile.size or digest(stock) != profile.stock:
        raise ValueError("Stock assembly checksum mismatch.")
    mask, mode = OPTIONS[action]
    output = bytearray(stock)

    def verify_stage(expected, size):
        if len(output) != size or digest(output) != expected:
            raise ValueError(f"{profile.name} {action} assembly checksum mismatch.")

    size = profile.size
    if mask & 1:
        _validation(output, profile)
        if profile is LINUX:
            verify_stage(STAGE2_HASH, size)
        inject_desktop(output, profile)
        verify_stage(profile.hashes["install"], size)
    if mask & 2:
        recover_terrain(output, profile)
        verify_stage(profile.hashes[BASES[mask & 3]], size)
    if mask & 4:
        cinematics.inject(output, profile)
        size += profile.cinema_bytes
        verify_stage(profile.hashes[BASES[mask]], size)
    if mode:
        menu.inject(output, mode, profile)
        verify_stage(target, size + menu_image.EXTRA)
    return output
