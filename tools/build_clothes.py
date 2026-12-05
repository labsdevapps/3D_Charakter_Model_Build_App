#!/usr/bin/env python3
"""MakeHuman kıyafetlerini (obj + mhclo) modellere uyduran ve uygulamanın okuyacağı
ikili dosyalara çeviren araç.

Kullanım (repo kökünden):
    python3 tools/build_clothes.py            # tools/clothes_src -> app/.../www/clothes

Gereken: numpy, scipy.

Yöntem
1. MakeHuman biriminden metreye benzerlik dönüşümü (ölçek + kaydırma). Katsayılar,
   dar kalıplı bir kıyafetin (punkduck_shapewear) kadın gövdesine en iyi oturduğu
   değerlerden alındı.
2. Erkek modeli kadın modeliyle AYNI topolojiye sahiptir (63750 köşe). Kıyafet önce kadın
   gövdesine oturtulur; erkek için, kadın -> erkek köşe farkı en yakın gövde köşelerinden
   yumuşatılarak kıyafete eklenir.
3. Gövdenin içinde kalan köşeler yüzeyin dışına itilir, ofset z_depth sırasına göre biraz artar
   (ceket pantolonun, pantolon iç çamaşırının üstünde kalsın diye).
4. Kemik ağırlıkları en yakın 4 gövde köşesinden alınır; böylece kıyafet animasyonla hareket eder.
Çıktı dosyası (little endian): float32 pos[n*3], uint8 joint[n*4], uint8 weight[n*4], uint32 idx[m*3], uint32 hide[h]
(h: gizlenecek gövde köşeleri)
Köşe sayısı n ve üçgen sayısı m manifest.json içindedir; joint değerleri manifestteki
"bones" listesinin sırasıdır.
"""
import json, os, re, struct, sys
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(HERE, 'clothes_src')
WWW = os.path.join(ROOT, 'app/src/main/assets/www')
OUT = os.path.join(WWW, 'clothes')

# MakeHuman birimi -> metre (kadın gövdesine dar kalıp kıyafetle yapılan uyum)
SCALE = 0.0965
OFFSET = np.array([0.0, 0.8224, 0.0])

# Dosya adı, Türkçe ad, cinsiyetler
GARMENTS = [
    ('punkduck_wetsuit', 'Wetsuit', 'mf'),
    ('elvs_all_tied_up_bikini', 'Bağlamalı bikini', 'f'),
    ('elvs_sporty_tracksuit_hoodie_dress1', 'Kapüşonlu elbise', 'f'),
    ('elvs_vintage_swimwear1_50s_strapless', 'Vintage mayo', 'f'),
    ('mindfront_f_ninja', 'Ninja', 'f'),
    ('mindfront_f_one-piece_swimsuit_01', 'Tek parça mayo', 'f'),
    ('punkduck_female_strapless_bodysuit', 'Straplez body', 'f'),
    ('punkduck_halterneck_romper', 'Halter tulum', 'f'),
    ('punkduck_one_piece_bikini01', 'Tek parça bikini', 'f'),
    ('punkduck_short_bodysuit_female', 'Kısa body', 'f'),
    ('punkduck_tennis_dress', 'Tenis elbisesi', 'f'),
    ('punkduck_triathlon_suit_female', 'Triatlon tulumu', 'f'),
    ('punkduck_comfortable_sneakers', 'Spor ayakkabı', 'mf'),
    ('toigo_ankle_boots_female', 'Bilek botu', 'f'),
    ('toigo_ballet_flats', 'Babet', 'f'),
    ('mindfront_shoes_oxford_female', 'Oxford ayakkabı', 'f'),
    ('culturalibre_heroine_boots_2', 'Uzun bot', 'f'),
    ('toigo_ankle_boots_male', 'Bilek botu', 'm'),
    ('mindfront_shoes_oxford_male', 'Oxford ayakkabı', 'm'),
    ('culturalibre_hero_boots_1', 'Uzun bot', 'm'),
    ('mindfront_shoes_monk_strap_male', 'Monk ayakkabı', 'm'),
]
GAP = 0.0035          # kıyafet ile cilt arası en az mesafe (m)
LAYER = 0.00012       # z_depth başına ek ofset (m)


# ---------------- GLB okuma (yalnızca gövde) ----------------
CT = {5126: 'f4', 5123: 'u2', 5125: 'u4', 5121: 'u1'}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def read_glb(path):
    d = open(path, 'rb').read()
    n = struct.unpack('<I', d[12:16])[0]
    j = json.loads(d[20:20 + n])
    return j, d[20 + n + 8:]


