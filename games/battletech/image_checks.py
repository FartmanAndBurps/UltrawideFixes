"""Independent test reader for the two Mono PE32 images. No patcher imports."""
from struct import unpack_from, iter_unpack
from unittest import TestCase

check = TestCase()
equal = check.assertEqual
# ECMA-335 table row sizes for the heap/index widths of these two images.
WIDTH = (12, 10, 20, 2, 10, 4, 18, 2, 8, 4, 12, 10, 12, 8, 10, 8, 6, 4,
         4, 2, 8, 4, 2, 10, 8, 10, 4, 4, 12, 6, 8, 4, 28, 4, 12, 28, 6,
         14, 12, 20, 16, 4, 12, 8, 4)
GROUPS = (
    ("AdvancedGraphicsSettings.IsResolutionSupported",
     "AdvancedGraphicsSettings.GetSupportedResolutions",
     "AdvancedGraphicsSettings.GetResolutionFromString",
     "VideoSettingsModule.GetSupportedResolutionStrings"),
    ("TerrainTextures.CalculateTerrainSky",),
    ("BinkMediaPlayer.get_MediaTexture", "BinkMediaPlayer.Play", "BinkMediaPlayer.CleanupPlayer"),
    ("MainMenu.SetBGVideo", "MainMenu.OnPooled", "MenuCamera.Update", "MenuCamera.OnDisable"),
)
IN_PLACE = {GROUPS[0][0], GROUPS[0][3], GROUPS[1][0]}


def dword(data, pos):
    return unpack_from("<I", data, pos)[0]


def align(value, unit):
    return (value + unit - 1) // unit * unit


