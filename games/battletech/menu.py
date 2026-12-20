"""Managed main menu presentation for Steam build 20387569.

Use the existing WebM decoder in APIOnly mode. Two non-interactive RawImages
live inside bg-fill, below the menu controls. Only the rear image sees blur.
"""
from cinematics import (Body, token, real, small, DUP, POP,
                        BR, TRUE, FALSE, EQ, NE)
from menu_image import Image

# ECMA-335 signature elements using the verified assembly's TypeRef rows.
VOID, BOOL, INT, LONG, FLOAT = (bytes([i]) for i in (1, 2, 8, 10, 12))
PLAYER, CLIP, TEXTURE = bytes.fromhex("1288b1"), bytes.fromhex("128a79"), bytes.fromhex("128259")
RAW, RT, MATERIAL, RECT = (bytes.fromhex(x) for x in ("1284e1", "1245", "1275", "128295"))
FIELDS = dict(owner=PLAYER, standard=CLIP, wide=CLIP, back=RAW, front=RAW,
              width=INT, height=INT, frame=LONG, blur=MATERIAL, surface=RT, scratch=RT,
              direction=INT, radius=INT, unavailable=BOOL)
METHODS = ('Register', 'Unregister', 'Drop', 'Layer', 'Layout', 'Target', 'Filter',
           'SwitchClip', 'Present')
NULL, ZERO, ONE, RET = b'\x14', b'\x16', b'\x17', b'\x2a'
ARG, ARG1, ARG2 = b'\x02', b'\x03', b'\x04'
V0, V1, V2, V3 = b'\x06', b'\x07', b'\x08', b'\x09'
ST0, ST1, ST2, ST3 = b'\x0a', b'\x0b', b'\x0c', b'\x0d'
AS_FLOAT, MUL, DIV, SUB = b'\x6b', b'\x5a', b'\x5b', b'\x59'
ALIVE, BLACK = token(0x28, 0x0A0002D7), token(0x28, 0x0A00027F)
VECTOR = token(0x73, 0x0A0001E7)
GAME_OBJECT = token(0x6F, 0x0A0001F4)


def get(image, name, op=0x7E):
    return token(op, 0x04000001 + image.counts[4] + list(FIELDS).index(name))


def put(image, name):
    return get(image, name, 0x80)


def invoke(image, name):
    return token(0x28, 0x06000001 + image.counts[6] + METHODS.index(name))


def ownership(image):
    p = image.profile
    il = Body()
    il.emit(ARG, get(image, 'owner'))
    il.branch(EQ, 'same')
    il.emit(invoke(image, 'Drop'))
    il.label('same')
    il.emit(ARG, put(image, 'owner'), ARG1, put(image, 'standard'), ARG2, put(image, 'wide'), RET)
    image.method('Register', VOID, [PLAYER, CLIP, CLIP], il.finish())

    il = Body()
    il.emit(ARG, get(image, 'owner'))
    il.branch(NE, 'done')
    il.emit(invoke(image, 'Drop'), NULL, put(image, 'owner'), NULL, put(image, 'standard'), NULL, put(image, 'wide'))
    il.label('done')
    il.emit(RET)
    image.method('Unregister', VOID, [PLAYER], il.finish())

    il = Body()
    il.emit(get(image, 'width'))
    il.branch(FALSE, 'done')
    for layer in ('front', 'back'):
        il.emit(get(image, layer), ALIVE)
        il.branch(FALSE, layer)
        # Hide synchronously, then let Unity destroy at its normal safe point.
        il.emit(get(image, layer), NULL, p.virtual(0x1212), get(image, layer), GAME_OBJECT, DUP,
                ZERO, p.virtual(0x1F6), p.call(0x29A))
        il.label(layer)
        il.emit(NULL, put(image, layer))
    for obj in ('surface', 'scratch', 'blur'):
        il.emit(get(image, obj), ALIVE)
        il.branch(FALSE, obj)
        if obj != 'blur':
            il.emit(get(image, obj), p.virtual(0x139E))  # RenderTexture.Release
        il.emit(get(image, obj), p.call(0x29A))
        il.label(obj)
        il.emit(NULL, put(image, obj))
    il.emit(ZERO, put(image, 'unavailable'), ZERO, put(image, 'width'), ZERO, put(image, 'height'), get(image, 'owner'), ALIVE)
    il.branch(FALSE, 'done')
    il.emit(get(image, 'owner'), ZERO, p.virtual(0x3063))  # CameraFarPlane
    il.label('done')
    il.emit(RET)
    image.method('Drop', VOID, [], il.finish())