def accessor(j, b, i):
    a = j['accessors'][i]
    bv = j['bufferViews'][a['bufferView']]
    c = NC[a['type']]
    dt = np.dtype(CT[a['componentType']])
    stride = bv.get('byteStride') or c * dt.itemsize
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    return np.ndarray((a['count'], c), dtype=dt, buffer=b, offset=off, strides=(stride, dt.itemsize)).copy()


def load_body(gender):
    j, b = read_glb(os.path.join(WWW, 'body_models', gender + '_animated.glb'))
    p = j['meshes'][0]['primitives'][0]
    at = p['attributes']
    return dict(
        pos=accessor(j, b, at['POSITION']).astype(np.float64),
        nor=accessor(j, b, at['NORMAL']).astype(np.float64),
        J=accessor(j, b, at['JOINTS_0']).astype(np.int64),
        W=accessor(j, b, at['WEIGHTS_0']).astype(np.float64) / 255.0,
        idx=accessor(j, b, p['indices']).astype(np.int64).reshape(-1, 3),
        bones=[j['nodes'][k]['name'] for k in j['skins'][0]['joints']],
    )


# ---------------- OBJ / mhclo ----------------
def read_obj(path):
    v, f = [], []
    for line in open(path, errors='ignore'):
        if line.startswith('v '):
            v.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('f '):
            ids = [int(t.split('/')[0]) - 1 for t in line.split()[1:]]
            for k in range(1, len(ids) - 1):
                f.append([ids[0], ids[k], ids[k + 1]])
    return np.array(v), np.array(f, dtype=np.int64)


def read_zdepth(path):
    for line in open(path, errors='ignore'):
        m = re.match(r'z_depth\s+(\d+)', line)
        if m:
            return int(m.group(1))
    return 50


def vertex_adjacency(n, faces):
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    e = np.concatenate([e, e[:, ::-1]])
    import scipy.sparse as sp
    A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
    A.data[:] = 1
    deg = np.asarray(A.sum(1)).ravel()
    deg[deg == 0] = 1
    return sp.diags(1 / deg) @ A


def nbr_max(x, faces):
    out = x.copy()
    for a, b in ((0, 1), (1, 2), (2, 0)):
        np.maximum.at(out, faces[:, a], x[faces[:, b]])
        np.maximum.at(out, faces[:, b], x[faces[:, a]])
    return out


def rotmat(rv):
    th = np.linalg.norm(rv)
    if th < 1e-9:
        return np.eye(3)
    k = rv / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def repose_arms(w, body):
    """MakeHuman'ın kol duruşu modelin A-pozundan farklı. Her kol için omuz eksenli bir dönüş bulunur
    (kıyafetin kol köşelerinden gövde koluna olan uzaklık en az olacak şekilde) ve omuzdan itibaren
    yumuşak ağırlıkla uygulanır."""
    from scipy.optimize import least_squares
    names = np.array(body['bones'])
    dom = body['J'][np.arange(len(body['J'])), body['W'].argmax(1)]
    isup = np.array([n.startswith('upperarm') for n in names[dom]])
    isarm = np.array([n.startswith(('upperarm', 'lowerarm')) for n in names[dom]])
    out = w.copy()
    for sgn in (1, -1):
        side = isarm & (sgn * body['pos'][:, 0] > 0)
        up = isup & (sgn * body['pos'][:, 0] > 0)
        top = body['pos'][up][np.argsort(-body['pos'][up][:, 1])[:30]].mean(0)
        pivot = top + np.array([-sgn * 0.02, -0.02, 0])
        tree = cKDTree(body['pos'][side])
        sel = (sgn * w[:, 0] > sgn * pivot[0] * sgn + 0.07) & (w[:, 1] > 0.85)
        if sel.sum() < 30:
            continue
        pts = w[sel]
        ax = pts.mean(0) - pivot
        ax /= np.linalg.norm(ax)
        s_all = (w - pivot) @ ax
        lat = np.linalg.norm((w - pivot) - np.outer(s_all, ax), axis=1)
        tw = np.clip((s_all - 0.0) / 0.06, 0, 1) * (lat < 0.14) * (sgn * w[:, 0] > 0.08)
        tw = tw * (w[:, 1] > 0.8)

        def apply(rv, t):
            R = rotmat(rv)
            return pivot + (R @ (w[sel] - pivot).T).T

        def res(rv):
            q = apply(rv, 1)
            d, _ = tree.query(q)
            return d
        r = least_squares(res, np.zeros(3), loss='soft_l1', f_scale=0.03)
        rv = r.x
        if np.linalg.norm(rv) > 0.9:       # makul olmayan dönüşü reddet
            continue
        idx = np.nonzero(tw > 0)[0]
        for i in idx:
            R = rotmat(rv * tw[i])
            out[i] = pivot + R @ (w[i] - pivot)
    return out


