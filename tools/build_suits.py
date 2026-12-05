#!/usr/bin/env python3
"""Erkek takım elbiseleri (suits01_cc0.zip) modele oturtur, dokularıyla birlikte uygulamaya ekler.

Kullanım (repo kökünden):
    python3 tools/build_suits.py [zip ...] [--all]

Gereken: numpy, scipy, Pillow.  Zip verilmezse /sdcard/Download/suits01_cc0.zip ve dress01_cc0.zip denenir.
Erkek takımlar suits01_cc0.zip'ten, kadın elbiseler dress01_cc0.zip'ten alınır (hangi zipte hangi klasör varsa o kurulur).
Mevcut clothes/manifest.json'a ekleme yapar (diğer kıyafetlere dokunmaz); aynı id tekrar çalıştırılırsa yenilenir.

build_clothes.py'deki oturtma adımlarını kullanır; bol (loose) kıyafetler için ek olarak:
  - üçgen içi itme (tri_push): köşeler dışarıda kalsa bile üçgenin ortası vücuda girmesin (diz, omuz)
  - itmeyi 5 cm ile sınırla ve komşularla yumuşat (sivri çıkıntı olmasın)
  - eksen tabanlı kol hizalama: kolun ekseni vücut koluna döndürülür
Bin biçimi build_clothes.py ile aynı; sonuna float32 uv[n*2] eklenir ve manifestte tex/uv alanları yazılır.
"""
import io, json, os, re, sys, zipfile
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_clothes as bc

DEFAULT_ZIPS = ['/sdcard/Download/suits01_cc0.zip', '/sdcard/Download/dress01_cc0.zip']
# (zip içi klasör, id, Türkçe ad, cinsiyet)
SUITS = [
    ('toigo_male_double-breasted_suit', 'toigo_male_double-breasted_suit', 'Çift sıra takım', 'm'),
    ('toigo_male_suit_3', 'toigo_male_suit_3', 'Klasik takım', 'm'),
    ('toigo_halter_dress_midi', 'toigo_halter_dress_midi', 'Halter midi elbise', 'f'),
    ('toigo_cut_out_dress', 'toigo_cut_out_dress', 'Cut-out elbise', 'f'),
]
SUITS_EXTRA = [
    ('toigo_suit_with_jacket_and_bowtie', 'toigo_suit_with_jacket_and_bowtie', 'Papyonlu takım', 'm'),
    ('toigo_suit_with_dinner_jacket', 'toigo_suit_with_dinner_jacket', 'Smokin', 'm'),
    ('toigo_shift_dress', 'toigo_shift_dress', 'Düz elbise', 'f'),
    ('toigo_keyhole_neck_dress', 'toigo_keyhole_neck_dress', 'Damla yaka elbise', 'f'),
]
MAXPUSH = 0.05
TEXMAX = 1024


# ---------- OBJ (uv'li, köşe ayırarak) ----------
def read_obj_uv(text):
    """-> v (welded), faces_w (v indeksli), oi (genişletilmiş köşe -> v indeksi), uv, faces (genişletilmiş)"""
    v, vt, corners = [], [], []
    for line in text.splitlines():
        if line.startswith('v '):
            v.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('vt '):
            vt.append([float(x) for x in line.split()[1:3]])
        elif line.startswith('f '):
            ids = []
            for tok in line.split()[1:]:
                p = tok.split('/')
                a = int(p[0])
                a = a - 1 if a > 0 else len(v) + a
                b = None
                if len(p) > 1 and p[1]:
                    b = int(p[1])
                    b = b - 1 if b > 0 else len(vt) + b
                ids.append((a, b))
            for k in range(1, len(ids) - 1):
                corners.append((ids[0], ids[k], ids[k + 1]))
    v = np.array(v)
    vt = np.array(vt) if vt else np.zeros((1, 2))
    key, oi, uv, faces, fw = {}, [], [], [], []
    for tri in corners:
        f, g = [], []
        for (a, b) in tri:
            k = (a, b)
            if k not in key:
                key[k] = len(oi)
                oi.append(a)
                uv.append(vt[b] if b is not None else (0.0, 0.0))
            f.append(key[k])
            g.append(a)
        faces.append(f)
        fw.append(g)
    return (v, np.array(fw, dtype=np.int64), np.array(oi, dtype=np.int64),
            np.array(uv, dtype=np.float64), np.array(faces, dtype=np.int64))


# ---------- bol kıyafet oturtma ----------
def tri_push(w, faces, body, gap):
    """Üçgenlerin iç noktaları (ağırlık merkezi + kenar orta noktaları) vücudun içindeyse köşeler için gereken itme."""
    t = w[faces]
    pts = [t.mean(1), (t[:, 0] + t[:, 1]) / 2, (t[:, 1] + t[:, 2]) / 2, (t[:, 2] + t[:, 0]) / 2]
    tree = cKDTree(body['pos'])
    need = np.zeros(len(w))
    for p in pts:
        d, i = tree.query(p)
        n = body['nor'][i]
        sd = ((p - body['pos'][i]) * n).sum(1)
        nd = np.clip(gap - sd, 0, None)
        nd[d > 0.15] = 0
        for k in range(3):
            np.maximum.at(need, faces[:, k], nd)
    return need


