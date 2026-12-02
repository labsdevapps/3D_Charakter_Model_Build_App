#!/usr/bin/env python3
"""add_torso.py - model.glb'ye govde kemiklerini ekler: omurga (7 boyun + 12 sirt + 5 bel omuru),
12 cift kaburga (1-7 kikirdakla gogus kemigine, 8-10 kaburga yayina bagli, 11-12 serbest) ve gogus kemigi.

Yeni KEMIK (bone) eklenmez; mesh mevcut kemiklere skinlenir:
  * omurlar: her omur sert bir kemiktir; agirligi omurun yuksekligine gore iki komsu kemik arasinda
    degisir (Hips - Spine - Chest - Neck - Head), boylece omurga govde egilirken kivrilir ama omur sekli bozulmaz.
  * kaburgalar, kikirdaklar ve gogus kemigi: %100 Chest (sert gogus kafesi).
Mesh 'bone' malzemesini kullanir (kuru kafayla ayni); add_skull.py'den SONRA calismalidir.
Geometri tamamen numpy ile uretilir (tup / loft yontemi); olculer karakterin govde sablonuna gore ayarlidir
(omurga z merkezi -0.045..-0.015, kafes genisligi +-0.15, gogus kemigi z 0.074..0.092; Hips 0.98, Chest 1.27, Neck 1.46).
Sonunda govde mesh'i gomlek sablonuna karsi olculur (en az bosluk yazdirilir).

Kullanim:  python3 add_torso.py girdi.glb cikti.glb [--check]
  --check: govde mesh'ini gomlek sablonuna karsi olcer (PC'de hizli; telefonda cok yavas, varsayilan kapali)
"""
import sys

import numpy as np

from add_fingers import accessor_view, read_glb, write_glb

# ----------------------------------------------------------------------------- olculer
CERV_Y = [1.622 - 0.0253 * k for k in range(7)]      # C1..C7 merkez y
THOR_Y = [1.448 - 0.0221 * k for k in range(12)]     # T1..T12
LUMB_Y = [1.178 - 0.0345 * k for k in range(5)]      # L1..L5
# omurga merkez hatti (y, z): boyun lordozu, sirt kifozu, bel lordozu
SPINE_Z = [(1.03, -0.030), (1.075, -0.022), (1.11, -0.015), (1.178, -0.020), (1.205, -0.030), (1.29, -0.044),
           (1.33, -0.046), (1.40, -0.038), (1.448, -0.030), (1.47, -0.020), (1.55, -0.018), (1.65, -0.022)]
# kemik zinciri (y, kemik): agirlik iki komsu arasinda dogrusal
CHAIN = [(0.98, 'Hips'), (1.10, 'Spine'), (1.27, 'Chest'), (1.43, 'Chest'), (1.47, 'Neck'), (1.54, 'Head')]

# kaburga i (1..12): yari genislik A (ellips), kaburga bandi yuksekligi/kalinligi
RIB_A = [0.050, 0.075, 0.098, 0.115, 0.128, 0.138, 0.145, 0.150, 0.150, 0.145, 0.130, 0.115]
# kemik kaburganin on ucu (x, z) ve kikirdagin gogus kemigine baglandigi y
RIB_END_X = [0.030, 0.062, 0.084, 0.100, 0.112, 0.120, 0.122, 0.128, 0.130, 0.126, None, None]
RIB_END_Z = [0.060, 0.068, 0.072, 0.074, 0.074, 0.074, 0.072, 0.066, 0.056, 0.042, 0.030, 0.000]
STERN_ATT_Y = [1.392, 1.358, 1.336, 1.314, 1.292, 1.272, 1.255]          # kaburga 1..7 bağlanma y
RIB_END_Y = [1.408, 1.348, 1.320, 1.294, 1.268, 1.242, 1.220, 1.200, 1.178, 1.160, None, None]
RIB_DROP_FREE = {10: 0.060, 11: 0.040}      # 11. ve 12. kaburga: serbest uc dususu (indeks 10, 11)
RIB_END_ANGLE_FREE = {10: 2.15, 11: 1.95}   # serbest kaburgalarin bitis acisi (rad)
STERN_TOP, STERN_BOT = (0.0, 1.402, 0.0735), (0.0, 1.232, 0.0915)


