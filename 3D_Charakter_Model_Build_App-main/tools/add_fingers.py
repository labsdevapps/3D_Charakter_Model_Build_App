#!/usr/bin/env python3
"""add_fingers.py - model.glb'ye el/parmak kemikleri ekler (her el icin 20 kemik).

Kemik yapisi (her el, Hand_L / Hand_R altinda; Mixamo gibi metakarpal kemigi yok):
    Thumb1 > Thumb2 > Thumb3 > ThumbTip      (CMC > MCP > IP > uc)
    Index1 > Index2 > Index3 > IndexTip      (MCP > PIP > DIP > uc)
    Middle*, Ring*, Pinky*                   (ayni yapi)
'*Tip' kemikleri uc kemigidir: agirligi yoktur, son boğumun yonunu/boyunu belirler
(Blender/Unity'ye aktarimda son kemigin kuyrugu olur, el baglama noktasi olarak da kullanilir).

Eklem noktalari elle yazilmaz; elin mesh'indeki parmak tuplerinin halkalarindan okunur
(her tup = kutup + 10'luk vertex halkalari). Mesh degisirse arac yeni yerleri kendisi bulur.

Skinning: vertex'ler parmak eksenine (eklem zinciri) izdusurulur; knuckle (Hand>1), PIP/CMC (1>2) ve
DIP (2>3) bolgelerinde agirliklar smoothstep ile iki kemik arasinda gecer. Tirnaklar son boguma baglanir.
Vertex basina en fazla 4 kemik, agirlik toplami tam 1.

Kullanim (sira onemli):
    python3 fix_model.py     model_original.glb  /tmp/m.glb      # tek kok kemik
    python3 add_fingers.py   /tmp/m.glb          model.glb       # el kemikleri
Girdide Hand_L/Hand_R'nin parmak kemigi olmamasi gerekir.
"""
import gc
import json
import struct
import sys

import numpy as np

SIDES = ('L', 'R')
FINGERS = ('Index', 'Middle', 'Ring', 'Pinky')     # z sirasi: onden arkaya (basparmak onde, serce arkada)
# (knuckle bolgesi: eline dogru / parmaga dogru, boğum gecis yari genisligi) - metre
ZONE_FINGER = dict(za=0.010, zb=0.012, h1=0.009, h2=0.007)
ZONE_THUMB = dict(za=0.014, zb=0.014, h1=0.010, h2=0.010)


# ----------------------------------------------------------------------------- GLB okuma/yazma
def read_glb(path):
    d = open(path, 'rb').read()
    assert d[:4] == b'glTF', 'GLB degil'
    jl = struct.unpack('<I', d[12:16])[0]
    j = json.loads(d[20:20 + jl])
    bl = struct.unpack('<I', d[20 + jl:24 + jl])[0]
    return j, bytearray(d[28 + jl:28 + jl + bl])


def write_glb(path, j, b):
    js = json.dumps(j, separators=(',', ':')).encode()
    while len(js) % 4:
        js += b' '
    while len(b) % 4:
        b.append(0)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(b))
    out += struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(b), 0x004E4942) + bytes(b)
    open(path, 'wb').write(out)


def accessor_view(j, b, ai):
    a = j['accessors'][ai]
    bv = j['bufferViews'][a['bufferView']]
    assert 'byteStride' not in bv, 'interleaved bufferView desteklenmiyor'
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]
    dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}[a['componentType']]
    return np.frombuffer(b, dtype=dt, count=a['count'] * n, offset=off).reshape(-1, n)   # b yazilabilir


# ----------------------------------------------------------------------------- geometri yardimcilari
def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def components(tri, members):
    """members: vertex indeksleri. Ucgenlerle bagli bilesenleri (union-find) dondurur."""
    parent = {int(v): int(v) for v in members}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, bb, c in tri:
        if a in parent and bb in parent and c in parent:
            for u, v in ((a, bb), (bb, c)):
                ru, rv = find(int(u)), find(int(v))
                if ru != rv:
                    parent[ru] = rv
    groups = {}
    for v in parent:
        groups.setdefault(find(v), []).append(v)
    return [np.array(sorted(g)) for g in groups.values()]