def _far_mean(pts, pivot):
    d = np.linalg.norm(pts - pivot, axis=1)
    return pts[d > 0.6 * d.max()].mean(0)


def repose_arms_axis(w, body):
    """Eksen tabanlı kol hizalama: kıyafet kolunun ekseni (omuzdan kol ucuna) vücut kolu eksenine döndürülür."""
    names = np.array(body['bones'])
    dom = body['J'][np.arange(len(body['J'])), body['W'].argmax(1)]
    isup = np.array([n.startswith('upperarm') for n in names[dom]])
    isarm = np.array([n.startswith(('upperarm', 'lowerarm')) for n in names[dom]])
    out = w.copy()
    for sgn in (1, -1):
        side = isarm & (sgn * body['pos'][:, 0] > 0)
        up = isup & (sgn * body['pos'][:, 0] > 0)
        if up.sum() < 10 or side.sum() < 30:
            continue
        top = body['pos'][up][np.argsort(-body['pos'][up][:, 1])[:30]].mean(0)
        pivot = top + np.array([-sgn * 0.02, -0.02, 0])
        ab = _far_mean(body['pos'][side], pivot) - pivot
        ab /= np.linalg.norm(ab)
        sel = (sgn * w[:, 0] > 0.24) & (w[:, 1] > pivot[1] - 0.75) & (w[:, 1] < pivot[1] + 0.05)
        if sel.sum() < 30:
            continue
        ag = _far_mean(w[sel], pivot) - pivot
        ag /= np.linalg.norm(ag)
        for _ in range(2):             # eksene yakın köşelerle yinele
            r = w - pivot
            s = r @ ag
            lat = np.linalg.norm(r - np.outer(s, ag), axis=1)
            keep = sel & (s > 0.05) & (lat < 0.11)
            if keep.sum() < 30:
                break
            ag = _far_mean(w[keep], pivot) - pivot
            ag /= np.linalg.norm(ag)
        ang = float(np.arccos(np.clip(ag @ ab, -1, 1)))
        if ang < 0.01 or ang > 0.9:
            print(f'    kol {"+" if sgn > 0 else "-"}: açı {np.degrees(ang):.1f} derece, atlandı' if ang > 0.9 else '')
            continue
        ax = np.cross(ag, ab)
        ax /= np.linalg.norm(ax)
        r = w - pivot
        s = r @ ag
        lat = np.linalg.norm(r - np.outer(s, ag), axis=1)
        tw = np.clip(s / 0.06, 0, 1) * np.clip((0.14 - lat) / 0.04, 0, 1)
        tw = tw * (sgn * w[:, 0] > 0.08) * (w[:, 1] > pivot[1] - 0.8)
        for i in np.nonzero(tw > 0)[0]:
            out[i] = pivot + bc.rotmat(ax * ang * tw[i]) @ (w[i] - pivot)
        print(f'    kol {"+" if sgn > 0 else "-"}: {np.degrees(ang):.1f} derece döndürüldü')
    return out


def fit_loose(v, faces, body, ref_f, ref_m, gap, male=True):
    w = v * bc.SCALE + bc.OFFSET
    w = repose_arms_axis(w, ref_f)
    M = bc.vertex_adjacency(len(w), faces)
    if male:
        t = cKDTree(ref_f['pos'])
        d, ii = t.query(w, k=24)
        wt = 1.0 / (d + 0.02) ** 2
        wt /= wt.sum(1, keepdims=True)
        dl = ((ref_m['pos'] - ref_f['pos'])[ii] * wt[..., None]).sum(1)
        for _ in range(12):
            dl = 0.4 * dl + 0.6 * (M @ dl)
        w = repose_arms_axis(w + dl, ref_m)
    tree = cKDTree(body['pos'])
    for it in range(6):
        d, i = tree.query(w)
        n = body['nor'][i]
        sd = ((w - body['pos'][i]) * n).sum(1)
        push = np.clip(gap - sd, 0, None)
        push[d > 0.15] = 0
        push = np.maximum(push, 0.8 * bc.nbr_max(push, faces))
        push = np.maximum(push, 0.8 * bc.nbr_max(push, faces))
        push = np.maximum(push, tri_push(w, faces, body, gap))
        push = np.minimum(push, MAXPUSH)
        disp = n * push[:, None]
        for _ in range(7):             # bol kıyafette itme alanı yayılsın
            disp = 0.5 * disp + 0.5 * (M @ disp)
        w = w + disp
    d, i = tree.query(w)
    n = body['nor'][i]
    sd = ((w - body['pos'][i]) * n).sum(1)
    push = np.clip(gap - sd, 0, None)
    push[d > 0.15] = 0
    push = np.minimum(np.maximum(push, tri_push(w, faces, body, gap)), MAXPUSH)
    return w + n * push[:, None]