def spine_z(y):
    ys, zs = zip(*SPINE_Z)
    return float(np.interp(y, ys, zs))


def stern_z(y):
    t = (STERN_TOP[1] - y) / (STERN_TOP[1] - STERN_BOT[1])
    return STERN_TOP[2] + t * (STERN_BOT[2] - STERN_TOP[2])


def stern_halfwidth(y):
    """manubrium (genis, ustte), govde, ksifoid (sivri uc)."""
    pts = [(1.402, 0.021), (1.396, 0.026), (1.380, 0.025), (1.362, 0.017), (1.330, 0.0165), (1.290, 0.0185),
           (1.262, 0.017), (1.250, 0.010), (1.238, 0.005), (1.232, 0.002)]
    ys, ws = zip(*pts[::-1])
    return float(np.interp(y, ys, ws))


# ----------------------------------------------------------------------------- mesh toplayici
class Mesh:
    def __init__(self):
        self.v, self.f, self.joint = [], [], []      # joint: (j0, j1, w1[0..1]) vertex basina
        self.n = 0

    def add(self, v, f, jw):
        v = np.asarray(v, float)
        f = np.asarray(f, np.int64)
        # kapali govde: hacim isareti negatifse yuzleri ters cevir (dista bakan normaller)
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        if np.einsum('ij,ij->', a, np.cross(b, c)) < 0:
            f = f[:, ::-1]
        self.v.append(v)
        self.f.append(f + self.n)
        self.joint.append(np.tile(np.array(jw, float), (len(v), 1)))
        self.n += len(v)

    def arrays(self):
        v = np.vstack(self.v)
        f = np.vstack(self.f)
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        fn = np.cross(b - a, c - a)
        nrm = np.zeros_like(v)
        for k in range(3):
            np.add.at(nrm, f[:, k], fn)             # alan agirlikli
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
        return v, nrm, f, np.vstack(self.joint)


# ----------------------------------------------------------------------------- geometri araclari
def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def catmull(points, per=3):
    P = np.array(points, float)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    t = np.linspace(0, 1, per, endpoint=False)[:, None]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2][None])
    return np.vstack(out)


def frames(C, ref, closed=False):
    """Yol boyunca (T, U, V): U = ref'in T'ye dik bileseni, V = T x U."""
    C = np.asarray(C, float)
    if closed:
        T = unit(np.roll(C, -1, 0) - np.roll(C, 1, 0))
    else:
        T = np.gradient(C, axis=0)
        T = unit(T)
    ref = np.broadcast_to(np.asarray(ref, float), C.shape)
    U = ref - (ref * T).sum(1, keepdims=True) * T
    bad = np.linalg.norm(U, axis=1) < 1e-6
    if bad.any():
        alt = np.broadcast_to(np.array([1.0, 0, 0]), C.shape)
        U2 = alt - (alt * T).sum(1, keepdims=True) * T
        U[bad] = U2[bad]
    U = unit(U)
    V = np.cross(T, U)
    return T, U, V


def ring_sections(C, U, V, ru, rv, n=8, power=2.0):
    """Her yol noktasinda ru x rv'lik halka (power>2: dikdortgene yakin / bant)."""
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s = np.cos(th), np.sin(th)
    if power != 2.0:
        c = np.sign(c) * np.abs(c) ** (2.0 / power)
        s = np.sign(s) * np.abs(s) ** (2.0 / power)
    ru = np.broadcast_to(np.asarray(ru, float), (len(C),))
    rv = np.broadcast_to(np.asarray(rv, float), (len(C),))
    return (C[:, None, :] + (ru[:, None] * c)[:, :, None] * U[:, None, :]
            + (rv[:, None] * s)[:, :, None] * V[:, None, :])


