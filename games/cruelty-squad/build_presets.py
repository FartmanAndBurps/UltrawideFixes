"""Build the 32:9 display and settings supplemental pack from a local Steam build 13357464 PCK."""

import argparse
import hashlib
from pathlib import Path
import struct
import sys

if sys.platform == "win32":
    from windows_support import open_regular
else:
    def open_regular(path):
        return path.open("rb")

STOCK_HASH = "3362b4eb6ef7ce767a0a2572d29f526e8816f9d5bf1b80648e252109a2a43d5b"
MENU_PATH = b"res://Menu_Test.gdc"
HUD_PATH = b"res://Scripts/UI.gdc"
GLOBAL_SCENE = b"res://Entities/Game_Manager.tscn"
BORDER_SHADER = b"res://uwf_border.shader"
STOCK_RESOURCES = {MENU_PATH, HUD_PATH, GLOBAL_SCENE}


def read_resources(pack):
    resources = {}
    with open_regular(pack) as source, open_regular(pack) as data_source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
        if digest.hexdigest() != STOCK_HASH:
            raise ValueError("Expected the stock PCK from Steam build 13357464")
        source.seek(84)
        (count,) = struct.unpack("<I", source.read(4))
        for _ in range(count):
            (length,) = struct.unpack("<I", source.read(4))
            path = source.read(length).rstrip(b"\0")
            offset, size, digest = struct.unpack("<QQ16s", source.read(32))
            if path in STOCK_RESOURCES:
                data_source.seek(offset)
                data = data_source.read(size)
                if hashlib.md5(data).digest() != digest:
                    raise ValueError(f"Stock resource checksum failed for {path!r}")
                resources[path] = data
    if resources.keys() != STOCK_RESOURCES:
        raise ValueError("Expected the stock menu, HUD and Global resources")
    return resources


def read_tokens(script, token_offset):
    token_starts = []
    tokens = []
    cursor = token_offset
    while cursor < len(script):
        token_starts.append(cursor)
        if script[cursor] & 0x80:
            tokens.append(struct.unpack_from("<I", script, cursor)[0] & ~0x80)
            cursor += 4
        else:
            tokens.append(script[cursor])
            cursor += 1

    return tokens, token_starts


def encode_identifiers(*names):
    data = bytearray()
    for name in names:
        value = name.encode() + b"\0"
        value += b"\0" * (-len(value) % 4)
        data.extend(struct.pack("<I", len(value)))
        data.extend(char ^ 0xB6 for char in value)
    return bytes(data)