def layers(image, blur, feather):
    p = image.profile
    il = Body()
    # new GameObject(name, typeof(RectTransform)), on the stock player's layer.
    il.emit(image.literal('UWF Menu'), ONE, token(0x8D, 0x01000013), DUP, ZERO,
            token(0xD0, 0x010000A5), p.call(0x29C), b'\xa2', p.member_op(0x73, 0x0F23),
            DUP, get(image, 'owner'), GAME_OBJECT, p.virtual(0x84F), p.virtual(0x4C0))
    raw_type = token(0xD0, 0x01000138) + p.call(0x29C)
    il.emit(ARG if feather else raw_type, p.virtual(0x299),
            token(0x74, 0x01000138), ST0, V0, ZERO, p.virtual(0x3B79),
            V0, p.virtual(0x6CA), ST1)
    # Use the full stretch bg-fill parent, not the oversized background child.
    il.emit(V1, get(image, 'owner'), p.virtual(0x2F8), p.virtual(0x641), ZERO, p.virtual(0x804),
            V1, p.call(0x69F), p.virtual(0xC65), V1, p.call(0x1DEA), p.virtual(0xC66),
            V1, p.call(0x69F), p.virtual(0xC92), V1, p.call(0x69F), p.virtual(0xBED), V0, RET)
    image.method('Layer', RAW, [b'\x12\x4d'] if feather else [], il.finish(), [RAW, RECT])

    il = Body()
    il.emit(get(image, 'front'), ALIVE)
    il.branch(TRUE, 'resize')
    if feather:
        il.emit(raw_type)
    il.emit(invoke(image, 'Layer'), put(image, 'back'), get(image, 'back'), BLACK, p.virtual(0xC93))
    if feather:
        # Only the foreground gets the second appended type, UwfMenuArtwork.
        il.emit(token(0xD0, 0x02000000 + image.counts[2] + 2), p.call(0x29C))
    il.emit(invoke(image, 'Layer'), put(image, 'front'), b'\x15\x6a', put(image, 'frame'))
    il.label('resize')
    il.emit(ARG, put(image, 'width'), ARG1, put(image, 'height'))
    # fraction = 16 * height / (9 * width). Centre the original, uncropped UVs.
    il.emit(ARG1, AS_FLOAT, real(16), MUL, ARG, AS_FLOAT, real(9), MUL, DIV, ST0,
            real(1), V0, SUB, real(.5), MUL, ST1,
            get(image, 'front'), p.virtual(0x6CA), V1, real(0), VECTOR, p.virtual(0xC65),
            get(image, 'front'), p.virtual(0x6CA), real(1), V1, SUB, real(1), VECTOR, p.virtual(0xC66))
    if blur:
        # Background only: cover the viewport with a centred, enlarged sample.
        il.emit(get(image, 'back'), real(0), V1, real(1), V0,
                p.member_op(0x73, 0x0278), p.virtual(0x4188))
    il.emit(RET)
    image.method('Layout', VOID, [INT, INT], il.finish(), [FLOAT, FLOAT])