def loft(sec, closed_path=False, caps=True):
    """sec: (S, N, 3) halkalar. Halkalar N boyunca sarilir; yol kapaliysa S boyunca da sarilir.
    Kapaklar ayri vertex'lerle (keskin kenar)."""
    S, N, _ = sec.shape
    idx = np.arange(S * N).reshape(S, N)
    faces = []
    last = S if closed_path else S - 1
    for s in range(last):
        s2 = (s + 1) % S
        for i in range(N):
            i2 = (i + 1) % N
            a, b, c, d = idx[s, i], idx[s, i2], idx[s2, i2], idx[s2, i]
            faces += [[a, b, c], [a, c, d]]
    v = sec.reshape(-1, 3)
    faces = np.array(faces)
    if caps and not closed_path:
        for ring in (sec[0], sec[-1]):
            ctr = ring.mean(0)
            base = len(v)
            v = np.vstack([v, ring, ctr[None]])
            for i in range(N):
                faces = np.vstack([faces, [[base + N, base + i, base + (i + 1) % N]]])
    return v, faces


def tube(m, path, ru, rv, ref, jw, n=8, power=2.0):
    path = np.asarray(path, float)
    T, U, V = frames(path, ref)
    v, f = loft(ring_sections(path, U, V, ru, rv, n, power))
    m.add(v, f, jw)


def torus(m, center, a, b, minor, jw, segs=20, n=7, minor_z=None):
    """Xz duzleminde a (x) x b (z) elipsi etrafinda halka (omur kemeri)."""
    th = np.linspace(0, 2 * np.pi, segs, endpoint=False)
    C = np.stack([center[0] + a * np.sin(th), np.full(segs, center[1]), center[2] + b * np.cos(th)], 1)
    T, U, V = frames(C, [0, 1, 0], closed=True)
    v, f = loft(ring_sections(C, U, V, minor, minor if minor_z is None else minor_z, n), closed_path=True, caps=False)
    m.add(v, f, jw)


# ----------------------------------------------------------------------------- kemik agirliklari
def chain_jw(y, names):
    """y'ye gore (j0, j1, w1) -- iki komsu kemik arasinda dogrusal."""
    ys = [c[0] for c in CHAIN]
    if y <= ys[0]:
        return (names[CHAIN[0][1]], names[CHAIN[0][1]], 0.0)
    if y >= ys[-1]:
        return (names[CHAIN[-1][1]], names[CHAIN[-1][1]], 0.0)
    for k in range(len(CHAIN) - 1):
        if ys[k] <= y <= ys[k + 1]:
            t = (y - ys[k]) / (ys[k + 1] - ys[k])
            return (names[CHAIN[k][1]], names[CHAIN[k + 1][1]], t)


