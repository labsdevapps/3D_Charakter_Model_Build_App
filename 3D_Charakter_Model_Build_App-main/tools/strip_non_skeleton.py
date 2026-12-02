#!/usr/bin/env python3
"""Remove all non-skeleton geometry from a GLB, preserving bone/teeth meshes and skinning."""
import json
import struct
import sys
from pathlib import Path

path = Path(sys.argv[1])
data = path.read_bytes()
if data[:4] != b"glTF":
    raise SystemExit("Not a GLB file")
_, version, total = struct.unpack_from("<4sII", data, 0)
if version != 2 or total != len(data):
    raise SystemExit("Unsupported or invalid GLB")
chunks, offset = [], 12
while offset < len(data):
    size, kind = struct.unpack_from("<I4s", data, offset)
    offset += 8
    chunks.append((kind, data[offset:offset + size]))
    offset += size
doc = json.loads(next(payload for kind, payload in chunks if kind == b"JSON"))
materials = doc.get("materials", [])
keep = [i for i, material in enumerate(materials)
        if material.get("name", "").lower() in ("bone", "teeth")]
if not keep:
    raise SystemExit("No bone/teeth materials found; refusing to strip model")
for mesh in doc.get("meshes", []):
    mesh["primitives"] = [p for p in mesh.get("primitives", [])
                          if p.get("material") in keep]
for mesh in doc.get("meshes", []):
    for primitive in mesh["primitives"]:
        primitive["material"] = keep.index(primitive["material"])
doc["materials"] = [materials[i] for i in keep]
json_payload = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
json_payload += b" " * ((4 - len(json_payload) % 4) % 4)
output = bytearray(struct.pack("<4sII", b"glTF", 2, 0))
for kind, payload in [(b"JSON", json_payload)] + [
        (kind, payload) for kind, payload in chunks if kind != b"JSON"]:
    if kind == b"BIN\\x00":
        payload += b"\\x00" * ((4 - len(payload) % 4) % 4)
    output += struct.pack("<I4s", len(payload), kind) + payload
struct.pack_into("<I", output, 8, len(output))
path.write_bytes(output)
print("Skeleton-only GLB written:", path)
