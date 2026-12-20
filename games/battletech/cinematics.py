"""BATTLETECH 20387569. Emit Bink presentation CIL using profile-specific assembly tokens."""

import struct

from menu_image import add, word


# Exact paths after BinkMediaPlayer.Play has resolved the extension. These are
# the only clips measured to have the 1920x820 safe aperture on this build.
MOVIES = (
    "0-opening", "1A-prologue", "1A-setting", "1B-betrayal", "1C-coup",
    "3-argo", "4A-mastiff", "4B-revolution", "5-newgrange", "6A-ambush",
    "6B-armory", "6C-ruin", "7-capture", "7-hostage", "8-crash", "9-finale",
)
TRIM = 130


def token(opcode, value):
    return struct.pack("<BI", opcode, value)


def real(number):
    return struct.pack("<Bf", 0x22, number)


def small(number):
    return bytes((0x1F, number))


class Body:
    """Resolve long CIL branches relative to the next instruction."""
    def __init__(self):
        self.code = bytearray()
        self.labels = {}
        self.branches = []

    def emit(self, *parts):
        self.code.extend(b"".join(parts))

    def label(self, name):
        if name in self.labels:
            raise ValueError(f"Duplicate label {name}")
        self.labels[name] = len(self.code)

    def branch(self, opcode, name):
        self.emit(token(opcode, 0))
        self.branches.append((len(self.code), name))

    def finish(self):
        for end, name in self.branches:
            struct.pack_into("<i", self.code, end - 4, self.labels[name] - end)
        return self.code


DUP, POP = b"\x25", b"\x26"
BR, FALSE, TRUE, EQ, NE = 0x38, 0x39, 0x3A, 0x3B, 0x40


