import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import base64
import os
import struct

XOR_MASK = 0xBA2E8BA

# ============================================================
# Low-level encoding / decoding
# ============================================================

def encode_varint(value):
    value ^= XOR_MASK
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return out

def decode_varint(data):
    result = 0
    shift = 0
    for i, b in enumerate(data):
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result ^ XOR_MASK, i + 1
        shift += 7
    return None, 0

def encode_varint_fixed(value, size):
    """Encode the XOR-masked game varint without changing the field size."""
    encoded = bytearray(encode_varint(value))
    if len(encoded) > size:
        return None
    if len(encoded) == size:
        return encoded
    encoded[-1] |= 0x80
    encoded.extend(b"\x80" * (size - len(encoded) - 1))
    encoded.append(0)
    return encoded

def find_exact_key_block(binary, key_bytes, tag):
    pattern = b'\x0A' + bytes([len(key_bytes)]) + key_bytes + b'\x10\x01' + bytes([tag])
    return binary.find(pattern)

def find_all_key_blocks(binary, key_bytes, tag):
    pattern = b'\x0A' + bytes([len(key_bytes)]) + key_bytes + b'\x10\x01' + bytes([tag])
    positions = []
    start = 0
    while True:
        pos = binary.find(pattern, start)
        if pos == -1:
            break
        positions.append(pos)
        start = pos + 1
    return positions

def patch_single_entry(binary, key_bytes, tag, new_value):
    pos = find_exact_key_block(binary, key_bytes, tag)
    if pos == -1:
        return False
    # Pattern: 0x0A + len_byte + key + 0x10 0x01 + tag (5+len bytes total)
    # Varint starts right after the tag byte
    varint_start = pos + 5 + len(key_bytes)
    varint_bytes = binary[varint_start:varint_start + 10]
    current_value, length = decode_varint(varint_bytes)
    if current_value is None:
        return False
    varint_end = varint_start + length
    encoded = encode_varint_fixed(new_value, length)
    if encoded is None:
        return False
    binary[varint_start:varint_end] = encoded
    return True

def patch_all_entries(binary, key_bytes, tag, new_value):
    positions = find_all_key_blocks(binary, key_bytes, tag)
    # Process from last to first; fixed-width writes keep parent protobuf lengths valid.
    positions.sort(reverse=True)
    patched = 0
    for pos in positions:
        varint_start = pos + 5 + len(key_bytes)
        varint_bytes = binary[varint_start:varint_start + 10]
        current_value, length = decode_varint(varint_bytes)
        if current_value is None:
            continue
        varint_end = varint_start + length
        encoded = encode_varint_fixed(new_value, length)
        if encoded is None:
            continue
        binary[varint_start:varint_end] = encoded
        patched += 1
    return patched

# ============================================================
# Protobuf raw varint (no XOR) + field builders
# ============================================================

def encode_varint_raw(value):
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value & 0x7F)
    return out

def encode_varint_raw_fixed(value, size):
    """Encode a protobuf varint while preserving the original byte count."""
    encoded = bytearray(encode_varint_raw(value))
    if len(encoded) > size:
        return None
    if len(encoded) == size:
        return encoded
    encoded[-1] |= 0x80
    encoded.extend(b"\x80" * (size - len(encoded) - 1))
    encoded.append(0)
    return encoded

def decode_varint_raw(data, offset=0):
    result = 0
    shift = 0
    i = offset
    while i < len(data):
        b = data[i]
        result |= (b & 0x7F) << shift
        i += 1
        if not (b & 0x80):
            return result, i - offset
        shift += 7
    return None, 0

def pb_tag(field_num, wire_type):
    return (field_num << 3) | wire_type

def pb_len_delimited(field_num, data):
    return bytes([pb_tag(field_num, 2)]) + encode_varint_raw(len(data)) + data

def pb_varint(field_num, value):
    return bytes([pb_tag(field_num, 0)]) + encode_varint_raw(value)

def pb_float(field_num, value):
    return bytes([pb_tag(field_num, 5)]) + struct.pack('<f', value)

def build_tutorial_tracks_field(tutorials, value=1):
    fields = bytearray()
    for tkey in tutorials:
        key_bytes = tkey.encode('ascii')
        entry = bytearray()
        entry += bytes([0x0A])
        entry += encode_varint_raw(len(key_bytes))
        entry += key_bytes
        entry += pb_varint(2, value)
        fields += pb_len_delimited(10, bytes(entry))
    return bytes(fields)

