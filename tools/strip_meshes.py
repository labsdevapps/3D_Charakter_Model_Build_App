#!/usr/bin/env python3
import json
import struct
import sys
from pathlib import Path

src = Path(sys.argv[1])
dst = Path(sys.argv[2])

data = src.read_bytes()
if data[:4] != b"glTF":
    raise SystemExit("Geçersiz GLB dosyası")

offset = 12
chunks = []

while offset < len(data):
    size, kind = struct.unpack_from("<I4s", data, offset)
    chunk = data[offset + 8:offset + 8 + size]
    chunks.append((kind, chunk))
    offset += 8 + size

doc = json.loads(next(c for k, c in chunks if k == b"JSON"))

# Mesh bağlantılarını node'lardan kaldır.
for node in doc.get("nodes", []):
    node.pop("mesh", None)
    node.pop("weights", None)

# Anatomik mesh ve malzemeleri kaldır.
doc.pop("meshes", None)
doc.pop("materials", None)
doc.pop("textures", None)
doc.pop("images", None)
doc.pop("samplers", None)

# Kemikler, skin, inverse bind matrices ve animasyonlar korunur.
json_chunk = json.dumps(
    doc, separators=(",", ":"), ensure_ascii=False
).encode("utf-8")
json_chunk += b" " * ((4 - len(json_chunk) % 4) % 4)

out = bytearray(struct.pack("<4sII", b"glTF", 2, 0))

for kind, chunk in chunks:
    if kind == b"JSON":
        chunk = json_chunk
    out += struct.pack("<I4s", len(chunk), kind)
    out += chunk

struct.pack_into("<I", out, 8, len(out))
dst.write_bytes(out)

print("Mesh'ler kaldırıldı:", dst)
print("Kemikler:", sum(len(s.get("joints", [])) for s in doc.get("skins", [])))
print("Animasyonlar:", [a.get("name") for a in doc.get("animations", [])])
print("Mesh alanı:", "YOK" if "meshes" not in doc else "VAR")
