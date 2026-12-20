"""Test with temporary local copies only. Never run the game or write to Steam."""

import ctypes as c
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import install
import cinematics
import menu_image
from menu_probe import probe_menu


HERE = Path(__file__).resolve().parent
MONO = Path("BattleTech_Data/MonoBleedingEdge/x86_64/libmonobdwgc-2.0.so")
MONO_HASH = "5c86061d51a2f9f89d473fcd936ac9c413c540f57ee5e12635addcf5753fbf9b"
ROWS = {(16, 9), (16, 10), (8, 5), (85, 48), (683, 384),
        (221, 124), (21, 9), (64, 27), (43, 18)}
IMAGES = {"stock": install.STOCK_HASH, "stage2": install.STAGE2_HASH,
          "patched": install.PATCHED_HASH, "terrain": install.TERRAIN_HASH,
          "both": install.BOTH_HASH, "cinema": install.CINEMA_HASH,
          "wide-cinema": install.WIDE_CINEMA_HASH, "terrain-cinema": install.TERRAIN_CINEMA_HASH,
          "all": install.ALL_HASH}
CINEMA_STATES = {"cinema", "wide-cinema", "terrain-cinema", "all"}
DESKTOP_STATES = {"patched", "both", "wide-cinema", "all"}


def resolutions():
    cases = {(5120, 1440), (3840, 1080), (2560, 720), (7680, 2160),
             (1280, 720), (1280, 800), (1360, 768), (1366, 768),
             (2560, 1080), (3440, 1440), (3840, 1600), (2520, 1080),
             (1024, 768), (1920, 1440), (0, 0), (-1, 720), (1280, -1)}
    for w, h in ROWS | {(32, 9)}:
        for scale in range(1, 257):
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, -1), (0, 1)):
                cases.add((w * scale + dx, h * scale + dy))
    return sorted(cases)


def run_probes(case, game, state, *, windows=False):
    # Mono caches native bindings. Use a fresh process for the cinematic UI
    # stand-ins when the same assembly also needs the menu UI stand-ins.
    base, _, mode = state.partition("/")
    flag = "--probe-windows" if windows else "--probe"
    passes = [[], ["--cinema"]] if mode and base in CINEMA_STATES else [[]]
    for extra in passes:
        result = subprocess.run([sys.executable, "-Bu", HERE / "test_install.py",
                                 flag, state, *extra], cwd=game,
                                env={**os.environ, "HOME": str(game)},
                                capture_output=True, text=True, timeout=45)
        case.assertEqual(result.returncode, 0, state + result.stdout + result.stderr)
        print(f"{flag} {state}: {result.stdout.strip()}", flush=True)