def build_experience_field(value):
    return pb_float(9, value)

def skip_top_fields(binary):
    """Skip field 1 (NameId), field 2 (Level), field 3 (World). Returns offset after field 3."""
    pos = 0
    if pos < len(binary) and binary[pos] == 0x0A:
        length = binary[pos + 1]
        pos += 2 + length
    if pos < len(binary) and binary[pos] == 0x10:
        _, vlen = decode_varint_raw(binary, pos + 1)
        pos += 1 + vlen
    if pos < len(binary) and binary[pos] == 0x1A:
        msglen, vlen = decode_varint_raw(binary, pos + 1)
        pos += 1 + vlen + msglen
    return pos

def get_end_of_message(binary):
    """Best-effort protobuf scanner. Falls back to preserving the whole file."""
    pos = 0
    while pos < len(binary):
        tag, tlen = decode_varint_raw(binary, pos)
        if tag is None or tlen == 0:
            return len(binary)
        wire_type = tag & 0x07
        pos += tlen
        if wire_type == 0:
            _, vlen = decode_varint_raw(binary, pos)
            if vlen == 0:
                return len(binary)
            pos += vlen
        elif wire_type == 2:
            length, vlen = decode_varint_raw(binary, pos)
            if length is None or vlen == 0 or pos + vlen + length > len(binary):
                return len(binary)
            pos += vlen + length
        elif wire_type == 5:
            pos += 4
        elif wire_type == 1:
            pos += 8
        else:
            return len(binary)
    return pos

def normalize_base64_text(text):
    b64 = "".join(text.split())
    return b64 + ("=" * (-len(b64) % 4))

def inject_appended_fields(file_path, new_fields_bytes, description=""):
    """Append protobuf fields to the end of the top-level message."""
    backup_save(file_path)
    binary = load_save(file_path)
    result = bytes(binary) + new_fields_bytes
    save_save(file_path, result)
    
    return len(new_fields_bytes)

def patch_hotspots(file_path, unlock_state=11):
    """Set all hotspots to given UnlockState. Returns count of patched."""
    backup_save(file_path)
    binary = load_save(file_path)
    
    i = 0
    patched = 0
    while i < len(binary) - 10:
        if binary[i] == 0x0A:
            length = binary[i + 1]
            if 8 <= length <= 60 and i + 2 + length <= len(binary):
                try:
                    text = binary[i + 2 : i + 2 + length].decode('ascii')
                    if text.startswith('hotspot_'):
                        after_pos = i + 2 + length
                        if after_pos < len(binary) and binary[after_pos] == 0x10:
                            old_val, old_len = decode_varint_raw(binary, after_pos + 1)
                            encoded = encode_varint_raw_fixed(unlock_state, old_len)
                            if old_val is not None and encoded is not None:
                                binary[after_pos + 1:after_pos + 1 + old_len] = encoded
                            if old_val is not None and old_val != unlock_state and encoded is not None:
                                patched += 1
                        i = after_pos
                        continue
                except:
                    pass
        i += 1
    
    save_save(file_path, binary)
    
    return patched

def count_prefixed_string_fields(binary, prefix):
    count = 0
    i = 0
    while i < len(binary) - 4:
        if binary[i] == 0x0A:
            length = binary[i + 1]
            if 1 <= length <= 80 and i + 2 + length <= len(binary):
                value = bytes(binary[i + 2:i + 2 + length])
                if value.startswith(prefix):
                    count += 1
                i += 2 + length
                continue
        i += 1
    return count

def inspect_save_health(file_path):
    binary = load_save(file_path)
    return {
        "decoded_size": len(binary),
        "hotspots": count_prefixed_string_fields(binary, b"hotspot_"),
        "skins": count_prefixed_string_fields(binary, b"skin_"),
        "recipes": count_prefixed_string_fields(binary, b"recipe_"),
    }

def looks_like_reset_save(health):
    return health["decoded_size"] < 6000 or health["hotspots"] < 20

# ============================================================
# Data definitions
# ============================================================

FLAG_UNLOCKED = 195225787  # raw byte 0x01 --- unlocked / owned
MAX_RESOURCE  = 999999      # safe max for resources (keeps varint small)

# -- CURRENCIES (editable individually) --
CURRENCY_ENTRIES = [
    {"label": "Lucky Coins",         "key": b"lucky_coin",          "tag": 0x18, "max_value": 50000},
    {"label": "Snoutlings",          "key": b"gold",                "tag": 0x18, "max_value": 1000000},
    {"label": "Friendship Essence",  "key": b"friendship_essence",  "tag": 0x18, "max_value": 50000},
]

