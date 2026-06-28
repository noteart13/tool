"""Check what bytes are at the end of the file vs end of top-level World message."""
import base64
from pathlib import Path

HEALTHY = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_021847")
raw = HEALTHY.read_text(encoding="utf-8").replace("\n","").strip()
while len(raw) % 4 != 0: raw = raw[:-1]
b = bytearray(base64.b64decode(raw))

print(f"File size: {len(b)} bytes")

# Decode top-level structure
pos = 0; field_idx = 0
while pos < len(b):
    if pos >= len(b) - 1: break
    tag = b[pos]; fn = tag >> 3; wire = tag & 0x07
    field_idx += 1
    if wire == 0:
        # varint
        i = pos + 1; val = 0; sh = 0
        while i < len(b):
            by = b[i]; val |= (by & 0x7F) << sh; i += 1
            if not (by & 0x80): break
            sh += 7
        print(f"  pos {pos}: tag=0x{tag:02X} field {fn} wire 0 varint = {val}")
        pos = i
    elif wire == 2:
        # length-delimited
        i = pos + 1; L = 0; sh = 0
        while i < len(b):
            by = b[i]; L |= (by & 0x7F) << sh; i += 1
            if not (by & 0x80): break
            sh += 7
        print(f"  pos {pos}: tag=0x{tag:02X} field {fn} wire 2 length={L}")
        # Show first 30 bytes of payload
        payload = b[i:i+min(L, 30)]
        print(f"          payload start: {' '.join(f'{x:02X}' for x in payload)}")
        pos = i + L
    elif wire == 5:
        print(f"  pos {pos}: tag=0x{tag:02X} field {fn} wire 5 32-bit")
        pos += 5
    elif wire == 1:
        print(f"  pos {pos}: tag=0x{tag:02X} field {fn} wire 1 64-bit")
        pos += 9
    else:
        print(f"  pos {pos}: tag=0x{tag:02X} field {fn} wire {wire} UNKNOWN, stopping")
        break

print(f"\nFinal pos: {pos}, file size: {len(b)}, gap: {len(b) - pos} bytes")
if pos < len(b):
    print(f"Trailing bytes (first 50): {' '.join(f'{x:02X}' for x in b[pos:pos+50])}")
