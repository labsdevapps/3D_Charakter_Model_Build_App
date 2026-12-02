#!/usr/bin/env python3
"""add_skull.py - model.glb'ye kuru kafa (kafatasi + hareketli alt cene) ve cene kemiklerini ekler.

Kemik yapisi (konusma / cene animasyonu icin):
    Head > Skull > Jaw > JawTip
      Skull   : kafatasi merkezi (kafatasi + ust dis bu kemige bagli, Head ile birlikte doner)
      Jaw     : cene eklemi (TMJ, iki yandaki kondillerin ortasi). Acilma = yerel X ekseni, + deger cene acar.
                Alt cene + alt dis %100 bu kemige bagli (sert kemik, yumusak skinning yok)
      JawTip  : cene ucu (cene kemiginin kuyrugu / ileride ceneye nesne baglamak icin)
Bind pozunda tum kemiklerin rotasyonu birimdir (diger kemiklerle ayni kural).

Mesh tools/skull_parts.npz dosyasindan okunur (tools/make_skull.py uretir); bu arac yalniz numpy ister.
Yeni malzemeler: 'bone' (kemik) ve 'teeth' (dis). 4 yeni primitive, hepsi mevcut skin'e bagli.

Kullanim (sira onemli):  fix_model.py > add_fingers.py > add_toes.py > add_skull.py
    python3 add_skull.py  girdi.glb  cikti.glb
"""
import os
import sys

import numpy as np

from add_fingers import accessor_view, read_glb, write_glb

# (isim, ebeveyn, dunya konumu)
BONES = [
    ('Skull', 'Head', (0.0, 1.690, -0.012)),
    ('Jaw', 'Skull', (0.0, 1.630, -0.018)),
    ('JawTip', 'Jaw', (0.0, 1.534, 0.058)),
]
# (npz parcasi, malzeme, bagli kemik)
PARTS = [
    ('skull', 'bone', 'Skull'),
    ('teeth_upper', 'teeth', 'Skull'),
    ('jaw', 'bone', 'Jaw'),
    ('teeth_lower', 'teeth', 'Jaw'),
]
MATERIALS = {
    'bone': {'baseColorFactor': [0.89, 0.86, 0.76, 1.0], 'metallicFactor': 0.0, 'roughnessFactor': 0.7},
    'teeth': {'baseColorFactor': [0.97, 0.96, 0.91, 1.0], 'metallicFactor': 0.0, 'roughnessFactor': 0.45},
}


def add_view(j, b, arr, target=None):
    """arr'i blob'a ekler; bufferView indeksini dondurur (4 bayt hizali)."""
    while len(b) % 4:
        b.append(0)
    raw = np.ascontiguousarray(arr).tobytes()
    bv = {'buffer': 0, 'byteOffset': len(b), 'byteLength': len(raw)}
    if target:
        bv['target'] = target
    b += raw
    j['bufferViews'].append(bv)
    return len(j['bufferViews']) - 1


def add_accessor(j, view, ctype, count, typ, **kw):
    a = {'bufferView': view, 'componentType': ctype, 'count': count, 'type': typ}
    a.update(kw)
    j['accessors'].append(a)
    return len(j['accessors']) - 1


def main(src, dst):
    j, b = read_glb(src)
    npz = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'skull_parts.npz'))
    nodes = j['nodes']
    name2i = {n['name']: i for i, n in enumerate(nodes)}
    for nm, _, _ in BONES:
        assert nm not in name2i, f'Girdide {nm} kemigi zaten var'
    sk = j['skins'][0]
    parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}

    def world(i):
        p = np.array(nodes[i].get('translation', [0, 0, 0]), float)
        return p + world(parent[i]) if i in parent else p

    # ---- kemikler
    ibm_old = accessor_view(j, b, sk['inverseBindMatrices']).copy()
    new_ibm, joint_of = [], {}
    wpos = {}
    for nm, par, w in BONES:
        w = np.array(w, float)
        pw = wpos[par] if par in wpos else world(name2i[par])
        nodes.append({'name': nm, 'translation': [round(float(x), 6) for x in (w - pw)]})
        i = len(nodes) - 1
        nodes[name2i[par]].setdefault('children', []).append(i)
        name2i[nm] = i
        m = np.eye(4, dtype=np.float32)
        m[3, :3] = -w                                     # glTF sutun-oncelikli: ceviri 12..14
        new_ibm.append(m.reshape(16))
        joint_of[nm] = len(sk['joints']) + len(joint_of)
        wpos[nm] = w
    total = len(sk['joints']) + len(BONES)
    assert total < 256, 'JOINTS_0 uint8 sigmaz'

    # ---- malzemeler
    mat_idx = {}
    for nm, pbr in MATERIALS.items():
        j['materials'].append({'name': nm, 'pbrMetallicRoughness': pbr})
        mat_idx[nm] = len(j['materials']) - 1

    # ---- primitive'ler
    prims = j['meshes'][0]['primitives']
    for part, mat, bone in PARTS:
        v, n, f = npz[part + '_v'], npz[part + '_n'], npz[part + '_f']
        nv = len(v)
        jt = np.zeros((nv, 4), np.uint8)
        jt[:, 0] = joint_of[bone]
        wt = np.zeros((nv, 4), np.uint8)
        wt[:, 0] = 255                                    # normalized UNSIGNED_BYTE: 255 = 1.0
        idx_t, ctype = (np.uint16, 5123) if nv < 65535 else (np.uint32, 5125)
        a_pos = add_accessor(j, add_view(j, b, v.astype(np.float32), 34962), 5126, nv, 'VEC3',
                             min=[float(x) for x in v.min(0)], max=[float(x) for x in v.max(0)])
        a_nor = add_accessor(j, add_view(j, b, n.astype(np.float32), 34962), 5126, nv, 'VEC3')
        a_jnt = add_accessor(j, add_view(j, b, jt, 34962), 5121, nv, 'VEC4')
        a_wgt = add_accessor(j, add_view(j, b, wt, 34962), 5121, nv, 'VEC4', normalized=True)
        a_idx = add_accessor(j, add_view(j, b, f.reshape(-1).astype(idx_t), 34963), ctype, f.size, 'SCALAR')
        prims.append({'attributes': {'POSITION': a_pos, 'NORMAL': a_nor, 'JOINTS_0': a_jnt, 'WEIGHTS_0': a_wgt},
                      'indices': a_idx, 'material': mat_idx[mat], 'mode': 4})
        print(f'  {part:12s} {nv:6d} vertex {len(f):6d} ucgen -> {bone}')

    # ---- skin: yeni eklemler + inverseBindMatrices (eski accessor yerinde guncellenir)
    ibm = np.vstack([ibm_old, np.array(new_ibm, dtype=np.float32)])
    acc = j['accessors'][sk['inverseBindMatrices']]
    bv = j['bufferViews'][acc['bufferView']]
    assert sum(1 for a in j['accessors'] if a.get('bufferView') == acc['bufferView']) == 1, 'IBM bufferView paylasiliyor'
    while len(b) % 4:
        b.append(0)
    bv['byteOffset'], bv['byteLength'] = len(b), ibm.nbytes
    b += ibm.astype(np.float32).tobytes()
    acc['count'] = len(ibm)
    acc.pop('byteOffset', None)
    sk['joints'].extend(name2i[nm] for nm, _, _ in BONES)
    j['buffers'][0]['byteLength'] = len(b)
    write_glb(dst, j, b)
    print(f'yazildi {dst}  (+{len(BONES)} kemik, toplam {len(sk["joints"])})')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
