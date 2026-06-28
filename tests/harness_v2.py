"""End-to-end harness v2: correct field-3 reader + correct os injection.

Key insight from diagnosis:
  - Save entry format: field 1 = key, field 2 = unlocked flag, field 3 = VALUE
  - The tool's find_exact_key_block pattern '\\x0A{len}{key}\\x10\\x01' accidentally matches
    even on real saves because field 2 varint = 1 (XOR'd back to 1). So the tool THINKS
    it found the value entry but actually patches the flag byte.
  - patch_single_entry overwrites field 2's 1-byte varint with multi-byte encoded 424242,
    corrupting the save structure silently.
"""
import ast
import base64
import sys
import traceback
from pathlib import Path

REPO = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main")
HEALTHY = REPO / "backups" / "player_backup_20260628_021847"
WORKDIR = REPO / "tests"
WORKDIR.mkdir(exist_ok=True)

SRC = (REPO / "abe_allstars_currency_hack.py").read_text(encoding="utf-8")
tree = ast.parse(SRC)
keep_names = {
    "XOR_MASK", "encode_varint", "decode_varint",
    "find_exact_key_block", "find_all_key_blocks",
    "patch_single_entry", "patch_all_entries",
    "encode_varint_raw", "decode_varint_raw",
    "pb_tag", "pb_len_delimited", "pb_varint", "pb_float",
    "build_tutorial_tracks_field", "build_experience_field",
    "skip_top_fields", "get_end_of_message",
    "inject_appended_fields", "patch_hotspots",
    "FLAG_UNLOCKED", "MAX_RESOURCE",
    "CURRENCY_ENTRIES", "SKIN_KEYS", "RECIPE_KEYS",
    "TUTORIAL_KEYS", "UNLOCK_KEYS", "RESOURCE_KEYS",
    "INGREDIENT_KEYS", "POTION_KEYS", "MASTERY_KEYS",
    "EVENT_KEYS", "ALL_KNOWN_KEYS_TAG18",
    "load_save", "save_save", "backup_save",
    "patch_currency", "patch_unlock_flags",
    "patch_max_resources", "patch_experience_max", "patch_mastery_max",
}
new_body = []
for node in tree.body:
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id in keep_names:
                new_body.append(node); break
    elif isinstance(node, ast.FunctionDef) and node.name in keep_names:
        new_body.append(node)

import os, shutil, datetime
ns = {"__name__": "abe_core", "os": os, "shutil": shutil, "datetime": datetime,
      "base64": base64, "struct": __import__("struct")}
exec(compile(ast.Module(body=new_body, type_ignores=[]), "<abe_core>", "exec"), ns)
abe = ns

XOR_MASK = abe["XOR_MASK"]
def fresh_copy(): return HEALTHY.read_bytes()
def load(path):
    raw = Path(path).read_text(encoding="utf-8").replace("\n","").strip()
    while len(raw) % 4 != 0: raw = raw[:-1]
    return bytearray(base64.b64decode(raw))
def save(path, binary):
    Path(path).write_text(base64.b64encode(binary).decode(), encoding="utf-8")

def decode_varint_xor(data, offset=0):
    """XOR'd varint decoder."""
    result = 0; shift = 0; i = offset
    while i < len(data):
        b = data[i]; result |= (b & 0x7F) << shift; i += 1
        if not (b & 0x80): return result ^ XOR_MASK, i - offset
        shift += 7
    return None, 0

def get_value_at_field(binary, key, target_field):
    """Read value of `target_field` (1-indexed field number) for entry with key."""
    pos = binary.find(b'\x0A' + bytes([len(key)]) + key)
    if pos == -1: return None
    a = pos + 2 + len(key)
    while a < len(binary) - 1:
        tag = binary[a]; wire = tag & 0x07; fn = tag >> 3
        a += 1
        if wire == 0:
            v, n = decode_varint_xor(binary, a)
            if fn == target_field: return v
            a += n
        elif wire == 2:
            L, n = decode_varint_xor(binary, a); a += n + L
        elif wire == 5: a += 4
        elif wire == 1: a += 8
        else: break
        # Stop at next entry boundary
        if a < len(binary) and binary[a] == 0x0A: break
    return None

def banner(t): print(f"\n\033[1m=== {t} ===\033[0m")

# === TESTS ===
def t1_roundtrip():
    banner("T1 encode/decode round-trip")
    fails = []
    for v in [0, 1, 100, 50000, 999999, 195225787]:
        enc = abe["encode_varint"](v)
        dec, n = abe["decode_varint"](enc)
        ok = dec == v and n == len(enc)
        if not ok: fails.append(v)
    print(f"  → {'PASS' if not fails else 'FAIL: ' + str(fails)}")
    return not fails

