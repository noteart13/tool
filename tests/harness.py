"""End-to-end harness for ABE AllStars Currency Hack.

Reads the source as text, extracts the pure (non-GUI) function/class definitions
via AST, and exec's them in a clean namespace. This avoids tkinter entirely
and lets us drive every patch function deterministically against fixture saves.
"""
import ast
import base64
import re
import sys
import traceback
from pathlib import Path

REPO = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main")
HEALTHY = REPO / "backups" / "player_backup_20260628_021847"
WORKDIR = REPO / "tests"
WORKDIR.mkdir(exist_ok=True)

SRC = (REPO / "abe_allstars_currency_hack.py").read_text(encoding="utf-8")

# Parse out only pure (non-GUI) top-level definitions
tree = ast.parse(SRC)

keep_names = {
    "XOR_MASK",
    "encode_varint", "decode_varint",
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

# Walk AST and build a sanitized source
new_body = []
for node in tree.body:
    if isinstance(node, ast.Assign):
        # Module-level constants
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id in keep_names:
                new_body.append(node)
                break
    elif isinstance(node, ast.FunctionDef) and node.name in keep_names:
        new_body.append(node)

# Strip references to messagebox (used inside patch_currency) since we stub it
ns = {"__name__": "abe_core"}
exec(compile(ast.Module(body=new_body, type_ignores=[]), "<abe_core>", "exec"), ns)

abe = ns
XOR_MASK = abe["XOR_MASK"]
encode_varint = abe["encode_varint"]
decode_varint = abe["decode_varint"]
find_exact_key_block = abe["find_exact_key_block"]
patch_single_entry = abe["patch_single_entry"]
patch_currency = abe["patch_currency"]
patch_unlock_flags = abe["patch_unlock_flags"]
patch_max_resources = abe["patch_max_resources"]
patch_experience_max = abe["patch_experience_max"]
patch_mastery_max = abe["patch_mastery_max"]
patch_hotspots = abe["patch_hotspots"]
CURRENCY_ENTRIES = abe["CURRENCY_ENTRIES"]
SKIN_KEYS = abe["SKIN_KEYS"]
RECIPE_KEYS = abe["RECIPE_KEYS"]
UNLOCK_KEYS = abe["UNLOCK_KEYS"]
RESOURCE_KEYS = abe["RESOURCE_KEYS"]
INGREDIENT_KEYS = abe["INGREDIENT_KEYS"]
POTION_KEYS = abe["POTION_KEYS"]
MASTERY_KEYS = abe["MASTERY_KEYS"]
FLAG_UNLOCKED = abe["FLAG_UNLOCKED"]
MAX_RESOURCE = abe["MAX_RESOURCE"]

# === helpers ===
def fresh_copy():
    return HEALTHY.read_bytes()

def load(path):
    raw = Path(path).read_text(encoding="utf-8").replace("\n","").strip()
    while len(raw) % 4 != 0: raw = raw[:-1]
    return bytearray(base64.b64decode(raw))

def save(path, binary):
    Path(path).write_text(base64.b64encode(binary).decode(), encoding="utf-8")

def decode_xor_at(data, offset):
    result = 0; shift = 0; i = offset
    while i < len(data):
        b = data[i]; result |= (b & 0x7F) << shift; i += 1
        if not (b & 0x80): return result ^ XOR_MASK, i - offset
        shift += 7
    return None, 0

def get_kv(binary, key_bytes):
    """Find first KV entry for key, return decoded XOR'd value or None."""
    pat = b'\x0A' + bytes([len(key_bytes)]) + key_bytes
    pos = binary.find(pat)
    if pos == -1: return None
    a = pos + 2 + len(key_bytes)
    if a >= len(binary) or binary[a] != 0x10: return None
    v, _ = decode_xor_at(binary, a+1)
    return v

def banner(t): print(f"\n\033[1m=== {t} ===\033[0m")

# === tests ===
def t1_roundtrip():
    banner("T1 encode/decode round-trip")
    fails = []
    for v in [0, 1, 100, 50000, 999999, 195225787]:
        enc = abe["encode_varint"](v)
        dec, n = abe["decode_varint"](enc)
        ok = dec == v and n == len(enc)
        print(f"  {v} → {bytes(enc).hex()} → {dec}  {'OK' if ok else 'FAIL'}")
        if not ok: fails.append(v)
    return len(fails) == 0

def t2_currency_actually_writes():
    banner("T2 patch_single_entry writes the correct value")
    p = WORKDIR / "t2.txt"; p.write_bytes(fresh_copy())
    b = load(p)
    before = {e["label"]: get_kv(b, e["key"]) for e in CURRENCY_ENTRIES}
    print(f"  Before: {before}")
    for e in CURRENCY_ENTRIES:
        ok = patch_single_entry(b, e["key"], e["tag"], 424242)
        print(f"    patch_single_entry({e['key']!r}, {e['tag']:#x}) → {ok}")
    save(p, b)
    after = {e["label"]: get_kv(load(p), e["key"]) for e in CURRENCY_ENTRIES}
    print(f"  After:  {after}")
    ok = all(v == 424242 for v in after.values())
    print(f"  → {'PASS' if ok else 'FAIL'}")
    return ok

def t3_experience_max():
    banner("T3 patch_experience_max")
    p = WORKDIR / "t3.txt"; p.write_bytes(fresh_copy())
    b = load(p)
    print(f"  Before experience = {get_kv(b, b'experience')}")
    ok = patch_experience_max(str(p))
    print(f"  After  experience = {get_kv(load(p), b'experience')}, return={ok}")
    success = get_kv(load(p), b"experience") == MAX_RESOURCE and ok
    print(f"  → {'PASS' if success else 'FAIL'}")
    return success

def t4_unlock_skins():
    banner("T4 patch_unlock_flags on SKIN_KEYS")
    p = WORKDIR / "t4.txt"; p.write_bytes(fresh_copy())
    before_vals = {k: get_kv(load(p), k) for k in SKIN_KEYS[:5]}
    print(f"  Before (first 5): {before_vals}")
    s, nf, f = patch_unlock_flags(str(p), SKIN_KEYS)
    after_vals = {k: get_kv(load(p), k) for k in SKIN_KEYS[:5]}
    print(f"  After  (first 5): {after_vals}")
    print(f"  success={s}, not_found={nf}, failed={f}")
    ok = (s == len(SKIN_KEYS) and f == 0 and
          all(v == FLAG_UNLOCKED for v in after_vals.values()))
    print(f"  → {'PASS' if ok else 'FAIL'}")
    return ok

def t5_max_resources():
    banner("T5 patch_max_resources on RESOURCE_KEYS")
    p = WORKDIR / "t5.txt"; p.write_bytes(fresh_copy())
    before = {k: get_kv(load(p), k) for k in RESOURCE_KEYS[:3]}
    print(f"  Before (first 3): {before}")
    n = patch_max_resources(str(p), RESOURCE_KEYS)
    after = {k: get_kv(load(p), k) for k in RESOURCE_KEYS[:3]}
    print(f"  After  (first 3): {after}")
    print(f"  Patched {n}")
    ok = all(v == MAX_RESOURCE for v in after.values() if v is not None)
    print(f"  → {'PASS' if ok else 'FAIL'}")
    return ok

def t6_size_invariant():
    banner("T6 file size should stay the same (varint-only patches)")
    p = WORKDIR / "t6.txt"; p.write_bytes(fresh_copy())
    sz0 = len(load(p))
    patch_currency(str(p), {"Lucky Coins": 50000, "Snoutlings": 500000, "Friendship Essence": 10000})
    sz1 = len(load(p))
    patch_experience_max(str(p))
    sz2 = len(load(p))
    patch_mastery_max(str(p))
    sz3 = len(load(p))
    print(f"  Before: {sz0}, after currency: {sz1}, after xp: {sz2}, after mastery: {sz3}")
    ok = sz0 == sz1 == sz2 == sz3
    print(f"  → {'PASS' if ok else 'FAIL: varint bytes count changed — potential size drift on in-place patches'}")
    return ok

def t7_hotspot():
    banner("T7 patch_hotspots")
    p = WORKDIR / "t7.txt"; p.write_bytes(fresh_copy())
    def count_states(binary):
        states = {}; i = 0
        while i < len(binary) - 10:
            if binary[i] == 0x0A:
                L = binary[i+1]
                if 8 <= L <= 60 and i+2+L <= len(binary):
                    try:
                        s = binary[i+2:i+2+L].decode('ascii')
                        if s.startswith('hotspot_'):
                            a = i+2+L
                            if a < len(binary) and binary[a] == 0x10:
                                states[binary[a+1]] = states.get(binary[a+1], 0) + 1
                            i = a; continue
                    except: pass
            i += 1
        return states
    sb = count_states(load(p))
    print(f"  Before: {sb}")
    n = patch_hotspots(str(p), 11)
    sa = count_states(load(p))
    print(f"  After:  {sa}")
    print(f"  Patched {n}")
    ok = sa.get(0x0B, 0) >= sb.get(0x0B, 0)
    print(f"  → {'PASS' if ok else 'FAIL'}")
    return ok

def t8_double_run_idempotency():
    banner("T8 idempotency: running same patch twice should be safe")
    p = WORKDIR / "t8.txt"; p.write_bytes(fresh_copy())
    patch_currency(str(p), {"Lucky Coins": 12345})
    snap1 = load(p)
    patch_currency(str(p), {"Lucky Coins": 12345})
    snap2 = load(p)
    ok = snap1 == snap2
    print(f"  → {'PASS' if ok else 'FAIL (double-patch changed bytes)'}")
    return ok

def t9_zero_value():
    banner("T9 patching to value 0 (boundary)")
    p = WORKDIR / "t9.txt"; p.write_bytes(fresh_copy())
    patch_single_entry(load := load(p), b"lucky_coin", 0x18, 0)
    save(p, load)
    v = get_kv(load(p), b"lucky_coin")
    print(f"  After patch to 0, lucky_coin = {v}")
    ok = v == 0
    print(f"  → {'PASS' if ok else 'FAIL'}")
    return ok

def t10_experience_max_resource():
    banner("T10 spot-check: in healthy save, lucky_coin current value readable?")
    p = WORKDIR / "t10.txt"; p.write_bytes(fresh_copy())
    b = load(p)
    for k in [b"lucky_coin", b"gold", b"friendship_essence", b"experience"]:
        print(f"  {k.decode()}: current = {get_kv(b, k)}")
    return True

if __name__ == "__main__":
    results = {}
    tests = [t1_roundtrip, t2_currency_actually_writes, t3_experience_max,
             t4_unlock_skins, t5_max_resources, t6_size_invariant,
             t7_hotspot, t8_double_run_idempotency, t9_zero_value, t10_experience_max_resource]
    for t in tests:
        try:
            results[t.__name__] = t()
        except Exception as e:
            results[t.__name__] = False
            print(f"  EXCEPTION: {e}")
            traceback.print_exc()

    banner("SUMMARY")
    for name, ok in results.items():
        print(f"  {name}: {'PASS' if ok else 'FAIL'}")