# -- UNLOCK ALL SKINS --
SKIN_KEYS = [
    b"skin_knight", b"skin_mage", b"skin_eliteknight", b"skin_elitemage",
    b"skin_guardian", b"skin_lightningbird", b"skin_eliteguardian", b"skin_elitelightningbird",
    b"skin_cleric", b"skin_elitecleric", b"skin_pirate", b"skin_elitepirate",
    b"skin_samurai", b"skin_elitesamurai", b"skin_tricksters", b"skin_elitetricksters",
    b"skin_druid", b"skin_elitedruid", b"skin_rainbird", b"skin_rogues",
    b"skin_eliterainbird", b"skin_eliterogues", b"skin_cannoneer", b"skin_elitecannoneer",
    b"skin_paladin", b"skin_princess", b"skin_elitepaladin", b"skin_witch",
    b"skin_elitewitch", b"skin_eliteprincess", b"skin_marksmen", b"skin_illusionist",
    b"skin_eliteillusionist", b"skin_berserk", b"skin_wizard", b"skin_elitewizard",
    b"skin_eliteberserk", b"skin_treasurehunters", b"skin_winterfighter",
    b"skin_elitewinterfighter", b"skin_captn", b"skin_bard", b"skin_thunderbird",
    b"skin_elitebard", b"skin_elitetreasurehunters", b"skin_elitecaptn",
    b"skin_elitethunderbird", b"skin_skulkers", b"skin_seadog", b"skin_eliteseadog",
    b"skin_eliteskulkers", b"skin_avenger", b"skin_eliteavenger", b"skin_stoneguard",
    b"skin_elitestoneguard", b"skin_frostguard", b"skin_elitemarksmen",
    b"skin_rocketbird", b"skin_elitecannoneer_sport",
]

# -- UNLOCK ALL RECIPES --
RECIPE_KEYS = [
    b"recipe_flotsam", b"recipe_wood", b"recipe_seashell", b"recipe_stone",
    b"recipe_banana", b"recipe_seeds", b"recipe_water", b"recipe_vial",
    b"recipe_shiny_sand", b"recipe_hot_tomato", b"recipe_cobalt_stone",
    b"recipe_potion_xp_01", b"recipe_potion_purify_01", b"recipe_ice_chili",
    b"recipe_crystal_water", b"recipe_magic_water", b"recipe_greater_vial",
    b"recipe_fossil", b"recipe_limestone", b"recipe_sea_berry", b"recipe_corals",
    b"recipe_seastar", b"recipe_rainbow_shell", b"recipe_slingshot_twig",
    b"recipe_potion_energy", b"recipe_burning_pumpkin", b"recipe_ore",
    b"recipe_snow_apple", b"recipe_pig_cherries", b"recipe_squarewood",
    b"recipe_potion_rage_03", b"recipe_metal_bar", b"recipe_potion_healing_13",
    b"recipe_potion_healing_all_09",
]

# -- COMPLETE ALL TUTORIALS --
TUTORIAL_KEYS = [
    b"tutorial_start_intro_battle", b"tutorial_start_first_battle",
    b"tutorial_defensive_ability", b"tutorial_save_yellow",
    b"tutorial_offensive_yellow", b"tutorial_defensive_yellow",
    b"tutorial_white", b"tutorial_tooltip_enemy",
    b"tutorial_craft_first_item", b"tutorial_harvest",
    b"tutorial_craft_healing_potion", b"tutorial_use_consumable",
    b"tutorial_buy_class", b"tutorial_exit_buy_class",
    b"tutorial_equip_class", b"tutorial_buy_mainhandequipment",
    b"tutorial_buy_mainhandequipment_2", b"tutorial_buy_consumable",
    b"tutorial_craft_second_item", b"tutorial_exit_buy_equipment",
    b"tutorial_use_gacha", b"tutorial_battle_rule", b"tutorial_enchantment",
]