def t2_tool_patches_field2_not_field3():
    """THE KEY BUG: tool patches the flag, not the value."""
    banner("T2 (BUG DEMO) tool patches field 2 (flag), game reads field 3 (value)")
    p = WORKDIR / "t2.txt"; p.write_bytes(fresh_copy())
    b = load(p)

    before_field2 = get_value_at_field(b, b"lucky_coin", 2)
    before_field3 = get_value_at_field(b, b"lucky_coin", 3)
    print(f"  Before: lucky_coin field-2 (flag) = {before_field2}, field-3 (value) = {before_field3}")

    # Use the tool's own patch function
    ok = abe["patch_single_entry"](b, b"lucky_coin", 0x18, 424242)
    print(f"  patch_single_entry returned: {ok}")
    save(p, b)

    after_field2 = get_value_at_field(load(p), b"lucky_coin", 2)
    after_field3 = get_value_at_field(load(p), b"lucky_coin", 3)
    print(f"  After:  lucky_coin field-2 (flag) = {after_field2}, field-3 (value) = {after_field3}")

    # The bug: field 3 (the value) didn't change!
    bug = (before_field3 == after_field3) and (after_field2 != before_field2)
    if bug:
        print(f"  → CONFIRMED BUG: field 3 (the in-game value) is {after_field3}, unchanged.")
        print(f"     Tool wrote 424242 into the FLAG byte. In-game currency is still {after_field3}.")
    else:
        print(f"  → Unexpected: tool actually changed the value (no bug here).")
    return bug

def t3_size_drift_on_flag_patches():
    """Tool patches 1-byte flag with multi-byte encoded varint — file grows."""
    banner("T3 file-size corruption: encoded varint may not fit original byte budget")
    p = WORKDIR / "t3.txt"; p.write_bytes(fresh_copy())
    sz_before = len(load(p))
    # Lucky_coin flag is 1 byte. New varint for 424242 is 4 bytes. Patch should grow by 3.
    binary = load(p)
    abe["patch_single_entry"](binary, b"lucky_coin", 0x18, 424242)
    save(p, binary)
    sz_after = len(load(p))
    print(f"  Size before: {sz_before}, after patching lucky_coin=424242: {sz_after}, delta: {sz_after - sz_before}")
    print(f"  → SIZE CHANGED by {sz_after - sz_before} bytes — base64 length also changes!")
    return sz_after != sz_before

def t4_correct_patch_via_field3():
    """Verify that patching field 3 directly DOES change the value."""
    banner("T4 (positive control) patching field 3 directly changes the value")
    p = WORKDIR / "t4.txt"; p.write_bytes(fresh_copy())
    b = load(p)
    pos = b.find(b'\x0A' + bytes([len(b'lucky_coin')]) + b'lucky_coin')
    a = pos + 2 + len(b'lucky_coin')
    # skip tag 0x10 and its varint
    a += 1  # tag 0x10
    _, n = decode_varint_xor(b, a); a += n  # skip flag varint
    # now a points at tag 0x18
    assert b[a] == 0x18, f"expected 0x18 got 0x{b[a]:02X}"
    a += 1  # tag
    cur, n = decode_varint_xor(b, a)
    print(f"  Patching lucky_coin field 3: current = {cur}")
    new_enc = abe["encode_varint"](999999)
    b[a:a+n] = new_enc
    save(p, b)
    after = get_value_at_field(load(p), b"lucky_coin", 3)
    print(f"  After correct patch: field-3 = {after}")
    ok = after == 999999
    print(f"  → {'PASS' if ok else 'FAIL'}")
    return ok

def t5_experience_value():
    banner("T5 actual current values from healthy save")
    for key in [b"lucky_coin", b"gold", b"friendship_essence", b"experience"]:
        f2 = get_value_at_field(load(HEALTHY), key, 2)
        f3 = get_value_at_field(load(HEALTHY), key, 3)
        print(f"  {key.decode():25s} field-2(flag)={f2}, field-3(value)={f3}")
    return True

if __name__ == "__main__":
    results = {}
    for t in [t1_roundtrip, t2_tool_patches_field2_not_field3,
              t3_size_drift_on_flag_patches, t4_correct_patch_via_field3,
              t5_experience_value]:
        try:
            results[t.__name__] = t()
        except Exception as e:
            results[t.__name__] = False
            print(f"  EXCEPTION: {e}"); traceback.print_exc()
    banner("SUMMARY")
    for name, ok in results.items():
        print(f"  {name}: {'PASS' if ok else 'FAIL'}")
