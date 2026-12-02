#!/usr/bin/env python3
"""make_skull.py - kuru kafa mesh'ini (kafatasi, ust dis, alt cene, alt dis) uretir -> tools/skull_parts.npz

Mesh, mesafe alani (SDF) + marching cubes ile uretilir; olculer elle, karakterin kafasina gore ayarlidir
(Head kemigi (0, 1.54, 0); cene altı y~1.526, tepe y~1.746; yuz +Z).
Bu arac sadece mesh'i degistirmek istediginde gerekir (scikit-image ister: pip install scikit-image).
Normal derleme (build_model.sh) hazir skull_parts.npz dosyasini kullanir, yalniz numpy gerekir.

Parcalar (hepsi bind pozunda DUNYA koordinatinda, cene kapali):
    skull        kafatasi + ust cene kemigi   -> Skull kemigi
    teeth_upper  ust dislar                   -> Skull kemigi
    jaw          alt cene (mandibula)         -> Jaw kemigi
    teeth_lower  alt dislar                   -> Jaw kemigi
Kullanim:  python3 tools/make_skull.py
"""
import os
import numpy as np
from skimage.measure import marching_cubes


# ------------------------------------------------------------------ SDF yardimcilari (x simetri: ax = |x|)
def ell(ax, y, z, c, r):
    q = np.sqrt(((ax - c[0]) / r[0]) ** 2 + ((y - c[1]) / r[1]) ** 2 + ((z - c[2]) / r[2]) ** 2)
    return (q - 1.0) * min(r)


def cap(ax, y, z, a, b, r):
    a, b = np.array(a, float), np.array(b, float)
    ba = b - a
    px, py, pz = ax - a[0], y - a[1], z - a[2]
    t = np.clip((px * ba[0] + py * ba[1] + pz * ba[2]) / (ba @ ba), 0, 1)
    return np.sqrt((px - t * ba[0]) ** 2 + (py - t * ba[1]) ** 2 + (pz - t * ba[2]) ** 2) - r


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def union(parts, k):
    d = parts[0]
    for p in parts[1:]:
        d = smin(d, p, k)
    return d


# ------------------------------------------------------------------ sekiller
def skull_sdf(ax, y, z):
    cran = ell(ax, y, z, (0, 1.690, -0.012), (0.070, 0.056, 0.070))
    cran = smin(cran, ell(ax, y, z, (0, 1.656, -0.010), (0.064, 0.030, 0.062)), 0.010)   # genis alt kafatasi (sakak bolgesi)
    cran = smax(cran, 1.634 - y, 0.004)                                    # duz kafa tabani
    face = ell(ax, y, z, (0, 1.624, 0.046), (0.048, 0.042, 0.040))
    d = smin(cran, face, 0.015)
    d = smin(d, ell(ax, y, z, (0, 1.596, 0.052), (0.034, 0.016, 0.026)), 0.008)          # ust cene kemigi (alveol)
    d = smin(d, cap(ax, y, z, (0.0, 1.676, 0.064), (0.046, 1.672, 0.050), 0.0095), 0.008)   # kas cizgisi
    d = smin(d, cap(ax, y, z, (0.042, 1.634, 0.054), (0.064, 1.638, 0.016), 0.0115), 0.008)  # elmacik
    d = smin(d, cap(ax, y, z, (0.064, 1.640, 0.016), (0.063, 1.646, -0.034), 0.0075), 0.006)  # elmacik kemeri
    d = smax(d, -ell(ax, y, z, (0.028, 1.656, 0.066), (0.019, 0.017, 0.030)), 0.003)       # goz yuvalari
    d = smax(d, -ell(ax, y, z, (0, 1.628, 0.078), (0.008, 0.015, 0.020)), 0.002)           # burun bosluğu
    return d


def teeth_sdf(ax, y, z, x_r, z0, z_r, y_top, y_bot, r=0.0040):
    ds = []
    for th in np.radians([6, 19, 32, 45, 58, 71]):                          # her yanda 6 dis
        x, zz = x_r * np.sin(th), z0 + z_r * np.cos(th)
        ds.append(cap(ax, y, z, (x, y_top, zz), (x, y_bot, zz), r))
    return union(ds, 0.001)


def jaw_sdf(ax, y, z):
    ds = []
    pts = [(0.057, 1.568, -0.014), (0.048, 1.548, 0.012), (0.036, 1.538, 0.038), (0.014, 1.534, 0.054), (0.0, 1.534, 0.058)]
    for a, b in zip(pts[:-1], pts[1:]):
        ds.append(cap(ax, y, z, a, b, 0.0085))
    top = [(0.046, 1.556, 0.004), (0.034, 1.553, 0.030), (0.012, 1.552, 0.050), (0.0, 1.552, 0.052)]
    for a, b in zip(top[:-1], top[1:]):
        ds.append(cap(ax, y, z, a, b, 0.0085))
    ds.append(cap(ax, y, z, (0.057, 1.568, -0.014), (0.063, 1.626, -0.020), 0.0075))        # ramus
    ds.append(cap(ax, y, z, (0.060, 1.606, -0.004), (0.056, 1.630, 0.006), 0.006))          # koronoid
    ds.append(ell(ax, y, z, (0.063, 1.629, -0.020), (0.007, 0.006, 0.008)))                 # kondil (cene eklemi)
    return union(ds, 0.004)


def extract(fn, lo, hi, h):
    xs = np.arange(-hi[0], hi[0] + h, h)                                      # x iki yana (simetrik)
    ys = np.arange(lo[1], hi[1] + h, h)
    zs = np.arange(lo[2], hi[2] + h, h)
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing='ij')
    vol = fn(np.abs(X), Y, Z).astype(np.float32)
    v, f, n, _ = marching_cubes(vol, 0.0, spacing=(h, h, h))
    v = v + np.array([xs[0], ys[0], zs[0]])
    fn_ = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    if (fn_ * n[f].mean(1)).sum() < 0:                                        # sargi yonu normallerle uyumlu olsun
        f = f[:, ::-1]
    n = n / np.linalg.norm(n, axis=1, keepdims=True)
    return v.astype(np.float32), n.astype(np.float32), f.astype(np.uint32)


def main():
    out = {}
    parts = {
        'skull': (skull_sdf, (0.086, 1.572, -0.100), (0.086, 1.762, 0.100), 0.0028),
        'teeth_upper': (lambda a, y, z: teeth_sdf(a, y, z, 0.036, 0.046, 0.028, 1.600, 1.577),
                        (0.045, 1.570, 0.030), (0.045, 1.606, 0.085), 0.0017),
        'jaw': (jaw_sdf, (0.075, 1.520, -0.040), (0.075, 1.650, 0.075), 0.0025),
        'teeth_lower': (lambda a, y, z: teeth_sdf(a, y, z, 0.033, 0.040, 0.026, 1.576, 1.558),
                        (0.042, 1.552, 0.025), (0.042, 1.582, 0.075), 0.0017),
    }
    for name, (fn, lo, hi, h) in parts.items():
        v, n, f = extract(fn, lo, hi, h)
        out[name + '_v'], out[name + '_n'], out[name + '_f'] = v, n, f
        print(f'{name:12s} {len(v):6d} vertex  {len(f):6d} ucgen   bbox {v.min(0).round(3)} {v.max(0).round(3)}')
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'skull_parts.npz')
    np.savez_compressed(path, **out)
    print('yazildi', path)


if __name__ == '__main__':
    main()