SHOE_IDS = ('sneakers', 'boots', 'flats', 'shoes_')


def is_shoe(gid):
    return any(k in gid for k in SHOE_IDS)


def foot_box(body, sgn):
    """Bir ayağın (foot.* + toe*) gövde köşelerinin sınır kutusu."""
    names = np.array(body['bones'])
    dom = body['J'][np.arange(len(body['J'])), body['W'].argmax(1)]
    side = '.L' if sgn > 0 else '.R'
    m = np.array([(n.startswith('foot.') or n.startswith('toe')) and n.endswith(side) for n in names[dom]])
    p = body['pos'][m]
    return p.min(0), p.max(0)


def align_shoe(w, body):
    """Ayakkabıyı her ayak için gövdenin ayak kutusuna oturtur: taban yere, uzunluk ve genişlik
    ayağa eşit olur. Etki, yükseklikle yumuşakça azalır (bot sapı bileğin üstünde bozulmasın)."""
    out = w.copy()
    for sgn in (1, -1):
        sel = (sgn * w[:, 0] > 0.02) & (w[:, 1] < 0.30)
        if sel.sum() < 20:
            continue
        foot = (sgn * w[:, 0] > 0.02) & (w[:, 1] < 0.07)      # yalnızca taban/ayak bölümü
        if foot.sum() < 20:
            continue
        smin, smax = w[foot].min(0), w[foot].max(0)
        bmin, bmax = foot_box(body, sgn)
        # hedef: ayak kutusu (altta ince bir taban payı kadar boşluk)
        sy = 1.0
        sz = (bmax[2] - bmin[2]) / max(smax[2] - smin[2], 1e-6)
        sx = (bmax[0] - bmin[0]) / max(smax[0] - smin[0], 1e-6)
        sz = float(np.clip(sz, 0.85, 1.25))
        sx = float(np.clip(sx, 0.85, 1.25))
        cx_s, cx_b = (smin[0] + smax[0]) / 2, (bmin[0] + bmax[0]) / 2
        cz_s, cz_b = (smin[2] + smax[2]) / 2, (bmin[2] + bmax[2]) / 2
        dy = bmin[1] - smin[1]                                  # tabanı ayak tabanına indir
        t = np.clip((0.30 - w[:, 1]) / 0.22, 0, 1)              # y<0.08 -> 1, y>0.30 -> 0
        t = np.where(sgn * w[:, 0] > 0.02, t, 0.0)
        nx = cx_b + (w[:, 0] - cx_s) * sx
        nz = cz_b + (w[:, 2] - cz_s) * sz
        out[:, 0] = np.where(t > 0, w[:, 0] + t * (nx - w[:, 0]), out[:, 0])
        out[:, 2] = np.where(t > 0, w[:, 2] + t * (nz - w[:, 2]), out[:, 2])
        out[:, 1] = np.where(t > 0, w[:, 1] + t * dy, out[:, 1])
    return out


def fit(v, faces, body, ref_f, ref_m, is_male, gap, shoe=False):
    """MakeHuman koordinatlarından hedef gövdeye oturtur."""
    w = v * SCALE + OFFSET
    w = repose_arms(w, ref_f)
    M = vertex_adjacency(len(w), faces)
    if is_male:
        t = cKDTree(ref_f['pos'])
        d, ii = t.query(w, k=24)
        wt = 1.0 / (d + 0.02) ** 2
        wt /= wt.sum(1, keepdims=True)
        delta = ref_m['pos'] - ref_f['pos']
        dl = (delta[ii] * wt[..., None]).sum(1)
        for _ in range(12):          # sivri çıkıntıları yumuşat
            dl = 0.4 * dl + 0.6 * (M @ dl)
        w = w + dl
        w = repose_arms(w, ref_m)      # erkek kol duruşuna ince ayar
    if shoe:
        w = align_shoe(w, body)
    tree = cKDTree(body['pos'])
    for it in range(6):
        d, i = tree.query(w)
        n = body['nor'][i]
        sd = ((w - body['pos'][i]) * n).sum(1)
        push = np.clip(gap - sd, 0, None)
        # çok uzaktaki (dışarıdaki) köşeleri itme
        push[d > 0.15] = 0
        push = np.maximum(push, 0.8 * nbr_max(push, faces))
        push = np.maximum(push, 0.8 * nbr_max(push, faces))
        disp = n * push[:, None]
        # yumuşat: komşularla ortalama (son sert geçiş yine de içeride kalanı düzeltir)
        disp = 0.5 * disp + 0.5 * (M @ disp)
        w = w + disp
    # son sert geçiş
    d, i = tree.query(w)
    n = body['nor'][i]
    sd = ((w - body['pos'][i]) * n).sum(1)
    push = np.clip(gap - sd, 0, None)
    push[d > 0.15] = 0
    w = w + n * push[:, None]
    if shoe:
        # taban zeminde (y=0) dursun: itme adımı tabanı yer altına indirmiş olabilir.
        lift = max(0.0, -float(w[:, 1].min()))
        t = np.clip((0.22 - w[:, 1]) / 0.17, 0, 1)      # y<0.05 -> 1, y>0.22 -> 0 (bot sapı yerinde kalır)
        w[:, 1] += lift * t
    return w


