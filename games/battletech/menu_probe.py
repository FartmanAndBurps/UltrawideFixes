"""Invoke the real injected menu helper under the bundled, isolated Mono runtime."""
import ctypes as c
from pathlib import Path
import os
from unittest import TestCase

import install
import menu
from menu_image import COUNTS


def probe_menu(api, domain, image, core, keep, field, bind, alive, allocated, sizes,
               resize, events, shaders, mode):
    check = TestCase()
    ptr, text, integer = c.c_void_p, c.c_char_p, c.c_int32
    find = api("class_from_name", ptr, ptr, text, text)
    new = api("object_new", ptr, ptr, ptr)
    set_field = api("field_set_value", None, ptr, ptr, ptr)
    get_field = api("field_get_value", None, ptr, ptr, ptr)
    invoke = api("runtime_invoke", ptr, ptr, ptr, ptr, ptr)
    method = api("get_method", ptr, ptr, c.c_uint32, ptr)
    unbox = api("object_unbox", ptr, ptr)
    vec = c.c_float * 2
    rgba = c.c_float * 4

    def module(name):
        path = Path.cwd() / install.MANAGED / f"UnityEngine.{name}.dll"
        return api("assembly_get_image", ptr, ptr)(
            api("domain_assembly_open", ptr, ptr, text)(domain, os.fsencode(path)))

    ui, video = module("UI"), module("VideoModule")

    def unity(name, assembly=core, ns=b"UnityEngine"):
        obj = keep(new(domain, find(assembly, ns, name)))
        alive(obj)
        return obj

    def read(obj, name, kind=ptr):
        value = kind()
        get_field(obj, field(obj, name), c.byref(value))
        return value

    def invoke_checked(fn, instance, *args):
        exc = ptr()
        result = invoke(fn, instance, (ptr * len(args))(*args), c.byref(exc))
        if exc:
            message = api("object_to_string", ptr, ptr, ptr)(exc, None)
            data = api("string_chars", ptr, ptr)(message)
            count = api("string_length", integer, ptr)(message)
            raise RuntimeError(c.string_at(data, 2 * count).decode("utf-16-le"))
        return bool(c.c_ubyte.from_address(unbox(result)).value) if result else None

    def run(row, instance, *args):
        return invoke_checked(method(image, 0x06000000 + row, None), instance, *args)

    def call(name, *args):
        return run(COUNTS[6] + 1 + menu.METHODS.index(name), None, *args)

    ns = b"UnityEngine.Video"
    player, other = (unity(b"VideoPlayer", video, ns) for _ in range(2))
    standard, wide = (unity(b"VideoClip", video, ns) for _ in range(2))
    source = unity(b"Texture2D")
    shaders["blur"] = unity(b"Shader")
    parent, child = unity(b"RectTransform"), unity(b"RectTransform")
    original = unity(b"GameObject")
    camera_rt = unity(b"RenderTexture")
    objects, images, anchors, modes, destroyed, selections = {}, [], {}, [], [], []
    playing, frame, selected, supported = True, 1, wide, True

    def initialize(obj, *_):
        keep(obj)
        alive(obj)

    def add(target, component):
        if target not in objects:
            rect = unity(b"RectTransform")
            objects[target] = rect
            return rect
        # Honour the actual type passed to AddComponent, including the
        # foreground subclass. Initialise the real RawImage UVs and tint.
        kind = api("reflection_type_get_type", ptr, ptr)(component)
        cls = api("class_from_mono_type", ptr, ptr)(kind)
        raw = keep(new(domain, cls))
        api("runtime_object_init", None, ptr)(raw)
        alive(raw)
        objects[raw] = target
        set_field(raw, field(raw, b"m_RectTransform"), objects[target])
        images.append(raw)
        return raw

    def choose(_, value):
        nonlocal selected
        selected = value
        selections.append(value)

    for name, result, func in (
        ("get_texture", ptr, lambda _: source), ("get_frame", c.c_int64, lambda _: frame),
        ("get_isPlaying", integer, lambda _: int(playing)), ("get_clip", ptr, lambda _: selected),
        ("Play", None, lambda _: events.append(("play",)))):
        bind("Video.VideoPlayer::" + name, result, [ptr], func)
    bind("Video.VideoPlayer::set_clip", None, [ptr, ptr], choose)
    bind("Video.VideoPlayer::set_renderMode", None, [ptr, integer], lambda _, m: modes.append(m))
    bind("Video.VideoPlayer::set_skipOnDrop", None, [ptr, integer], lambda *_: None)
    bind("Behaviour::get_isActiveAndEnabled", integer, [ptr], lambda _: 0)
    bind("GameObject::Internal_CreateGameObject", None, [ptr, ptr], initialize)
    bind("GameObject::Internal_AddComponentWithType", ptr, [ptr, ptr], add)
    bind("GameObject::get_layer", integer, [ptr], lambda _: 5)
    bind("GameObject::set_layer", None, [ptr, integer], lambda *_: None)
    bind("GameObject::SetActive", None, [ptr, integer], lambda *_: None)
    bind("Component::get_gameObject", ptr, [ptr], lambda t: original if t == player else objects[t])
    bind("Component::get_transform", ptr, [ptr], lambda t: child if t == player else None)
    bind("Transform::GetParent", ptr, [ptr], lambda t: parent if t == child else None)
    bind("Transform::SetParent", None, [ptr, ptr, integer],
         lambda *args: events.append(("parent", *args)))
    for prop in ("anchorMin", "anchorMax", "sizeDelta", "anchoredPosition"):
        bind(f"RectTransform::set_{prop}_Injected", None, [ptr, ptr],
             lambda t, v, p=prop: anchors.__setitem__((t, p), tuple(vec.from_address(v))))
    bind("Shader::get_isSupported", integer, [ptr], lambda _: int(supported))
    bind("Graphics::Blit2", None, [ptr, ptr], lambda *args: events.append(("sample", *args)))
    bind("RenderTexture::GetActive", ptr, [], lambda: camera_rt)
    bind("RenderTexture::SetActive", None, [ptr], lambda t: events.append(("restore", t)))
    bind("RenderTexture::Release", None, [ptr], allocated.discard)
    bind("Object::Destroy", None, [ptr, c.c_float], lambda t, _: destroyed.append(t))

    canvas = unity(b"Canvas", module("UIModule"))
    default_material, white = unity(b"Material"), unity(b"Texture2D")
    bind("Canvas::GetDefaultCanvasMaterial", ptr, [], lambda: default_material)
    bind("Material::GetTextureImpl", ptr, [ptr, integer], lambda *_: white)
    bind("Canvas::get_renderMode", integer, [ptr], lambda _: 2)
    bind("Texture::GetDataWidth", integer, [ptr], lambda _: 1920)
    bind("Texture::GetDataHeight", integer, [ptr], lambda _: 1080)
    bind("Texture::get_texelSize_Injected", None, [ptr, ptr],
         lambda _, v: c.memmove(v, vec(1 / 1920, 1 / 1080), 8))
    bounds = rgba()
    bind("RectTransform::get_rect_Injected", None, [ptr, ptr],
         lambda _, v: c.memmove(v, bounds, 16))
    helper = keep(new(domain, find(ui, b"UnityEngine.UI", b"VertexHelper")))
    populate = method(ui, 0x0600039A, None)

    def mesh_list(name, kind):
        data = read(helper, name).value
        count = read(data, b"_size", integer).value
        array = read(data, b"_items").value
        start = api("array_addr_with_size", ptr, ptr, integer, integer)(array, c.sizeof(kind), 0)
        return (kind * count).from_address(start)

    def mesh(raw, height, feather):
        width = height * 16 / 9
        bounds[:] = (-width / 2, -height / 2, width, height)
        set_field(raw, field(raw, b"m_Canvas"), canvas)
        fn = api("object_get_virtual_method", ptr, ptr, ptr)(raw, populate)
        check.assertEqual(fn != populate, mode == 'blur' and raw == images[-1])
        invoke_checked(fn, raw, helper)
        positions = mesh_list(b"m_Positions", c.c_float * 3)
        colors = mesh_list(b"m_Colors", c.c_ubyte * 4)
        uv = mesh_list(b"m_Uv0S", vec)
        indices = mesh_list(b"m_Indices", integer)
        if not feather:
            check.assertEqual((len(positions), len(indices)), (4, 6))
            check.assertEqual([col[3] for col in colors], [255] * 4)
            return
        check.assertEqual((len(positions), len(indices)), (52, 150))
        for i, (x, y, z) in enumerate(positions):
            check.assertAlmostEqual(uv[i][0], x / width + .5, places=6)
            check.assertEqual((y, z, uv[i][1]), (height * ((i % 2) - .5), 0, i % 2))
            check.assertEqual(tuple(colors[i][:3]), (255, 255, 255))
            check.assertEqual(colors[i][3], colors[50 - (i // 2) * 2][3])
        for i in range(25):
            j = i * 2
            check.assertEqual(indices[i*6:i*6+6], [j, j+1, j+3, j+3, j+2, j])
            check.assertLess(positions[j][0], positions[j+2][0])
        edge = height / 20
        for i, expected in ((0, -width/2), (24, -width/2+edge), (26, width/2-edge), (50, width/2)):
            check.assertAlmostEqual(positions[i][0], expected, delta=.001)
        # Compare actual interpolated alpha, including byte quantisation,
        # with smoothstep for every pixel of the left band. The right mirrors it.
        for pixel in range(int(edge) + 1):
            t = pixel / edge
            segment = min(11, int(t * 12))
            f = t * 12 - segment
            a = colors[2*segment][3] * (1-f) + colors[2*segment+2][3] * f
            check.assertAlmostEqual(a / 255, t*t*(3-2*t), delta=.007)
        check.assertEqual([colors[i][3] for i in (0, 24, 26, 50)], [0, 255, 255, 0])

    def present(w=5120, h=1440, target=player):
        events.clear()
        resize(w, h)
        return call('Present', target)

    def geometry(ratio):
        back, front = images[-2:]
        for raw, margin in ((back, 0), (front, (1 - ratio) / 2)):
            rect = objects[objects[raw]]
            check.assertEqual(read(raw, b"m_RaycastTarget", c.c_ubyte).value, 0)
            for prop, expected in (("anchorMin", (margin, 0)), ("anchorMax", (1-margin, 1)),
                                   ("anchoredPosition", (0, 0)), ("sizeDelta", (0, 0))):
                for actual, wanted in zip(anchors[rect, prop], expected):
                    check.assertAlmostEqual(actual, wanted, places=6)
        check.assertEqual(read(front, b"m_Texture").value, source)
        back_color = tuple(read(back, b"m_Color", rgba))
        if mode == "fit" or not supported:
            check.assertEqual(back_color, (0, 0, 0, 1))
            check.assertIsNone(read(back, b"m_Texture").value)
        else:
            for value in back_color[:3]:
                check.assertAlmostEqual(value, .55)
            check.assertEqual(back_color[3], 1)
            for value, wanted in zip(read(back, b"m_UVRect", rgba), (0, (1-ratio)/2, 1, ratio)):
                check.assertAlmostEqual(value, wanted, places=6)

    call('Register', player, standard, wide)
    check.assertFalse(present(target=other))
    for screen in ((1920, 1080), (2560, 1080), (3440, 1440), (1920, 1200), (0, 0)):
        check.assertFalse(present(*screen))
    check.assertFalse(images or modes or selections)
    check.assertTrue(present())
    check.assertEqual(modes, [4])
    check.assertEqual(selections, [standard])
    check.assertEqual(events.count(("play",)), 1)
    check.assertEqual([e[2:] for e in events if e[0] == "parent"], [(parent, 0)] * 2)
    geometry(.5)
    targets = [e[1] for e in events if e[0] == "new"]
    if mode != "fit":
        check.assertEqual([sizes[t] for t in targets], [[48, 27]] * 2)
        a, b = targets
        check.assertEqual([e for e in events if e[0] == "sample"], [("sample", source, a)])
        check.assertEqual([e[1:3] for e in events if e[0] == "blit"], [(a, b), (b, a)] * 2)
        check.assertEqual([e[4] for e in events if e[0] == "blit"], [0] * 4)
        check.assertEqual(events[-1], ("restore", camera_rt))
        check.assertEqual([e[1] for e in events if e[0] == "axis"], [(1, 0), (0, 1)] * 2)
        check.assertEqual([e[1] for e in events if e[0] == "radius"], [1.25, 2.75])
        check.assertEqual(read(images[0], b"m_Texture").value, a)
    else:
        check.assertFalse(targets)
    for height in (1440, 1080, 2160, 720, 1440):
        mesh(images[-1], height, mode == 'blur')
    mesh(images[-2], 1440, False)
    for screen in ((5120, 1440), (3840, 1080), (3840, 1440)):
        check.assertTrue(present(*screen))
        check.assertFalse(events)
        geometry(16 * screen[1] / (9 * screen[0]))
    frame += 1
    check.assertTrue(present())
    check.assertEqual(sum(e[0] == 'sample' for e in events), int(mode != 'fit'))
    check.assertEqual(len(images), 2)
    for target in targets:
        allocated.remove(target)
        check.assertTrue(present())
        check.assertIn(("create", target), events)
        check.assertIn(("sample", source, a), events)
    check.assertFalse(present(3440, 1440))
    check.assertEqual(selections, [standard, wide])
    check.assertEqual(modes, [4, 0])
    check.assertFalse(allocated.intersection(targets))
    check.assertTrue(set(targets).issubset(destroyed))
    check.assertEqual(len(destroyed), 5 if targets else 2)
    supported = False
    check.assertTrue(present())
    geometry(.5)
    mesh(images[-1], 1440, False)
    playing = False
    check.assertFalse(present())
    check.assertEqual(len(destroyed), 7 if targets else 4)
    playing = True
    check.assertTrue(present())
    call('Unregister', player)
    check.assertFalse(present())
    check.assertEqual(modes[-1], 0)

    # Exercise the actual redirected methods and the camera's stock tail.
    main = unity(b"MainMenu", image, b"BattleTech.UI")
    camera = unity(b"MenuCamera", image, b"BattleTech.Rendering")
    for name, value in [(b"bgVideoPlayer", player), (b"wideBgVideo", standard),
                        (b"ultraWideBgVideo", wide)]:
        set_field(main, field(main, name), value)
    for name in (b"_uiCamera", b"_worldUICamera", b"_mainCamera"):
        set_field(camera, field(camera, name), unity(b"Camera"))
    set_field(camera, field(camera, b"_video"), player)
    set_field(camera, field(camera, b"_uiRT"), camera_rt)
    allocated.add(camera_rt)
    sizes[camera_rt] = [5120, 1440]
    for name, kind in (("Behaviour::set_enabled", integer), ("Camera::set_clearFlags", integer),
                       ("Camera::set_depth", c.c_float), ("Camera::set_targetTexture", ptr),
                       ("Camera::set_allowMSAA", integer), ("Camera::set_backgroundColor_Injected", ptr),
                       ("Video.VideoPlayer::set_targetCamera", ptr)):
        bind(name, None, [ptr, kind], lambda *_: None)
    bind("Behaviour::get_enabled", integer, [ptr], lambda _: 0)
    bind("Camera::get_pixelWidth", integer, [ptr], lambda _: sizes[camera_rt][0])
    bind("Camera::get_pixelHeight", integer, [ptr], lambda _: sizes[camera_rt][1])
    bind("Application::set_targetFrameRate", None, [integer], lambda _: None)
    aspect = []
    bind("Video.VideoPlayer::set_aspectRatio", None, [ptr, integer], lambda _, r: aspect.append(r))
    supported = True
    resize(5120, 1440)
    run(0x10BDE, main)
    run(0xE3E3, camera)
    geometry(.5)
    check.assertEqual(modes[-1], 4)
    check.assertFalse(aspect)
    resize(3440, 1440)
    run(0xE3E3, camera)
    check.assertEqual(modes[-1], 0)
    check.assertEqual(aspect, [4])
    check.assertEqual(selected, wide)
    resize(5120, 1440)
    run(0xE3E3, camera)
    run(0xE3E5, camera)
    check.assertEqual(modes[-1], 0)
    print(f"menu {mode} passed, layout, sampling, reuse, loss and teardown")