def patch_menu(menu, omitted_display_fixes):
    magic, version, identifiers, constants, lines, token_count = struct.unpack_from("<4s5I", menu)
    # Build-specific offsets and constant indexes, guarded by the stock PCK hash.
    line_offset = 23248
    insertion_index = 967
    if (magic, version, lines, token_count) != (b"GDSC", 13, 1557, 14050):
        raise ValueError("Unexpected menu bytecode header")

    token_offset = line_offset + lines * 8
    tokens, token_starts = read_tokens(menu, token_offset)

    # TK_BUILT_IN_TYPE Vector2, parentheses, constants and comma tokens.
    vector = [5 << 8 | 4, 80, 55 << 8 | 2, 82, 55 << 8 | 2, 81]
    if len(tokens) != token_count or tokens[insertion_index - 6:insertion_index + 1] != vector + [77]:
        raise ValueError("Expected the final 1080x1080 preset and array terminator")

    new_tokens = []
    # Existing constants 65, 62 and 55 hold 1440, 3840 and 1080 respectively.
    for width, height in ((constants, 65), (62, 55)):
        new_tokens.extend((82, vector[0], 80, width << 8 | 2, 82, height << 8 | 2, 81))
    # Reuse the stock Start handler's synchronous Global.save_settings() call.
    save_call = tokens[5851:5856]
    if save_call != [46081, 84, 87809, 80, 81]:
        raise ValueError("Expected the stock settings save call")
    if tokens[6113:6120] != [51713, 80, 81, 84, 91649, 80, 81]:
        raise ValueError("Expected the stock Quit call site")
    if tokens[7967:7972] != [46081, 84, 8193, 84, 102401]:
        raise ValueError("Expected the stock go_back call site")

    # if not in_game: (main-menu Quit)
    quit_save = [38, 15, 34817, 86, 601, *save_call, 345]
    # if active_menus[active_menus.size() - 1] == menu[SETTINGS]:
    # Both Return and keyboard Back use go_back and the active menu stack.
    settings_menu = 30 << 8 | 1
    settings_check = [*tokens[8016:8028], 7, *tokens[8029:8031], settings_menu, *tokens[8032:8035]]
    return_save = [*settings_check, 601, *save_call, 345]
    # All menu views share this root. Use the stock vertical expression for X too.
    uniform_menu_x = [*tokens[9626:9630], *tokens[9643:9651]]
    uniform_helper_x = [*tokens[9757:9761], *tokens[9769:9772]]
    # Refresh the active HUD immediately after a preset change, even while paused.
    global_ui = [46081, 84, identifiers << 8 | 1]
    hud_layout_call = [*global_ui, 84, (identifiers + 1) << 8 | 1, 80, 81]
    if_hud_valid = [38, 22789, 80, *global_ui, 81, 86]

    # When the desktop window is already fullscreen, only apply the render size.
    # Copy the stock resolution assignment, menu scale, and fullscreen viewport call.
    fullscreen_switch = [
        38, *tokens[11500:11503], 86, 601,
        *tokens[9549:9568], 601,
        *uniform_menu_x, 601, *tokens[9639:9651], 601,
        *tokens[11512:11543], 601,
        *if_hud_valid, 857, *hud_layout_call, 601,
        46, 345,
    ]
    edits = [
        (insertion_index, insertion_index, new_tokens),
        (6113, 6113, quit_save),
        (7967, 7967, return_save),
        (9519, 9519, fullscreen_switch),
        (9569, 9569, [*if_hud_valid, 601, *hud_layout_call, 345]),
        (9626, 9638, uniform_menu_x),
        (9757, 9764, uniform_helper_x),
        (9882, 9894, uniform_menu_x),
    ]
    names = ["UI", "_uwf_apply_hud_layout"]
    fix_centring = "centring" not in omitted_display_fixes
    centring = tokens[9825:9882]
    if fix_centring:
        # Clamp the computed X coordinate rather than copying the Y coordinate.
        centring[9875 - 9825] = tokens[9867]
        edits.extend([(9619, 9620, [tokens[9611]]), (9875, 9876, [tokens[9867]])])

    if "startup" not in omitted_display_fixes:
        no_signal = (identifiers + len(names)) << 8 | 1
        names.append("set_pressed_no_signal")
        # Initialize checkbox state without invoking the fullscreen handler.
        checkbox = [*tokens[2037:2046], no_signal, 80, *tokens[2048:2051], 81, 345]
        edits.append((2037, 2090, checkbox))

        # Keep the saved mode, configure a windowed client once, then use the
        # existing fullscreen entry at the end of set_res.
        if_windowed = [38, 15, *tokens[11500:11503], 86, 601]
        window_setup = [
            601 if token == 345 else token
            for token in [*tokens[9803:9815], *centring]
        ]
        window_setup[-1] = 345
        startup = [
            *tokens[9783:9786], *tokens[9789:9792], 345,
            *tokens[9815:9825], *if_windowed, *window_setup,
        ]
        edits = [edit for edit in edits if edit[0] != 9875]
        edits.append((9783, 9882, startup))

    if "restoration" not in omitted_display_fixes:
        was_fullscreen = (identifiers + len(names)) << 8 | 1
        names.append("was_fullscreen")
        edits.append((11547, 11547, [59, was_fullscreen, 23, *tokens[11500:11503], 601]))
        window_resize = [*tokens[9803:9807], *tokens[11526:11543]]
        window_restore = [38, was_fullscreen, 86, 857, *window_resize]
        if fix_centring:
            window_restore.append(857)
            window_restore.extend(857 if token == 345 else token for token in centring)
        window_restore.append(601)
        edits.append((11565, 11565, window_restore))

    edits.sort(key=lambda edit: edit[0])
    added_identifiers = encode_identifiers(*names)
    identifier_end = 24
    for _ in range(identifiers):
        (length,) = struct.unpack_from("<I", menu, identifier_end)
        identifier_end += 4 + length

    # Shift line-map indices and drop lines removed by replaced statements.
    line_map = bytearray()
    for index, line in struct.iter_unpack("<II", menu[line_offset:token_offset]):
        if any(start < index < end for start, end, _ in edits):
            continue
        shift = sum(len(extra) - (end - start) for start, end, extra in edits if end <= index)
        line_map.extend(struct.pack("<II", index + shift, line))
    added = sum(len(extra) - (end - start) for start, end, extra in edits)
    header = struct.pack(
        "<4s5I", magic, version, identifiers + len(names), constants + 1,
        len(line_map) // 8, token_count + added,
    )
    result = bytearray(header + menu[24:identifier_end] + added_identifiers)
    result.extend(menu[identifier_end:line_offset] + struct.pack("<Ii", 2, 5120) + line_map)
    cursor = token_offset
    for start, end, extra in edits:
        result.extend(menu[cursor:token_starts[start]])
        for token in extra:
            result.extend(struct.pack("<I", token | 0x80) if token >= 0x80 else bytes([token]))
        cursor = token_starts[end]
    result.extend(menu[cursor:])
    return bytes(result)


