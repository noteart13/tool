"""Regression test for ABE AllStars Currency Hack.

Captures every bug we found during diagnosis. Re-run after fixes to verify
they're resolved. Each test prints PASS / FAIL with evidence.

Run:  python tests/regression.py
"""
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

# Load pure functions from the GUI module via AST
SRC = (REPO / "abe_allstars_currency_hack.py").read_text(encoding="utf-8")
tree = ast.parse(SRC)
keep = {"XOR_MASK","encode_varint","decode_varint","encode_varint_fixed",
        "find_exact_key_block","find_all_key_blocks",
        "patch_single_entry","patch_all_entries","encode_varint_raw","decode_varint_raw",
        "encode_varint_raw_fixed","pb_tag","pb_len_delimited","pb_varint","pb_float",
        "build_tutorial_tracks_field","build_experience_field","skip_top_fields",
        "get_end_of_message","normalize_base64_text",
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

def fresh(p): p.write_bytes(HEALTHY.read_bytes())
def load(p):
    raw = Path(p).read_text(encoding="utf-8").replace("\n","").strip()
    raw += "=" * (-len(raw) % 4)
    return bytearray(base64.b64decode(raw, validate=True))
def save(p, b): Path(p).write_text(base64.b64encode(b).decode(), encoding="utf-8")

def decode_xor(d, off):
    r = 0; sh = 0; i = off
    while i < len(d):
        b = d[i]; r |= (b & 0x7F) << sh; i += 1
        if not (b & 0x80): return r ^ XOR_MASK, i - off
        sh += 7
    return None, 0

def get_value_field(binary, key, target_field=3):
    """Read value at target_field of entry with given key."""
    pos = binary.find(b'\x0A' + bytes([len(key)]) + key)
    if pos == -1: return None
    a = pos + 2 + len(key)
    while a < len(binary) - 1:
        tag = binary[a]; wire = tag & 0x07; fn = tag >> 3
        a += 1
        if wire == 0:
            v, n = decode_xor(binary, a)
            if fn == target_field: return v
            a += n
        elif wire == 2:
            L, n = decode_xor(binary, a); a += n + L
        elif wire == 5: a += 4
        elif wire == 1: a += 8
        else: break
        if a < len(binary) and binary[a] == 0x0A: break
    return None

# ---- TEST CASES ----
results = []

def case(name, fn):
    try:
        ok, evidence = fn()
        results.append((name, ok, evidence))
    except Exception as e:
        results.append((name, False, f"EXCEPTION: {e}"))
        traceback.print_exc()

def T01_currency_writes_value():
    p = WORKDIR / "r01.txt"; fresh(p)
    b = load(p)
    abe["patch_currency"](str(p), {"Lucky Coins": 50000, "Snoutlings": 999999, "Friendship Essence": 33333})
    a = load(p)
    ok = (get_value_field(a, b"lucky_coin") == 50000 and
          get_value_field(a, b"gold") == 999999 and
          get_value_field(a, b"friendship_essence") == 33333)
    return ok, f"lucky_coin={get_value_field(a, b'lucky_coin')}, gold={get_value_field(a, b'gold')}, essence={get_value_field(a, b'friendship_essence')}"

def T02_currency_doesnt_corrupt_other_keys():
    """Currency patch should not affect other keys' values."""
    p = WORKDIR / "r02.txt"; fresh(p)
    before = {k: get_value_field(load(p), k) for k in [b"experience", b"resource_wood"]}
    abe["patch_currency"](str(p), {"Lucky Coins": 12345})
    after = {k: get_value_field(load(p), k) for k in [b"experience", b"resource_wood"]}
    ok = before == after
    return ok, f"before={before} after={after}"

def T03_skin_unlock_should_change_skins():
    """BUG: 0 of 59 skins found. After fix this should be 59 found + 59 patched."""
    p = WORKDIR / "r03.txt"; fresh(p)
    s, nf, f = abe["patch_unlock_flags"](str(p), abe["SKIN_KEYS"])
    ok = (s == len(abe["SKIN_KEYS"]) and nf == 0)
    return ok, f"success={s}, not_found={nf}, failed={f} (expected all {len(abe['SKIN_KEYS'])} patched)"

def T04_recipe_unlock_should_change_recipes():
    p = WORKDIR / "r04.txt"; fresh(p)
    s, nf, f = abe["patch_unlock_flags"](str(p), abe["RECIPE_KEYS"])
    ok = (s == len(abe["RECIPE_KEYS"]) and nf == 0)
    return ok, f"success={s}, not_found={nf} (expected all {len(abe['RECIPE_KEYS'])} patched)"

def T05_progression_unlock_should_change_unlocks():
    p = WORKDIR / "r05.txt"; fresh(p)
    s, nf, f = abe["patch_unlock_flags"](str(p), abe["UNLOCK_KEYS"])
    ok = (s == len(abe["UNLOCK_KEYS"]) and nf == 0)
    return ok, f"success={s}, not_found={nf} (expected all {len(abe['UNLOCK_KEYS'])} patched)"

def T06_experience_max_should_change_xp():
    p = WORKDIR / "r06.txt"; fresh(p)
    ok_fn = abe["patch_experience_max"](str(p))
    after = get_value_field(load(p), b"experience")
    ok = ok_fn and after == abe["MAX_RESOURCE"]
    return ok, f"returned={ok_fn}, experience={after} (expected {abe['MAX_RESOURCE']})"

def T07_resource_max_should_change_resources():
    p = WORKDIR / "r07.txt"; fresh(p)
    n = abe["patch_max_resources"](str(p), abe["RESOURCE_KEYS"])
    after_wood = get_value_field(load(p), b"resource_wood")
    ok = n >= 1 and after_wood == abe["MAX_RESOURCE"]
    return ok, f"patched={n}, resource_wood={after_wood} (expected {abe['MAX_RESOURCE']})"

def T08_mastery_max_should_change_mastery():
    p = WORKDIR / "r08.txt"; fresh(p)
    n = abe["patch_mastery_max"](str(p))
    after = get_value_field(load(p), b"mastery_all")
    ok = n >= 1 and after is not None
    return ok, f"patched={n}, mastery_all={after}"

def T09_hotspot_patch_works():
    p = WORKDIR / "r09.txt"; fresh(p)
    n = abe["patch_hotspots"](str(p), 11)
    # Verify at least one hotspot moved to state 0x0B
    binary = load(p)
    found = binary.find(b"hotspot_001_camp")
    # After 'hotspot_001_camp' (16 chars) at found+2+16=found+18 is field 2 tag (0x10),
    # and at found+19 is the varint value byte.
    varint_byte_at = found + 2 + 16 + 1  # tag byte + first varint byte
    ok = n >= 1 and found >= 0 and binary[varint_byte_at] == 0x0B
    return ok, f"patched={n}, hotspot_001_camp varint byte at offset {varint_byte_at} = 0x{binary[varint_byte_at]:02X}"

def T10_inject_appended_should_not_truncate():
    """BUG: inject_appended_fields calls get_end_of_message which stops at
    deprecated start-group field, then TRUNCATES the file at that position.
    This loses 1560 bytes of trailing data."""
    p = WORKDIR / "r10.txt"; fresh(p)
    sz0 = len(load(p))
    TUTORIAL_KEY_STRINGS = [t.decode() for t in abe["TUTORIAL_KEYS"]]
    abe["inject_appended_fields"](str(p), abe["build_tutorial_tracks_field"](TUTORIAL_KEY_STRINGS))
    sz1 = len(load(p))
    # file should grow, not shrink — appending tutorial entries should add bytes
    ok = sz1 > sz0
    return ok, f"size before={sz0}, after={sz1}, delta={sz1-sz0} (expected positive growth)"

def T10b_tutorial_entries_are_repeated_fields():
    fields = abe["build_tutorial_tracks_field"](["tutorial_a", "tutorial_b"])
    tag_count = fields.count(b"\x52")
    ok = tag_count == 2
    return ok, f"field-10 tag count={tag_count} (expected 2 repeated map entries)"

def T11_idempotent_patch():
    """Patching same value twice should produce identical files."""
    p = WORKDIR / "r11a.txt"; fresh(p)
    abe["patch_currency"](str(p), {"Lucky Coins": 12345})
    snap1 = load(p)
    p2 = WORKDIR / "r11b.txt"; fresh(p2)
    abe["patch_currency"](str(p2), {"Lucky Coins": 12345})
    abe["patch_currency"](str(p2), {"Lucky Coins": 12345})
    snap2 = load(p2)
    ok = snap1 == snap2
    return ok, f"two patches == one patch? {ok}"

def T12_zero_value_patch():
    """Patching currency to 0 should not corrupt the file."""
    p = WORKDIR / "r12.txt"; fresh(p)
    b = load(p)
    abe["patch_single_entry"](b, b"lucky_coin", 0x18, 0)
    save(p, b)
    v = get_value_field(load(p), b"lucky_coin")
    # Verify hotspot_001_camp still parseable
    pos = load(p).find(b"hotspot_001_camp")
    ok = v == 0 and pos >= 0
    return ok, f"lucky_coin after patch-to-0: {v}, hotspot_001_camp still at offset {pos}"

# ---- RUN ----
case("T01_currency_writes_value", T01_currency_writes_value)
case("T02_currency_doesnt_corrupt_other_keys", T02_currency_doesnt_corrupt_other_keys)
case("T03_skin_unlock_should_change_skins", T03_skin_unlock_should_change_skins)
case("T04_recipe_unlock_should_change_recipes", T04_recipe_unlock_should_change_recipes)
case("T05_progression_unlock_should_change_unlocks", T05_progression_unlock_should_change_unlocks)
case("T06_experience_max_should_change_xp", T06_experience_max_should_change_xp)
case("T07_resource_max_should_change_resources", T07_resource_max_should_change_resources)
case("T08_mastery_max_should_change_mastery", T08_mastery_max_should_change_mastery)
case("T09_hotspot_patch_works", T09_hotspot_patch_works)
case("T10_inject_appended_should_not_truncate", T10_inject_appended_should_not_truncate)
case("T10b_tutorial_entries_are_repeated_fields", T10b_tutorial_entries_are_repeated_fields)
case("T11_idempotent_patch", T11_idempotent_patch)
case("T12_zero_value_patch", T12_zero_value_patch)

# ---- REPORT ----
print("\n" + "="*72)
print("REGRESSION TEST RESULTS")
print("="*72)
passed = sum(1 for _,ok,_ in results if ok)
print(f"\n{passed}/{len(results)} tests passed\n")
for name, ok, ev in results:
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}")
    print(f"       {ev}")
print()