def chain_param(V, C):
    """V: (n,3) noktalar, C: (k,3) eklem zinciri. Her nokta icin zincir boyunca yay uzunlugu s.
    Ilk eklemden once s negatif (zincirin ilk dogrusu geriye uzatilir)."""
    seg = np.diff(C, axis=0)
    ln = np.linalg.norm(seg, axis=1)
    S = np.concatenate([[0.0], np.cumsum(ln)])
    best_d = np.full(len(V), np.inf)
    best_s = np.zeros(len(V))
    for i in range(len(seg)):
        d = seg[i] / ln[i]
        t = (V - C[i]) @ d
        lo = -np.inf if i == 0 else 0.0
        hi = np.inf if i == len(seg) - 1 else ln[i]
        t = np.clip(t, lo, hi)
        dist = np.linalg.norm(V - (C[i] + np.outer(t, d)), axis=1)
        better = dist < best_d
        best_d[better] = dist[better]
        best_s[better] = S[i] + t[better]
    return best_s, S


def chain_weights(V, C, zone):
    """Zincir: C[0]=knuckle (eklem 1), C[1], C[2] = sonraki eklemler, C[3] = uc.
    Donus: (n,4) agirlik = [el, kemik1, kemik2, kemik3]."""
    s, S = chain_param(V, C)
    L1, L2 = S[1], S[2] - S[1]
    h1 = min(zone['h1'], 0.45 * min(L1, L2))
    h2 = min(zone['h2'], 0.45 * min(L2, S[3] - S[2]))
    a0 = smooth((s + zone['za']) / (zone['za'] + zone['zb']))
    a1 = smooth((s - (S[1] - h1)) / (2 * h1))
    a2 = smooth((s - (S[2] - h2)) / (2 * h2))
    return np.stack([1 - a0, a0 - a1, a1 - a2, a2], axis=1)