# -- PROGRESSION UNLOCKS --
UNLOCK_KEYS = [
    b"unlock_rage", b"unlock_hide_turns", b"unlock_gloden_pig_rage",
    b"unlock_sponsored_rewards", b"unlock_bps", b"unlock_itemcraftedonce",
    b"unlock_potioncraftedonce", b"unlock_reroll_first_reroll",
    b"unlock_reroll_failed_roll", b"unlock_eventcampaign_dungeon",
    b"story_shop", b"story_mailbox", b"story_forge",
    b"comic_cutscene_01", b"news_introduction", b"daily_chain_introduction",
    b"collection_elite_chest_campaign", b"permanent_golden_chili",
    b"chronicle_cave_update_2021", b"skill_env_cc_floor_01",
    b"bird_weapon_yellow_staff_start",
    b"star_aquiredreward_01", b"star_popup_01",
    b"star_aquiredreward_02", b"star_popup_02",
    b"star_aquiredreward_04", b"star_popup_04",
    b"star_aquiredreward_05", b"star_popup_05",
    b"banner_emblem_08", b"collection_event_stars",
    b"xp_multiplier_consumable_01",
    b"offer_recipe_potion_healing_all_10",
    b"offer_recipe_potion_healing_all_11",
    b"offer_recipe_potion_healing_all_12",
    b"offer_recipe_potion_healing_14",
    b"offer_recipe_potion_healing_15",
    b"offer_recipe_potion_healing_16",
]

# -- RESOURCES (max out) --
RESOURCE_KEYS = [
    b"resource_wood", b"resource_stone", b"resource_flotsam",
    b"resource_seashell", b"resource_cobalt_stone", b"resource_seastar",
    b"resource_rainbow_shell", b"resource_bamboo",
]

# -- INGREDIENTS (max out) --
INGREDIENT_KEYS = [
    b"ingredient_banana", b"ingredient_water", b"ingredient_vial",
    b"ingredient_hot_tomato", b"ingredient_seeds", b"ingredient_greater_vial",
    b"ingredient_shiny_sand", b"ingredient_crystal_water", b"ingredient_magic_water",
    b"ingredient_ice_chili", b"ingredient_burning_pumpkin", b"ingredient_pig_cherries",
    b"ingredient_snow_apple",
]

# -- POTIONS (max out) --
POTION_KEYS = [
    b"potion_xp_01", b"potion_purify_01", b"potion_energy",
    b"potion_rage_03", b"potion_healing_13", b"potion_healing_all_09",
]

# -- MASTERY (max out) --
MASTERY_KEYS = [
    b"mastery_rocketbird", b"mastery_skulkers", b"mastery_all",
    b"mastery_bird_blue", b"mastery_bird_yellow",
]

# -- EVENT --
EVENT_KEYS = [
    b"event_energy", b"event_gate_unlock",
]

# All keys that use tag 0x18 (most do, some don't)
# We'll try tag 0x18 first, fall back to scanning
ALL_KNOWN_KEYS_TAG18 = (
    SKIN_KEYS + RECIPE_KEYS + TUTORIAL_KEYS + UNLOCK_KEYS +
    RESOURCE_KEYS + INGREDIENT_KEYS + POTION_KEYS + MASTERY_KEYS +
    EVENT_KEYS
)

# ============================================================
# Core patching logic
# ============================================================

