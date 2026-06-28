"""Scan keys in the actual save file used by regression test."""
import base64
import re
from pathlib import Path

HEALTHY = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_021847")
raw = HEALTHY.read_text(encoding="utf-8").replace("\n", "").strip()
while len(raw) % 4 != 0:
    raw = raw[:-1]
binary = bytearray(base64.b64decode(raw))
print(f"File size: {len(binary)} bytes (base64 chars: {len(raw)})")

# Pull all printable ASCII runs of length >= 4
text = binary.decode('latin1', errors='replace')
strings = re.findall(r'[\x20-\x7e]{4,}', text)

print(f"\n--- Looking for expected keys ---")
expected = ['lucky_coin', 'gold', 'friendship_essence', 'experience',
            'skin_knight', 'recipe_', 'tutorial_', 'unlock_', 'hotspot_',
            'resource_', 'ingredient_', 'potion_', 'mastery_',
            'snoutling', 'coin', 'essence', 'potion', 'skin_', 'bird_', 'red_']
for e in expected:
    matches = [s for s in strings if e in s]
    print(f"  {e!r:30s} -> {len(matches)} matches"
          + (f"  e.g. {matches[:3]}" if matches else ""))

# Show all unique field-1 strings (tag 0x0A)
print("\n--- All field-1 strings (tag 0x0A) with length 4..40 ---")
i = 0
field1_strings = []
while i < len(binary) - 4:
    if binary[i] == 0x0A:
        L = binary[i + 1]
        if 4 <= L <= 40 and i + 2 + L <= len(binary):
            try:
                s = binary[i + 2:i + 2 + L].decode('ascii')
                if all(c.isalnum() or c in '_-.' for c in s):
                    field1_strings.append((i, s))
            except UnicodeDecodeError:
                pass
    i += 1

unique_strs = sorted(set(s for _, s in field1_strings))
print(f"Unique field-1 string values: {len(unique_strs)}")
for s in unique_strs[:40]:
    print(f"  {s}")
if len(unique_strs) > 40:
    print(f"  ... ({len(unique_strs)-40} more)")

# Also look for raw substring matches (no 0x0A tag required)
print("\n--- Raw substring matches (any occurrence in binary) ---")
for e in ['skin_knight', 'skin_mage', 'recipe_flotsam', 'unlock_rage',
          'experience', 'lucky_coin', 'friendship_essence', 'mastery_',
          'potion_xp_01', 'resource_wood', 'tutorial_']:
    positions = []
    start = 0
    while True:
        pos = binary.find(e.encode(), start)
        if pos == -1: break
        positions.append(pos)
        start = pos + 1
    print(f"  {e!r:30s} -> {len(positions)} hits"
          + (f"  first @ {positions[0]}, context: ...{binary[max(0,positions[0]-3):positions[0]+len(e)+5]!r}..." if positions else ""))