# ---------- zip / doku ----------
def find_in_zip(z, folder, base):
    for n in z.namelist():
        if n.startswith(f'clothes/{folder}/') and os.path.basename(n).lower() == base.lower():
            return n
    return None


def get_texture(z, folder, outdir, gid):
    mat = [n for n in z.namelist() if n.startswith(f'clothes/{folder}/') and n.endswith('.mhmat')]
    tex = None
    if mat:
        m = re.search(r'^diffuseTexture\s+(\S+)', z.read(mat[0]).decode('utf-8', 'ignore'), re.M)
        if m:
            tex = find_in_zip(z, folder, os.path.basename(m.group(1)))
    if not tex:
        c = [n for n in z.namelist() if n.startswith(f'clothes/{folder}/') and n.lower().endswith('.png')
             and not re.search(r'spec|norm|bump|thumb', n.lower())]
        tex = c[0] if c else None
    if not tex:
        return None, False
    from PIL import Image
    im = Image.open(io.BytesIO(z.read(tex)))
    im.load()
    alpha = False
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        alpha = int(np.asarray(im.getchannel('A')).min()) < 250
    if not alpha:
        im = im.convert('RGB')
    if max(im.size) > TEXMAX:
        k = TEXMAX / max(im.size)
        im = im.resize((max(1, round(im.size[0] * k)), max(1, round(im.size[1] * k))), Image.LANCZOS)
    name = gid + ('.png' if alpha else '.jpg')
    if alpha:
        im.save(os.path.join(outdir, name), optimize=True)
    else:
        im.save(os.path.join(outdir, name), quality=86, optimize=True)
    return name, alpha


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    zpaths = args or [z for z in DEFAULT_ZIPS if os.path.exists(z)]
    items_src = SUITS + (SUITS_EXTRA if '--all' in sys.argv else [])
    fem, mal = bc.load_body('female'), bc.load_body('male')
    mpath = os.path.join(bc.OUT, 'manifest.json')
    manifest = json.load(open(mpath, encoding='utf-8'))
    new = []
    for zpath in zpaths:
        z = zipfile.ZipFile(zpath)
        names = z.namelist()
        for folder, gid, label, gen in items_src:
            if not any(n.startswith(f'clothes/{folder}/') for n in names):
                continue
            print(f'== {gid} ({gen}) <- {os.path.basename(zpath)}')
            body = mal if gen == 'm' else fem
            mhclo = [n for n in names if n.startswith(f'clothes/{folder}/') and n.endswith('.mhclo')][0]
            txt = z.read(mhclo).decode('utf-8', 'ignore')
            zd = int(m.group(1)) if (m := re.search(r'^z_depth\s+(\d+)', txt, re.M)) else 50
            obj = find_in_zip(z, folder, re.search(r'^obj_file\s+(\S+)', txt, re.M).group(1))
            v, fw, oi, uv, faces = read_obj_uv(z.read(obj).decode('utf-8', 'ignore'))
            gap = bc.GAP + max(zd - 30, 0) * bc.LAYER
            w = fit_loose(v, fw, body, fem, mal, gap, male=(gen == 'm'))
            tree = cKDTree(body['pos'])
            d, i = tree.query(w)
            sd = ((w - body['pos'][i]) * body['nor'][i]).sum(1)
            print(f'    köşe {len(v)} (uv ile {len(oi)}), üçgen {len(faces)}, z {zd}')
            print(f'    yükseklik {w[:, 1].min():.2f}..{w[:, 1].max():.2f} m, x {w[:, 0].min():.2f}..{w[:, 0].max():.2f}')
            print(f'    vücut içinde kalan köşe: {(sd < 0).sum()} ({100 * (sd < 0).mean():.2f}%), en derin {sd.min() * 100:.1f} cm')
            J, W = bc.skin(w, body)
            hide = bc.covered(w, fw, body)
            tex, alpha = get_texture(z, folder, bc.OUT, gid)
            print(f'    doku: {tex} alpha={alpha}')
            name = f'{gid}_{gen}.bin'
            with open(os.path.join(bc.OUT, name), 'wb') as fh:
                fh.write(w[oi].astype('<f4').tobytes())
                fh.write(J[oi].tobytes())
                fh.write(W[oi].tobytes())
                fh.write(faces.astype('<u4').tobytes())
                fh.write(hide.astype('<u4').tobytes())
                fh.write(uv.astype('<f4').tobytes())
            g = dict(file=name, verts=int(len(oi)), tris=int(len(faces)), hide=int(len(hide)), uv=1)
            if tex:
                g['tex'] = tex
                if alpha:
                    g['alpha'] = 1
            new.append(dict(id=gid, name=label, genders=[gen], z=zd, **{gen: g}))
    ids = {n['id'] for n in new}
    manifest['items'] = [it for it in manifest['items'] if it['id'] not in ids] + new
    json.dump(manifest, open(mpath, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'{len(new)} parça eklendi')


if __name__ == '__main__':
    main()