# ----------------------------------------------------------------------------- omurlar
def vertebra(m, kind, k, y, h, names):
    """kind: 'C','T','L'; k: bolge ici indeks. y: merkez; h: omur govdesi yuksekligi."""
    jw = chain_jw(y, names)
    zb = spine_z(y)
    if kind == 'C':
        a = 0.0108 + 0.0006 * k
        b = 0.0092 + 0.0004 * k
        arch_minor, tp_len, sp_len, sp_drop = 0.0034, 0.011 + 0.0008 * k, 0.012 + 0.0015 * k, 0.003 + 0.001 * k
    elif kind == 'T':
        a = 0.0125 + 0.00055 * k
        b = 0.0108 + 0.00048 * k
        arch_minor, tp_len, sp_len, sp_drop = 0.0042, 0.024 - 0.0006 * k, 0.026, 0.018 - 0.0004 * k
    else:
        a = 0.0205 + 0.0008 * k
        b = 0.0165 + 0.0006 * k
        arch_minor, tp_len, sp_len, sp_drop = 0.0048, 0.030 + 0.001 * k, 0.020, 0.004
    # --- govde: hafif belli (beli ince) silindir, yuvarlak kenarlar
    ts = np.array([0.0, 0.06, 0.25, 0.5, 0.75, 0.94, 1.0])
    fac = np.array([0.0, 0.86, 0.96, 0.90, 0.96, 0.86, 0.0])
    for_y = y + (0.5 - ts) * h
    th = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    sec = np.stack([a * fac[:, None] * np.sin(th)[None], np.broadcast_to(for_y[:, None], (7, 16)),
                    zb + b * fac[:, None] * np.cos(th)[None]], -1)
    sec[0, :, [0, 2]] = np.array([[0.0], [zb]])
    sec[-1, :, [0, 2]] = np.array([[0.0], [zb]])
    v, f = loft(sec, caps=False)
    m.add(v, f, jw)
    # --- kanal halkasi (pedikul + lamina)
    db = 0.78 * b
    da = 0.85 * b + 0.2 * a
    zc = zb - b - db + 0.0025
    ya = y + 0.1 * h
    torus(m, (0.0, ya, zc), da, db, arch_minor, jw)
    zback = zc - db - arch_minor
    # --- dikensi cikinti (arkaya ve asagiya)
    p0 = np.array([0.0, ya, zback + 0.002])
    p1 = np.array([0.0, ya - sp_drop * 0.45, zback - sp_len * 0.55])
    p2 = np.array([0.0, ya - sp_drop, zback - sp_len])
    path = catmull([p0, p1, p2], 3)
    tube(m, path, np.linspace(0.0030, 0.0016, len(path)), np.linspace(0.0036, 0.0020, len(path)), [1, 0, 0], jw, n=6)
    # --- enine cikintilar (yanlara, hafif arkaya)
    for sgn in (1, -1):
        q0 = np.array([sgn * (da + 0.002), ya, zc])
        q1 = np.array([sgn * (da + tp_len * 0.55), ya + 0.001, zc - 0.003])
        q2 = np.array([sgn * (da + tp_len), ya, zc - 0.005])
        path = catmull([q0, q1, q2], 3)
        r = np.linspace(0.0040 if kind != 'C' else 0.0032, 0.0026, len(path))
        tube(m, path, r, r, [0, 1, 0], jw, n=6)
    # --- C ve L icin kucuk ek: lumbar mamillar / servikal on tuberkuller atlanir (sade)
    return dict(a=a, b=b, zb=zb, x_tp=da + tp_len, zc=zc, z_tp=zc - 0.005, da=da)


def atlas_axis(m, y1, y2, names):
    """C1 (atlas: yalniz halka + yan kitleler) ve C2 (aksis: govde + dens)."""
    jw1 = chain_jw(y1, names)
    z = spine_z(y1)
    torus(m, (0.0, y1, z - 0.0030), 0.0185, 0.0150, 0.0045, jw1, segs=24, n=7, minor_z=0.0040)
    for sgn in (1, -1):
        path = catmull([[sgn * 0.0185, y1, z - 0.003], [sgn * 0.0270, y1, z - 0.004], [sgn * 0.0330, y1, z - 0.005]], 3)
        r = np.linspace(0.0045, 0.0028, len(path))
        tube(m, path, r, r, [0, 1, 0], jw1, n=6)
    # C2 -- dens yukari uzanir (atlasin on halkasinin arkasina oturur)
    jw2 = chain_jw(y2, names)
    info = vertebra(m, 'C', 1, y2, 0.0215, names)
    zb = info['zb']
    dens = [[0.0, y2 + 0.010, zb + 0.001], [0.0, y2 + 0.020, zb + 0.004], [0.0, y1 - 0.001, z + 0.007]]
    path = catmull(dens, 3)
    r = np.linspace(0.0050, 0.0035, len(path))
    tube(m, path, r, r, [1, 0, 0], jw2, n=8)


# ----------------------------------------------------------------------------- kaburgalar
CHEST_JW = None   # main'de (Chest, Chest, 0)


