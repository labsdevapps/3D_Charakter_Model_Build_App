#!/usr/bin/env python3
"""add_toes.py - model.glb'ye ayak parmagi kemikleri ekler (her ayak icin 19 kemik).

Kemik yapisi (her ayak, Foot_L / Foot_R altinda; ToeBase kemigi yok, parmaklar dogrudan ayaga baglanir):
    BigToe1  > BigToe2  > BigToeTip                 (MCP > IP > uc)           2 falanks
    SecondToe1 > SecondToe2 > SecondToe3 > SecondToeTip   (MCP > PIP > DIP > uc)   3 falanks
    ThirdToe*, FourthToe*, LittleToe*               (ayni yapi)
'*Tip' kemikleri uc kemigidir: agirligi yoktur, son falanksin yonunu/boyunu belirler.

Modelde cıplak ayak yok; ayaklar sadece ayakkabi mesh'i ('shoe' malzemesi). Parmaklar ayakkabinin icinde
durur. Bu yuzden:
  * Eklem yerleri mesh'ten okunmaz, ayakkabinin burun kismina (z = 0.09..0.21) gore sabit olculerle konur
    (ayak merkezine gore: u = yanal kayma, medial = eksi; sag ayak ayna).
  * Skinning: ayakkabinin on kismi (top/MCP cizgisinden once yumusak gecisle) parmaklarin 1. kemiklerine
    baglanir; iki komsu parmak arasinda yanal smoothstep. Vertex basina en fazla 3 kemik (Foot + 2 parmak).
    2./3. falanks ve Tip kemikleri mesh'e agirlik tasimaz (ayakkabi burnu sert bir kapaktir).
  * Ayakkabi tabani/govdesi 6 adet 4 vertex'lik duz dikdortgenden olusur; esilme icin once bu yuzler
    ince ucgenlere bolunur (kenarlar ortak orta noktalarla, catlak olusmaz).

Kullanim (sira onemli):
    python3 fix_model.py    model_original.glb /tmp/m.glb
    python3 add_fingers.py  /tmp/m.glb         /tmp/m2.glb
    python3 add_toes.py     /tmp/m2.glb        model.glb
Girdide ayak parmagi kemiklerinin olmamasi gerekir.
"""
import gc
import sys

import numpy as np

from add_fingers import accessor_view, components, read_glb, smooth, write_glb

SIDES = ('L', 'R')
Y = 0.038                                   # parmak yuksekligi (ayakkabi burnunun orta cizgisi), metre
# isim: (yanal u, [eklem z'leri ... uc z'si])   u: ayak merkezine gore, medial = eksi (sol ayak icin x yonu)
TOES = {
    'BigToe':    (-0.024, [0.100, 0.150, 0.190]),
    'SecondToe': (-0.010, [0.108, 0.140, 0.164, 0.182]),
    'ThirdToe':  (0.003, [0.106, 0.136, 0.158, 0.176]),
    'FourthToe': (0.015, [0.103, 0.130, 0.150, 0.167]),
    'LittleToe': (0.026, [0.098, 0.121, 0.138, 0.152]),
}
BALL_Z = 0.103                              # on ayak (top) egilme cizgisi
BALL_H = 0.030                              # gecis yari genisligi: z = 0.073 .. 0.133
SUBDIV = 3                                  # duz yuzler icin 1->4 bolme sayisi


def replace_accessor_data(j, b, ai, arr):
    """Accessor'i yeni veriyle yerinde guncelle (veri blob'un sonuna eklenir, bufferView ona tasinir)."""
    acc = j['accessors'][ai]
    bv = j['bufferViews'][acc['bufferView']]
    assert sum(1 for a in j['accessors'] if a.get('bufferView') == acc['bufferView']) == 1, 'bufferView paylasiliyor'
    while len(b) % 4:
        b.append(0)
    off = len(b)
    raw = np.ascontiguousarray(arr).tobytes()
    b += raw
    bv['byteOffset'], bv['byteLength'] = off, len(raw)
    bv.pop('byteStride', None)
    acc['count'] = len(arr)
    acc.pop('byteOffset', None)