def patch_hud(script):
    magic, version, identifiers, constants, lines, count = struct.unpack_from("<4s5I", script)
    if (magic, version, identifiers, constants, lines, count) != (b"GDSC", 13, 231, 71, 402, 3519):
        raise ValueError("Unexpected HUD bytecode header")

    # These offsets and token slices are specific to the hash-checked stock UI.gdc.
    cursor = 24
    for _ in range(identifiers):
        (length,) = struct.unpack_from("<I", script, cursor)
        cursor += 4 + length
    identifier_end = cursor
    line_offset = 5004
    token_offset = line_offset + lines * 8
    tokens, starts = read_tokens(script, token_offset)

    def identifier(index):
        return index << 8 | 1

    def constant(index):
        return index << 8 | 2

    # Uniform scale = height / 720.0. Keep the stock left and top margins.
    if len(tokens) != count or tokens[1624] != identifier(173) or tokens[1672] == 345:
        raise ValueError("Expected the stock HUD scale and margins")
    scale_x = tokens[1624:1628]
    scale_y = tokens[1637:1641]
    scale_y_read = scale_y[:3]
    width = tokens[1628:1634]
    height = tokens[1641:1647]
    # Width ratio between stock nonuniform scaling and the new uniform scaling.
    aspect = [*width, 19, *scale_y_read, 19, constant(31)]
    margin_left = identifier(174)
    margin_right = identifier(identifiers)
    reload_x = tokens[589:593]
    # Reflow the containers over their original screen-space width. Move drawn
    # HUD anchors by the same horizontal ratio, keeping their shapes uniform.
    layout = [
        *scale_y, *height, 19, constant(constants), 345,
        *scale_x, *scale_y_read, 345,
        *tokens[1650:1672],
        margin_right, 23, margin_left, 16, 80, constant(constants + 1),
        17, margin_left, 81, 18, 80, *aspect, 81, 345,
        *reload_x, *tokens[593:596], 18, 80, *aspect, 81, 345,
    ]
    # The two death-effect draw origins share the same stock X calculation.
    cube_x = [18, 80, *aspect, 81]
    layout_method = identifier(identifiers + 1)
    edits = [
        (1624, 1672, [layout_method, 80, 81, 345]),
        (2905, 2905, cube_x),
        (3134, 3134, cube_x),
        (count - 1, count - 1, [48, layout_method, 80, 81, 86, 345, *layout[:-1], 89]),
    ]
    if any(tokens[start] != 82 for start in (2905, 3134)):
        raise ValueError("Expected the stock death-effect X/Y separator")

    def encode(sequence):
        return b"".join(
            struct.pack("<I", token | 0x80) if token >= 0x80 else bytes([token])
            for token in sequence
        )

    # Keep original line information and associate new tokens with their edit line.
    line_map = bytearray()
    last_index = -1
    for index, line in struct.iter_unpack("<II", script[line_offset:token_offset]):
        shift = 0
        for start, end, extra in edits:
            if index >= end:
                shift += len(extra) - (end - start)
            elif index >= start:
                index = start
                break
        index += shift
        if index > last_index:
            line_map.extend(struct.pack("<II", index, line))
            last_index = index

    added_identifier = encode_identifiers("margin_right", "_uwf_apply_hud_layout")
    added_constants = struct.pack("<IfIi", 3, 720.0, 2, 1149)
    added_tokens = sum(len(extra) - (end - start) for start, end, extra in edits)
    result = bytearray(struct.pack(
        "<4s5I", magic, version, identifiers + 2, constants + 2, len(line_map) // 8,
        count + added_tokens,
    ))
    result.extend(script[24:identifier_end] + added_identifier)
    result.extend(script[identifier_end:line_offset] + added_constants + line_map)
    cursor = token_offset
    for start, end, extra in edits:
        result.extend(script[cursor:starts[start]])
        result.extend(encode(extra))
        cursor = starts[end]
    result.extend(script[cursor:])
    return bytes(result)