def rib_geometry(i, y0, vinfo):
    """Kaburga i (0..11): omurdan on uca ellips yayi + omur ucunda boyun/bas kismi. (yol, on uc noktasi) dondurur."""
    A = RIB_A[i]
    zb, a, x_tp, z_tp = vinfo['zb'], vinfo['a'], vinfo['x_tp'], vinfo['z_tp']
    # tuberkul: enine cikintinin ucuna yakin; bas: omur govdesinin yani
    x_t = min(x_tp - 0.003, A * 0.62)
    z_t = z_tp + 0.002
    phi0 = np.arcsin(x_t / A)
    free = i >= 10
    if free:
        phi_end = RIB_END_ANGLE_FREE[i]
        zend = RIB_END_Z[i]
        B = (zend - z_t) / (np.cos(phi0) - np.cos(phi_end))
        y_end = y0 - RIB_DROP_FREE[i]
    else:
        x_end = RIB_END_X[i]
        phi_end = np.pi - np.arcsin(min(x_end / A, 0.985))
        zend = RIB_END_Z[i]
        B = (zend - z_t) / (np.cos(phi0) - np.cos(phi_end))
        y_end = RIB_END_Y[i]
    zc = z_t + B * np.cos(phi0)
    phi = np.linspace(phi0, phi_end, 22)
    u = (phi - phi0) / (phi_end - phi0)
    s = u ** 1.35                                          # kaburga on tarafta daha cok iner
    # yukselen kisim: kaburga boynu hafif yukari-yana, sonra iner (omur hizasi y0)
    ys = y0 + (y_end - y0) * s + 0.0025 * np.sin(np.pi * np.clip(u * 3, 0, 1))
    xs = A * np.sin(phi)
    zs = zc - B * np.cos(phi)
    arc = np.stack([xs, ys, zs], 1)
    # bas + boyun (omur govdesinin yanindan tuberkule)
    head = np.array([a * 0.95, y0 + 0.0045, zb - 0.002])
    neck = np.array([(a + x_t) * 0.5, y0 + 0.004, (zb + z_t) * 0.5 - 0.002])
    path = np.vstack([head, neck, arc])
    return path, arc[-1]


def build_ribs(m, vinfos, thor_y):
    ends = []        # (sag) kemik uc noktalari (x>0 yari)
    for i in range(12):
        path, end = rib_geometry(i, thor_y[i], vinfos[i])
        ends.append(end)
        P = catmull(path, 3)
        # kaburga bandi: yukseklik ru, kalinlik rv; boyun kisminda yuvarlak, govdede yassi, uca dogru incelir
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        t = L / L[-1]
        h = 0.0064 if i < 10 else 0.0050
        th = 0.0030 if i < 10 else 0.0024
        ru = h * (0.55 + 0.45 * np.clip(t * 6, 0, 1)) * (1.0 - 0.22 * t)
        rv = th * (0.95 - 0.25 * t)
        for sgn in (1, -1):
            Q = P * np.array([sgn, 1, 1])
            tube(m, Q, ru, rv, [0, 1, 0], (CHEST_JW[0], CHEST_JW[0], 0.0), n=10, power=2.6)
    return ends


def build_cartilage(m, ends):
    """Kemik kaburga uclarindan gogus kemigine (1-7) ya da bir ustteki kikirdaga (8-10) bagli kikirdaklar."""
    carts = []       # her biri x>0 yari yol (E -> S)
    for i in range(10):
        E = np.array(ends[i])
        if i < 7:
            ya = STERN_ATT_Y[i]
            S = np.array([stern_halfwidth(ya) - 0.0015, ya, stern_z(ya) + 0.001])
        else:
            prev = carts[i - 1]
            S = prev[0] + 0.35 * (prev[-1] - prev[0])
            S = S + np.array([0.0, 0.0, 0.0])
        mid = E + 0.5 * (S - E) + np.array([-0.004 if i < 7 else -0.002, 0.003, 0.004])
        q1 = E + 0.22 * (S - E) + np.array([0.0, 0.0, 0.002])
        path = catmull([E - np.array([0.0, 0.0, 0.0]), q1, mid, S], 4)
        carts.append(path)
        r1 = np.linspace(0.0050, 0.0044, len(path))
        r2 = np.linspace(0.0034, 0.0030, len(path))
        for sgn in (1, -1):
            Q = path * np.array([sgn, 1, 1])
            tube(m, Q, r1, r2, [0, 1, 0], (CHEST_JW[0], CHEST_JW[0], 0.0), n=8, power=2.4)
    return carts