def subdivide(pos, nrm, J, W, tri, sel, levels):
    """sel (bool, ucgen basina) ile isaretli ucgenleri 'levels' kez 1->4 boler; kenar orta noktalari ortaktir."""
    count = len(pos)
    rows = {'P': [], 'N': [], 'J': [], 'W': []}
    cache = {}

    def mid_vertex(a, b2):
        nonlocal count
        k = (a, b2) if a < b2 else (b2, a)
        if k in cache:
            return cache[k]
        pa = pos[a] if a < len(pos) else rows['P'][a - len(pos)]
        pb = pos[b2] if b2 < len(pos) else rows['P'][b2 - len(pos)]
        na = nrm[a] if a < len(pos) else rows['N'][a - len(pos)]
        nb = nrm[b2] if b2 < len(pos) else rows['N'][b2 - len(pos)]
        ja = J[a] if a < len(pos) else rows['J'][a - len(pos)]
        wa = W[a] if a < len(pos) else rows['W'][a - len(pos)]
        n = na + nb
        n = n / (np.linalg.norm(n) or 1.0)
        rows['P'].append(0.5 * (pa + pb))
        rows['N'].append(n.astype(np.float32))
        rows['J'].append(ja)
        rows['W'].append(wa)
        cache[k] = count
        count += 1
        return cache[k]

    cur = [tuple(t) for t in tri[sel]]
    for _ in range(levels):
        nxt = []
        for a, b2, c in cur:
            ab, bc, ca = mid_vertex(a, b2), mid_vertex(b2, c), mid_vertex(c, a)
            nxt += [(a, ab, ca), (ab, b2, bc), (ca, bc, c), (ab, bc, ca)]
        cur = nxt
    out_tri = np.vstack([tri[~sel], np.array(cur, dtype=tri.dtype)])
    if rows['P']:
        pos = np.vstack([pos, np.array(rows['P'], dtype=pos.dtype)])
        nrm = np.vstack([nrm, np.array(rows['N'], dtype=nrm.dtype)])
        J = np.vstack([J, np.array(rows['J'], dtype=J.dtype)])
        W = np.vstack([W, np.array(rows['W'], dtype=W.dtype)])
    return pos, nrm, J, W, out_tri