# ----------------------------------------------------------------------------- ana is
def main(src, dst):
    j, b = read_glb(src)
    nodes = j['nodes']
    name2i = {n['name']: i for i, n in enumerate(nodes)}
    for s in SIDES:
        assert 'Thumb1_' + s not in name2i, 'Girdide parmak kemikleri zaten var'
    sk = j['skins'][0]
    parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}

    def world(i):
        p = np.array(nodes[i].get('translation', [0, 0, 0]), float)
        return p + world(parent[i]) if i in parent else p

    # mesh: 'skin' malzemeli primitive (kafa + eller)
    prim = next(p for p in j['meshes'][0]['primitives'] if j['materials'][p['material']]['name'] == 'skin')
    pos = accessor_view(j, b, prim['attributes']['POSITION']).astype(float)
    J = accessor_view(j, b, prim['attributes']['JOINTS_0'])
    W = accessor_view(j, b, prim['attributes']['WEIGHTS_0'])
    tri = accessor_view(j, b, prim['indices']).astype(int).reshape(-1, 3)
    dom = J[np.arange(len(J)), W.argmax(1)].astype(int)

    ibm_old = accessor_view(j, b, sk['inverseBindMatrices']).copy()
    new_ibm, new_joint_nodes = [], []
    report = []

    for side in SIDES:
        hand_node = name2i['Hand_' + side]
        hand_j = sk['joints'].index(hand_node)
        hand_w = world(hand_node)
        members = np.where(dom == hand_j)[0]
        comps = components(tri, members)
        tubes = [c for c in comps if len(c) % 10 == 2 and len(c) >= 100]         # kutup + 10'luk halkalar
        nails = [c for c in comps if len(c) < 90 and len(c) % 10 != 2 and len(c) > 20]
        assert len(tubes) == 5, f'{side}: 5 tup bekleniyordu, {len(tubes)} bulundu'
        # basparmak = halka sayisi farkli (102 vertex) olan tup; digerleri z ile siralanir
        thumb = min(tubes, key=lambda c: len(c))
        others = sorted([c for c in tubes if c is not thumb], key=lambda c: -pos[c][:, 2].mean())
        assert len(others) == 4 and len(thumb) < len(others[0])

        def rings(c):
            P = pos[c]
            n = (len(c) - 2) // 10
            return [P[1 + 10 * r:11 + 10 * r].mean(0) for r in range(n)]

        # her parmak: (isim, tup, zincir[4], bolge)
        defs = []
        for name, c in zip(FINGERS, others):
            r = rings(c)
            knuckle = 0.5 * (r[3] + r[4])            # eklem kuresi merkezi
            defs.append((name, c, np.array([knuckle, r[5], r[6], r[10]]), ZONE_FINGER))
        r = rings(thumb)
        defs.append(('Thumb', thumb, np.array([r[3], r[4], r[5], r[9]]), ZONE_THUMB))

        for name, c, C, zone in defs:
            # --- kemikler: Name1 > Name2 > Name3 > NameTip
            names = [f'{name}{k}_{side}' for k in (1, 2, 3)] + [f'{name}Tip_{side}']
            first_idx = len(nodes)
            prev_w, prev_i = hand_w, hand_node
            for k, nm in enumerate(names):
                nodes.append({'name': nm, 'translation': [round(float(x), 6) for x in (C[k] - prev_w)]})
                i = len(nodes) - 1
                nodes[prev_i].setdefault('children', []).append(i)
                m = np.eye(4, dtype=np.float32)
                m[3, :3] = -C[k]                     # glTF sutun-oncelikli: ceviri 12..14
                new_ibm.append(m.reshape(16))
                new_joint_nodes.append(i)
                prev_w, prev_i = C[k], i
            jidx = [len(sk['joints']) + len(new_joint_nodes) - 4 + k for k in range(4)]
            # --- agirliklar: tup + onun tirnagi
            nail = [n for n in nails if np.linalg.norm(pos[n].mean(0) - C[3]) < 0.03]
            nail = min(nail, key=lambda n: np.linalg.norm(pos[n].mean(0) - C[3])) if nail else None
            idx = np.array(c)
            w4 = chain_weights(pos[idx], C, zone)
            jj = np.tile([hand_j, jidx[0], jidx[1], jidx[2]], (len(idx), 1))
            if nail is not None:
                idx = np.concatenate([idx, nail])
                w4 = np.vstack([w4, np.tile([0, 0, 0, 1.0], (len(nail), 1))])
                jj = np.vstack([jj, np.tile([hand_j, jidx[0], jidx[1], jidx[2]], (len(nail), 1))])
            # buyukten kucuge sirala, sifir agirlikli yuvalari 0'la, toplami tam 1 yap
            order = np.argsort(-w4, axis=1, kind='stable')
            w4 = np.take_along_axis(w4, order, 1)
            jj = np.take_along_axis(jj, order, 1)
            w4[w4 < 1e-4] = 0.0
            w4 = (w4 / w4.sum(1, keepdims=True)).astype(np.float32)
            w4[:, 0] = 1.0 - w4[:, 1:].sum(1)
            jj[w4 == 0] = 0
            J[idx] = jj.astype(np.uint16)
            W[idx] = w4
            report.append((f'{name}_{side}', len(idx), C[3] - C[0]))

    # --- skin: yeni eklemler + yeni inverseBindMatrices
    ibm = np.vstack([ibm_old, np.array(new_ibm, dtype=np.float32)])
    del J, W, dom                                # bytearray'i buyutmeden once view'lari birak
    gc.collect()
    while len(b) % 4:
        b.append(0)
    off = len(b)
    b += ibm.astype(np.float32).tobytes()
    acc = j['accessors'][sk['inverseBindMatrices']]            # eski IBM accessor'i yerinde guncelle (yetim nesne kalmasin)
    bv = j['bufferViews'][acc['bufferView']]
    assert sum(1 for a in j['accessors'] if a.get('bufferView') == acc['bufferView']) == 1, 'IBM bufferView paylasiliyor'
    bv['byteOffset'], bv['byteLength'] = off, ibm.nbytes
    acc['count'] = len(ibm)
    acc.pop('byteOffset', None)
    sk['joints'].extend(new_joint_nodes)
    j['buffers'][0]['byteLength'] = len(b)
    write_glb(dst, j, b)

    for nm, n, v in report:
        print(f'  {nm:10s} {n:4d} vertex   knuckle>uc = ({v[0]:+.3f}, {v[1]:+.3f}, {v[2]:+.3f})')
    print(f'yazildi {dst}  (+{len(new_joint_nodes)} kemik, toplam {len(sk["joints"])})')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