def filter_video(image, supported):
    p = image.profile
    # Persistent ARGB32 pair, bilinear and clamped. No frame-time temporary pool.
    il = Body()
    il.emit(small(48), small(27), ZERO, ZERO, p.member_op(0x73, 0x1390),
            DUP, ONE, p.virtual(0x2CF), DUP, ONE, p.virtual(0x2EC),
            DUP, small(52), p.virtual(0x2E3), RET)
    image.method('Target', RT, [], il.finish())

    il = Body()
    il.emit(get(image, 'unavailable'))
    il.branch(TRUE, 'done')
    il.emit(get(image, 'blur'), ALIVE)
    il.branch(TRUE, 'check')
    il.emit(image.literal('Hidden/BT-Blur'), p.call(0x2DA), ST0, V0, ALIVE)
    il.branch(FALSE, 'fallback')
    il.emit(V0, supported)
    il.branch(FALSE, 'fallback')
    il.emit(V0, p.member_op(0x73, 0x02DB), put(image, 'blur'),
            image.literal('_Direction'), p.call(0x13B8), put(image, 'direction'),
            image.literal('_BlurSize'), p.call(0x13B8), put(image, 'radius'),
            invoke(image, 'Target'), put(image, 'surface'), invoke(image, 'Target'), put(image, 'scratch'))
    il.label('check')
    for target in ('surface', 'scratch'):
        il.emit(get(image, target), p.virtual(0x1EA))
        il.branch(TRUE, target)
        il.emit(b'\x15\x6a', put(image, 'frame'), get(image, target), p.virtual(0x1EB))
        il.branch(FALSE, 'fallback')
        il.label(target)
    il.emit(ARG1, get(image, 'frame'))
    il.branch(EQ, 'done')
    # Pass 0 is the stock linear seven-tap kernel. Pass 1 thresholds bloom
    # and would lose the dark artwork. No camera or UI render target is read.
    il.emit(p.call(0x1438), ST1, ARG, get(image, 'surface'), p.call(0x2E5))
    for radius in (1.25, 2.75):
        il.emit(get(image, 'blur'), get(image, 'radius'), real(radius), p.virtual(0x2D9))
        for x, y, src, dest in [(1, 0, 'surface', 'scratch'), (0, 1, 'scratch', 'surface')]:
            il.emit(get(image, 'blur'), get(image, 'direction'), real(x), real(y), real(0), real(0),
                    p.member_op(0x73, 0x0DCC), p.virtual(0x1383),
                    get(image, src), get(image, dest), get(image, 'blur'), ZERO, p.call(0x2EF))
    il.emit(V1, p.call(0x1439), ARG1, put(image, 'frame'), get(image, 'back'), p.virtual(0x1210), get(image, 'surface'))
    il.branch(EQ, 'done')
    il.emit(get(image, 'back'), get(image, 'surface'), p.virtual(0x1212), get(image, 'back'),
            real(.55), real(.55), real(.55), real(1), p.member_op(0x73, 0x02DF), p.virtual(0xC93))
    il.label('done')
    il.emit(RET)
    il.label('fallback')
    il.emit(ONE, put(image, 'unavailable'), get(image, 'back'), NULL, p.virtual(0x1212),
            get(image, 'back'), BLACK, p.virtual(0xC93), RET)
    image.method('Filter', VOID, [TEXTURE, LONG], il.finish(), [bytes.fromhex('12811d'), RT])


