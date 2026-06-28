import base64
from pathlib import Path
p = Path(r'C:\Users\lehoa\Downloads\ABE-AllStars-Currency-Hack-main\backups\player_backup_20260628_021847')
raw = p.read_text(encoding='utf-8').replace(chr(10),'').strip()
while len(raw) % 4 != 0: raw = raw[:-1]
b = bytearray(base64.b64decode(raw))
positions = []
pos = 0
while True:
    pos = b.find(b'hotspot_001_camp', pos)
    if pos == -1: break
    positions.append(pos); pos += 1
print('hotspot_001_camp positions:', positions)
for pp in positions:
    start = pp-3; end = pp+22
    print(f'  @ {pp}: {" ".join(f"{x:02X}" for x in b[start:end])}')
