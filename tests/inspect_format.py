"""Inspect actual save format around known keys to verify the encoding assumptions."""
import base64
from pathlib import Path

BACKUP = Path(r"C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_025332")

raw = BACKUP.read_text(encoding="utf-8").replace("\n", "").strip()
while len(raw) % 4 != 0:
    raw = raw[:-1]
binary = bytearray(base64.b64decode(raw))
print(f"Save size: {len(binary)} bytes")

XOR_MASK = 0xBA2E8BA

def decode_varint_raw(data, offset=0):
    result = 0
    shift = 0
    i = offset
    while i < len(data):
        b = data[i]
        result |= (b & 0x7F) << shift
        i += 1
        if not (b & 0x80):
            return result, i - offset
        shift += 7
    return None, 0

def decode_varint_xor(data, offset=0):
    v, n = decode_varint_raw(data, offset)
    if v is None:
        return None, 0
    return v ^ XOR_MASK, n

# Look for lucky_coin
key = b"lucky_coin"
i = 0
hits = []
while True:
    pos = binary.find(key, i)
    if pos == -1:
        break
    hits.append(pos)
    i = pos + 1

print(f"\nFound {len(hits)} occurrences of '{key.decode()}':")
for p in hits[:3]:
    print(f"\n  At offset {p}:")
    # Show 30 bytes before and 40 after
    start = max(0, p - 6)
    end = min(len(binary), p + len(key) + 40)
    print(f"  Bytes [{start}..{end}]:")
    print(f"  {' '.join(f'{b:02X}' for b in binary[start:end])}")
    # Try parsing: tag 0x0A at pos-2 means field 1, then length
    if p >= 2 and binary[p-2] == 0x0A:
        keylen = binary[p-1]
        # Now what's the next tag byte?
        after_key = p + keylen
        if after_key < len(binary):
            tag = binary[after_key]
            print(f"  After key (tag byte): 0x{tag:02X}")
            # Try both raw and XOR decode
            v_raw, n_raw = decode_varint_raw(binary, after_key + 1)
            v_xor, n_xor = decode_varint_xor(binary, after_key + 1)
            print(f"  Raw decode at {after_key+1}: value={v_raw} len={n_raw}")
            print(f"  XOR decode at {after_key+1}: value={v_xor} len={n_xor}")

# Same for 'gold'
key = b"gold"
i = 0
hits = []
while True:
    pos = binary.find(key, i)
    if pos == -1:
        break
    hits.append(pos)
    i = pos + 1
print(f"\nFound {len(hits)} occurrences of 'gold':")
for p in hits[:3]:
    start = max(0, p - 6)
    end = min(len(binary), p + len(key) + 40)
    print(f"  At {p}: {' '.join(f'{b:02X}' for b in binary[start:end])}")
    if p >= 2 and binary[p-2] == 0x0A:
        keylen = binary[p-1]
        after_key = p + keylen
        if after_key < len(binary):
            tag = binary[after_key]
            v_raw, n_raw = decode_varint_raw(binary, after_key + 1)
            v_xor, n_xor = decode_varint_xor(binary, after_key + 1)
            print(f"  tag=0x{tag:02X}, raw={v_raw} (len={n_raw}), xor={v_xor} (len={n_xor})")

# Look for experience key
key = b"experience"
pos = binary.find(key)
print(f"\n'experience' at offset {pos}")
if pos >= 0:
    start = max(0, pos - 6)
    end = min(len(binary), pos + len(key) + 40)
    print(f"  Bytes: {' '.join(f'{b:02X}' for b in binary[start:end])}")

# Dump first 200 bytes
print(f"\nFirst 80 bytes hex: {' '.join(f'{b:02X}' for b in binary[:80])}")
print(f"First 80 bytes repr: {binary[:80]!r}")