def load_save(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        b64_data = normalize_base64_text(f.read())
    return bytearray(base64.b64decode(b64_data, validate=True))

def save_save(file_path, binary):
    tmp_path = f"{file_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(base64.b64encode(binary).decode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, file_path)

def backup_save(file_path):
    import shutil, datetime
    backup_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backups")
    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_name = f"{os.path.basename(file_path)}_backup_{timestamp}"
    backup_path = os.path.join(backup_dir, backup_name)
    shutil.copy2(file_path, backup_path)
    return backup_path

def patch_currency(file_path, values):
    backup_save(file_path)
    binary = load_save(file_path)
    for entry in CURRENCY_ENTRIES:
        new_value = values.get(entry["label"])
        if new_value is None:
            continue
        ok = patch_single_entry(binary, entry["key"], entry["tag"], new_value)
        if not ok:
            raise ValueError(f"{entry['label']}: key not found or value does not fit existing field")
    save_save(file_path, binary)

def patch_unlock_flags(file_path, keys):
    backup_save(file_path)
    binary = load_save(file_path)
    success = 0
    not_found = 0
    failed = 0
    for key in keys:
        # Try tag 0x18 first, then try with the tag found at runtime
        pos = find_exact_key_block(binary, key, 0x18)
        if pos != -1:
            tag = 0x18
        else:
            # Try scanning for any tag
            found = False
            for tag in [0x08, 0x10, 0x20, 0x22, 0x28, 0x2A, 0x30, 0x38, 0x40, 0x52, 0x5A, 0xEA, 0xF2]:
                pos = find_exact_key_block(binary, key, tag)
                if pos != -1:
                    found = True
                    break
            if not found:
                not_found += 1
                continue
        
        varint_start = pos + 5 + len(key)
        varint_bytes = binary[varint_start:varint_start + 10]
        current_value, length = decode_varint(varint_bytes)
        if current_value is None:
            failed += 1
            continue
        varint_end = varint_start + length
        encoded = encode_varint_fixed(FLAG_UNLOCKED, length)
        if encoded is None:
            failed += 1
            continue
        binary[varint_start:varint_end] = encoded
        success += 1
    
    save_save(file_path, binary)
    return success, not_found, failed

def patch_max_resources(file_path, keys, max_amount=MAX_RESOURCE):
    backup_save(file_path)
    binary = load_save(file_path)
    success = 0
    for key in keys:
        # Find ALL occurrences and max them
        for tag in [0x18, 0x2A, 0x38, 0x40]:
            patched = patch_all_entries(binary, key, tag, max_amount)
            success += patched
    save_save(file_path, binary)
    return success

def patch_experience_max(file_path):
    backup_save(file_path)
    binary = load_save(file_path)
    pos = find_exact_key_block(binary, b"experience", 0x18)
    if pos != -1:
        varint_start = pos + 5 + len(b"experience")
        varint_bytes = binary[varint_start:varint_start + 10]
        current_value, length = decode_varint(varint_bytes)
        if current_value is not None:
            varint_end = varint_start + length
            encoded = encode_varint_fixed(MAX_RESOURCE, length)
            if encoded is None:
                return False
            binary[varint_start:varint_end] = encoded
            save_save(file_path, binary)
            return True
    return False

def patch_mastery_max(file_path):
    backup_save(file_path)
    binary = load_save(file_path)
    success = 0
    for key in MASTERY_KEYS:
        pos = find_exact_key_block(binary, key, 0x18)
        if pos != -1:
            varint_start = pos + 5 + len(key)
            varint_bytes = binary[varint_start:varint_start + 10]
            current_value, length = decode_varint(varint_bytes)
            if current_value is not None:
                varint_end = varint_start + length
                encoded = encode_varint_fixed(999999, length)
                if encoded is None:
                    continue
                binary[varint_start:varint_end] = encoded
                success += 1
    save_save(file_path, binary)
    return success

# ============================================================
# UI
# ============================================================

def find_default_save_file():
    local_appdata = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
    locallow = local_appdata.replace("Local", "LocalLow")
    default_path = os.path.join(locallow, "Drippy Studios", "All Stars", "prefs", "player")
    return default_path if os.path.exists(default_path) else None

def select_file():
    default_dir = os.path.dirname(find_default_save_file() or "")
    file_path = filedialog.askopenfilename(
        title="Select 'player' File",
        initialdir=default_dir
    )
    if file_path:
        file_var.set(file_path)
        file_label.configure(text=os.path.basename(file_path))

def ensure_file():
    fp = file_var.get()
    if not fp:
        messagebox.showwarning("No File", "Please select a file first.")
        set_status("No file selected", "red")
        return None
    return fp

def ensure_bulk_patch_save():
    fp = ensure_file()
    if not fp:
        return None
    try:
        health = inspect_save_health(fp)
    except Exception as e:
        set_status_err(f"Failed to inspect save: {e}")
        return None
    if looks_like_reset_save(health):
        msg = (
            "This save looks like a new/reset save: "
            f"{health['decoded_size']} decoded bytes, {health['hotspots']} hotspots. "
            "Restore a larger backup before running bulk patches."
        )
        set_status_err(msg)
        messagebox.showerror("Save looks reset", msg)
        return None
    return fp

def set_status(msg, tag="info"):
    """Update status label and log to console area"""
    colors = {"ok": "#0a0", "err": "#c00", "info": "#333", "warn": "#c80"}
    status_label.config(text=msg, foreground=colors.get(tag, "#333"))
    log_text.config(state="normal")
    prefix = {"ok": "[OK]", "err": "[ERR]", "warn": "[WARN]", "info": "[...]"}.get(tag, "[...]")
    log_text.insert("end", f"{prefix} {msg}\n")
    log_text.tag_config(tag, foreground=colors.get(tag, "#333"))
    log_text.see("end")
    log_text.config(state="disabled")
    root.update_idletasks()

def set_status_ok(msg):
    set_status(msg, "ok")

def set_status_err(msg):
    set_status(msg, "err")

def run_currency_patch():
    fp = ensure_file()
    if not fp:
        return
    try:
        binary = load_save(fp)
    except Exception as e:
        set_status_err(f"Failed to load save: {e}")
        return

    values = {}
    for entry in CURRENCY_ENTRIES:
        pos = find_exact_key_block(binary, entry["key"], entry["tag"])
        if pos == -1:
            set_status_err(f"{entry['label']}: key not found in save")
            continue
        varint_start = pos + 5 + len(entry["key"])
        varint_bytes = binary[varint_start:varint_start + 10]
        current_value, _ = decode_varint(varint_bytes)
        if current_value is None:
            set_status_err(f"{entry['label']}: failed to decode")
            continue
        try:
            value = simpledialog.askinteger(
                title=" ",
                prompt=f"{entry['label']}\n\nCurrent value: {current_value}\nEnter new value:",
                minvalue=0,
                maxvalue=entry["max_value"],
                parent=root
            )
            if value is not None:
                values[entry['label']] = value
        except Exception as e:
            set_status_err(f"Invalid input: {e}")
            return

    if values:
        try:
            patch_currency(fp, values)
            detail = ", ".join(f"{k}={v}" for k, v in values.items())
            set_status_ok(f"Currency patched: {detail}")
        except Exception as e:
            set_status_err(str(e))
    else:
        set_status("No changes made", "warn")

def run_unlock_all_skins():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        s, nf, f = patch_unlock_flags(fp, SKIN_KEYS)
    except Exception as e:
        set_status_err(str(e))
        return
    if f or nf:
        set_status_err(f"Skins: unlocked {s}, not found {nf}, failed {f}")
    else:
        set_status_ok(f"Skins: unlocked {s}")

def run_unlock_all_recipes():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        s, nf, f = patch_unlock_flags(fp, RECIPE_KEYS)
    except Exception as e:
        set_status_err(str(e))
        return
    if f or nf:
        set_status_err(f"Recipes: unlocked {s}, not found {nf}, failed {f}")
    else:
        set_status_ok(f"Recipes: unlocked {s}")

TUTORIAL_KEY_STRINGS = [
    "tutorial_start_intro_battle", "tutorial_start_first_battle",
    "tutorial_defensive_ability", "tutorial_save_yellow",
    "tutorial_offensive_yellow", "tutorial_defensive_yellow",
    "tutorial_white", "tutorial_tooltip_enemy",
    "tutorial_craft_first_item", "tutorial_harvest",
    "tutorial_craft_healing_potion", "tutorial_use_consumable",
    "tutorial_buy_class", "tutorial_exit_buy_class",
    "tutorial_equip_class", "tutorial_buy_mainhandequipment",
    "tutorial_buy_mainhandequipment_2", "tutorial_buy_consumable",
    "tutorial_craft_second_item", "tutorial_exit_buy_equipment",
    "tutorial_use_gacha", "tutorial_battle_rule", "tutorial_enchantment",
]

def run_complete_tutorials():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        n = inject_appended_fields(fp, build_tutorial_tracks_field(TUTORIAL_KEY_STRINGS))
        inject_appended_fields(fp, build_experience_field(999999.0))
        set_status_ok(f"Tutorials: 23 completed + XP maxed ({n} bytes written)")
    except Exception as e:
        set_status_err(str(e))

def run_complete_all_maps():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    if not messagebox.askyesno("Confirm", "Complete ALL maps?\n\nThis sets every hotspot to Resolved state (3 stars)."):
        set_status("Map completion cancelled", "warn")
        return
    try:
        n = patch_hotspots(fp, 11)
        set_status_ok(f"Maps: {n} hotspots set to Resolved (3 stars)")
    except Exception as e:
        set_status_err(str(e))

def run_unlock_progression():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        s, nf, f = patch_unlock_flags(fp, UNLOCK_KEYS)
    except Exception as e:
        set_status_err(str(e))
        return
    if f or nf:
        set_status_err(f"Progression: unlocked {s}, not found {nf}, failed {f}")
    else:
        set_status_ok(f"Progression: unlocked {s}")

def run_max_resources():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        n = patch_max_resources(fp, RESOURCE_KEYS)
        set_status_ok(f"Resources: maxed {n} entries")
    except Exception as e:
        set_status_err(str(e))

def run_max_ingredients():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        n = patch_max_resources(fp, INGREDIENT_KEYS)
        set_status_ok(f"Ingredients: maxed {n} entries")
    except Exception as e:
        set_status_err(str(e))

def run_max_potions():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        n = patch_max_resources(fp, POTION_KEYS)
        set_status_ok(f"Potions: maxed {n} entries")
    except Exception as e:
        set_status_err(str(e))

def run_max_mastery():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        n = patch_mastery_max(fp)
        set_status_ok(f"Mastery: maxed {n} entries")
    except Exception as e:
        set_status_err(str(e))

def run_max_experience():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    try:
        if patch_experience_max(fp):
            set_status_ok("XP: maxed")
        else:
            set_status_err("XP: experience key not found or value does not fit existing field")
    except Exception as e:
        set_status_err(str(e))

def run_unlock_everything():
    fp = ensure_bulk_patch_save()
    if not fp:
        return
    
    if not messagebox.askyesno("Confirm", "Unlock EVERYTHING?\n\nThis will:\n- Unlock all skins\n- Unlock all recipes\n- Unlock all progression\n- Max all resources\n- Max all potions\n- Max mastery\n- Max XP\n- Max ingredients\n- Complete all maps\n\nTutorial append is skipped for safety.\nBackup will be made automatically!"):
        set_status("Unlock everything cancelled", "warn")
        return
    
    set_status("Running UNLOCK EVERYTHING...", "info")
    ok_count = 0
    try:
        s, nf, f = patch_unlock_flags(fp, SKIN_KEYS)
        set_status_ok(f"  Skins: {s}")
        ok_count += 1
        
        s, nf, f = patch_unlock_flags(fp, RECIPE_KEYS)
        set_status_ok(f"  Recipes: {s}")
        ok_count += 1
        
        s, nf, f = patch_unlock_flags(fp, UNLOCK_KEYS)
        set_status_ok(f"  Progression: {s}")
        ok_count += 1
        
        n = patch_max_resources(fp, RESOURCE_KEYS)
        set_status_ok(f"  Resources: {n}")
        ok_count += 1
        
        n = patch_max_resources(fp, INGREDIENT_KEYS)
        set_status_ok(f"  Ingredients: {n}")
        ok_count += 1
        
        n = patch_max_resources(fp, POTION_KEYS)
        set_status_ok(f"  Potions: {n}")
        ok_count += 1
        
        n = patch_mastery_max(fp)
        set_status_ok(f"  Mastery: {n}")
        ok_count += 1
        
        if patch_experience_max(fp):
            set_status_ok("  XP: maxed")
        else:
            set_status("  XP: experience key not found", "warn")
        ok_count += 1
        
        n = patch_max_resources(fp, EVENT_KEYS)
        set_status_ok(f"  Event: {n}")
        ok_count += 1
        
        m = patch_hotspots(fp, 11)
        set_status_ok(f"  Maps: {m}")
        ok_count += 1
    except Exception as e:
        set_status_err(f"Unlock Everything stopped after {ok_count} operations: {e}")
        messagebox.showerror("Error", f"Unlock Everything stopped after {ok_count} operations.\n\n{e}")
        return
    
    set_status_ok(f"ALL DONE - {ok_count} operations completed")
    messagebox.showinfo("Success", f"Unlock Everything complete!\n{ok_count} operations successful.")

# ============================================================
# Main Window
# ============================================================
def main():
    global root, file_var, file_label, status_label, log_text, canvas

    root = tk.Tk()
    root.title("ABE All Stars - Save Editor")
    root.geometry("440x620")
    root.resizable(False, False)

    style = ttk.Style()
    style.theme_use("clam")
    style.configure("TButton", font=("Segoe UI", 9), padding=4)
    style.configure("TLabel", font=("Segoe UI", 9))
    style.configure("Header.TLabel", font=("Segoe UI", 14, "bold"))
    style.configure("Section.TLabel", font=("Segoe UI", 10, "bold"))
    style.configure("Green.TButton", font=("Segoe UI", 9))

    file_var = tk.StringVar()

    file_frame = ttk.Frame(root, padding=(10, 10, 10, 5))
    file_frame.pack(fill="x")

    title_label = ttk.Label(file_frame, text="ABE All Stars - Save Editor", style="Header.TLabel")
    title_label.pack(pady=(0, 5))

    select_frame = ttk.Frame(file_frame)
    select_frame.pack(fill="x", pady=(0, 5))
    select_btn = ttk.Button(select_frame, text="Select Save File", command=select_file)
    select_btn.pack(side="left", padx=(0, 10))

    default_path = find_default_save_file()
    if default_path:
        file_var.set(default_path)
        file_label = ttk.Label(select_frame, text=os.path.basename(default_path), foreground="black")
    else:
        file_label = ttk.Label(select_frame, text="No file selected", foreground="gray")
    file_label.pack(side="left")

    ttk.Separator(root, orient="horizontal").pack(fill="x", padx=10, pady=5)

    canvas = tk.Canvas(root, highlightthickness=0)
    scrollbar = ttk.Scrollbar(root, orient="vertical", command=canvas.yview)
    scroll_frame = ttk.Frame(canvas)

    scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)

    canvas.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=5)
    scrollbar.pack(side="right", fill="y", pady=5)

    def _on_mousewheel(event):
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
    canvas.bind_all("<MouseWheel>", _on_mousewheel)

    sec1 = ttk.Label(scroll_frame, text="Currency", style="Section.TLabel")
    sec1.pack(anchor="w", pady=(5, 2))
    ttk.Button(scroll_frame, text="Edit Currency (Lucky Coins / Snoutlings / Friendship Essence)", command=run_currency_patch).pack(fill="x", pady=2)

    sec2 = ttk.Label(scroll_frame, text="Characters & Skins", style="Section.TLabel")
    sec2.pack(anchor="w", pady=(10, 2))
    ttk.Button(scroll_frame, text="Unlock All Skins", command=run_unlock_all_skins).pack(fill="x", pady=2)

    sec3 = ttk.Label(scroll_frame, text="Progression & Unlocks", style="Section.TLabel")
    sec3.pack(anchor="w", pady=(10, 2))
    ttk.Button(scroll_frame, text="Unlock All Progression & Story", command=run_unlock_progression).pack(fill="x", pady=2)
    ttk.Button(scroll_frame, text="Complete All Tutorials (Skip)", command=run_complete_tutorials).pack(fill="x", pady=2)
    ttk.Button(scroll_frame, text="Complete All Maps (World)", command=run_complete_all_maps).pack(fill="x", pady=2)

    sec4 = ttk.Label(scroll_frame, text="Level & Mastery", style="Section.TLabel")
    sec4.pack(anchor="w", pady=(10, 2))
    ttk.Button(scroll_frame, text="Max Experience / XP", command=run_max_experience).pack(fill="x", pady=2)
    ttk.Button(scroll_frame, text="Max Mastery", command=run_max_mastery).pack(fill="x", pady=2)

    sec5 = ttk.Label(scroll_frame, text="Recipes", style="Section.TLabel")
    sec5.pack(anchor="w", pady=(10, 2))
    ttk.Button(scroll_frame, text="Unlock All Recipes", command=run_unlock_all_recipes).pack(fill="x", pady=2)

    sec6 = ttk.Label(scroll_frame, text="Inventory", style="Section.TLabel")
    sec6.pack(anchor="w", pady=(10, 2))
    ttk.Button(scroll_frame, text="Max Resources", command=run_max_resources).pack(fill="x", pady=2)
    ttk.Button(scroll_frame, text="Max Ingredients", command=run_max_ingredients).pack(fill="x", pady=2)
    ttk.Button(scroll_frame, text="Max Potions", command=run_max_potions).pack(fill="x", pady=2)

    ttk.Separator(scroll_frame, orient="horizontal").pack(fill="x", pady=10)
    sec_all = ttk.Label(scroll_frame, text="ONE-CLICK", style="Section.TLabel", foreground="red")
    sec_all.pack(anchor="w", pady=(5, 2))
    unlock_all_btn = ttk.Button(scroll_frame, text="UNLOCK EVERYTHING", command=run_unlock_everything)
    unlock_all_btn.pack(fill="x", pady=5)

    ttk.Separator(scroll_frame, orient="horizontal").pack(fill="x", pady=5)
    log_label = ttk.Label(scroll_frame, text="Activity Log", style="Section.TLabel")
    log_label.pack(anchor="w", pady=(2, 2))
    log_text = tk.Text(scroll_frame, height=6, width=52, state="disabled", bg="#f5f5f5",
                        font=("Consolas", 8), wrap="word", relief="sunken", borderwidth=2)
    log_text.pack(fill="x", padx=0, pady=(0, 5))
    log_text.bind("<MouseWheel>", lambda e: log_text.yview_scroll(int(-1*(e.delta/120)), "units"))

    status_label = ttk.Label(root, text="Ready", relief="sunken", anchor="w", padding=(5, 2),
                              font=("Segoe UI", 8, "bold"))
    status_label.pack(fill="x", side="bottom")
    set_status("Ready - select a save file", "info")

    root.mainloop()


if __name__ == "__main__":
    main()