def presentation(image, blur):
    p = image.profile
    clip = token(0x6F, 0x0A000000 + image.member(0x22C, 'get_clip', CLIP))
    texture = token(0x6F, 0x0A000000 + image.member(0x22C, 'get_texture', TEXTURE))
    frame = token(0x6F, 0x0A000000 + image.member(0x22C, 'get_frame', LONG))
    il = Body()
    il.emit(get(image, 'owner'), clip, ARG)
    il.branch(EQ, 'done')
    il.emit(get(image, 'owner'), p.virtual(0x3CE7), ST0, get(image, 'owner'), ARG, p.virtual(0x3CEC), V0)
    il.branch(FALSE, 'done')
    il.emit(get(image, 'owner'), p.virtual(0x30D9))
    il.label('done')
    il.emit(RET)
    image.method('SwitchClip', VOID, [CLIP], il.finish(), [BOOL])

    il = Body()
    # Only the player registered by MainMenu.SetBGVideo can opt out of the
    # original camera path. Preserve every stock ratio, including 43:18.
    il.emit(ARG, ALIVE)
    il.branch(FALSE, 'missing')
    il.emit(ARG, get(image, 'owner'))
    il.branch(NE, 'stock')
    il.emit(p.call(0x1E5), ST0, p.call(0x1E6), ST1, V1, ZERO)
    il.branch(0x3E, 'normal')  # ble
    il.emit(V0, small(18), MUL, V1, small(43), MUL)
    il.branch(0x3E, 'normal')
    il.emit(ARG, p.virtual(0x3CE7))
    il.branch(FALSE, 'missing')
    il.emit(get(image, 'width'))
    il.branch(TRUE, 'playing')
    # Width -1 owns the player while waiting for the first decoded texture.
    il.emit(b'\x15', put(image, 'width'), get(image, 'standard'), invoke(image, 'SwitchClip'),
            ARG, ZERO, p.virtual(0x3066), ARG, b'\x1a', p.virtual(0x3063))  # APIOnly
    il.label('playing')
    il.emit(ARG, texture, ST2, V2, ALIVE)
    il.branch(FALSE, 'handled')
    il.emit(V0, get(image, 'width'))
    il.branch(NE, 'resize')
    il.emit(V1, get(image, 'height'))
    il.branch(EQ, 'source')
    il.label('resize')
    il.emit(V0, V1, invoke(image, 'Layout'))
    il.label('source')
    il.emit(get(image, 'front'), p.virtual(0x1210), V2)
    il.branch(EQ, 'unchanged')
    il.emit(get(image, 'front'), V2, p.virtual(0x1212), b'\x15\x6a', put(image, 'frame'))
    il.label('unchanged')
    if blur:
        il.emit(V2, ARG, frame, invoke(image, 'Filter'))
    il.label('handled')
    il.emit(ONE, RET)
    il.label('normal')
    il.emit(get(image, 'width'))
    il.branch(FALSE, 'stock')
    il.emit(invoke(image, 'Drop'), token(0x28, 0x06000000 + p.row(0xE14F)))
    il.branch(FALSE, 'standard')
    il.emit(get(image, 'wide'), invoke(image, 'SwitchClip'))
    il.branch(BR, 'stock')
    il.label('standard')
    il.emit(get(image, 'standard'), invoke(image, 'SwitchClip'))
    il.branch(BR, 'stock')
    il.label('missing')
    il.emit(invoke(image, 'Drop'))
    il.label('stock')
    il.emit(ZERO, RET)
    image.method('Present', BOOL, [PLAYER], il.finish(), [INT, INT, TEXTURE])


