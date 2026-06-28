"""Verify hypothesis: tool patches field 2 (flag), but game reads field 3 (value)."""
import base64
from pathlib import Path
import re

HEALTHY = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_021847")
raw = HEALTHY.read_text(encoding="utf-8").replace("\n","").strip()
while len(raw) % 4 != 0: raw = raw[:-1]
b = bytearray(base64.b64decode(raw))

XOR_MASK = 0xBA2E8BA

def decode_varint(data, offset=0):
    """Decode varint (with XOR), return (value, length)."""
    result = 0; shift = 0; i = offset
    while i < len(data):
        b = data[i]; result |= (b & 0x7F) << shift; i += 1
        if not (b & 0x80): return result ^ XOR_MASK, i - offset
        shift += 7
    return None, 0

def parse_entry(binary, key, start=0):
    """Find key and return dict of field_tag → decoded value for following fields."""
    pat = b'\x0A' + bytes([len(key)]) + key
    pos = binary.find(pat, start)
    if pos == -1: return None, {}
    # Start parsing fields right after the key
    a = pos + 2 + len(key)
    fields = {}
    while a < len(binary) - 1:
        tag = binary[a]; wire = tag & 0x07; fn = tag >> 3
        a += 1
        if wire == 0:  # varint
            v, n = decode_varint(binary, a); fields[fn] = v; a += n
        elif wire == 2:  # length-delimited
            L, n = decode_varint(binary, a); a += n + L
        elif wire == 5:  # 32-bit
            a += 4
        elif wire == 1: a += 8
        else: break
        # Stop if next tag seems like a new entry (0x0A field 1 string)
        if a < len(binary) and binary[a] == 0x0A:
            break
    return pos, fields

print(f"Save size: {len(b)} bytes\n")
print("Parsing first occurrence of each key and showing ALL field numbers with values:\n")

for key in [b"lucky_coin", b"gold", b"friendship_essence", b"experience",
            b"skin_knight", b"resource_wood", b"ingredient_banana", b"potion_xp_01"]:
    pos, fields = parse_entry(b, key)
    if pos is None:
        print(f"  {key.decode():25s} NOT FOUND")
        continue
    print(f"  {key.decode():25s} @ {pos} → fields: {fields}")

# Also count ALL occurrences to see duplicates
print("\n\nAll occurrences with fields:")
for key in [b"lucky_coin", b"gold", b"friendship_essence", b"experience"]:
    print(f"\n--- {key.decode()} ---")
    pos = 0; occ = 0
    while True:
        pos = b.find(b'\x0A' + bytes([len(key)]) + key, pos)
        if pos == -1: break
        _, fields = parse_entry(b, key, start=pos)
        print(f"  occ #{occ+1} @ {pos}: {fields}")
        pos += 1; occ += 1
