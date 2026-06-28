"""Test the actual patch functions on a healthy save — does each one really work?"""
import ast
import base64
import os
import shutil
import datetime
import struct
import sys
import traceback
from pathlib import Path

REPO = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main")
HEALTHY = REPO / "backups" / "player_backup_20260628_021847"
WORKDIR = REPO / "tests"

SRC = (REPO / "abe_allstars_currency_hack.py").read_text(encoding="utf-8")
tree = ast.parse(SRC)
keep = {"XOR_MASK","encode_varint","decode_varint","find_exact_key_block","find_all_key_blocks",
        "patch_single_entry","patch_all_entries","encode_varint_raw","decode_varint_raw",
        "pb_tag","pb_len_delimited","pb_varint","pb_float","build_tutorial_tracks_field",
        "build_experience_field","skip_top_fields","get_end_of_message",
        "inject_appended_fields","patch_hotspots","FLAG_UNLOCKED","MAX_RESOURCE",
        "CURRENCY_ENTRIES","SKIN_KEYS","RECIPE_KEYS","TUTORIAL_KEYS","UNLOCK_KEYS",
        "RESOURCE_KEYS","INGREDIENT_KEYS","POTION_KEYS","MASTERY_KEYS","EVENT_KEYS",
        "ALL_KNOWN_KEYS_TAG18","load_save","save_save","backup_save",
        "patch_currency","patch_unlock_flags","patch_max_resources","patch_experience_max",
        "patch_mastery_max"}
new_body = []
for node in tree.body:
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id in keep: new_body.append(node); break
    elif isinstance(node, ast.FunctionDef) and node.name in keep:
        new_body.append(node)
ns = {"__name__":"abe","__file__":str(REPO / "abe_allstars_currency_hack.py"),
      "os":os,"shutil":shutil,"datetime":datetime,
      "base64":base64,"struct":struct}
exec(compile(ast.Module(body=new_body, type_ignores=[]), "<abe>","exec"), ns)
abe = ns
XOR_MASK = abe["XOR_MASK"]

def load(path):
    raw = Path(path).read_text(encoding="utf-8").replace("\n","").strip()
    while len(raw) % 4 != 0: raw = raw[:-1]
    return bytearray(base64.b64decode(raw))
def save(path, binary):
    Path(path).write_text(base64.b64encode(binary).decode(), encoding="utf-8")
def fresh(): return HEALTHY.read_bytes()

def decode_xor_at(d, off):
    r = 0; sh = 0; i = off
    while i < len(d):
        b = d[i]; r |= (b & 0x7F) << sh; i += 1
        if not (b & 0x80): return r ^ XOR_MASK, i - off
        sh += 7
    return None, 0

def get_all_field_values(binary, key):
    """Parse ALL varint fields after the key."""
    pos = binary.find(b'\x0A' + bytes([len(key)]) + key)
    if pos == -1: return None
    a = pos + 2 + len(key)
    out = {}
    while a < len(binary) - 1:
        tag = binary[a]; wire = tag & 0x07; fn = tag >> 3
        if wire == 0:
            v, n = decode_xor_at(binary, a + 1)
            out[fn] = v; a += 1 + n
        elif wire == 2:
            L, n = decode_xor_at(binary, a + 1); a += 1 + n + L
        elif wire == 5: a += 1 + 4
        elif wire == 1: a += 1 + 8
        else: break
        if a < len(binary) and binary[a] == 0x0A: break
    return out

def run_test(label, before_keys, after_keys, expected_change):
    p = WORKDIR / f"test_{abs(hash(label))}.txt"
    p.write_bytes(fresh())
    b = load(p)
    before = {k: get_all_field_values(b, k) for k in before_keys}
    yield p
    try:
        b = load(p)
        after = {k: get_all_field_values(b, k) for k in after_keys}
        print(f"  {label}")
        for k in before_keys[:3]:
            print(f"    {k.decode():25s}  before={before[k]}  after={after.get(k)}")
    finally:
        pass