# ----------------------------------------------------------------------------- gogus kemigi
def build_sternum(m):
    ys = np.linspace(STERN_TOP[1], STERN_BOT[1], 46)
    th = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    p = 3.2                                      # kose yuvarlatilmis dikdortgen (levha)
    c = np.sign(np.cos(th)) * np.abs(np.cos(th)) ** (2 / p)
    s = np.sign(np.sin(th)) * np.abs(np.sin(th)) ** (2 / p)
    secs = []
    for y in ys:
        w = stern_halfwidth(y)
        t = 0.0050 if y > 1.364 else (0.0038 if y > 1.262 else 0.0028)
        secs.append(np.stack([w * c, np.full_like(c, y), stern_z(y) + t * s], 1))
    v, f = loft(np.array(secs))
    # uc halkalari yassi: kapak ucgenleri kucuk -- kabul
    m.add(v, f, (CHEST_JW[0], CHEST_JW[0], 0.0))


# ----------------------------------------------------------------------------- govde sablonuna karsi olcum
def shirt_gap(j, b, V):
    """Her tepe icin +-z (on/arka) ve +-x (yan) isinlarinda giysi sablonuna en yakin mesafe (m). (min, on/arka dis, yan dis)"""
    mats = [mm.get('name') for mm in j['materials']]
    if 'shirt' not in mats:
        return None
    sm = mats.index('shirt')
    prim = [p for p in j['meshes'][0]['primitives'] if p.get('material') == sm][0]
    S = accessor_view(j, b, prim['attributes']['POSITION']).astype(float)
    F = accessor_view(j, b, prim['indices']).astype(np.int64).reshape(-1, 3)
    A, B, C = S[F[:, 0]], S[F[:, 1]], S[F[:, 2]]
    e1, e2 = B - A, C - A

    def cast(P, d):
        best = np.full(len(P), np.inf)
        for s0 in range(0, len(P), 1500):
            Pc = P[s0:s0 + 1500]
            h = np.cross(d, e2)                              # (T,3)
            det = (e1 * h).sum(1)
            ok = np.abs(det) > 1e-12
            inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
            sv = Pc[:, None, :] - A[None]
            u = (sv * h[None]).sum(2) * inv[None]
            q = np.cross(sv, e1[None])
            vv = (q * d).sum(2) * inv[None]
            tt = (q * e2[None]).sum(2) * inv[None]
            hit = ok[None] & (u >= 0) & (vv >= 0) & (u + vv <= 1) & (tt > 1e-6)
            tt = np.where(hit, tt, np.inf)
            best[s0:s0 + 1500] = tt.min(1)
        return best

    sel = (V[:, 1] > 0.98) & (V[:, 1] < 1.43)
    P = V[sel]
    dz = np.minimum(cast(P, np.array([0, 0, 1.0])), cast(P, np.array([0, 0, -1.0])))
    zf, zb_ = cast(P, np.array([0, 0, 1.0])), cast(P, np.array([0, 0, -1.0]))
    outside = np.isinf(zf) | np.isinf(zb_)                  # on ya da arka duvar yok = dista
    dx = np.minimum(cast(P, np.array([1.0, 0, 0])), cast(P, np.array([-1.0, 0, 0])))
    return dict(min_z=float(np.where(np.isinf(dz), 9, dz).min()), min_x=float(np.where(np.isinf(dx), 9, dx).min()),
                outside=int(outside.sum()), total=int(sel.sum()))


