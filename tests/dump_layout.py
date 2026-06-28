"""Dump actual byte layout around lucky_coin in the healthy save."""
import base64
from pathlib import Path

HEALTHY = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_021847")
raw = HEALTHY.read_text(encoding="utf-8").replace("\n","").strip()
while len(raw) % 4 != 0: raw = raw[:-1]
b = bytearray(base64.b64decode(raw))

for key in [b"lucky_coin", b"gold", b"friendship_essence", b"experience", b"skin_knight"]:
    print(f"\n--- {key.decode()} ---")
    i = 0
    while True:
        pos = b.find(key, i)
        if pos == -1: break
        # Show context: -3 to +20
        start = max(0, pos-3); end = min(len(b), pos+len(key)+20)
        ctx = b[start:end]
        print(f"  offset {pos}: " + " ".join(f"{x:02X}" for x in ctx))
        # Show what's the varint after tag 0x10
        a = pos + len(key)
        if a < len(b) and b[a] == 0x10:
            # Decode varint at a+1
            j = a+1; val=0; shift=0
            while j < len(b):
                by = b[j]; val |= (by & 0x7F) << shift; j+=1
                if not (by & 0x80): break
                shift += 7
            print(f"    tag=0x10, raw varint bytes: {' '.join(f'{x:02X}' for x in b[a+1:j])} → raw value={val:#x}")
            print(f"    XOR with 0x{XOR_MASK:x} → {val ^ 0xBA2E8BA}")
        elif a < len(b):
            print(f"    byte AFTER key: 0x{b[a]:02X}  (NOT 0x10 — pattern \\x10\\x01 won't match!)")
        i = pos + 1
    pat = b'\x0A' + bytes([len(key)]) + key + b'\x10\x01'
    patpos = b.find(pat)
    print(f"  Pattern {pat.hex()} found at: {patpos}")

XOR_MASK = 0xBA2E8BA