def t_currency():
    print("\n=== T_CURRENCY: patch_currency({Lucky:50000, Snout:999999, Essence:33333}) ===")
    p = WORKDIR / "tc.txt"; p.write_bytes(fresh())
    before = {e["label"]: get_all_field_values(load(p), e["key"]) for e in abe["CURRENCY_ENTRIES"]}
    print("  BEFORE:")
    for k,v in before.items(): print(f"    {k:25s} {v}")
    abe["patch_currency"](str(p), {"Lucky Coins":50000, "Snoutlings":999999, "Friendship Essence":33333})
    after = {e["label"]: get_all_field_values(load(p), e["key"]) for e in abe["CURRENCY_ENTRIES"]}
    print("  AFTER:")
    for k,v in after.items(): print(f"    {k:25s} {v}")
    print("  Size:", len(load(p)), "(was 11329)")

def t_experience():
    print("\n=== T_EXPERIENCE: patch_experience_max ===")
    p = WORKDIR / "tx.txt"; p.write_bytes(fresh())
    print("  Before experience:", get_all_field_values(load(p), b"experience"))
    ok = abe["patch_experience_max"](str(p))
    print("  After experience:", get_all_field_values(load(p), b"experience"))
    print("  Returned:", ok, "  Size:", len(load(p)))

def t_unlock_skins():
    print("\n=== T_UNLOCK_SKINS: patch_unlock_flags(SKIN_KEYS) ===")
    p = WORKDIR / "ts.txt"; p.write_bytes(fresh())
    before_skin = {k: get_all_field_values(load(p), k) for k in abe["SKIN_KEYS"][:5]}
    print("  BEFORE first 5 skins:", before_skin)
    s, nf, f = abe["patch_unlock_flags"](str(p), abe["SKIN_KEYS"])
    print(f"  Result: success={s}, not_found={nf}, failed={f}")
    after_skin = {k: get_all_field_values(load(p), k) for k in abe["SKIN_KEYS"][:5]}
    print("  AFTER first 5 skins:", after_skin)
    print(f"  Size: {len(load(p))} (was 11329)")

def t_unlock_recipes():
    print("\n=== T_UNLOCK_RECIPES: patch_unlock_flags(RECIPE_KEYS) ===")
    p = WORKDIR / "tr.txt"; p.write_bytes(fresh())
    s, nf, f = abe["patch_unlock_flags"](str(p), abe["RECIPE_KEYS"])
    print(f"  Result: success={s}, not_found={nf}, failed={f}")
    print(f"  Size: {len(load(p))} (was 11329)")

def t_unlock_progression():
    print("\n=== T_UNLOCK_PROGRESSION: patch_unlock_flags(UNLOCK_KEYS) ===")
    p = WORKDIR / "tu.txt"; p.write_bytes(fresh())
    s, nf, f = abe["patch_unlock_flags"](str(p), abe["UNLOCK_KEYS"])
    print(f"  Result: success={s}, not_found={nf}, failed={f}")

def t_max_resources():
    print("\n=== T_MAX_RESOURCES: patch_max_resources(RESOURCE_KEYS) ===")
    p = WORKDIR / "tmr.txt"; p.write_bytes(fresh())
    print("  Before resource_wood:", get_all_field_values(load(p), b"resource_wood"))
    n = abe["patch_max_resources"](str(p), abe["RESOURCE_KEYS"])
    print(f"  Patched {n}")
    print("  After resource_wood:", get_all_field_values(load(p), b"resource_wood"))

def t_mastery():
    print("\n=== T_MASTERY: patch_mastery_max ===")
    p = WORKDIR / "tma.txt"; p.write_bytes(fresh())
    print("  Before mastery_all:", get_all_field_values(load(p), b"mastery_all"))
    n = abe["patch_mastery_max"](str(p))
    print(f"  Patched {n}")
    print("  After mastery_all:", get_all_field_values(load(p), b"mastery_all"))

def t_hotspots():
    print("\n=== T_HOTSPOTS: patch_hotspots(fp, 11) ===")
    p = WORKDIR / "th.txt"; p.write_bytes(fresh())
    def count(binary):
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
    print("  Before states:", count(load(p)))
    n = abe["patch_hotspots"](str(p), 11)
    print("  Patched", n)
    print("  After states:", count(load(p)))

if __name__ == "__main__":
    for fn in [t_currency, t_experience, t_unlock_skins, t_unlock_recipes,
               t_unlock_progression, t_max_resources, t_mastery, t_hotspots]:
        try: fn()
        except Exception as e:
            print(f"  EXCEPTION in {fn.__name__}: {e}"); traceback.print_exc()