class Reader:
    def __init__(self, data):
        self.data = data = bytes(data)
        u = lambda p: dword(data, p)
        pe = u(60)
        equal(data[pe:pe+4], b"PE\0\0")
        opt = pe + 24
        equal(unpack_from("<H", data, opt)[0], 0x10B)
        directory = opt + 96
        sec = opt + unpack_from("<H", data, pe+20)[0]
        equal(unpack_from("<H", data, pe+6)[0], 3)
        section, file = unpack_from("<II", data, opt+32)
        equal((section, file), (8192, 512))
        raw, va = u(opt+60), section
        parts = []
        for i, name in enumerate((b".text", b".rsrc", b".reloc")):
            pos = sec + i*40
            equal(data[pos:pos+8].rstrip(b"\0"), name)
            used, base, size, offset = unpack_from("<4I", data, pos+8)
            equal((offset, base, size % file), (raw, va, 0))
            check.assertLessEqual(used, size)
            parts.append((offset, base, used))
            raw += size
            va += align(used, section)
        equal((raw, va), (len(data), u(opt+56)))
        (text, start, used), (resource, rva, _), (reloc, page, _) = parts
        equal((u(opt+4), u(opt+20), u(opt+24)), (resource-text, start, rva))
        self.bias, self.limit = start-text, text+used
        self.resource = resource
        equal((u(directory+16), u(directory+40)), (rva, page))
        equal(u(resource+72), rva+88)
        entry = u(opt+16)
        # One HIGHLOW relocation at the absolute address operand of JMP [IAT].
        equal(unpack_from("<IIHH", data, reloc),
              (entry & ~4095, 12, 0x3000 | ((entry+2) & 4095), 0))
        ep = entry-self.bias
        equal(data[ep:ep+2], b"\xff\x25")
        iat = u(directory+96)
        equal(u(ep+2), u(opt+28)+iat)
        imp = u(directory+8)-self.bias
        equal(u(imp+16), iat)
        equal(u(u(imp)-self.bias), u(iat-self.bias))
        equal(self.string(u(imp+12)-self.bias), b"mscoree.dll")
        equal(self.string(u(iat-self.bias)-self.bias+2), b"_CorDllMain")
        debug = u(directory+48)-self.bias
        for pos in range(debug, debug+u(directory+52), 28):
            equal(u(pos+20)-self.bias, u(pos+24))
            check.assertLessEqual(u(pos+24)+u(pos+16), imp)
        self.debug, self.fields = debug, ep+6
        clr = u(directory+112)-self.bias
        self.root = root = u(clr+8)-self.bias
        self.end = root+u(clr+12)
        check.assertLessEqual(self.end, debug)
        equal(data[root:root+4], b"BSJB")
        pos = root+16+u(root+12)
        equal(unpack_from("<H", data, pos+2)[0], 5)
        pos += 4
        self.streams = {}
        last = 0
        for _ in range(5):
            name = self.string(pos+8)
            begin, size = root+u(pos), u(pos+4)
            check.assertGreaterEqual(begin, last)
            equal(begin % 4, 0)
            last = begin+size
            self.streams[name] = data[begin:last]
            pos += align(9+len(name), 4)
        equal(last, self.end)
        tables = self.streams[b"#~"]
        equal(tables[6] & 7, 5)
        valid = unpack_from("<Q", tables, 8)[0]
        pos = 24
        self.count = {}
        for table in range(len(WIDTH)):
            if valid & (1 << table):
                self.count[table] = dword(tables, pos)
                pos += 4
        self.rows = {}
        for table, count in self.count.items():
            stop = pos + WIDTH[table]*count
            self.rows[table] = tables[pos:stop]
            pos = stop
        check.assertIn(len(tables)-pos, range(8))
        check.assertFalse(any(tables[pos:]))
        self.methods = list(iter_unpack("<I14s", self.rows[6]))
        self.types = [(dword(self.rows[2], k+16), self.name(dword(self.rows[2], k+4)))
                      for k in range(0, len(self.rows[2]), 20)]

    def string(self, pos):
        return self.data[pos:self.data.index(0, pos)]

    def name(self, index):
        heap = self.streams[b"#Strings"]
        return heap[index:heap.index(0, index)].decode()

    def method_name(self, i):
        owner = next(t for start, t in reversed(self.types) if start <= i+1)
        return owner + "." + self.name(dword(self.methods[i][1], 4))

    def body(self, i):
        pos = self.methods[i][0]-self.bias
        check.assertGreater(pos, 0)
        if self.data[pos] & 3 == 2:
            start, size, sig = pos+1, self.data[pos] >> 2, 0
        else:
            equal(self.data[pos+1] >> 4, 3)
            start, size, sig = pos+12, dword(self.data, pos+4), dword(self.data, pos+8)
        check.assertLessEqual(start+size, self.limit)
        return pos, start+size, sig, self.data[start:start+size]

    def reference(self, token):
        table, row = token >> 24, token & 0xFFFFFF
        if table == 0x70:
            heap = self.streams[b"#US"]
            size = heap[row]
            if size & 128:
                size = ((size & 63) << 8) | heap[row+1]
                row += 1
            check.assertLessEqual(row+1+size, len(heap))
            return table, heap[row+1:row+1+size]
        check.assertTrue(1 <= row <= self.count[table], hex(token))
        pos = (row-1)*WIDTH[table]
        if table == 6:
            return table, self.method_name(row-1)
        if table in (1, 2, 4, 10):
            return table, self.name(dword(self.rows[table], pos+{1: 2, 2: 4, 4: 2, 10: 4}[table]))
        return table, row

    def instructions(self, i):
        # Operand widths for the CIL subset in the affected methods.
        _, _, sig, code = self.body(i)
        if sig:
            equal(sig >> 24, 17)
            yield self.reference(sig)
        pos, offsets, branches = 0, set(), set()
        while pos < len(code):
            offsets.add(pos)
            op = code[pos]
            pos += 1
            if op == 0xFE:
                op = 0xFE00 | code[pos]
                pos += 1
            if (op in (0x27, 0x28, 0x29, 0x79, 0x81, 0x8C, 0x8D, 0x8F, 0xA3, 0xA4,
                       0xA5, 0xD0, 0xFE06, 0xFE07, 0xFE15, 0xFE16, 0xFE1C)
                    or 0x6F <= op <= 0x75 or 0x7B <= op <= 0x80):
                yield op, self.reference(dword(code, pos))
                pos += 4
                continue
            if 0x2B <= op <= 0x37 or op == 0xDE:
                branches.add(pos+1+unpack_from("<b", code, pos)[0])
                size = 1
            elif 0x38 <= op <= 0x44 or op == 0xDD:
                branches.add(pos+4+unpack_from("<i", code, pos)[0])
                size = 4
            elif op == 0x45:
                size = 4+4*dword(code, pos)
                branches.update(pos+size+v for v, in iter_unpack("<i", code[pos+4:pos+size]))
            elif 0x0E <= op <= 0x13 or op == 0x1F:
                size = 1
            else:
                size = {0x20: 4, 0x21: 8, 0x22: 4, 0x23: 8}.get(op, 0)
            yield op, code[pos:pos+size]
            pos += size
        equal(pos, len(code))
        equal(branches-offsets, set())


