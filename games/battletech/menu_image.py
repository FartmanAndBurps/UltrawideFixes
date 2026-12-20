"""Append a small static helper type and CIL to the verified build 20387569.

All table indices and existing heap offsets stay valid. Expand .text by one
section alignment immediately after metadata, before the debug directory,
native import thunk, FieldRVA data and earlier fixes' relocated bodies.
"""

from struct import pack, pack_into, unpack_from
from profiles import LINUX

COUNTS = LINUX.counts  # Compatibility with the Linux Mono probe.

EXTRA = 0x2000
STRIDES = {2: 20, 4: 10, 6: 18, 10: 12, 17: 4}
STREAMS = (32, 44, 64, 76, 92)  # #~, #Strings, #US, #GUID, #Blob
BIAS = 0x1E00


def word(data, pos):
    return unpack_from("<I", data, pos)[0]


def add(data, pos, amount):
    pack_into("<I", data, pos, word(data, pos) + amount)


def align(buf):
    buf.extend(bytes(-len(buf) % 4))


class Image:
    def __init__(self, data, profile):
        self.profile = profile
        self.counts = profile.counts
        self.data = data
        self.rows = {i: bytearray() for i in STRIDES}
        self.heaps = [bytearray() for _ in STREAMS]
        self.code = bytearray()
        self.redirects = {}
        self.body_start = self.profile.end + 0x1000

    def heap(self, index, content):
        extra = self.heaps[index]
        pos = word(self.data, self.profile.root + STREAMS[index] + 4) + len(extra)
        extra.extend(content)
        return pos

    def name(self, text):
        return self.heap(1, text.encode('ascii') + b'\0')

    def blob(self, sig):
        if len(sig) >= 128:
            raise ValueError("Expected a short signature")
        return self.heap(4, bytes([len(sig)]) + sig)

    def literal(self, value):
        raw = value.encode('utf-16le') + b'\0'
        return pack('<BI', 0x72, 0x70000000 + self.heap(2, bytes([len(raw)]) + raw))

    def helper(self, fields):
        # abstract sealed class extending System.Object, static assembly fields
        self.rows[2].extend(pack('<IIIHHI', 0x100180, self.name('UwfMenu'), 0,
                                 0x0A * 4 + 1, self.counts[4] + 1, self.counts[6] + 1))
        for name, kind in fields.items():
            self.rows[4].extend(pack('<HII', 0x13, self.name(name), self.blob(b'\x06' + kind)))

    def component(self, name, parent):
        # Sealed type without fields, extending an existing Unity TypeRef.
        self.rows[2].extend(pack('<IIIHHI', 0x100101, self.name(name), 0,
                                 parent * 4 + 1, self.counts[4] + len(self.rows[4]) // 10 + 1,
                                 self.counts[6] + len(self.rows[6]) // 18 + 1))

    def member(self, owner, name, result, args=()):
        # Instance member on a TypeRef already in this assembly.
        sig = bytes([0x20, len(args)]) + result + b''.join(args)
        self.rows[10].extend(pack('<III', 8 * owner + 1, self.name(name),
                                  self.blob(sig)))
        return self.counts[10] + len(self.rows[10]) // 12

    def body(self, code, locals_=()):
        sig = 0
        if locals_:
            blob = self.blob(bytes([7, len(locals_)]) + b''.join(locals_))
            self.rows[17].extend(pack('<I', blob))
            sig = 0x11000000 + self.counts[17] + len(self.rows[17]) // 4
        rva = self.body_start + len(self.code) + BIAS
        self.code.extend(pack('<HHII', 0x3013, 12, len(code), sig))
        self.code.extend(code)
        align(self.code)
        return rva

    def method(self, name, result, args, code, locals_=(), flags=0x93):
        sig = bytes([0 if flags & 0x10 else 0x20, len(args)]) + result + b''.join(args)
        self.rows[6].extend(pack('<IHHIIH', self.body(code, locals_), 0, flags,
                                 self.name(name), self.blob(sig), self.counts[8] + 1))

    def original(self, row):
        start = word(self.data, self.profile.entry(row)) - BIAS
        if self.data[start] & 3 == 2:
            return self.data[start + 1:start + 1 + (self.data[start] >> 2)]
        if self.data[start:start + 2] != b'\x13\x30' or word(self.data, start + 8):
            raise ValueError("Unexpected menu method header")
        return self.data[start + 12:start + 12 + word(self.data, start + 4)]

    def redirect(self, row, code):
        self.redirects[self.profile.row(row)] = self.body(code)

    def finish(self):
        data = self.data
        root, end = self.profile.root, self.profile.end
        tables_start = root + 0x6C
        methods = self.profile.table_ends[1]
        imports = word(data, 0x100) - BIAS
        # These pointers all refer into the tail that moves by exactly EXTRA.
        resource = word(data, 0x1B4)
        for pos in (0x9C, 0xA8, 0xB0, 0xD0, 0x100, 0x108, 0x120, 0x128,
                    0x180, 0x188, 0x1AC, 0x1B4, 0x1D4, 0x1DC, 0x200,
                    end + 20, end + 24, end + 48, end + 52,
                    imports, imports + 12, imports + 40, resource + 0x48, word(data, 0x1DC)):
            add(data, pos, EXTRA)
        for i in range(303):
            add(data, self.profile.field_rva + i * 6, EXTRA)
        for i in range(self.counts[6]):
            pos = methods + i * 18
            if word(data, pos) >= self.profile.end + BIAS:
                add(data, pos, EXTRA)
        for row, rva in self.redirects.items():
            pack_into('<I', data, methods + (row - 1) * 18, rva)

        valid = unpack_from('<Q', data, tables_start + 8)[0]
        tables = self.heaps[0]
        start = tables_start
        for table, stride in STRIDES.items():
            count_pos = tables_start + 24 + 4 * (valid & ((1 << table) - 1)).bit_count()
            if word(data, count_pos) != self.counts[table] or len(self.rows[table]) % stride:
                raise ValueError("Invalid metadata table size")
            add(data, count_pos, len(self.rows[table]) // stride)
        for table, stop in zip(STRIDES, self.profile.table_ends):
            tables.extend(data[start:stop])
            tables.extend(self.rows[table])
            start = stop
        tables.extend(data[start:root + word(data, root + STREAMS[1])])

        metadata = data[root:tables_start]
        for i, header in enumerate(STREAMS):
            offset, length = unpack_from('<II', data, root + header)
            heap = self.heaps[i]
            if i:
                heap[:0] = data[root + offset:root + offset + length]
            align(heap)
            pack_into('<II', metadata, header, len(metadata), len(heap))
            metadata.extend(heap)
        if (root + len(metadata) > self.body_start
                or self.body_start + len(self.code) > end + EXTRA):
            raise ValueError("Menu patch exceeds its reserved space")
        pack_into('<I', data, 0x214, len(metadata))
        payload = metadata.ljust(self.body_start - root, b'\0') + self.code
        data[root:end] = payload.ljust(end + EXTRA - root, b'\0')
