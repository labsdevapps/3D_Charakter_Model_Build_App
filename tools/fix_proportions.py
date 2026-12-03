#!/usr/bin/env python3
"""Kol oranlarını standart insan oranına (Drillis-Contini) çeker. Boy H, kuru kafa meshinin tepesinden alınır.
  üst kol (omuz→dirsek) = 0.186 H,  ön kol (dirsek→bilek) = 0.146 H,  el (bilek→orta parmak ucu) = 0.108 H
Yalnız eklem konumları (node translation) ölçeklenir; kollara bağlı mesh yoktur, animasyonlar kolda sadece rotasyon kullanır.
Ters bağlama matrisleri (IBM) yeniden hesaplanır. Betik idempotenttir: hedef mutlak uzunluktur, tekrar çalıştırmak aynı sonucu verir.
Kullanim: python3 fix_proportions.py girdi.glb [cikti.glb]"""
import json, struct, sys
import numpy as np
from pathlib import Path

src = Path(sys.argv[1]); dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src
data = src.read_bytes()
jlen = struct.unpack_from("<I", data, 12)[0]
doc = json.loads(data[20:20 + jlen])
off = 20 + jlen
blen = struct.unpack_from("<I", data, off)[0]
B = bytearray(data[off + 8: off + 8 + blen])
N = doc["nodes"]; names = [n.get("name") for n in N]; idx = {n: i for i, n in enumerate(names)}
par = {c: i for i, n in enumerate(N) for c in n.get("children", [])}
for n in N:
    if "rotation" in n or "scale" in n or "matrix" in n:
        if n.get("name") in ("UpperArm_L","UpperArm_R","LowerArm_L","LowerArm_R","Hand_L","Hand_R") or par.get(idx.get(n.get("name")),-1) == idx["Hand_L"]:
            if any(abs(v - e) > 1e-6 for v, e in zip(n.get("rotation", [0,0,0,1]), [0,0,0,1])) or "matrix" in n:
                raise SystemExit("Kol kemiklerinde bind rotasyonu var; bu betik yalnız birim rotasyon için")

def world_pos(i):
    p = np.zeros(3)
    while i is not None:
        p += np.array(N[i].get("translation", [0, 0, 0])); i = par.get(i)
    return p
def subtree(i):
    out = []
    for c in N[i].get("children", []): out += [c] + subtree(c)
    return out

# boy H: kemik/diş malzemeli primitiflerin en yüksek noktası
mats = {i: m.get("name", "").lower() for i, m in enumerate(doc["materials"])}
H = max(doc["accessors"][p["attributes"]["POSITION"]]["max"][1]
        for m in doc["meshes"] for p in m["primitives"] if mats.get(p.get("material")) in ("bone", "teeth"))
print("Boy H = %.1f cm" % (H * 100))
T = {"upper": 0.186 * H, "fore": 0.146 * H, "hand": 0.108 * H}

changed = set()
for s in "LR":
    ua, la, ha = idx["UpperArm_" + s], idx["LowerArm_" + s], idx["Hand_" + s]
    tip = idx["MiddleTip_" + s]
    def scale_local(i, f):
        t = np.array(N[i]["translation"]) * f; N[i]["translation"] = t.tolist(); changed.add(i)
    cur_up = np.linalg.norm(N[la]["translation"]); scale_local(la, T["upper"] / cur_up)
    cur_fo = np.linalg.norm(N[ha]["translation"]); scale_local(ha, T["fore"] / cur_fo)
    cur_hand = np.linalg.norm(world_pos(tip) - world_pos(ha))
    f = T["hand"] / cur_hand
    for c in subtree(ha): scale_local(c, f)
    print(s, "üst kol %.1f→%.1f  ön kol %.1f→%.1f  el %.1f→%.1f cm" % (cur_up*100, T["upper"]*100, cur_fo*100, T["fore"]*100, cur_hand*100, T["hand"]*100))

# IBM'leri değişen eklemler için yeniden hesapla (dünya bind matrisi birim rotasyonlu: yalnız öteleme)
skin = doc["skins"][0]; a = doc["accessors"][skin["inverseBindMatrices"]]; bv = doc["bufferViews"][a["bufferView"]]
base = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
ibm = np.frombuffer(B, dtype="<f4", count=a["count"] * 16, offset=base).reshape(a["count"], 16)   # sütun-öncelikli
for k, jn in enumerate(skin["joints"]):
    if jn in changed:
        M = np.eye(4); M[:3, 3] = world_pos(jn)
        inv = np.linalg.inv(M).T.reshape(16).astype("<f4")      # glTF sütun-öncelikli
        B[base + k * 64: base + k * 64 + 64] = inv.tobytes()

js = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
js += b" " * ((4 - len(js) % 4) % 4)
out = bytearray(struct.pack("<4sII", b"glTF", 2, 0))
out += struct.pack("<I4s", len(js), b"JSON") + js
out += struct.pack("<I4s", len(B), b"BIN\x00") + bytes(B)
struct.pack_into("<I", out, 8, len(out))
dst.write_bytes(out)
print("Oranlar düzeltildi:", dst)
