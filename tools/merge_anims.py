#!/usr/bin/env python3
"""Animasyon klipleri character.glb'den skinned sablona eklenir.
Kullanim: python3 merge_anims.py <sablon.glb> <character.glb> <cikti.glb>
- Kanal hedefleri dugum ADIYLA eslestirilir (iki dosyada indeksler farkli olabilir).
- Ayni isimli kliplerde character.glb (kodun versiyonu) gecerli; sablonun obur klipleri korunur.
- Sablonda olmayan dugumleri hedefleyen kanallar atlanir ve raporlanir. Sadece numpy'siz, standart kutuphane."""
import sys, json, struct

def read_glb(p):
    d = open(p, 'rb').read()
    magic, ver, _ = struct.unpack_from('<4sII', d, 0)
    if magic != b'glTF' or ver != 2: sys.exit(p + ': GLB 2.0 degil')
    off, js, bn = 12, None, b''
    while off < len(d):
        n, t = struct.unpack_from('<I4s', d, off); c = d[off + 8:off + 8 + n]; off += 8 + n
        if t == b'JSON': js = json.loads(c.decode('utf-8'))
        elif t == b'BIN\0': bn = c
    return js, bytearray(bn)

def write_glb(p, js, bn):
    j = json.dumps(js, separators=(',', ':')).encode('utf-8'); j += b' ' * (-len(j) % 4)
    bn = bytes(bn) + b'\0' * (-len(bn) % 4)
    tot = 12 + 8 + len(j) + 8 + len(bn)
    with open(p, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, tot))
        f.write(struct.pack('<I4s', len(j), b'JSON') + j)
        f.write(struct.pack('<I4s', len(bn), b'BIN\0') + bn)

CS = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}

def acc_bytes(js, bn, ai):
    a = js['accessors'][ai]
    if 'sparse' in a: sys.exit('sparse accessor desteklenmiyor')
    el = CS[a['componentType']] * NC[a['type']]
    bv = js['bufferViews'][a['bufferView']]
    s = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or el
    if stride == el: return bytes(bn[s:s + a['count'] * el])
    return b''.join(bytes(bn[s + i * stride:s + i * stride + el]) for i in range(a['count']))

def main(tp, cp, op):
    t, tb = read_glb(tp); c, cb = read_glb(cp)
    tn = {n.get('name'): i for i, n in enumerate(t['nodes']) if n.get('name')}
    cn = [n.get('name') for n in c['nodes']]
    t.setdefault('buffers', [{'byteLength': 0}]); t.setdefault('bufferViews', []); t.setdefault('accessors', [])
    cache, skipped = {}, {}

    def copy_acc(ai):
        if ai in cache: return cache[ai]
        a = dict(c['accessors'][ai]); data = acc_bytes(c, cb, ai)
        tb.extend(b'\0' * (-len(tb) % 4)); off = len(tb); tb.extend(data)
        t['bufferViews'].append({'buffer': 0, 'byteOffset': off, 'byteLength': len(data)})
        a['bufferView'] = len(t['bufferViews']) - 1; a.pop('byteOffset', None)
        t['accessors'].append(a); cache[ai] = len(t['accessors']) - 1
        return cache[ai]

    new = []
    for an in c.get('animations', []):
        chans, samps, smap = [], [], {}
        for ch in an['channels']:
            tg = ch['target']; name = cn[tg['node']] if 'node' in tg else None
            if name not in tn or tg['path'] not in ('translation', 'rotation', 'scale'):
                skipped.setdefault(an.get('name'), set()).add(name or tg['path']); continue
            si = ch['sampler']
            if si not in smap:
                s = an['samplers'][si]
                samps.append({'input': copy_acc(s['input']), 'output': copy_acc(s['output']),
                              'interpolation': s.get('interpolation', 'LINEAR')})
                smap[si] = len(samps) - 1
            chans.append({'sampler': smap[si], 'target': {'node': tn[name], 'path': tg['path']}})
        if chans: new.append({'name': an.get('name'), 'channels': chans, 'samplers': samps})

    names = {a['name'] for a in new}
    kept = [a for a in t.get('animations', []) if a.get('name') not in names]
    replaced = len(t.get('animations', [])) - len(kept)
    t['animations'] = kept + new
    t['buffers'][0]['byteLength'] = len(tb)
    write_glb(op, t, tb)
    print(f'{len(new)} klip eklendi ({replaced} ayni isimli sablon klibi degistirildi), toplam {len(t["animations"])} klip')
    for k, v in skipped.items(): print(f'  atlandi [{k}]: {sorted(map(str, v))[:5]}')

if __name__ == '__main__':
    if len(sys.argv) != 4: sys.exit(__doc__)
    main(*sys.argv[1:])
