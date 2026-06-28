"""Dump exact bytes around the parser stop point and at known key locations."""
import base64
from pathlib import Path

HEALTHY = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_021847")
raw = HEALTHY.read_text(encoding="utf-8").replace("\n", "").strip()
while len(raw) % 4 != 0:
    raw = raw[:-1]
binary = bytearray(base64.b64decode(raw))

def hexdump(data, start, length, label=""):
    print(f"\n[{label}] offset {start}-{start+length-1}:")
    for off in range(0, length, 32):
        chunk = data[start+off:start+off+32]
        hex_part = ' '.join(f'{b:02X}' for b in chunk)
        ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
        print(f"  {start+off:5d} | {hex_part:<96} | {ascii_part}")

# Region around pos 9755-9800 (where parser stops)
hexdump(binary, 9750, 80, "AROUND PARSER STOP")

# Region around each known key
for key in [b"skin_knight", b"recipe_flotsam", b"experience",
            b"lucky_coin", b"resource_wood", b"friendship_essence",
            b"tutorial_start_intro_battle"]:
    pos = binary.find(key)
    if pos < 0:
        print(f"\n{key!r}: NOT FOUND")
        continue
    hexdump(binary, pos - 8, 40, f"AROUND {key.decode()}")

# Region around end of file
hexdump(binary, len(binary) - 80, 80, "END OF FILE")