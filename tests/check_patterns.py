"""Find what byte patterns actually exist for various key types."""
import base64
from pathlib import Path

HEALTHY = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_021847")
raw = HEALTHY.read_text(encoding="utf-8").replace("\n","").strip()
while len(raw) % 4 != 0: raw = raw[:-1]
b = bytearray(base64.b64decode(raw))

XOR_MASK = 0xBA2E8BA

def dump_entry(binary, key):
    pat = b'\x0A' + bytes([len(key)]) + key
    pos = 0; occ = 0
    while True:
        pos = binary.find(pat, pos)
        if pos == -1: break
        end = min(len(binary), pos + len(key) + 30)
        print(f"  {key.decode():25s} #{occ+1} @ {pos}: {' '.join(f'{x:02X}' for x in binary[pos:end])}")
        occ += 1; pos += 1

# Test with all key categories
for key in [b"lucky_coin", b"gold", b"friendship_essence", b"experience",
            b"skin_knight", b"skin_mage", b"recipe_flotsam", b"recipe_wood",
            b"tutorial_start_intro_battle", b"unlock_rage",
            b"resource_wood", b"ingredient_banana", b"potion_xp_01",
            b"mastery_all", b"event_energy",
            b"hotspot_001_camp"]:
    dump_entry(b, key)
    print()

# Show actual pattern matching for find_exact_key_block
print("="*60)
print("Testing find_exact_key_block for various keys/tags:")
for tag in [0x10, 0x18, 0x22]:
    print(f"\n--- tag=0x{tag:02X} ---")
    for key in [b"lucky_coin", b"skin_knight", b"recipe_flotsam",
                b"unlock_rage", b"resource_wood", b"mastery_all",
                b"hotspot_001_camp"]:
        pat = b'\x0A' + bytes([len(key)]) + key + b'\x10\x01' + bytes([tag])
        pos = b.find(pat)
        if pos >= 0:
            ctx = b[pos:pos+len(pat)+8]
            print(f"  {key.decode():25s} FOUND @ {pos}: {' '.join(f'{x:02X}' for x in ctx)}")
        else:
            print(f"  {key.decode():25s} NOT FOUND with pattern tag=0x{tag:02X}")