def inspect(stock, output, mask, mode):
    old, new = Reader(stock), Reader(output)
    equal(old.root, new.root)
    shift = new.debug-old.debug
    equal(shift, 8192 if mode else 0)
    # Original heaps and table rows must be exact prefixes, including every
    # native import, except for the two tables containing adjusted RVAs.
    for name in (b"#Strings", b"#US", b"#GUID", b"#Blob"):
        check.assertTrue(new.streams[name].startswith(old.streams[name]))
    delta = {k: n-old.count[k] for k, n in new.count.items() if old.count[k] != n}
    expected = {}
    if mode:
        expected = ({2: 2, 4: 14, 6: 11, 10: 7, 17: 6} if mode == 'blur' else
                    {2: 1, 4: 14, 6: 9, 10: 4, 17: 5})
    equal(delta, expected)
    for k in old.rows.keys()-{6, 29}:
        check.assertTrue(new.rows[k].startswith(old.rows[k]), k)
    for (a, f), (b, g) in zip(iter_unpack("<IH", old.rows[29]), iter_unpack("<IH", new.rows[29])):
        equal((b, g), (a+shift, f))
        check.assertTrue(new.fields <= b-new.bias < new.limit)
    check.assertTrue(stock[old.fields:old.limit] == output[new.fields:old.limit+shift])

    selected = {name for bit, group in enumerate(GROUPS)
                if (mask | (8 if mode else 0)) & (1 << bit) for name in group}
    changed, code = set(), {}
    # Reconstruct the original method region by undoing only in-place edits.
    original = bytearray(output[:new.root])
    allocations = []
    for i, (rva, rest) in enumerate(new.methods):
        if i < len(old.methods):
            same, details = old.methods[i]
            equal(rest, details)
            if rva == same:
                name_index = dword(rest, 4)
                if new.name(name_index) not in IN_PLACE_NAMES:
                    continue
                name = new.method_name(i)
                if name not in selected & IN_PLACE:
                    continue
                pos, end, _, _ = old.body(i)
                check.assertLessEqual(new.body(i)[1], end)
                check.assertTrue(stock[pos:end] != output[pos:end])
                original[pos:end] = stock[pos:end]
            else:
                name = new.method_name(i)
                check.assertIn(name, selected-IN_PLACE)
                check.assertTrue(rva > same)
            changed.add(name)
        else:
            name = new.method_name(i)
            check.assertTrue(name.startswith(("UwfMenu.", "UwfMenuArtwork.")))
        if name not in IN_PLACE:
            pos, end, _, _ = new.body(i)
            equal(pos % 4, 0)
            if name in GROUPS[0]:
                check.assertTrue(old.limit+shift <= pos < end <= old.resource+shift)
            elif name in GROUPS[2]:
                check.assertTrue(old.resource+shift <= pos < end <= new.resource)
            else:
                check.assertTrue(new.end <= pos < end <= new.debug)
            allocations.append((pos, end))
        code[name] = list(new.instructions(i))
    equal(changed, selected)
    equal(len(code), len(selected)+expected.get(6, 0))
    allocations.sort()
    for (_, stop), (start, _) in zip(allocations, allocations[1:]):
        check.assertLessEqual(stop, start)
    check.assertTrue(original[0x250:] == stock[0x250:old.root])
    return code


IN_PLACE_NAMES = {name.rsplit(".", 1)[1] for name in IN_PLACE}


def inspect_pair(images, mask, mode):
    linux, windows = [inspect(stock, data, mask, mode) for stock, data in images]
    equal(linux.keys(), windows.keys())
    for name in linux:
        equal(linux[name], windows[name], name)
