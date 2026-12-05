#!/usr/bin/env python3
"""MakeHuman saçlarını (obj + doku) kadın modeline oturtup uygulamanın okuyacağı dosyalara çeviren araç.

Kullanım (repo kökünden):
    python3 tools/build_hair.py [kaynak_klasor]     # varsayılan: tools/hair_src
    kaynak_klasor, her saç için bir alt klasör içerir (ör. elvs_daisy_hair/ içinde .obj, .mhmat, .png).

Gereken: numpy, scipy, Pillow.

Çıktı: app/src/main/assets/www/hair/
  manifest.json            bones listesi + saç listesi
  <id>.bin  (little endian) float32 pos[n*3], float32 uv[n*2], uint8 joint[n*4], uint8 weight[n*4], uint32 idx[m*3]
  <id>.webp                gri tonlu + alfa doku (renk, saç rengiyle çarpılır)

Yöntem: kıyafetlerle aynı MakeHuman -> metre dönüşümü (build_clothes.SCALE/OFFSET), kafa derisinin içinde kalan
köşeler dışarı itilir, kemik ağırlıkları en yakın gövde köşelerinden alınır (kafa kemiğiyle hareket eder).
"""
import json, os, re, sys
import numpy as np
from scipy.spatial import cKDTree
from PIL import Image, PngImagePlugin

PngImagePlugin.MAX_TEXT_CHUNK = 64 * 1024 * 1024   # bazı dokularda çok büyük exif metin bloğu var

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_clothes as B

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'hair_src')
OUT = os.path.join(B.WWW, 'hair')
TEX_MAX = 512
GAP = 0.004
MAX_PUSH = 0.008     # tek seferde en fazla bu kadar itilir (kulak gibi girintilerde saç parçalanmasın)

# klasör adı, kısa kimlik, Türkçe ad
HAIRS = [
    ('elvs_ashley_may_hair', 'ashley', 'Katmanlı'),
    ('elvs_daisy_hair', 'daisy', 'Uzun dalgalı'),
    ('elvs_witchy_lil_bob', 'bangbob', 'Küt bob'),
    ('elvs_katherine_hair', 'katherine', 'Kakülli uzun'),
    ('elvs_lady_hippy_hair', 'hippy', 'Uzun düz'),
    ('elvs_50s_updo', 'updo', 'Retro topuz'),
    ('elvs_lara_hair', 'lara', 'Örgü'),
]


def read_obj_uv(path):
    v, vt, tri = [], [], []
    for line in open(path, errors='ignore'):
        if line.startswith('v '):
            v.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('vt '):
            vt.append([float(x) for x in line.split()[1:3]])
        elif line.startswith('f '):
            ids = []
            for t in line.split()[1:]:
                p = t.split('/')
                vi = int(p[0]) - 1
                ti = int(p[1]) - 1 if len(p) > 1 and p[1] else -1
                ids.append((vi, ti))
            for k in range(1, len(ids) - 1):
                tri.append((ids[0], ids[k], ids[k + 1]))
    v, vt = np.array(v), np.array(vt) if vt else np.zeros((1, 2))
    # (köşe, uv) çiftlerini tekilleştir
    key = {}
    pos, uv, faces = [], [], []
    for t in tri:
        f = []
        for vi, ti in t:
            k = (vi, ti)
            if k not in key:
                key[k] = len(pos)
                pos.append(v[vi])
                uv.append(vt[ti] if ti >= 0 else (0, 0))
            f.append(key[k])
        faces.append(f)
    return np.array(pos), np.array(uv), np.array(faces, dtype=np.int64)


def diffuse_name(d):
    for f in os.listdir(d):
        if f.endswith('.mhmat'):
            for line in open(os.path.join(d, f), errors='ignore'):
                m = re.match(r'diffuseTexture\s+(\S+)', line.strip())
                if m:
                    return m.group(1)
    return None


def make_texture(src, dst):
    try:
        im = Image.open(src).convert('RGBA')
    except Exception:
        # Pillow'un okuyamadığı PNG'ler (bozuk/ağır meta blok): ImageMagick ile temizleyip oku
        import subprocess, tempfile
        tmp = os.path.join(tempfile.mkdtemp(), 'clean.png')
        subprocess.run(['convert', src, '-strip', tmp], check=True)
        im = Image.open(tmp).convert('RGBA')
    im.thumbnail((TEX_MAX, TEX_MAX), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32) / 255.0
    lum = a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114
    al = a[..., 3]
    opaque = al > 0.5
    mean = lum[opaque].mean() if opaque.any() else 0.5
    g = np.clip(lum * (0.85 / max(mean, 0.05)), 0, 1)       # ortalama parlaklık ~0.85: renk saç rengine yakın çıkar
    out = np.dstack([g, g, g, al])
    Image.fromarray((out * 255 + 0.5).astype(np.uint8), 'RGBA').save(dst, 'WEBP', quality=82, alpha_quality=90, method=6)
    return im.size


def fit_hair(v, faces, body):
    w = v * B.SCALE + B.OFFSET
    M = B.vertex_adjacency(len(w), faces)
    tree = cKDTree(body['pos'])
    for _ in range(6):
        d, i = tree.query(w)
        n = body['nor'][i]
        sd = ((w - body['pos'][i]) * n).sum(1)
        push = np.clip(GAP - sd, 0, MAX_PUSH)
        push[d > 0.06] = 0                       # uzakta duran uçlara dokunma
        push = np.maximum(push, 0.8 * B.nbr_max(push, faces))
        disp = n * push[:, None]
        disp = 0.5 * disp + 0.5 * (M @ disp)
        w = w + disp
    d, i = tree.query(w)
    n = body['nor'][i]
    sd = ((w - body['pos'][i]) * n).sum(1)
    push = np.clip(GAP - sd, 0, MAX_PUSH)
    push[d > 0.06] = 0
    return w + n * push[:, None]


def main():
    os.makedirs(OUT, exist_ok=True)
    fem = B.load_body('female')
    manifest = dict(bones=fem['bones'], items=[])
    for folder, hid, label in HAIRS:
        d = os.path.join(SRC, folder)
        obj = [f for f in os.listdir(d) if f.endswith('.obj')][0]
        v, uv, faces = read_obj_uv(os.path.join(d, obj))
        w = fit_hair(v, faces, fem)
        J, W = B.skin(w, fem)
        tex = diffuse_name(d)
        with open(os.path.join(OUT, hid + '.bin'), 'wb') as fh:
            fh.write(w.astype('<f4').tobytes())
            fh.write(uv.astype('<f4').tobytes())
            fh.write(J.tobytes())
            fh.write(W.tobytes())
            fh.write(faces.astype('<u4').tobytes())
        size = make_texture(os.path.join(d, tex), os.path.join(OUT, hid + '.webp'))
        manifest['items'].append(dict(id=hid, name=label, file=hid + '.bin', tex=hid + '.webp',
                                      verts=int(len(w)), tris=int(len(faces))))
        print(f'{hid:10s} {len(w):6d} v {len(faces):6d} t  tex {size}  y {w[:,1].min():.3f}..{w[:,1].max():.3f}')
    json.dump(manifest, open(os.path.join(OUT, 'manifest.json'), 'w'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
