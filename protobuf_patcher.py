"""
Comprehensive protobuf save patcher.
Adds tutorial completion, experience, and map progression to save files.
"""
import base64
import struct
import os
import shutil
import datetime

def encode_varint(value):
    """Encode unsigned varint to bytes"""
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value & 0x7F)
    return bytes(out)

def encode_varint_fixed(value, size):
    encoded = bytearray(encode_varint(value))
    if len(encoded) > size:
        return None
    if len(encoded) == size:
        return encoded
    encoded[-1] |= 0x80
    encoded.extend(b"\x80" * (size - len(encoded) - 1))
    encoded.append(0)
    return bytes(encoded)

def decode_varint(data, offset=0):
    """Decode unsigned varint at given offset, return (value, bytes_consumed)"""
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

def encode_tag_field(field_num, wire_type):
    """Encode protobuf tag: (field_number << 3) | wire_type"""
    return (field_num << 3) | wire_type

def encode_length_delimited(field_num, data):
    """Encode field with length-delimited data"""
    tag = bytes([encode_tag_field(field_num, 2)])
    return tag + encode_varint(len(data)) + data

def encode_varint_field(field_num, value):
    """Encode field with varint value"""
    tag = bytes([encode_tag_field(field_num, 0)])
    return tag + encode_varint(value)

def encode_float_field(field_num, value):
    """Encode field with 32-bit float"""
    tag = bytes([encode_tag_field(field_num, 5)])
    return tag + struct.pack('<f', value)

# Tutorial keys that need to be "completed"
TUTORIAL_KEYS = [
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

def build_tutorial_tracks_field(tutorials, value=1):
    """Build protobuf-encoded TutorialTracks map (field 10, wire 2).
    Map<string,int32> is encoded as repeated sub-messages, each with:
      field 1 (key): string
      field 2 (value): int32 varint
    """
    fields = bytearray()
    for tkey in tutorials:
        entry = bytearray()
        # field 1: key string
        key_bytes = tkey.encode('ascii')
        entry += bytes([0x0A])  # field 1, wire 2
        entry += encode_varint(len(key_bytes))
        entry += key_bytes
        # field 2: value varint
        entry += encode_varint_field(2, value)
        fields += encode_length_delimited(10, bytes(entry))
    
    return bytes(fields)

def build_experience_field(value):
    """Build field 9 (Experience, float)"""
    return encode_float_field(9, value)

def load_save(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        b64 = "".join(f.read().split())
    b64 += "=" * (-len(b64) % 4)
    return bytearray(base64.b64decode(b64, validate=True))

def save_save(file_path, binary):
    tmp_path = f"{file_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(base64.b64encode(binary).decode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, file_path)

def backup_save(file_path):
    backup_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backups")
    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_name = f"{os.path.basename(file_path)}_backup_{timestamp}"
    backup_path = os.path.join(backup_dir, backup_name)
    shutil.copy2(file_path, backup_path)
    return backup_path

def patch_tutorials_and_xp(file_path):
    """Inject tutorial completion and max XP into the save file."""
    backup_save(file_path)
    binary = load_save(file_path)
    
    new_fields = bytearray()
    new_fields += build_experience_field(999999.0)
    new_fields += build_tutorial_tracks_field(TUTORIAL_KEYS, 1)
    result = bytes(binary) + bytes(new_fields)
    
    save_save(file_path, result)
    print(f"Patched: appended {len(new_fields)} bytes for tutorials + XP")

def patch_hotspots(file_path):
    """Set all hotspots to UnlockState=11 (Resolved)"""
    backup_save(file_path)
    binary = load_save(file_path)
    
    # Find all hotspot NameId strings and set their UnlockState
    i = 0
    patched = 0
    
    while i < len(binary) - 10:
        if binary[i] == 0x0A:  # field 1, wire 2
            length = binary[i + 1]
            if 8 <= length <= 60 and i + 2 + length <= len(binary):
                try:
                    text = binary[i + 2 : i + 2 + length].decode('ascii')
                    if text.startswith('hotspot_'):
                        after_pos = i + 2 + length
                        
                        # The next byte should be field 2 tag (0x10) for UnlockState
                        if after_pos < len(binary) and binary[after_pos] == 0x10:
                            old_val, old_len = decode_varint(binary, after_pos + 1)
                            encoded = encode_varint_fixed(0x0B, old_len)
                            if old_val is not None and encoded is not None:
                                binary[after_pos + 1:after_pos + 1 + old_len] = encoded
                            if old_val is not None and old_val != 0x0B and encoded is not None:
                                patched += 1
                        
                        i = after_pos
                        continue
                except:
                    pass
        i += 1
    
    save_save(file_path, binary)
    print(f"Patched {patched} hotspots to Resolved state")
    return patched


def patch_hotspots_resolved_better(file_path):
    """Set all hotspots to UnlockState=12 (ResolvedBetter)"""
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
                            old_val, old_len = decode_varint(binary, after_pos + 1)
                            encoded = encode_varint_fixed(0x0C, old_len)
                            if old_val is not None and encoded is not None:
                                binary[after_pos + 1:after_pos + 1 + old_len] = encoded
                            if old_val is not None and old_val != 0x0C and encoded is not None:
                                patched += 1
                        i = after_pos
                        continue
                except:
                    pass
        i += 1
    
    save_save(file_path, binary)
    print(f"Patched {patched} hotspots to ResolvedBetter state")
    return patched

# ============ Test ============
if __name__ == "__main__":
    test_file = r"C:\Users\lehoa\AppData\LocalLow\Drippy Studios\All Stars\prefs\player"
    # Make a test copy
    test_copy = r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\test_patched_save"
    shutil.copy2(test_file, test_copy)
    
    patch_tutorials_and_xp(test_copy)
    patch_hotspots(test_copy)
    
    print("=== Verification ===")
    binary = load_save(test_copy)
    print(f"New file size: {len(binary)} bytes (was 8914)")
    
    # Check if tutorial keys exist now
    text = binary.decode('ascii', errors='replace')
    found_tuts = [k for k in TUTORIAL_KEYS if k in text]
    print(f"Tutorial keys found in binary: {len(found_tuts)}/23")
    for k in found_tuts:
        print(f"  {k}")
    
    # Check hotspots
    i = 0
    hot_states = {}
    while i < len(binary) - 10:
        if binary[i] == 0x0A:
            length = binary[i + 1]
            if 8 <= length <= 60 and i + 2 + length <= len(binary):
                try:
                    s = binary[i + 2 : i + 2 + length].decode('ascii')
                    if s.startswith('hotspot_'):
                        after = i + 2 + length
                        if after < len(binary) and binary[after] == 0x10:
                            state = binary[after + 1]
                            hot_states[state] = hot_states.get(state, 0) + 1
                        i = after
                        continue
                except:
                    pass
        i += 1
    print(f"\nHotspot state distribution after patch: {hot_states}")