class Presentation:
    def __init__(self, profile):
        self.p = profile
        self.image = self.p.load(0xB04C)        # mediaImage, the BinkVideo RawImage only
        self.rect = self.image + self.p.virtual(0x6CA)  # Graphic.rectTransform
        self.parent = self.rect + self.p.virtual(0x641)  # Representation
        self.image_type = token(0xD0, 0x010000A9) + self.p.call(0x29C)  # typeof(UnityEngine.UI.Image)
        self.backing = self.parent + self.image_type + self.p.virtual(0x8FD)  # Component.GetComponent(Type)
        self.temp_flags = small(52)  # HideFlags.DontSave, like the stock video texture
        self.clear_target = b"\x02" + token(0x7E, 0x0A0001EC) + self.p.field_op(0x7D, 0xB05A)

    def match_paths(self, il, stems, yes, no):
        # Compare exact ASCII code units on texture creation only. Keep the path on
        # the stack until a match or miss. No string allocations or new #US heap.
        paths = ["Video/" + stem + ".bk2" for stem in stems]
        il.emit(self.p.load(0xB045), DUP)
        il.branch(FALSE, yes + "_pop")
        for path in paths:
            il.emit(DUP, self.p.virtual(0x3A2), small(len(path)))  # String.Length
            il.branch(NE, path)
            for i, char in enumerate(path):
                il.emit(DUP, small(i), self.p.virtual(0x501), small(ord(char)))  # String.Chars
                il.branch(NE, path)
            il.emit(POP)
            il.branch(BR, yes)
            il.label(path)
        il.label(yes + "_pop")
        il.emit(POP)
        il.branch(BR, no)


    def uv(self, trim):
        # RawImage.uvRect = Rect(0, trim / 1080, 1, (1080 - 2*trim) / 1080)
        return (self.image + real(0) + real(trim / 1080) + real(1) + real((1080 - 2*trim) / 1080)
                + token(0x73, 0x0A000278) + self.p.virtual(0x4188))


    def full_anchors(self):
        return (self.rect + self.p.call(0x69F) + self.p.virtual(0xC65)
                + self.rect + self.p.call(0x1DEA) + self.p.virtual(0xC66))


    def layout(self, il):
        il.emit(self.p.load(0xB059), token(0x7E, 0x0A0001EC), self.p.call(0x1ED))  # bink == IntPtr.Zero
        il.branch(TRUE, "return")
        # V0,V1 are the viewport dimensions. V2,V3 hold the effective picture size.
        il.emit(self.p.load(0xB05C), b"\x0c", self.p.load(0xB05D), b"\x0d")
        for value in (b"\x08", b"\x09", b"\x06\x6b", b"\x07\x6b"):
            il.emit(value, real(0))
            il.branch(0x43, "unchanged")  # ble.un, also catches NaN
        il.emit(b"\x08", real(640))
        il.branch(NE, "check_hd")
        il.emit(b"\x09", real(480))
        il.branch(NE, "full")
        self.match_paths(il, ["placeholder"], "unchanged", "full")
        il.label("check_hd")
        il.emit(b"\x08", real(1920))
        il.branch(NE, "full")
        il.emit(b"\x09", real(1080))
        il.branch(NE, "full")
        self.match_paths(il, MOVIES, "trim", "full")
        il.label("trim")
        il.emit(self.uv(TRIM), real(1080 - 2 * TRIM), b"\x0d")
        il.branch(BR, "fit")
        il.label("full")
        il.emit(self.uv(0))
        il.label("fit")
        # Representation is the bare, full-screen parent of video, subtitles,
        # curtain and prompt. A graphic on the parent draws behind every child.
        il.emit(self.backing, b"\x14", self.p.call(0x2CD))  # Unity Object == null
        il.branch(FALSE, "position")
        il.emit(self.parent, self.p.virtual(0x1F4), self.image_type, self.p.virtual(0x299),  # gameObject.AddComponent
                token(0x74, 0x010000A9), DUP, self.temp_flags, self.p.virtual(0x2E3),
                DUP, b"\x16", self.p.virtual(0x3B79),  # no raycasts
                self.p.call(0x27F), self.p.virtual(0xC93))  # Color.black, Graphic.color
        il.label("position")
        # Parent and viewport have the same aspect. Fractional anchors survive
        # CanvasScaler changes. The stock pivot is centred and offsets are zero.
        # V4 = min(viewportWidth / pictureWidth, viewportHeight / pictureHeight)
        il.emit(b"\x06\x6b\x08\x5b\x07\x6b\x09\x5b", self.p.call(0x2FE), b"\x13\x04")
        il.emit(self.rect)
        for picture, viewport in ((b"\x08", b"\x06"), (b"\x09", b"\x07")):
            # margin = (1 - picture * scale / viewport) / 2
            il.emit(real(1), picture, b"\x11\x04\x5a", viewport, b"\x6b\x5b\x59", real(.5), b"\x5a")
        il.emit(token(0x73, 0x0A0001E7), self.p.virtual(0xC65))  # new Vector2, anchorMin
        il.emit(self.rect, self.p.call(0x1DEA), self.rect, self.p.virtual(0xDC2),
                self.p.call(0x3A9), self.p.virtual(0xC66))
        il.branch(BR, "return")
        il.label("unchanged")
        il.emit(self.uv(0), self.full_anchors())


    def getter(self, original):
        il = Body()
        # Keep the existing fast path, redirecting its final beq to the same return.
        il.emit(original[:0x4D])
        il.branch(EQ, "return")
        il.emit(original[0x52:0x68])
        # Keep the newly constructed RenderTexture on the stack instead of in V2.
        # This permits reuse of local signature 0x110000C1 (int,int,six floats).
        il.emit(DUP, original[0x6A:0x9C])
        for start, stop in ((0x9C, 0xA3), (0xA3, 0xAA), (0xAA, 0xB1),
                            (0xB1, 0xB8), (0xB8, 0xC0)):
            il.emit(DUP, original[start + 1:stop])
        il.emit(original[0xC1:0xD7], self.clear_target)
        self.layout(il)
        il.label("return")
        il.emit(original[0xD7:])
        return il.finish()


    def play(self, original):
        # Normally cleanup has already dropped the target. Invalidate any stale
        # one so even a same-size clip runs layout after Play reads Bink.GetInfo.
        il = Body()
        il.emit(self.p.load(0xB04D), b"\x14", self.p.call(0x2CD))
        il.branch(TRUE, "play")
        il.emit(self.p.load(0xB04D), self.p.call(0x2DE), b"\x02\x14", self.p.field_op(0x7D, 0xB04D))
        il.label("play")
        il.emit(original)
        return il.finish()


    def cleanup(self, original):
        il = Body()
        # The stock null branch at IL_003F also lands here, after texture disposal.
        il.emit(original[:0x53], self.clear_target, self.image, b"\x14", self.p.call(0x2CD))
        il.branch(TRUE, "close")
        il.emit(self.image, b"\x14", self.p.virtual(0x1212), self.uv(0), self.full_anchors())
        il.emit(self.backing, b"\x14", self.p.call(0x2CD))
        il.branch(TRUE, "close")
        il.emit(self.backing, self.p.virtual(0x222C), self.temp_flags)
        il.branch(NE, "close")
        il.emit(self.backing, self.p.call(0x2DE))  # only the added parent Image
        il.label("close")
        il.emit(original[0x53:])  # original Bink.Close and handle reset
        return il.finish()


def inject(output, profile):
    layout = Presentation(profile)
    end = profile.text_end
    area = bytearray()
    for ref, rewrite, signature in (
        (0x12260, layout.getter, 0x110000C1),
        (0x12265, layout.play, 0x11001B3E),
        (0x12272, layout.cleanup, 0)
    ):
        header = profile.header(output, ref)
        size = word(output, header + 4)
        code = rewrite(output[header + 12:header + 12 + size])
        struct.pack_into("<I", output, profile.entry(ref), end + len(area) + 0x1E00)
        area.extend(struct.pack("<HHII", 0x3013, 10, len(code), signature))
        area.extend(code)
        area.extend(bytes(-len(area) % 4))

    # Linux fills the existing gap. Windows needs another section alignment.
    # Nothing before the inserted bodies moves, including the native entry
    # point. The base relocation *page* therefore stays unchanged here.
    growth, shift = profile.cinema_bytes, profile.section_shift
    if (len(area) > growth or end != word(output, 0x1B4)
            or end + growth + 0x1E00 > word(output, 0x108) + shift):
        raise ValueError("Invalid cinematic allocation")
    if shift:
        for pos in (0xB0, 0xD0, 0x108, 0x120, 0x1AC, 0x1D4, end + 0x48):
            add(output, pos, shift)
    output[end:end] = area.ljust(growth, b"\0")
    struct.pack_into("<I", output, 0x180, end - 0x200 + len(area))
    for pos in (0x9C, 0x188, 0x1B4, 0x1DC):
        add(output, pos, growth)