def main(src, dst):
    j, b = read_glb(src)
    nodes = j['nodes']
    name2i = {n['name']: i for i, n in enumerate(nodes)}
    for s in SIDES:
        assert 'BigToe1_' + s not in name2i, 'Girdide ayak parmagi kemikleri zaten var'
    sk = j['skins'][0]
    parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}

    def world(i):
        p = np.array(nodes[i].get('translation', [0, 0, 0]), float)
        return p + world(parent[i]) if i in parent else p

    prim = next(p for p in j['meshes'][0]['primitives'] if j['materials'][p['material']]['name'] == 'shoe')
    at = prim['attributes']
    pos = accessor_view(j, b, at['POSITION']).copy()
    nrm = accessor_view(j, b, at['NORMAL']).copy()
    J = accessor_view(j, b, at['JOINTS_0']).copy()
    W = accessor_view(j, b, at['WEIGHTS_0']).copy()
    tri = accessor_view(j, b, prim['indices']).astype(np.int64).reshape(-1, 3)
    ibm_old = accessor_view(j, b, sk['inverseBindMatrices']).copy()
    gc.collect()

    # ---- 1) duz ayakkabi yuzlerini bol (6 yuz x 4 vertex / ayak)
    posd = pos.astype(float)
    dom = J[np.arange(len(J)), W.argmax(1)].astype(int)
    sel = np.zeros(len(tri), bool)
    nbox = 0
    for s in SIDES:
        fj = sk['joints'].index(name2i['Foot_' + s])
        for c in components(tri, np.where(dom == fj)[0]):
            if len(c) == 4:
                nbox += 1
                cs = set(int(v) for v in c)
                sel |= np.array([all(int(v) in cs for v in t) for t in tri])
    assert nbox == 12, f'12 duz yuz bekleniyordu, {nbox} bulundu'
    pos, nrm, J, W, tri = subdivide(pos, nrm, J, W, tri, sel, SUBDIV)
    posd = pos.astype(float)
    dom = J[np.arange(len(J)), W.argmax(1)].astype(int)

    # ---- 2) kemikler + agirliklar
    new_ibm, new_joint_nodes = [], []
    report = []
    for side in SIDES:
        foot_node = name2i['Foot_' + side]
        foot_j = sk['joints'].index(foot_node)
        foot_w = world(foot_node)
        sg = 1.0 if foot_w[0] > 0 else -1.0                 # medial yon: sol ayakta -x, sagda +x (u * sg)
        first = []                                          # (u, joint indeksi) her parmagin 1. kemigi
        for name, (u, zs) in TOES.items():
            prev_w, prev_i = foot_w, foot_node
            nb = len(zs) - 1
            for k in range(len(zs)):
                nm = f'{name}{k + 1}_{side}' if k < nb else f'{name}Tip_{side}'
                w = np.array([foot_w[0] + sg * u, Y, zs[k]])
                nodes.append({'name': nm, 'translation': [round(float(x), 6) for x in (w - prev_w)]})
                i = len(nodes) - 1
                nodes[prev_i].setdefault('children', []).append(i)
                m = np.eye(4, dtype=np.float32)
                m[3, :3] = -w                                # glTF sutun-oncelikli: ceviri 12..14
                new_ibm.append(m.reshape(16))
                if k == 0:
                    first.append((u, len(sk['joints']) + len(new_joint_nodes)))
                new_joint_nodes.append(i)
                prev_w, prev_i = w, i
        first.sort()
        us = np.array([f[0] for f in first])
        js = np.array([f[1] for f in first])

        idx = np.where(dom == foot_j)[0]
        z = posd[idx, 2]
        a = smooth((z - (BALL_Z - BALL_H)) / (2 * BALL_H))                     # on ayak payi
        uv = sg * (posd[idx, 0] - foot_w[0])                                   # yanal konum (medial = eksi)
        hi = np.clip(np.searchsorted(us, uv), 1, len(us) - 1)
        lo = hi - 1
        lam = smooth((uv - us[lo]) / (us[hi] - us[lo]))                        # <0 / >1 uclarda kenetlenir
        wl = a * (1 - lam)
        wh = a * lam
        jj = np.stack([np.full(len(idx), foot_j), js[lo], js[hi], np.zeros(len(idx), int)], axis=1)
        ww = np.stack([1 - a, wl, wh, np.zeros(len(idx))], axis=1)
        order = np.argsort(-ww, axis=1, kind='stable')
        ww = np.take_along_axis(ww, order, 1)
        jj = np.take_along_axis(jj, order, 1)
        ww[ww < 1e-4] = 0.0
        ww = (ww / ww.sum(1, keepdims=True)).astype(np.float32)
        ww[:, 0] = 1.0 - ww[:, 1:].sum(1)
        jj[ww == 0] = 0
        J[idx] = jj.astype(J.dtype)
        W[idx] = ww
        report.append((side, len(idx), int((a > 0).sum())))

    # ---- 3) yazma: shoe verileri + skin
    assert np.allclose(W.sum(1), 1.0, atol=1e-5), 'agirlik toplami 1 degil'
    total = len(sk['joints']) + len(new_joint_nodes)
    assert int(J.max()) < total
    ibm = np.vstack([ibm_old, np.array(new_ibm, dtype=np.float32)])
    del posd, dom
    gc.collect()
    replace_accessor_data(j, b, at['POSITION'], pos.astype(np.float32))
    replace_accessor_data(j, b, at['NORMAL'], nrm.astype(np.float32))
    replace_accessor_data(j, b, at['JOINTS_0'], J)
    replace_accessor_data(j, b, at['WEIGHTS_0'], W.astype(np.float32))
    replace_accessor_data(j, b, prim['indices'], tri.reshape(-1).astype(np.uint32))
    replace_accessor_data(j, b, sk['inverseBindMatrices'], ibm.astype(np.float32))
    sk['joints'].extend(new_joint_nodes)
    j['buffers'][0]['byteLength'] = len(b)
    write_glb(dst, j, b)

    for side, n, moving in report:
        print(f'  Foot_{side}: {n} ayakkabi vertex, {moving} tanesi parmaklara bagli')
    print(f'yazildi {dst}  (+{len(new_joint_nodes)} kemik, toplam {len(sk["joints"])}; ayakkabi {len(pos)} vertex)')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