def attach_border_shader(scene):
    header = b"[gd_scene load_steps=13 format=2]"
    first_subresource = b'[sub_resource type="Shader" id=1]'
    border = b'[node name="Border" type="TextureRect" parent="BorderContainer"]'
    if any(scene.count(marker) != 1 for marker in (header, first_subresource, border)):
        raise ValueError("Expected the stock Global scene and border node")
    scene = scene.replace(header, b"[gd_scene load_steps=15 format=2]", 1)
    scene = scene.replace(
        first_subresource,
        b'[ext_resource path="' + BORDER_SHADER + b'" type="Shader" id=11]\n\n' + first_subresource,
        1,
    )
    scene = scene.replace(
        b'[node name="Global" type="Node"]',
        b'[sub_resource type="ShaderMaterial" id=3]\nshader = ExtResource( 11 )\n\n'
        b'[node name="Global" type="Node"]',
        1,
    )
    return scene.replace(border, border + b"\nmaterial = SubResource( 3 )", 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_pack", type=Path)
    parser.add_argument("output_pack", type=Path)
    parser.add_argument(
        "--omit-display-fix", choices=("startup", "restoration", "centring"),
        action="append", default=[], help="Rebuild with this correction omitted for comparison",
    )
    args = parser.parse_args()
    stock = read_resources(args.stock_pack)
    shader = Path(__file__).resolve().with_name("border.shader")
    resources = [
        (MENU_PATH, patch_menu(stock[MENU_PATH], args.omit_display_fix)),
        (HUD_PATH, patch_hud(stock[HUD_PATH])),
        (GLOBAL_SCENE, attach_border_shader(stock[GLOBAL_SCENE])),
        (BORDER_SHADER, shader.read_bytes()),
    ]
    resources = [(name + b"\0" * (-len(name) % 4), data) for name, data in resources]
    offset = 88 + sum(36 + len(name) for name, _ in resources)
    with args.output_pack.open("xb") as output:
        output.write(struct.pack("<22I", 0x43504447, 1, 3, 5, 2, *([0] * 16), len(resources)))
        for name, data in resources:
            output.write(struct.pack("<I", len(name)))
            output.write(name)
            output.write(struct.pack("<QQ16s", offset, len(data), hashlib.md5(data).digest()))
            offset += len(data)
        for _, data in resources:
            output.write(data)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as error:
        raise SystemExit(f"Error: {error}") from None