def feathered_artwork(image):
    """Keep RawImage's exact corner coordinates, UVs and tint. Subdivide only
    the two edge bands during UI mesh generation. No work in Present/Filter.
    """
    p = image.profile
    vertex, helper, color = (bytes.fromhex(s) for s in ('118ab5', '1284a9', '118311'))
    image.component('UwfMenuArtwork', 0x138)
    ctor = image.member(0x138, '.ctor', VOID)
    populate = image.member(0x138, 'OnPopulateMesh', VOID, [helper])
    read = image.member(0x12A, 'PopulateUIVertex', VOID, [b'\x10' + vertex, INT])
    image.method('.ctor', VOID, [], ARG + token(0x28, 0x0A000000 + ctor) + RET, flags=0x1886)

    def addr(i):
        return bytes([0x12, i])  # ldloca.s

    def field(index):
        return p.member_op(0x7B, index)

    il = Body()
    il.emit(ARG, ARG1, token(0x28, 0x0A000000 + populate), get(image, 'unavailable'))
    il.branch(TRUE, 'done')  # shader fallback retains the ordinary Fit quad
    il.emit(ARG1, p.virtual(0x40CE), small(4))
    il.branch(NE, 'done')
    # V0..3 are bottom left, top left, top right and bottom right.
    for i in range(4):
        il.emit(ARG1, addr(i), small(i), token(0x6F, 0x0A000000 + read))
    il.emit(ARG1, p.virtual(0xD1C), addr(0), field(0x40C9), b'\x13\x04')

    # V4 tint, V5 column, V6 normalised distance from the closer edge,
    # V7 horizontal fraction, V8 index of the preceding bottom vertex.
    tint, column, t, u, index = (bytes([0x11, i]) for i in range(4, 9))
    steps = 12
    last = steps * 2 + 1
    # The foreground is always 16:9. 5% of its height is 9/320 of its width.
    band = real(.05 * 9 / 16)
    il.label('column')
    il.emit(column, small(steps))
    il.branch(0x3D, 'right')  # bgt
    il.emit(column, AS_FLOAT, real(steps), DIV, b'\x13\x06', t, band, MUL)
    il.branch(BR, 'sample')
    il.label('right')
    il.emit(small(last), column, SUB, AS_FLOAT, real(steps), DIV, b'\x13\x06',
            real(1), t, band, MUL, SUB)
    il.label('sample')
    il.emit(b'\x13\x07')
    # Round original alpha * smoothstep(t) to the nearest byte.
    il.emit(addr(4), addr(0), p.member_op(0x7C, 0x40C9), field(0x7AF), AS_FLOAT,
            t, t, MUL, real(3), real(2), t, MUL, SUB, MUL, MUL,
            real(.5), b'\x58\xd2', p.member_op(0x7D, 0x07AF))
    for left, right in ((0, 3), (1, 2)):
        # AddVert(Vector3.Lerp(...), tint, Vector2.Lerp(...)) preserves the
        # original mapping across both ramps and the single opaque centre quad.
        il.emit(ARG1, addr(left), field(0x40C8), addr(right), field(0x40C8), u, p.call(0x499),
                tint, addr(left), field(0x40CD), addr(right), field(0x40CD), u, p.call(0x3BB7),
                p.virtual(0xD0D))
    il.emit(column)
    il.branch(FALSE, 'next')
    il.emit(column, ONE, SUB, small(2), MUL, b'\x13\x08')
    for tri in ((0, 1, 3), (3, 2, 0)):
        il.emit(ARG1)
        for offset in tri:
            il.emit(index, small(offset), b'\x58')
        il.emit(p.virtual(0xD10))
    il.label('next')
    il.emit(column, ONE, b'\x58\x13\x05', column, small(last))
    il.branch(0x3E, 'column')  # ble
    il.label('done')
    il.emit(RET)
    image.method('OnPopulateMesh', VOID, [helper], il.finish(),
                 [vertex] * 4 + [color, INT, FLOAT, FLOAT, INT], flags=0xC4)


def inject(data, mode, profile):
    if mode not in ('fit', 'blur', 'blur-original'):
        raise ValueError("Invalid menu presentation")
    blur = mode != 'fit'
    p = profile
    image = Image(data, profile)
    image.helper(FIELDS)
    ownership(image)
    layers(image, blur, mode == 'blur')
    filter_video(image, token(0x6F, 0x0A000000 + image.member(0x47, 'get_isSupported', BOOL)))
    presentation(image, blur)
    if mode == 'blur':
        feathered_artwork(image)
    # Original clip selection and lifecycle stay in MainMenu. Register only
    # the exact player and clip references, without any scene-wide searches.
    player = p.load(0x9E77)
    image.redirect(0x10BDE, player + p.load(0x9E78) + p.load(0x9E79) + invoke(image, 'Register')
                   + image.original(0x10BDE))
    image.redirect(0x10BCA, player + invoke(image, 'Unregister') + image.original(0x10BCA))
    image.redirect(0xE3E5, invoke(image, 'Drop') + image.original(0xE3E5))
    # MenuCamera.Update retains its camera setup and stock tail. Handle the
    # menu only at the point where it normally forces CameraFarPlane.
    stock = image.original(0xE3E3)
    image.redirect(0xE3E3, stock[:0x17C] + DUP + invoke(image, 'Present')
                   + b'\x2c\x02' + POP + RET + stock[0x17C:])
    image.finish()
