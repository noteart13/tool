"""Verify inject_appended_fields (run_complete_tutorials) is safe."""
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

def load(p):
    raw = Path(p).read_text(encoding="utf-8").replace("\n","").strip()
    while len(raw) % 4 != 0: raw = raw[:-1]
    return bytearray(base64.b64decode(raw))

def t_inject_tutorials():
    print("\n=== T_INJECT_TUTORIALS: inject_appended_fields with build_tutorial_tracks_field ===")
    p = WORKDIR / "tinj.txt"; p.write_bytes(HEALTHY.read_bytes())
    sz0 = len(load(p))
    print(f"  Before size: {sz0}")
    TUTORIAL_KEY_STRINGS = [t.decode() for t in abe["TUTORIAL_KEYS"]]
    n = abe["inject_appended_fields"](str(p), abe["build_tutorial_tracks_field"](TUTORIAL_KEY_STRINGS))
    sz1 = len(load(p))
    print(f"  After size:  {sz1}  (+{sz1-sz0})")
    # Check if the new bytes are at end of file or somewhere in middle
    before_bytes = load(HEALTHY)
    after_bytes = load(p)
    if after_bytes[:sz0] == before_bytes:
        print(f"  ✓ Original bytes preserved at start")
    else:
        print(f"  ✗ Original bytes MUTATED — corruption!")
    if after_bytes[sz0:] == before_bytes[:sz1-sz0]:
        print(f"  ✗ Appended bytes contain OLD data, not new fields!")
    print(f"  Last 60 bytes: {' '.join(f'{x:02X}' for x in after_bytes[-60:])}")
    # Verify can still find hotspots (top-level structure preserved)
    has_player = b"player" in after_bytes[:50]
    has_hotspot = b"hotspot_001_camp" in after_bytes
    print(f"  player field intact: {has_player}")
    print(f"  hotspot_001_camp intact: {has_hotspot}")

def t_size_invariant_for_currency():
    print("\n=== T_CURRENCY_SIZE: patching currency doesn't change file size ===")
    p = WORKDIR / "tcs.txt"; p.write_bytes(HEALTHY.read_bytes())
    sz0 = len(load(p))
    abe["patch_currency"](str(p), {"Lucky Coins": 1, "Snoutlings": 999999999, "Friendship Essence": 0})
    sz1 = len(load(p))
    print(f"  Before: {sz0}, After: {sz1}, Delta: {sz1-sz0}")
    print(f"  → {'PASS (no size drift)' if sz0 == sz1 else 'WARN (file grew/shrank)'}")

if __name__ == "__main__":
    try: t_inject_tutorials()
    except Exception as e: print(f"EXC: {e}"); traceback.print_exc()
    try: t_size_invariant_for_currency()
    except Exception as e: print(f"EXC: {e}"); traceback.print_exc()