# ----------------------------------------------------------------------------- GLB'ye yazma
def append_mesh(j, b, m, mat):
    """Mesh toplayicisini 'bone' malzemeli tek primitive olarak GLB'ye ekler; (v, f) dondurur."""
    v, n, f, jw = m.arrays()
    nv = len(v)
    # --- skin: iki kemik (j0 agirlik 1-w, j1 agirlik w); toplam tam 255
    jt = np.zeros((nv, 4), np.uint8)
    wt = np.zeros((nv, 4), np.uint8)
    jt[:, 0] = jw[:, 0].astype(np.uint8)
    jt[:, 1] = jw[:, 1].astype(np.uint8)
    w1 = np.where(jw[:, 0] == jw[:, 1], 0, np.round(jw[:, 2] * 255)).astype(np.uint8)
    wt[:, 1] = w1
    wt[:, 0] = 255 - w1

    def add_view(arr, target):
        while len(b) % 4:
            b.append(0)
        raw = np.ascontiguousarray(arr).tobytes()
        j['bufferViews'].append({'buffer': 0, 'byteOffset': len(b), 'byteLength': len(raw), 'target': target})
        b.extend(raw)
        return len(j['bufferViews']) - 1

    def add_acc(view, ctype, count, typ, **kw):
        a = {'bufferView': view, 'componentType': ctype, 'count': count, 'type': typ}
        a.update(kw)
        j['accessors'].append(a)
        return len(j['accessors']) - 1

    idx_t, ctype = (np.uint16, 5123) if nv < 65535 else (np.uint32, 5125)
    a_pos = add_acc(add_view(v.astype(np.float32), 34962), 5126, nv, 'VEC3',
                    min=[float(x) for x in v.min(0)], max=[float(x) for x in v.max(0)])
    a_nor = add_acc(add_view(n.astype(np.float32), 34962), 5126, nv, 'VEC3')
    a_jnt = add_acc(add_view(jt, 34962), 5121, nv, 'VEC4')
    a_wgt = add_acc(add_view(wt, 34962), 5121, nv, 'VEC4', normalized=True)
    a_idx = add_acc(add_view(f.reshape(-1).astype(idx_t), 34963), ctype, f.size, 'SCALAR')
    j['meshes'][0]['primitives'].append(
        {'attributes': {'POSITION': a_pos, 'NORMAL': a_nor, 'JOINTS_0': a_jnt, 'WEIGHTS_0': a_wgt},
         'indices': a_idx, 'material': mat, 'mode': 4})
    j['buffers'][0]['byteLength'] = len(b)
    return v, f



# ----------------------------------------------------------------------------- ana akis
def main(src, dst, check=False):
    global CHEST_JW
    j, b = read_glb(src)
    mats = [mm.get('name') for mm in j['materials']]
    assert 'bone' in mats, "'bone' malzemesi yok: once add_skull.py calistirilmali"
    mat = mats.index('bone')
    nodes, sk = j['nodes'], j['skins'][0]
    jidx = {nodes[n]['name']: k for k, n in enumerate(sk['joints'])}
    names = {nm: jidx[nm] for nm in ('Hips', 'Spine', 'Chest', 'Neck', 'Head')}
    CHEST_JW = (names['Chest'], names['Chest'], 0.0)

    m = Mesh()
    vinfos_t = []
    atlas_axis(m, CERV_Y[0], CERV_Y[1], names)
    for k in range(2, 7):
        vertebra(m, 'C', k, CERV_Y[k], 0.0215, names)
    for k in range(12):
        vinfos_t.append(vertebra(m, 'T', k, THOR_Y[k], 0.0182, names))
    for k in range(5):
        vertebra(m, 'L', k, LUMB_Y[k], 0.0290, names)
    ends = build_ribs(m, vinfos_t, THOR_Y)
    build_cartilage(m, ends)
    build_sternum(m)

    v, f = append_mesh(j, b, m, mat)
    print(f'  govde kemikleri: {len(v)} vertex, {len(f)} ucgen')
    g = shirt_gap(j, b, v) if check else None
    if g:
        print(f"  gomlek bosluklari: on/arka en az {g['min_z']*1000:.1f} mm, yan en az {g['min_x']*1000:.1f} mm; "
              f"dista kalan vertex {g['outside']}/{g['total']}")
        if g['outside'] or g['min_z'] < 0.001:
            print('  UYARI: gomlege cok yakin ya da disinda')
    write_glb(dst, j, b)
    print(f'yazildi {dst}')


if __name__ == '__main__':
    args = [x for x in sys.argv[1:] if x != '--check']
    if len(args) != 2:
        sys.exit(__doc__)
    main(args[0], args[1], '--check' in sys.argv)