def probe(state, windows=False, cinema=False):
    """Run the actual CIL in a dedicated Mono process, separate for each variant."""
    directory = Path.cwd() / install.MANAGED
    profile, _, mode = state.partition("/")
    base = IMAGES[profile]
    checksum = install.MENU_HASHES[base][install.MENU_MODES.index(mode)] if mode else base
    if windows:
        from profiles import WINDOWS
        action = next(k for k, h in install.TARGETS.items() if h == checksum)
        checksum = WINDOWS.hashes[action]
    patched = profile == "stage2" or profile in DESKTOP_STATES
    install.verify(directory / install.DLL, checksum)
    if install.digest(Path(MONO.name).read_bytes()) != MONO_HASH:
        raise ValueError("Unexpected Mono runtime")
    mono = c.CDLL(str(Path.cwd() / MONO.name), mode=c.RTLD_GLOBAL)
    ptr = c.c_void_p

    def api(name, result, *args):
        function = getattr(mono, "mono_" + name)
        function.argtypes = args
        function.restype = result
        if windows and name == "get_method":
            # The probe calls only late game methods and appended helpers.
            # Shift those lookups independently of the patcher's token mapping.
            def lookup(target, token, context):
                return function(target, token + (28 if target == image else 0), context)
            return lookup
        return function

    api("set_assemblies_path", None, c.c_char_p)(os.fsencode(directory))
    domain = api("jit_init_version", ptr, c.c_char_p, c.c_char_p)(b"test", b"v4.0.30319")
    if not domain:
        raise RuntimeError("Mono initialization failed")
    assembly = api("domain_assembly_open", ptr, ptr, c.c_char_p)(
        domain, os.fsencode(directory / install.DLL))
    if not assembly:
        raise RuntimeError("Failed to load the temporary assembly")
    image = api("assembly_get_image", ptr, ptr)(assembly)
    method = api("get_method", ptr, ptr, c.c_uint32, ptr)(image, 0x0600E14E, None)
    if not method or api("method_get_name", c.c_char_p, ptr)(method) != b"IsResolutionSupported":
        raise RuntimeError("Unexpected method token")
    invoke = api("runtime_invoke", ptr, ptr, ptr, ptr, ptr)
    unbox = api("object_unbox", ptr, ptr)
    modes = resolutions()
    accepted = 0
    for w, h in modes:
        width, height = c.c_int32(w), c.c_int32(h)
        args = (ptr * 2)(c.addressof(width), c.addressof(height))
        exception = ptr()
        result = invoke(method, None, args, c.byref(exception))
        if exception or not result:
            raise RuntimeError(f"Mono invocation failed for {w}x{h}")
        actual = bool(c.c_ubyte.from_address(unbox(result)).value)
        divisor = math.gcd(w, h) or 1
        ratio = (w // divisor, h // divisor)
        wanted = w >= 1280 and h >= 720 and (ratio in ROWS or (patched and ratio == (32, 9)))
        if actual != wanted:
            raise AssertionError(f"{w}x{h}: returned {actual}, expected {wanted}")
        accepted += actual
    print(f"{len(modes)} checked, {accepted} accepted")
    probe_display(api, domain, image, profile, None if cinema else mode)
    api("jit_cleanup", None, ptr)(domain)


def probe_display(api, domain, image, state, menu_mode):
    """Supply Unity's display inputs in the isolated test process, using real game CIL."""
    ptr, text, integer = c.c_void_p, c.c_char_p, c.c_int32
    mode = integer * 3  # UnityEngine.Resolution, width / height / refresh
    open_assembly = api("domain_assembly_open", ptr, ptr, text)
    core = open_assembly(domain, os.fsencode(Path.cwd() / install.MANAGED / "UnityEngine.CoreModule.dll"))
    core_image = api("assembly_get_image", ptr, ptr)(core)
    find_class = api("class_from_name", ptr, ptr, text, text)
    resolution = find_class(core_image, b"UnityEngine", b"Resolution")
    get_method = api("get_method", ptr, ptr, c.c_uint32, ptr)
    invoke = api("runtime_invoke", ptr, ptr, ptr, ptr, ptr)
    unbox = api("object_unbox", ptr, ptr)
    new_array = api("array_new", ptr, ptr, ptr, c.c_size_t)
    item = api("array_addr_with_size", ptr, ptr, integer, c.c_size_t)
    new_object = api("object_new", ptr, ptr, ptr)
    object_class = api("object_get_class", ptr, ptr)
    find_field = api("class_get_field_from_name", ptr, ptr, text)
    get_field = api("field_get_value", None, ptr, ptr, ptr)
    set_field = api("field_set_value", None, ptr, ptr, ptr)
    new_string = api("string_new", ptr, ptr, text)
    chars = api("string_chars", ptr, ptr)
    length = api("string_length", integer, ptr)
    pin = api("gchandle_new", c.c_uint32, ptr, integer)
    free = api("gchandle_free", None, c.c_uint32)
    handles = []

    def keep(obj):
        if not obj:
            raise RuntimeError("Missing Mono object")
        handles.append(pin(obj, 1))
        return obj

    def field(obj, name):
        result = find_field(object_class(obj), name)
        if not result:
            raise RuntimeError(f"Unknown field {name}")
        return result

    def read_list(obj, strings=False):
        count, array = integer(), ptr()
        get_field(obj, field(obj, b"_size"), c.byref(count))
        get_field(obj, field(obj, b"_items"), c.byref(array))
        if not strings:
            return [tuple(mode.from_address(item(array, 12, i))) for i in range(count.value)]
        result = []
        for i in range(count.value):
            s = ptr.from_address(item(array, c.sizeof(ptr), i)).value
            result.append(c.string_at(chars(s), length(s) * 2).decode("utf-16-le"))
        return result

    def call(token, obj=None, *arguments):
        method = get_method(image, 0x06000000 | token, None)
        if not method:
            raise RuntimeError(f"Missing MethodDef {token:x}")
        exc = ptr()
        args = (ptr * len(arguments))(*arguments) if arguments else None
        result = invoke(method, obj, args, c.byref(exc))
        if exc or not result:
            raise RuntimeError(f"MethodDef {token:x} failed")
        return keep(result)

    def value(*args):
        return tuple(mode.from_address(unbox(call(*args))))

    # Bind Unity's native calls only in this test process. Capture the argument
    # passed by Unity's bool-to-FullScreenMode overload, without opening a window.
    requests = []
    callbacks = {
        "Screen::get_resolutions": c.CFUNCTYPE(ptr)(lambda: raw),
        "Screen::get_currentResolution_Injected": c.CFUNCTYPE(None, ptr)(
            lambda dest: c.memmove(dest, mode(*desktop), 12)),
        "Screen::get_width": c.CFUNCTYPE(integer)(lambda: render[0]),
        "Screen::get_height": c.CFUNCTYPE(integer)(lambda: render[1]),
        "Screen::SetResolution": c.CFUNCTYPE(None, integer, integer, integer, integer)(
            lambda w, h, kind, hz: requests.append((w, h, kind, hz))),
        "Screen::set_fullScreen": c.CFUNCTYPE(None, integer)(lambda _: None),
        "SystemInfo::GetOperatingSystemFamily": c.CFUNCTYPE(integer)(lambda: 3),
        "PlayerPrefs::TrySetInt": c.CFUNCTYPE(integer, ptr, integer)(lambda *_: 1),
        "Cursor::get_lockState": c.CFUNCTYPE(integer)(lambda: 0),
        "Cursor::set_lockState": c.CFUNCTYPE(None, integer)(lambda _: None),
        "DebugLogHandler::Internal_Log": c.CFUNCTYPE(None, integer, integer, ptr, ptr)(lambda *_: None),
    }
    for name, callback in callbacks.items():
        api("add_internal_call", None, text, ptr)(b"UnityEngine." + name.encode(), callback)

    def instance(namespace, name):
        cls = find_class(image, namespace, name)
        if not cls:
            raise RuntimeError(f"Unknown class {name}")
        return keep(new_object(domain, cls))

    # Populate only the fields read by the dropdown and startup selectors.
    panel = instance(b"BattleTech.UI", b"VideoSettingsModule")
    settings = instance(b"BattleTech.Save", b"LocalUserSettings")
    toggle = instance(b"BattleTech.UI", b"HBSToggle")
    machine = instance(b"HBS.FSM", b"BasicMachine")
    button = instance(b"HBS.FSM", b"BasicState")
    game = instance(b"BattleTech", b"UnityGameInstance")
    for obj, name, ref in [(panel, b"playerSettings", settings),
                           (panel, b"unsuportedResToggle", toggle),
                           (toggle, b"buttonState", machine),
                           (machine, b"currentState", button)]:
        set_field(obj, field(obj, name), ref)

    def check(label, actual, expected):
        if actual != expected:
            raise AssertionError(f"{label} at {desktop}: {actual} != {expected}")

    def check_application(request, closest):
        requests.clear()
        monitor = integer(0)
        fullscreen = call(0x110A5, None, c.addressof(monitor), c.addressof(request), None)
        for _ in range(3):
            call(0x140DB, fullscreen)
        windowed = call(0x110A4, None, c.addressof(request))
        for _ in range(2):
            call(0x140D5, windowed)
        check("Unity requests", requests, [(*closest[:2], 1, desktop[2]),
                                           (*request[:2], 3, desktop[2])])

    base = [(800, 600, 60), (1280, 720, 60), (1920, 1080, 60),
            (2560, 1080, 60), (2560, 1440, 60), (3440, 1440, 60)]
    # Native Linux cache observed on DP-1 during Stage 3, in Unity's order.
    observed = [(w, h, 60) for w, h in (
        (720, 480), (768, 480), (800, 480), (854, 480), (960, 540), (1024, 576),
        (1024, 600), (960, 640), (1024, 640), (1136, 640), (1152, 720), (1280, 720),
        (1152, 768), (1280, 768), (1366, 768), (1280, 800), (1280, 864), (1440, 900),
        (1600, 900), (1440, 960), (1600, 1024), (1680, 1050), (1920, 1080), (2560, 1080),
        (2048, 1152), (1920, 1200), (2160, 1440), (2304, 1440), (2560, 1440), (3440, 1440),
    )]
    cases = [
        (observed, (5120, 1440, 144), True),
        ([r for r in observed if r[1] <= 1080], (3840, 1080, 120), True),
        (base, (5120, 1440, 144), True),
        (base[:4], (3840, 1080, 120), True),
        (base, (3440, 1440, 165), False),
        (base, (5120, 1439, 144), False),
        (base, (3840, 1600, 60), False),
        (base, (0, 0, 0), False),
        (base[:1], (1920, 540, 60), False),
        (base[:2], (1920, 1080, 75), True),
        (base[:3], (2560, 1440, 144), True),
        (base + [(5120, 1440, 60)], (5120, 1440, 144), False),
        (base + [base[-1]], (5120, 1440, 144), True),
        ([], (5120, 1440, 144), True),
    ]
    for modes, desktop, missing_valid in cases:
        raw = keep(new_array(domain, resolution, len(modes)))
        for i, row in enumerate(modes):
            c.memmove(item(raw, 12, i), mode(*row), 12)
        all_rows = list(dict.fromkeys(modes))
        ratios = ROWS | {(32, 9)} if state == "stage2" or state in DESKTOP_STATES else ROWS
        allowed = []
        for w, h, hz in all_rows:
            divisor = math.gcd(w, h)
            if w >= 1280 and h >= 720 and (w // divisor, h // divisor) in ratios:
                allowed.append((w, h, hz))
        expected = allowed if len(allowed) > 2 else all_rows.copy()
        if state in DESKTOP_STATES and missing_valid:
            expected.append(desktop)
            all_rows.append(desktop)
        supported = call(0xE152)
        check("managed modes", read_list(supported), expected)
        for enabled, rows in [(0, expected), (1, all_rows), (0, expected)]:
            set_field(button, field(button, b"idx"), c.byref(integer(enabled)))
            options = read_list(call(0x1110C, panel), strings=True)
            check(f"dropdown {enabled}", options, list(dict.fromkeys(f"{w}x{h}" for w, h, _ in rows)))
        if state in DESKTOP_STATES:
            saved = keep(new_string(domain, f"{desktop[0]}x{desktop[1]}".encode()))
            parsed = value(0xE17B, None, saved)
            check("saved request", parsed[:2], desktop[:2])
            blank = keep(new_string(domain, b""))
            valid = missing_valid or any(r[:2] == desktop[:2] for r in expected)
            check("blank selection", value(0xE17B, None, blank), desktop if valid else modes[-1])
            closest = min(expected, key=lambda r: math.dist(r[:2], desktop[:2]))
            request = mode(*parsed)
            check("fullscreen choice", value(0xE153, None, c.addressof(request)), closest)
            check_application(request, closest)
            for existing in expected:
                # Exercise a lower choice on a wide desktop, including its
                # original 60 Hz list row versus the desktop refresh request.
                check_application(mode(*existing), existing)
            for render in [desktop, (1920, 1080, 0), (3440, 1440, 0)]:
                wanted = render[:2] if any(r[:2] == render[:2] for r in expected) else max(
                    reversed(expected), key=lambda r: r[0])[:2]
                check("startup choice", value(0x768A, game, supported)[:2], wanted)
    def resize(width, height):
        nonlocal render
        render = width, height, 0

    probe_terrain(api, domain, image, core_image, state, keep, field, callbacks, resize, menu_mode)
    for handle in reversed(handles):
        free(handle)
    print(f"{len(cases)} display scenarios passed")


def probe_terrain(api, domain, image, core, state, keep, field, callbacks, resize, menu_mode):
    """Run stock Update and its real sky regeneration path with stand-in GPU resources."""
    ptr, text, integer = c.c_void_p, c.c_char_p, c.c_int32
    find = api("class_from_name", ptr, ptr, text, text)
    new = api("object_new", ptr, ptr, ptr)
    set_field = api("field_set_value", None, ptr, ptr, ptr)
    get_field = api("field_get_value", None, ptr, ptr, ptr)
    invoke = api("runtime_invoke", ptr, ptr, ptr, ptr, ptr)
    update = api("get_method", ptr, ptr, c.c_uint32, ptr)(image, 0x0600E4B9, None)
    terrain = keep(new(domain, find(image, b"BattleTech.Rendering", b"TerrainTextures")))
    sizes, allocated, events, bindings = {}, set(), [], []
    sky = b"terrainSkyVisibilty"  # Stock field spelling.

    def alive(obj):
        # Nonzero cached pointer makes Unity's overloaded null check pass.
        set_field(obj, field(obj, b"m_CachedPtr"), c.byref(ptr(1)))

    def attach(name, kind, size=None):
        obj = keep(new(domain, find(core, b"UnityEngine", kind)))
        alive(obj)
        set_field(terrain, field(terrain, name), obj)
        if size:
            sizes[obj] = list(size)
            allocated.add(obj)
        return obj

    def bind(name, result, args, func):
        cb = c.CFUNCTYPE(result, *args)(func)
        callbacks[name] = cb
        api("add_internal_call", None, text, ptr)(b"UnityEngine." + name.encode(), cb)

    def construct(obj):
        keep(obj)
        alive(obj)
        sizes[obj] = [0, 0]
        events.append(("new", obj))

    def create(obj):
        allocated.add(obj)
        events.append(("create", obj))
        return 1

    def property_id(name):
        data = api("string_chars", ptr, ptr)(name)
        count = api("string_length", integer, ptr)(name)
        return {"_BT_TerrainSky": 1, "_NormalTex": 2}.get(
            c.string_at(data, 2 * count).decode("utf-16-le"), 3)

    bind("SystemInfo::GetGraphicsDeviceType", integer, [], lambda: 17)  # OpenGLCore
    bind("SystemInfo::HasRenderTextureNative", integer, [integer], lambda fmt: 1)
    bind("QualitySettings::get_activeColorSpace", integer, [], lambda: 1)
    bind("MaterialPropertyBlock::CreateImpl", ptr, [], lambda: None)
    bind("MaterialPropertyBlock::DestroyImpl", None, [ptr], lambda _: None)
    shaders = {}
    bind("Shader::Find", ptr, [ptr], lambda name: shaders.get("blur"))
    bind("Shader::PropertyToID", integer, [ptr], property_id)
    bind("Shader::EnableKeyword", None, [ptr], lambda _: None)
    bind("Shader::SetGlobalVectorImpl_Injected", None, [integer, ptr], lambda *_: None)
    bind("Shader::SetGlobalTextureImpl", None, [integer, ptr],
         lambda slot, obj: bindings.append(obj) if slot == 1 else None)
    bind("Object::SetName", None, [ptr, ptr], lambda *_: None)
    flags = {}
    bind("Object::set_hideFlags", None, [ptr, integer], flags.__setitem__)
    bind("Object::get_hideFlags", integer, [ptr], lambda obj: flags.get(obj, 0))
    for setter in ("Texture::set_filterMode", "Texture::set_wrapMode", "Texture::set_anisoLevel"):
        bind(setter, None, [ptr, integer], lambda *_: None)

    def destroy(obj, _):
        allocated.discard(obj)
        events.append(("destroy", obj))

    bind("Object::DestroyImmediate", None, [ptr, integer], destroy)
    bind("RenderTexture::Internal_Create", None, [ptr], construct)
    bind("RenderTexture::IsCreated", integer, [ptr], lambda obj: int(obj in allocated))
    bind("RenderTexture::Create", integer, [ptr], create)
    for index, dimension in enumerate(("width", "height")):
        bind("RenderTexture::get_" + dimension, integer, [ptr],
             lambda obj, i=index: sizes[obj][i])
        bind("RenderTexture::set_" + dimension, None, [ptr, integer],
             lambda obj, value, i=index: sizes[obj].__setitem__(i, value))
    for setter in ("set_depth", "set_format", "SetSRGBReadWrite", "set_useMipMap",
                   "set_autoGenerateMips"):
        bind("RenderTexture::" + setter, None, [ptr, integer], lambda *_: None)
    bind("Material::CreateWithShader", None, [ptr, ptr], lambda obj, _: alive(keep(obj)))
    bind("Material::SetFloatImpl", None, [ptr, integer, c.c_float],
         lambda _, key, value: events.append(("radius", value)))
    bind("Material::SetColorImpl_Injected", None, [ptr, integer, ptr],
         lambda _, key, v: events.append(("axis", tuple((c.c_float * 2).from_address(v)))))
    bind("Material::SetTextureImpl", None, [ptr, integer, ptr],
         lambda *args: events.append(("normal", *args)))
    bind("Graphics::Internal_GetMaxDrawMeshInstanceCount", integer, [], lambda: 1023)
    bind("Graphics::Internal_BlitMaterial", None, [ptr, ptr, ptr, integer, integer],
         lambda *args: events.append(("blit", *args)))
    bind("RenderTexture::GenerateMips", None, [ptr], lambda obj: events.append(("mips", obj)))

    # Other targets stay healthy so the real Update can run without a camera or GPU.
    attach(b"terrainCameraGO", b"GameObject")
    material = attach(b"_skyVisibilityMaterial", b"Material")
    height = attach(b"terrainHeight", b"Texture2D")
    normal = attach(b"terrainNormalTex", b"Texture2D")
    for name in (b"terrainAlbedo", b"terrainNormal", b"terrainFlow", b"terrainRadiance",
                 b"terrainRadianceDir"):
        side = 2048 if name in (b"terrainAlbedo", b"terrainNormal") else 128
        attach(name, b"RenderTexture", (side, side))
    set_field(terrain, field(terrain, b"skySize"), c.byref(integer(512)))

    def frame(old, should_build):
        events.clear()
        bindings.clear()
        exc, result = ptr(), ptr()
        invoke(update, terrain, None, c.byref(exc))
        if exc:
            message = api("object_to_string", ptr, ptr, ptr)(exc, None)
            data = api("string_chars", ptr, ptr)(message)
            count = api("string_length", integer, ptr)(message)
            raise RuntimeError(c.string_at(data, 2 * count).decode("utf-16-le"))
        get_field(terrain, field(terrain, sky), c.byref(result))
        obj = result.value
        expected = []
        if should_build:
            if obj == old or obj not in allocated or sizes[obj] != [512, 512]:
                raise AssertionError("Expected new allocated 512x512 sky texture")
            expected = [("destroy", old), ("new", obj), ("create", obj),
                        ("normal", material, 2, normal), ("blit", height, obj, material, 0, 1),
                        ("mips", obj)]
        elif obj != old:
            raise AssertionError("Unexpected texture replacement")
        if events != expected or bindings != [obj]:
            raise AssertionError(f"Bad recovery sequence: {events}, {bindings}, wanted {expected}")
        return obj

    obj = frame(None, True)
    obj = frame(obj, False)
    fixed = state in ("terrain", "both", "terrain-cinema", "all")
    for _ in range(2):
        allocated.discard(obj)  # Simulate Unity releasing the surface during resize.
        obj = frame(obj, fixed)
        obj = frame(obj, False)
    allocated.add(obj)
    for mismatch in ([256, 512], [512, 256]):
        sizes[obj] = mismatch
        obj = frame(obj, True)
    set_field(terrain, field(terrain, b"skyConstantUpdate"), c.byref(c.c_ubyte(1)))
    frame(obj, True)
    print("9 terrain frames passed, recovery", "enabled" if fixed else "stock")
    if menu_mode:
        probe_menu(api, domain, image, core, keep, field, bind, alive, allocated, sizes,
                   resize, events, shaders, menu_mode)
    elif state in CINEMA_STATES:
        probe_cinematics(api, domain, image, core, keep, field, callbacks, bind, alive,
                         allocated, sizes, resize, events)


def probe_cinematics(api, domain, image, core, keep, field, callbacks, bind, alive,
                     allocated, sizes, resize, events):
    """Invoke the patched getter and teardown, using in-process UI stand-ins."""
    ptr, text, integer = c.c_void_p, c.c_char_p, c.c_int32
    find = api("class_from_name", ptr, ptr, text, text)
    new = api("object_new", ptr, ptr, ptr)
    set_field = api("field_set_value", None, ptr, ptr, ptr)
    get_field = api("field_get_value", None, ptr, ptr, ptr)
    new_string = api("string_new", ptr, ptr, text)
    method = api("get_method", ptr, ptr, c.c_uint32, ptr)
    invoke = api("runtime_invoke", ptr, ptr, ptr, ptr, ptr)
    ui_path = Path.cwd() / install.MANAGED / "UnityEngine.UI.dll"
    ui = api("assembly_get_image", ptr, ptr)(
        api("domain_assembly_open", ptr, ptr, text)(domain, os.fsencode(ui_path)))

    def obj(assembly, namespace, kind):
        cls = find(assembly, namespace, kind)
        if not cls:
            raise RuntimeError(f"Unknown test class {kind}")
        instance = keep(new(domain, cls))
        alive(instance)
        return instance

    def read(instance, name, kind=ptr):
        value = kind()
        get_field(instance, field(instance, name), c.byref(value))
        return value

    player = obj(image, b"BattleTech.BinkMedia", b"BinkMediaPlayer")
    raw = obj(ui, b"UnityEngine.UI", b"RawImage")
    background = obj(ui, b"UnityEngine.UI", b"Image")
    rect = obj(core, b"UnityEngine", b"RectTransform")
    parent = obj(core, b"UnityEngine", b"RectTransform")
    container = obj(core, b"UnityEngine", b"GameObject")
    set_field(raw, field(raw, b"m_RectTransform"), rect)
    set_field(player, field(player, b"mediaImage"), raw)
    anchors, writes, added, closed = {}, [], [], []
    vec = c.c_float * 2

    def set_anchor(name, target, value):
        writes.append(target)
        anchors[name] = tuple(vec.from_address(value))

    def add(target, _):
        added.append(target)
        return background

    bind("Behaviour::get_isActiveAndEnabled", integer, [ptr], lambda _: 0)
    bind("Application::get_streamingAssetsPath", ptr, [], lambda: None)
    bind("Component::get_gameObject", ptr, [ptr], lambda t: container if t == parent else None)
    bind("Transform::GetParent", ptr, [ptr], lambda t: parent if t == rect else None)
    bind("GameObject::GetComponent", ptr, [ptr, ptr], lambda *_: background if added else None)
    bind("GameObject::Internal_AddComponentWithType", ptr, [ptr, ptr], add)
    bind("RectTransform::set_anchorMin_Injected", None, [ptr, ptr],
         lambda t, v: set_anchor("min", t, v))
    bind("RectTransform::set_anchorMax_Injected", None, [ptr, ptr],
         lambda t, v: set_anchor("max", t, v))
    bind("RectTransform::get_anchorMin_Injected", None, [ptr, ptr],
         lambda _, v: c.memmove(v, vec(*anchors["min"]), 8))
    # Resolve Bink.Close to a test callback without loading the native player.
    callbacks["close"] = c.CFUNCTYPE(None, ptr)(closed.append)
    callbacks["open_lib"] = c.CFUNCTYPE(ptr, text, integer, ptr, ptr)(
        lambda name, *_: 1 if name and b"BinkPlugin" in name else None)
    callbacks["symbol"] = c.CFUNCTYPE(ptr, ptr, text, ptr, ptr)(
        lambda lib, name, *_: c.cast(callbacks["close"], ptr).value if name == b"BinkPluginClose" else None)
    api("dl_fallback_register", ptr, ptr, ptr, ptr, ptr)(
        callbacks["open_lib"], callbacks["symbol"], None, None)

    def call(token):
        exc = ptr()
        value = invoke(method(image, 0x06000000 | token, None), player, None, c.byref(exc))
        if exc:
            message = api("object_to_string", ptr, ptr, ptr)(exc, None)
            data = api("string_chars", ptr, ptr)(message)
            count = api("string_length", integer, ptr)(message)
            raise RuntimeError(c.string_at(data, 2 * count).decode("utf-16-le"))
        return value

    def check(actual, expected):
        if actual != expected:
            raise AssertionError(f"{path} at {viewport}: {actual} != {expected}")

    def check_rect(trim, margins):
        uv = read(raw, b"m_UVRect", c.c_float * 4)
        values = (*uv, *anchors["min"], *anchors["max"])
        x, y = margins
        expected = (0, trim / 1080, 1, (1080 - 2*trim) / 1080, x, y, 1-x, 1-y)
        if not all(abs(a - b) < 1e-6 for a, b in zip(values, expected)):
            raise AssertionError(f"{path} at {viewport}: {values} != {expected}")

    verified = ("0-opening 1A-prologue 1A-setting 1B-betrayal 1C-coup 3-argo 4A-mastiff "
                "4B-revolution 5-newgrange 6A-ambush 6B-armory 6C-ruin 7-capture 7-hostage "
                "8-crash 9-finale").split()
    cases = [("Video/" + stem + ".bk2", 1920, 1080, 130) for stem in verified]
    cases += [("Video/unknown.bk2", 1920, 1080, 0), ("Video/0-opening.bk2", 1920, 800, 0),
              ("Video/placeholder.bk2", 640, 480, 0), ("Video/other.bk2", 640, 480, 0),
              ("Video/0-openinx.bk2", 1920, 1080, 0), ("Video/other.bk2", 1080, 1920, 0)]
    screens = [(5120, 1440), (1920, 1080), (2560, 1080), (3440, 1440), (3840, 1080),
               (1280, 1024), (1920, 820), (1080, 1920), (5120, 1440)]
    for path, width, height, trim in cases:
        placeholder = path == "Video/placeholder.bk2"
        viewport = screens[0]
        resize(*viewport)
        # Exercise Play with a pre-existing, same-size target. Stop it at
        # Path.Combine(null, ...) before any file access or native Bink.Open.
        writes.clear()
        stale = call(0x12260)
        allocated.add(stale)
        check(writes, [])
        events.clear()
        arg = keep(new_string(domain, (Path(path).stem + ".mp4").encode()))
        exc, culture = ptr(), integer(0)
        invoke(method(image, 0x06012265, None), player, (ptr * 2)(arg, c.addressof(culture)),
               c.byref(exc))
        if not exc:
            raise AssertionError("Play did not stop at the simulated null assets path")
        cls = api("object_get_class", ptr, ptr)(exc)
        check(api("class_get_name", text, ptr)(cls), b"ArgumentNullException")
        check(events, [("destroy", stale)])
        check(read(player, b"mediaTexture").value, None)
        set_field(player, field(player, b"bink"), c.byref(ptr(1)))
        for name, value in ((b"binkw", width), (b"binkh", height)):
            set_field(player, field(player, name), c.byref(c.c_float(value)))
        for viewport in screens:
            resize(*viewport)
            writes.clear()
            set_field(player, field(player, b"our_cached_native_target_texture"), c.byref(ptr(123)))
            texture = call(0x12260)
            check(sizes[texture], list(viewport))
            check(read(player, b"our_cached_native_target_texture").value, None)
            check(read(raw, b"m_Texture").value, texture)
            check(added, [] if placeholder else [container])
            if not placeholder:
                check(tuple(read(background, b"m_Color", c.c_float * 4)), (0, 0, 0, 1))
                check(read(background, b"m_RaycastTarget", c.c_ubyte).value, 0)
            check(writes, [rect, rect])
            vw, vh = viewport
            sh = height - 2 * trim
            scale = min(vw / width, vh / sh)
            margins = ((vw - width*scale)/(2*vw), (vh - sh*scale)/(2*vh))
            check_rect(trim, (0, 0) if placeholder else margins)
            allocated.add(texture)  # Bink.Update calls Create before its next getter call.
            writes.clear()
            check(call(0x12260), texture)
            check(writes, [])
        allocated.remove(texture)
        replacement = call(0x12260)
        check(replacement != texture, True)
        check(added, [] if placeholder else [container])
        check_rect(trim, (0, 0) if placeholder else margins)
        closed.clear()
        events.clear()
        set_field(player, field(player, b"our_cached_native_target_texture"), c.byref(ptr(123)))
        call(0x12272)
        check(closed, [1])
        check(events, [("destroy", replacement)] + ([] if placeholder else [("destroy", background)]))
        added.clear()
        check(read(player, b"bink").value, None)
        check(read(player, b"our_cached_native_target_texture").value, None)
        check(read(player, b"mediaTexture").value, None)
        check(read(raw, b"m_Texture").value, None)
        check_rect(0, (0, 0))
    print(f"{len(cases)} video cases x {len(screens)} viewports passed")


class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        game = os.environ.get("BT_GAME_DIR")
        cls.source = Path(game) if game else install.discover_game()
        managed = cls.source / install.MANAGED
        current, _ = install.read_file(managed / install.DLL)
        checksum = install.digest(current)
        if checksum in install.STATES and checksum != install.STOCK_HASH:
            cls.stock = install.verify(managed / install.BACKUP, install.STOCK_HASH)
        else:
            cls.stock = install.verify(managed / install.DLL, install.STOCK_HASH)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name) / "Test game"
        self.directory = self.game / install.MANAGED
        self.directory.mkdir(parents=True)
        self.live = self.directory / install.DLL
        self.live.write_bytes(self.stock)
        self.live.chmod(0o751)
        self.backup = self.directory / install.BACKUP

    def command(self, action, success=True):
        result = subprocess.run([sys.executable, "-B", HERE / "install.py", action, self.game],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout + result.stderr)
        if not success:
            self.assertIn("Error:", result.stderr)
        self.assertFalse(list(self.directory.glob(".uwf-bt-*")))
        return result.stdout if success else result.stderr

    def test_mono_display_terrain_and_cinematics(self):
        shutil.copyfile(self.source / MONO, self.game / MONO.name)
        for entry in (HERE / "MANAGED.SHA256SUMS").read_text().splitlines():
            checksum, name = entry.split("  ", 1)
            if name != install.DLL:
                shutil.copyfile(self.source / install.MANAGED / name, self.directory / name)
            self.assertEqual(install.digest((self.directory / name).read_bytes()), checksum)
        run_probes(self, self.game, "stock")
        self.backup.write_bytes(self.stock)
        self.live.write_bytes(install.build_stage2(self.stock))
        run_probes(self, self.game, "stage2")
        states = ("stock", "patched", "terrain", "both", "cinema", "wide-cinema",
                  "terrain-cinema", "all")
        for action, (mask, mode) in install.OPTIONS.items():
            if action != "restore":
                self.command("install-ultrawide" if action == "install" else action)
                run_probes(self, self.game, states[mask] + ("/" + mode if mode else ""))
        self.command("restore")
        run_probes(self, self.game, "stock")

    def test_round_trip(self):
        self.command("status")
        self.assertFalse(self.backup.exists())
        self.command("install-ultrawide")
        patched = install.verify(self.live, install.PATCHED_HASH)
        stage2 = install.build_stage2(self.stock)
        # Allow only .text VirtualSize, two MethodDef RVAs, the dropdown's
        # code size and body, and the relocated bodies in .text padding.
        compare = bytearray(patched)
        for start, end in [(0x180, 0x184), (0x6C4388, 0x6C438C), (0x6C466A, 0x6C466E),
                           (0x4842A4, 0x4842A8), (0x4842AC, 0x484374), (0xCF84A0, 0xCF8600)]:
            compare[start:end] = stage2[start:end]
        self.assertEqual(compare, stage2)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertEqual(self.live.stat().st_mode & 0o777, 0o751)
        ids = self.live.stat().st_ino, self.backup.stat().st_ino
        self.command("install-ultrawide")
        self.assertEqual(ids, (self.live.stat().st_ino, self.backup.stat().st_ino))
        self.command("uninstall")
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.live.stat().st_mode & 0o777, 0o751)
        self.command("restore")
        self.command("install-ultrawide")
        self.assertEqual(self.live.read_bytes(), patched)
        self.assertEqual(self.backup.stat().st_ino, ids[1])
        self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_stage2_upgrade_and_restore(self):
        stage2 = install.build_stage2(self.stock)
        self.live.write_bytes(stage2)
        self.command("install-ultrawide", False)
        self.assertEqual(self.live.read_bytes(), stage2)
        self.backup.write_bytes(stage2)
        self.command("install-ultrawide", False)
        self.assertEqual(self.live.read_bytes(), stage2)
        self.backup.write_bytes(self.stock)
        identity = self.backup.stat()
        self.assertIn("Stage 2", self.command("status"))
        self.command("install-ultrawide")
        self.assertIn("Stage 4", self.command("status"))
        self.assertEqual(self.live.read_bytes(), install.build_image(self.stock))
        live_id = self.live.stat().st_ino
        self.command("install-ultrawide")
        self.assertEqual(self.live.stat().st_ino, live_id)
        self.command("restore")
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertEqual(self.backup.stat().st_ino, identity.st_ino)
        self.assertEqual(self.backup.stat().st_mtime_ns, identity.st_mtime_ns)

    def test_terrain_scope(self):
        # Verify the stock MethodDef location independently of the patch offsets.
        def code_start(row):
            entry = 0x5C6BD6 + (row - 1) * 18
            rva = struct.unpack_from("<I", self.stock, entry)[0]
            return rva - 0x1E00 + 12  # verified .text mapping, fat header

        sky = code_start(0xE4B2)
        update = code_start(0xE4B9)
        # Unconditional Update tail: flow, sky, global textures, return.
        self.assertEqual(self.stock[update + 0x89:update + 0x9D], bytes.fromhex(
            "02 28 a8 e4 00 06 26 02 28 b2 e4 00 06 02 28 ae e4 00 06 2a"))
        for base, target in [(self.stock, install.TERRAIN_HASH),
                             (install.build_image(self.stock), install.BOTH_HASH)]:
            result = install.build_image(self.stock, target)
            self.assertEqual(install.digest(result), target)
            self.assertEqual(result[:sky + 6], base[:sky + 6])
            # Every byte from get_height onwards, including regeneration and
            # the entire metadata table, must be identical to the chosen base.
            self.assertEqual(result[sky + 0x27:], base[sky + 0x27:])
            self.assertEqual(result[sky + 0x10:sky + 0x18],
                             bytes.fromhex("06 6f ea 01 00 0a 2c 27"))

    def test_cinematic_scope(self):
        # Independently locate the three Bink MethodDef RVAs, then undo only
        # their relocation and the PE extension. Everything else must match.
        for target, base_hash in install.CINEMA_BASES.items():
            base = (self.stock if base_hash == install.STOCK_HASH
                    else install.build_image(self.stock, base_hash))
            result = install.build_image(self.stock, target)
            self.assertEqual(install.digest(result), target)
            self.assertEqual(len(result), len(base) + 0x1C00)
            for row in (0x12260, 0x12265, 0x12272):
                entry = 0x5C6BD6 + (row - 1) * 18
                offset = struct.unpack_from("<I", result, entry)[0] - 0x1E00
                self.assertEqual(offset % 4, 0)
                self.assertGreaterEqual(offset, 0xCF8600)
                end = offset + 12 + struct.unpack_from("<I", result, offset + 4)[0]
                self.assertLessEqual(end, 0xCFA200)
                if row == 0x12265:
                    self.assertEqual(result[end - 539:end], base[0x4D6204:0x4D6204 + 539])
                result[entry:entry + 4] = base[entry:entry + 4]
            del result[0xCF8600:0xCFA200]
            for pos in (0x9C, 0x180, 0x188, 0x1B4, 0x1DC):
                result[pos:pos + 4] = base[pos:pos + 4]
            self.assertEqual(install.digest(result), base_hash)

    def test_menu_scope(self):
        # Compare every original MethodDef and its original code. Only four
        # menu methods may point into the inserted region. Relocated bodies
        # from Stages 4 and 6 move with the .text tail and retain their bytes.
        original = install.build_image(self.stock, install.ALL_HASH)
        read = menu_image.word
        for variant in install.MENU_HASHES[install.ALL_HASH]:
            result = install.build_image(self.stock, variant)
            self.assertEqual(len(result), len(original) + 8192)
            self.assertEqual(result[0x250:0x517BB4], original[0x250:0x517BB4])
            self.assertEqual(result[0xCE93D8:0xCFC200], original[0xCE73D8:0xCFA200])
            old_start = 0x5C6BD6
            extra_types = read(result, 0x517BB4 + 0x6C + 32) - 8561
            self.assertEqual(extra_types, 2 if variant == install.TARGETS["install-all-blur"] else 1)
            start = old_start + extra_types * 20 + 10 * (read(result, 0x517BB4 + 0x6C + 36) - 53472)
            end = start + 83071 * 18
            rows = result[start:end]
            changes = set()
            for entry in range(0, len(rows), 18):
                old = read(original, old_start + entry)
                new = read(rows, entry)
                if new != old + (8192 if old >= 0xCE9004 else 0):
                    changes.add(entry // 18 + 1)
                    self.assertTrue(0xCEA004 <= new < 0xCEB004)
                struct.pack_into("<I", rows, entry, old)
            self.assertEqual(changes, {0x10BDE, 0x10BCA, 0xE3E3, 0xE3E5})
            self.assertEqual(install.digest(rows), install.digest(original[old_start:0x733CC4]))
            # Embedded version resource, CLR entry point, imports and relocation.
            resource = read(result, 0x1B4)
            self.assertEqual(read(result, resource + 0x48), read(result, 0x108) + 0x58)
            self.assertEqual(read(result, 0x200), read(result, 0x100) + 52)
            self.assertEqual(read(result, read(result, 0x1DC)), read(result, 0xA8) & ~4095)

    def test_menu_profiles(self):
        self.command("install-all")
        backup = self.backup.stat()
        checks = 0
        for action, digest in install.TARGETS.items():
            if digest not in install.MENU_PROFILES:
                continue
            self.command(action)
            identity = self.live.stat()
            self.assertIn(digest, self.command("status"))
            self.command(action)
            self.assertEqual(self.live.stat().st_ino, identity.st_ino)
            self.assertEqual(self.live.stat().st_mtime_ns, identity.st_mtime_ns)
            self.assertEqual(self.live.stat().st_mode & 0o777, 0o751)
            self.assertEqual(self.backup.stat().st_ino, backup.st_ino)
            self.assertEqual(self.backup.stat().st_mtime_ns, backup.st_mtime_ns)
            checks += 1
        self.assertEqual(checks, 24)
        self.command("install-all")
        self.assertEqual(self.live.read_bytes(), install.build_image(self.stock, install.ALL_HASH))
        self.command("install-all-blur")
        self.command("restore")
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_blur_upgrade_and_rollback(self):
        self.command("install-all-blur-original")
        previous = self.live.read_bytes()
        self.assertEqual(install.digest(previous),
                         "c65955169feca00224af22ac57192e1668391db4d64f72118fc14c3c229a4f95")
        backup = self.backup.stat()
        self.command("install-all-blur")
        refined = self.live.read_bytes()
        self.assertNotEqual(install.digest(refined), install.digest(previous))
        # Compare actual filtering, frame dispatch and teardown CIL between
        # the two full configurations, independent of method relocation.
        def body(data, row):
            tables = 0x517BB4 + 0x6C
            methods = (0x5C6BD6 + 20 * (menu_image.word(data, tables + 32) - 8561)
                       + 10 * (menu_image.word(data, tables + 36) - 53472))
            offset = menu_image.word(data, methods + (83071 + row) * 18) - 0x1E00
            size = menu_image.word(data, offset + 4)
            return data[offset + 12:offset + 12 + size]

        for row in (0, 1, 2, 5, 6, 7, 8):
            self.assertEqual(body(previous, row), body(refined, row))
        self.command("install-all-blur-original")
        self.assertEqual(self.live.read_bytes(), previous)
        self.command("install-all-fit")
        self.assertEqual(install.digest(self.live.read_bytes()),
                         "9eb6d6ff390ecb139fe14bb240f98c2605f312b1da58647e78e2eb3afc91abee")
        self.command("install-all-blur")
        self.assertEqual(self.live.read_bytes(), refined)
        self.command("restore")
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertEqual(self.backup.stat().st_ino, backup.st_ino)
        self.assertEqual(self.backup.stat().st_mtime_ns, backup.st_mtime_ns)

    def test_menu_guards(self):
        self.command("install-all-blur")
        live = self.live.read_bytes()
        self.backup.unlink()
        self.command("install-all-fit", False)
        self.backup.write_bytes(live)
        self.command("restore", False)
        self.assertEqual(self.live.read_bytes(), live)
        self.backup.write_bytes(self.stock)
        for offset in (0xCE8210, 0xCE9204, -1):
            unknown = bytearray(live)
            unknown[offset] ^= 1
            self.live.write_bytes(unknown)
            for action in ("install-all-fit", "install-all-blur", "install-all", "restore", "status"):
                self.command(action, False)
            self.assertEqual(self.live.read_bytes(), unknown)
            self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_select_and_restore_profiles(self):
        self.command("install-all")
        original_backup = self.backup.stat()
        for action in ("install-both", "install-all", "install", "install-ultrawide-cinematics",
                       "install-terrain", "install-terrain-cinematics", "restore",
                       "install-cinematics", "install-all", "uninstall"):
            self.command(action)
            expected = install.RECOMMENDED if action == "install" else action
            self.assertEqual(install.digest(self.live.read_bytes()), install.TARGETS[expected])
            first = self.live.stat()
            self.command(action)
            self.assertEqual(self.live.stat().st_ino, first.st_ino)
            self.assertEqual(self.live.stat().st_mtime_ns, first.st_mtime_ns)
            self.assertEqual(self.live.stat().st_mode & 0o777, 0o751)
            self.assertEqual(self.backup.stat().st_ino, original_backup.st_ino)
            self.assertEqual(self.backup.stat().st_mtime_ns, original_backup.st_mtime_ns)
            self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertEqual(self.live.read_bytes(), self.stock)

    def test_stage2_to_all(self):
        self.live.write_bytes(install.build_stage2(self.stock))
        self.backup.write_bytes(self.stock)
        identity = self.backup.stat()
        self.command("install-all")
        self.assertEqual(install.digest(self.live.read_bytes()), install.ALL_HASH)
        self.command("restore")
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.backup.stat().st_ino, identity.st_ino)
        self.assertEqual(self.backup.stat().st_mtime_ns, identity.st_mtime_ns)

    def test_upgrade_guards(self):
        for target in (install.PATCHED_HASH, install.TERRAIN_HASH, install.BOTH_HASH,
                       *install.CINEMA_BASES):
            current = install.build_image(self.stock, target)
            self.live.write_bytes(current)
            for action in ("install-both", "install", "install-terrain", "install-all", "restore"):
                self.command(action, False)
            self.assertFalse(self.backup.exists())
            self.backup.write_bytes(current)
            self.command("install-both", False)
            self.command("install-all", False)
            self.command("restore", False)
            self.assertEqual(self.backup.read_bytes(), current)
            self.assertEqual(self.live.read_bytes(), current)
            self.backup.unlink()

    def test_damaged_cinematic_code(self):
        self.backup.write_bytes(self.stock)
        for target in install.CINEMA_BASES:
            damaged = install.build_image(self.stock, target)
            damaged[0xCF8600 + 100] ^= 1
            self.live.write_bytes(damaged)
            for action in ("status", "install-all", "install-both", "restore"):
                self.command(action, False)
            self.assertEqual(self.live.read_bytes(), damaged)
            self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_unknown_assembly(self):
        for original in (self.stock, install.build_stage2(self.stock), install.build_image(self.stock),
                         install.build_image(self.stock, install.TERRAIN_HASH),
                         install.build_image(self.stock, install.BOTH_HASH)):
            damaged = bytearray(original)
            damaged[-1] ^= 1
            self.live.write_bytes(damaged)
            for action in ("install", "install-both", "install-terrain", "restore", "status"):
                self.command(action, False)
                self.assertEqual(self.live.read_bytes(), damaged)
                self.assertFalse(self.backup.exists())
        self.live.write_bytes(self.stock[:-1])
        self.command("install", False)
        self.assertFalse(self.backup.exists())

    def test_backup_guards(self):
        self.command("install")
        patched = self.live.read_bytes()
        self.backup.unlink()
        for action in ("install", "uninstall"):
            self.assertIn("verify game files in Steam", self.command(action, False))
            self.assertEqual(self.live.read_bytes(), patched)
        self.backup.write_bytes(patched)
        for action in ("status", "install", "restore"):
            self.assertIn("Patched DLL", self.command(action, False))
            self.assertEqual(self.live.read_bytes(), patched)
        self.live.write_bytes(self.stock)
        self.assertIn("DLL is stock", self.command("install", False))
        self.assertEqual(self.backup.read_bytes(), patched)
        self.assertEqual(self.live.read_bytes(), self.stock)

    def test_refuse_restore_over_unknown_update(self):
        self.command("install")
        update = bytearray(self.live.read_bytes())
        update[install.CODE + 27] ^= 1
        self.live.write_bytes(update)
        for action in ("restore", "install"):
            self.command(action, False)
            self.assertEqual(self.live.read_bytes(), update)
            self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_symlink_refusal(self):
        self.backup.symlink_to(self.live)
        self.command("install", False)
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.backup.unlink()
        self.live.rename(self.backup)
        self.live.symlink_to(self.backup)
        self.command("install", False)
        self.assertTrue(self.live.is_symlink())
        self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_change_during_staging(self):
        def change():
            if self.backup.exists():
                self.live.write_bytes(b"unexpected update")

        with patch.object(install, "check_game_closed", side_effect=change):
            with self.assertRaises(ValueError):
                install.run(self.game, "install")
        self.assertEqual(self.live.read_bytes(), b"unexpected update")
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertFalse(list(self.directory.glob(".uwf-bt-*")))


if __name__ == "__main__":
    if sys.argv[1:2] in (["--probe"], ["--probe-windows"]):
        probe(sys.argv[2], windows=sys.argv[1] == "--probe-windows", cinema="--cinema" in sys.argv)
    else:
        unittest.main()
