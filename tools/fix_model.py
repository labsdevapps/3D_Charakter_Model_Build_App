#!/usr/bin/env python3
"""model.glb duzeltici:
  1) Tek kok kemik: 'Root' -> Hips (sahne kokleri: Root + Character)
  2) (SMOOTH=1 ile, deneysel) Yumusak skinning: eklem yakinlarinda agirliklar iki kemik arasinda gecer.
     Mesh'te eklem halkasi yoksa ucgenler gerilir; modeli ureten script'e halka eklemek daha dogru.
Kullanim: python3 fix_model.py girdi.glb cikti.glb
"""
import json, struct, sys
import numpy as np

src, dst = sys.argv[1], sys.argv[2]
d = open(src, 'rb').read()
jl = struct.unpack('<I', d[12:16])[0]
j = json.loads(d[20:20 + jl])
bl = struct.unpack('<I', d[20 + jl:24 + jl])[0]
b = bytearray(d[28 + jl:28 + jl + bl])

nodes = j['nodes']
name2i = {n['name']: i for i, n in enumerate(nodes)}
N = lambda s: name2i[s]

# ---- bind pose dunya konumlari (sadece translation var) ----
parent = {}
for i, n in enumerate(nodes):
    for c in n.get('children', []):
        parent[c] = i
def world(i):
    p = np.array(nodes[i].get('translation', [0, 0, 0]), float)
    return p + world(parent[i]) if i in parent else p
P = {i: world(i) for i in range(len(nodes))}

def view(ai):
    a = j['accessors'][ai]; bv = j['bufferViews'][a['bufferView']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    n = {'VEC3': 3, 'VEC4': 4, 'MAT4': 16, 'SCALAR': 1}[a['type']]
    dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}[a['componentType']]
    return np.frombuffer(b, dtype=dt, count=a['count'] * n, offset=off).reshape(-1, n)  # b yazilabilir

# ---- eklem gecis bolgeleri: (ust kemik, alt kemik, eklem noktasi kemigi, yon, yari genislik) ----
UP = np.array([0, 1, 0.]); DOWN = -UP
def axis(a, c):
    v = P[N(c)] - P[N(a)]; return v / np.linalg.norm(v)
ZONES = [   # (ust, alt, eklem, yon, yari genislik)  - komsu bolgeler birbirine binmemeli
    ('Hips', 'Spine', 'Spine', UP, 0.05),
    ('Spine', 'Chest', 'Chest', UP, 0.07),
    ('Chest', 'Neck', 'Neck', UP, 0.05),
    ('Neck', 'Head', 'Head', UP, 0.03),
    ('Hips', 'UpperLeg_L', 'UpperLeg_L', DOWN, 0.10),
    ('Hips', 'UpperLeg_R', 'UpperLeg_R', DOWN, 0.10),
    ('UpperLeg_L', 'LowerLeg_L', 'LowerLeg_L', DOWN, 0.15),
    ('UpperLeg_R', 'LowerLeg_R', 'LowerLeg_R', DOWN, 0.15),
    ('LowerLeg_L', 'Foot_L', 'Foot_L', DOWN, 0.06),
    ('LowerLeg_R', 'Foot_R', 'Foot_R', DOWN, 0.06),
    ('Chest', 'UpperArm_L', 'UpperArm_L', None, 0.08),
    ('Chest', 'UpperArm_R', 'UpperArm_R', None, 0.08),
    ('UpperArm_L', 'LowerArm_L', 'LowerArm_L', None, 0.10),
    ('UpperArm_R', 'LowerArm_R', 'LowerArm_R', None, 0.10),
    ('LowerArm_L', 'Hand_L', 'Hand_L', None, 0.06),
    ('LowerArm_R', 'Hand_R', 'Hand_R', None, 0.06),
]
zones = []
for a, c, jn, dr, h in ZONES:
    dr = axis(a, c) if dr is None else dr
    zones.append((N(a), N(c), P[N(jn)], dr, h))

def smooth(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)

import os
SMOOTH = os.environ.get('SMOOTH') == '1'   # DENEYSEL: mesh'te eklem halkasi yoksa ucgenleri gerer, varsayilan kapali
J = W = pos = newJ = newW = None
stats = {'blended': 0, 'total': 0}
for prim in j['meshes'][0]['primitives']:
    if not SMOOTH: break
    pos = view(prim['attributes']['POSITION']).astype(float)
    J = view(prim['attributes']['JOINTS_0']); W = view(prim['attributes']['WEIGHTS_0'])
    dom = J[np.arange(len(J)), W.argmax(1)].astype(int)       # baskin kemik
    newJ = np.zeros_like(J); newW = np.zeros_like(W)
    newJ[:, 0] = dom; newW[:, 0] = 1.0
    best = np.full(len(pos), np.inf)
    for a, c, jp, dr, h in zones:
        s = (pos - jp) @ dr                                    # eklemden itibaren yon boyunca mesafe
        ok = ((dom == a) | (dom == c)) & (np.abs(s) < h) & (np.abs(s) < best)
        t = smooth((s + h) / (2 * h))                          # 0 = ust kemik, 1 = alt kemik
        idx = np.where(ok)[0]
        newJ[idx, 0] = a; newJ[idx, 1] = c
        newW[idx, 0] = 1 - t[idx]; newW[idx, 1] = t[idx]
        best[idx] = np.abs(s)[idx]
    stats['blended'] += int((best < np.inf).sum()); stats['total'] += len(pos)
    J[:] = newJ; W[:] = newW.astype(np.float32)

import gc
del J, W, pos, newJ, newW
gc.collect()

# ---- tek kok kemik: Root ----
root = len(nodes)
nodes.append({'name': 'Root', 'children': [name2i['Hips']]})
sk = j['skins'][0]
ibm_old = view(sk['inverseBindMatrices']).copy()
ibm_new = np.vstack([ibm_old, np.eye(4, dtype=np.float32).reshape(1, 16)])   # Root = identity (orijinde)
while len(b) % 4: b.append(0)
off = len(b); b += ibm_new.astype(np.float32).tobytes()
j['bufferViews'].append({'buffer': 0, 'byteOffset': off, 'byteLength': ibm_new.nbytes})
j['accessors'].append({'bufferView': len(j['bufferViews']) - 1, 'componentType': 5126, 'count': len(ibm_new), 'type': 'MAT4'})
sk['inverseBindMatrices'] = len(j['accessors']) - 1
sk['joints'].append(root)
sk['skeleton'] = root
char = name2i['Character']
j['scenes'][0]['nodes'] = [root, char]
j['buffers'][0]['byteLength'] = len(b)

# ---- GLB yaz ----
js = json.dumps(j, separators=(',', ':')).encode()
while len(js) % 4: js += b' '
out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(b))
out += struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(b), 0x004E4942) + bytes(b)
open(dst, 'wb').write(out)
print('yazildi', dst, 'blend:', stats)
