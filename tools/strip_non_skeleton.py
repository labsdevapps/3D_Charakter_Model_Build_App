#!/usr/bin/env python3
"""GLB'den iskelet dışı her şeyi atar: yalnız 'bone' ve 'teeth' malzemeli mesh'ler kalır.
Kullanılmayan malzeme, doku, görsel, accessor ve bufferView'lar da silinir, BIN yeniden yazılır.
Kullanim: python3 strip_non_skeleton.py girdi.glb [cikti.glb]   (cikti verilmezse girdinin üstüne yazar)"""
import json, struct, sys
from pathlib import Path

src = Path(sys.argv[1]); dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src
data = src.read_bytes()
if data[:4] != b"glTF":
    raise SystemExit("Not a GLB file")
jlen = struct.unpack_from("<I", data, 12)[0]
doc = json.loads(data[20:20 + jlen])
off = 20 + jlen
blen = struct.unpack_from("<I", data, off)[0]
bin_ = data[off + 8: off + 8 + blen]

mats = doc.get("materials", [])
keep = [i for i, m in enumerate(mats) if m.get("name", "").lower() in ("bone", "teeth")]
if not keep:
    raise SystemExit("No bone/teeth materials found; refusing to strip model")
remap = {old: new for new, old in enumerate(keep)}
for mesh in doc["meshes"]:
    mesh["primitives"] = [p for p in mesh["primitives"] if p.get("material") in remap]
    for p in mesh["primitives"]:
        p["material"] = remap[p["material"]]
doc["materials"] = [mats[i] for i in keep]

# kullanılan accessor'lar
used = set()
for mesh in doc["meshes"]:
    for p in mesh["primitives"]:
        used.update(p["attributes"].values())
        if "indices" in p: used.add(p["indices"])
        for t in p.get("targets", []): used.update(t.values())
for sk in doc.get("skins", []):
    if "inverseBindMatrices" in sk: used.add(sk["inverseBindMatrices"])
for an in doc.get("animations", []):
    for s in an["samplers"]: used.update((s["input"], s["output"]))
acc_map = {o: n for n, o in enumerate(sorted(used))}
accs = [doc["accessors"][o] for o in sorted(used)]
bv_used = sorted({a["bufferView"] for a in accs if "bufferView" in a})
bv_map = {o: n for n, o in enumerate(bv_used)}

new_bin = bytearray(); new_bvs = []
for o in bv_used:
    bv = dict(doc["bufferViews"][o])
    while len(new_bin) % 4: new_bin.append(0)
    start = bv.get("byteOffset", 0)
    chunk = bin_[start:start + bv["byteLength"]]
    bv["byteOffset"] = len(new_bin); bv["buffer"] = 0
    new_bin += chunk; new_bvs.append(bv)
while len(new_bin) % 4: new_bin.append(0)
for a in accs:
    if "bufferView" in a: a["bufferView"] = bv_map[a["bufferView"]]
doc["accessors"] = accs; doc["bufferViews"] = new_bvs
doc["buffers"] = [{"byteLength": len(new_bin)}]
for mesh in doc["meshes"]:
    for p in mesh["primitives"]:
        p["attributes"] = {k: acc_map[v] for k, v in p["attributes"].items()}
        if "indices" in p: p["indices"] = acc_map[p["indices"]]
for sk in doc.get("skins", []):
    if "inverseBindMatrices" in sk: sk["inverseBindMatrices"] = acc_map[sk["inverseBindMatrices"]]
for an in doc.get("animations", []):
    for s in an["samplers"]:
        s["input"] = acc_map[s["input"]]; s["output"] = acc_map[s["output"]]

# kemik/diş malzemeleri doku kullanmıyorsa doku ve görseller de gider
tex_used = set()
for m in doc["materials"]:
    pbr = m.get("pbrMetallicRoughness", {})
    for key in ("baseColorTexture", "metallicRoughnessTexture"):
        if key in pbr: tex_used.add(pbr[key]["index"])
    for key in ("normalTexture", "occlusionTexture", "emissiveTexture"):
        if key in m: tex_used.add(m[key]["index"])
if not tex_used:
    for k in ("textures", "images", "samplers"): doc.pop(k, None)

js = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
js += b" " * ((4 - len(js) % 4) % 4)
out = bytearray(struct.pack("<4sII", b"glTF", 2, 0))
out += struct.pack("<I4s", len(js), b"JSON") + js
out += struct.pack("<I4s", len(new_bin), b"BIN\x00") + bytes(new_bin)
struct.pack_into("<I", out, 8, len(out))
dst.write_bytes(out)
print("Skeleton-only GLB written:", dst, len(data), "->", len(out), "bytes")