def covered(w, faces, body, R=0.012):
    """Kıyafetin altında kalan gövde köşeleri (MakeHuman delete_verts benzeri).
    Kıyafet yüzeyi yoğun örneklenir; R içindeki gövde köşeleri örtülü sayılır, bir halka aşındırılır."""
    t = w[faces]
    pts = [w, t.mean(1), (t[:, 0] + t[:, 1]) / 2, (t[:, 1] + t[:, 2]) / 2, (t[:, 2] + t[:, 0]) / 2,
           (2 * t[:, 0] + t[:, 1] + t[:, 2]) / 4, (t[:, 0] + 2 * t[:, 1] + t[:, 2]) / 4, (t[:, 0] + t[:, 1] + 2 * t[:, 2]) / 4]
    tree = cKDTree(np.concatenate(pts))
    d, _ = tree.query(body['pos'])
    cov = d < R
    # aşındır: tüm komşuları da örtülü olan köşe gizlenir
    f = body['idx']
    bad = np.zeros(len(cov), bool)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        bad[f[:, a][~cov[f[:, b]]]] = True
        bad[f[:, b][~cov[f[:, a]]]] = True
    return np.nonzero(cov & ~bad)[0].astype(np.uint32)


def skin(w, body, k=4):
    tree = cKDTree(body['pos'])
    d, ii = tree.query(w, k=k)
    wt = 1.0 / (d + 1e-3) ** 2
    nb = len(body['bones'])
    n = len(w)
    S = np.zeros((n, nb))
    for c in range(k):
        for s in range(4):
            np.add.at(S, (np.arange(n), body['J'][ii[:, c], s]), wt[:, c] * body['W'][ii[:, c], s])
    top = np.argsort(-S, axis=1)[:, :4]
    tw = np.take_along_axis(S, top, 1)
    tw /= np.maximum(tw.sum(1, keepdims=True), 1e-9)
    q = np.round(tw * 255).astype(np.int64)
    q[np.arange(n), 0] += 255 - q.sum(1)
    return top.astype(np.uint8), q.astype(np.uint8)


def main():
    os.makedirs(OUT, exist_ok=True)
    fem = load_body('female')
    mal = load_body('male')
    assert fem['bones'] == mal['bones']
    manifest = dict(bones=fem['bones'], items=[])
    for gid, label, genders in GARMENTS:
        d = os.path.join(SRC, gid)
        obj_name = [f for f in os.listdir(d) if f.endswith('.obj')][0]
        v, faces = read_obj(os.path.join(d, obj_name))
        z = read_zdepth(os.path.join(d, gid + '.mhclo'))
        gap = GAP + max(z - 30, 0) * LAYER
        item = dict(id=gid, name=label, genders=[], z=z)
        for g in ('f', 'm'):
            if g not in genders:
                continue
            body = fem if g == 'f' else mal
            w = fit(v, faces, body, fem, mal, g == 'm', gap, shoe=is_shoe(gid))
            J, W = skin(w, body)
            name = f'{gid}_{g}.bin'
            with open(os.path.join(OUT, name), 'wb') as fh:
                fh.write(w.astype('<f4').tobytes())
                fh.write(J.tobytes())
                fh.write(W.tobytes())
                fh.write(faces.astype('<u4').tobytes())
                hide = covered(w, faces, body)
                fh.write(hide.astype('<u4').tobytes())
            item['genders'].append(g)
            item[g] = dict(file=name, verts=int(len(w)), tris=int(len(faces)), hide=int(len(hide)))
            print(f'{name:60s} {len(w):6d} v {len(faces):6d} t')
        manifest['items'].append(item)
    json.dump(manifest, open(os.path.join(OUT, 'manifest.json'), 'w'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
