"""Grep for any currency/resource/skin-like keys in the save."""
import base64
import re
from pathlib import Path

BACKUP = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_025332")
raw = BACKUP.read_text(encoding="utf-8").replace("\n", "").strip()
while len(raw) % 4 != 0:
    raw = raw[:-1]
binary = bytearray(base64.b64decode(raw))

# Pull all printable ASCII runs of length >= 4
text = binary.decode('latin1', errors='replace')
strings = re.findall(r'[\x20-\x7e]{4,}', text)

# Categorize
print(f"Total strings extracted: {len(strings)}")
print(f"\n--- Looking for expected keys ---")
expected = ['lucky_coin', 'gold', 'friendship_essence', 'experience',
            'skin_knight', 'recipe_', 'tutorial_', 'unlock_', 'hotspot_',
            'resource_', 'ingredient_', 'potion_', 'mastery_',
            'snoutling', 'coin', 'essence']
for e in expected:
    matches = [s for s in strings if e in s]
    print(f"  {e!r:30s} → {len(matches)} matches" + (f"  e.g. {matches[:3]}" if matches else ""))

# Show all unique hotspots
hotspots = sorted({s for s in strings if s.startswith('hotspot_')})
print(f"\nUnique hotspot_* strings: {len(hotspots)}")

# Show ALL string field contents (tag 0x0A)
print("\n--- All field-1 strings (tag 0x0A) with length 4..40 ---")
i = 0
field1_strings = []
while i < len(binary) - 4:
    if binary[i] == 0x0A:
        L = binary[i+1]
        if 4 <= L <= 40 and i + 2 + L <= len(binary):
            try:
                s = binary[i+2:i+2+L].decode('ascii')
                if all(c.isalnum() or c in '_-.' for c in s):
                    field1_strings.append((i, s))
            except UnicodeDecodeError:
                pass
    i += 1

# Show unique
unique_strs = sorted(set(s for _, s in field1_strings))
print(f"Unique field-1 string values: {len(unique_strs)}")
for s in unique_strs[:60]:
    print(f"  {s}")
if len(unique_strs) > 60:
    print(f"  ... ({len(unique_strs)-60} more)")
    print("\n--- Last 30 ---")
    for s in unique_strs[-30:]:
        print(f"  {s}")
