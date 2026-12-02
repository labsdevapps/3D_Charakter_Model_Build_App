#!/usr/bin/env python3
"""add_pelvis.py - model.glb'ye kalca kemiklerini ekler: sakrum, kuyruk sokumu (koksiks) ve iki kalca kemigi
(iliyum kanadi, kalca eklemi cukuru, oturma kemigi, kasik kemigi, obturator deligi, kasik birlesimi).

Yeni KEMIK (bone) eklenmez; tum pelvis %100 Hips kemigine skinlenir (tek sert parca: bacaklar pelvis
cukurunda doner). Mesh 'bone' malzemesini kullanir; add_skull.py ve add_torso.py'den SONRA calismalidir.
Geometri numpy ile uretilir; olculer karakterin sablonuna gore ayarlidir
(Hips 0.98, kalca eklemi UpperLeg x=+-0.095 y=0.95, L5 alt kenari ~1.02, kasik birlesimi z ~ +0.07).
Sag taraf uretilir, sol taraf ayna (x -> -x) olarak eklenir.

Kullanim:  python3 add_pelvis.py girdi.glb cikti.glb
"""
import sys

import numpy as np

from add_fingers import read_glb, write_glb
from add_torso import Mesh, append_mesh, catmull, frames, loft, ring_sections, tube, unit

HIP = np.array([0.095, 0.950, 0.000])            # UpperLeg eklemi (sag)
CREST_Y, WING_BOT_Y = 1.060, 0.955               # iliyum krest yuksekligi / kanat alt ucu
# iliyum krest egrisi (x, z): arka-ust diken (PSIS) > yan cikinti (tuberkul) > on-ust diken (ASIS)
CREST = [(0.044, -0.058), (0.092, -0.050), (0.124, -0.012), (0.122, 0.034), (0.106, 0.070)]
# obturator deligini cevreleyen kapali halka (sag taraf): kalca cukuru > ust kasik dali > kasik birlesimi >
# alt kasik dali > oturma tuberozitesi > oturma govdesi
OBT_LOOP = [(0.083, 0.929, 0.022), (0.062, 0.936, 0.044), (0.034, 0.936, 0.060), (0.013, 0.928, 0.064),
            (0.020, 0.908, 0.058), (0.040, 0.892, 0.040), (0.058, 0.884, 0.012), (0.068, 0.884, -0.020),
            (0.080, 0.900, -0.030), (0.087, 0.922, -0.016)]


def catmull_closed(points, per=4):
    P = np.array(points, float)
    n = len(P)
    out = []
    t = np.linspace(0, 1, per, endpoint=False)[:, None]
    for i in range(n):
        p0, p1, p2, p3 = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return np.vstack(out)


def tube_loop(m, path, ru, rv, ref, jw, n=8, power=2.0):
    """Kapali yol boyunca tup (ucu yok)."""
    T, U, V = frames(path, ref, closed=True)
    v, f = loft(ring_sections(path, U, V, ru, rv, n, power), closed_path=True, caps=False)
    m.add(v, f, jw)


def torus_axis(m, center, axis, R, minor, jw, segs=28, n=8, squash=1.0):
    """Keyfi eksenli halka (kalca eklemi cukuru): axis halkanin normali."""
    ax = unit(np.asarray(axis, float))
    e1 = unit(np.cross(ax, [0.0, 0.0, 1.0]) if abs(ax[2]) < 0.9 else np.cross(ax, [0.0, 1.0, 0.0]))
    e2 = np.cross(ax, e1)
    th = np.linspace(0, 2 * np.pi, segs, endpoint=False)
    C = np.asarray(center, float) + R * (np.cos(th)[:, None] * e1 + squash * np.sin(th)[:, None] * e2)
    T, U, V = frames(C, ax, closed=True)
    v, f = loft(ring_sections(C, U, V, minor, minor, n), closed_path=True, caps=False)
    m.add(v, f, jw)


# ----------------------------------------------------------------------------- sakrum + koksiks
def sacrum(m, jw):
    ys = np.linspace(1.022, 0.912, 14)
    u = (1.022 - ys) / (1.022 - 0.912)
    w = 0.033 * (1 - u) ** 0.85 + 0.0085 * (1 - u) + 0.003
    d = 0.019 * (1 - u) ** 0.7 + 0.0075
    zc = np.interp(ys, [0.912, 0.95, 0.99, 1.022], [-0.043, -0.052, -0.046, -0.031])   # on tarafa ici oyuk kavisli
    th = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    p = 2.6
    c = np.sign(np.cos(th)) * np.abs(np.cos(th)) ** (2 / p)
    s = np.sign(np.sin(th)) * np.abs(np.sin(th)) ** (2 / p)
    sec = np.stack([w[:, None] * s[None], np.broadcast_to(ys[:, None], (14, 20)), zc[:, None] + d[:, None] * c[None]], -1)
    v, f = loft(sec)
    m.add(v, f, jw)
    # kanatciklar (ala): sakrumun ustunden iliyuma uzanir
    for sgn in (1, -1):
        path = catmull([[sgn * 0.026, 1.014, -0.036], [sgn * 0.044, 1.010, -0.047], [sgn * 0.058, 1.005, -0.054]], 3)
        ru = np.linspace(0.0085, 0.0060, len(path))
        rv = np.linspace(0.0060, 0.0042, len(path))
        tube(m, path, ru, rv, [0, 1, 0], jw, n=8)
    # sirt ortasi sakral kret kabarciklari (arka yuzde, 4 adet)
    for yy in (0.992, 0.970, 0.948, 0.928):
        z0 = float(np.interp(yy, ys[::-1], zc[::-1])) - float(np.interp(yy, ys[::-1], d[::-1]))
        path = catmull([[0, yy, z0 + 0.002], [0, yy - 0.001, z0 - 0.004]], 2)
        r = np.linspace(0.0030, 0.0020, len(path))
        tube(m, path, r, r, [1, 0, 0], jw, n=6)
    # kuyruk sokumu: sakrum ucundan kivrilarak asagi-one
    path = catmull([[0, 0.918, -0.045], [0, 0.896, -0.041], [0, 0.876, -0.032], [0, 0.862, -0.022]], 4)
    ru = np.linspace(0.0072, 0.0022, len(path))
    tube(m, path, ru, ru * 0.8, [1, 0, 0], jw, n=8)


# ----------------------------------------------------------------------------- kalca kemigi (sag)
def hip_bone(m, jw, mirror):
    """Sag kalca kemigi; mirror=True ise x'i ters cevirir (sol)."""
    sx = -1.0 if mirror else 1.0

    def M(P):
        return np.asarray(P, float) * np.array([sx, 1, 1])

    # --- iliyum kanadi: krest egrisinin (arka>on) kapali ince kabuk loft'u; asagi inerken kanat daralir, iceri kayar
    arc = catmull(CREST, 6)
    s_par = np.linspace(0, 1, len(arc))
    tang = np.gradient(arc, axis=0)
    nrm = unit(np.stack([tang[:, 1], -tang[:, 0]], 1))
    nrm[nrm[:, 0] < 0] *= -1                       # dis yuze (x+) bakan normal
    nrm[:, 0] = np.where(nrm[:, 0] < 0.1, 0.1, nrm[:, 0])
    levels = np.linspace(CREST_Y, WING_BOT_Y, 18)
    NP = 26
    uni = []
    for y in levels:
        uu = (CREST_Y - y) / (CREST_Y - WING_BOT_Y)
        s0 = 0.40 * uu ** 1.15                     # arka kenar asagi inerken one (kalca cukuruna) kayar
        s1 = 1.0 - 0.36 * uu ** 1.25               # on kenar geriye dogru toplanir -> kanat yelpaze gibi daralir
        g_ = 1 - 0.19 * uu                         # x'te ice kayma
        ss = np.linspace(s0, s1, NP)
        a2 = np.stack([np.interp(ss, s_par, arc[:, c]) for c in range(2)], 1)
        n2 = np.stack([np.interp(ss, s_par, nrm[:, c]) for c in range(2)], 1)
        n2 = unit(n2)
        t_ = (0.0040 + 0.0028 * uu ** 1.5) * (1.0 + 0.5 * (1 - uu) ** 6)     # alta dogru kalinlasir, krest kenari kalin
        ypart = y - 0.020 * ss                     # on taraf arkadan asagida (kanat one egik)
        outer = np.stack([a2[:, 0] * g_ + n2[:, 0] * t_, ypart, a2[:, 1] + n2[:, 1] * t_], 1)
        inner = np.stack([a2[:, 0] * g_ - n2[:, 0] * t_, ypart, a2[:, 1] - n2[:, 1] * t_], 1)
        uni.append(np.vstack([outer, inner[::-1]]))
    v, f = loft(np.array(uni))
    m.add(M(v), f, jw)
    # krest kenari: kalin yuvarlak kordon (arka ust dikenden on ust dikene)
    crest = catmull([(x * 1.0, CREST_Y - 0.020 * s, z) for (x, z), s in zip(CREST, np.linspace(0, 1, len(CREST)))], 5)
    r1 = np.linspace(0.0036, 0.0046, len(crest))
    r1[-8:] = np.linspace(0.0046, 0.0040, 8)
    tube(m, M(crest), r1, r1 * 0.9, M([1, 0, 0]) * 0 + [0, 1, 0], jw, n=8)
    # --- kalca eklemi cukuru (asetabulum): yanlara-asagiya-one bakan halka
    center = HIP + np.array([-0.006, 0.0, 0.0])
    torus_axis(m, M(center), M([0.86, -0.34, 0.22]), 0.0255, 0.0062, jw, squash=1.0)
    # cukurun ici: hafif ince yuvarlak levha (kase tabani)
    ax = unit(np.array([0.86, -0.34, 0.22]))
    base = center - ax * 0.002
    e1 = unit(np.cross(ax, [0, 0, 1.0]))
    e2 = np.cross(ax, e1)
    th = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    rings = []
    for kk, (rr, off) in enumerate([(0.0, -0.0105), (0.0125, -0.0092), (0.0200, -0.0055), (0.0240, -0.0015)]):
        rings.append(base + off * ax + rr * (np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2))
    rings[0] = np.tile(rings[0].mean(0), (24, 1))
    v, f = loft(np.array(rings), caps=False)
    m.add(M(v), f, jw)
    # --- iliyum govdesi: kanat altindan cukura inen kalin kopru
    nk = catmull([[0.098, 0.985, -0.030], [0.095, 0.968, -0.012], [0.092, 0.957, 0.004]], 3)
    ru = np.linspace(0.0125, 0.0115, len(nk))
    rv = np.linspace(0.0060, 0.0060, len(nk))
    tube(m, M(nk), ru, rv, [0, 1, 0], jw, n=10)
    # --- obturator deligi cevresi (kasik dallari + oturma kemigi), kapali halka
    loop = catmull_closed(OBT_LOOP, 5)
    k_ = len(loop)
    # dallarin kalinligi: kalca cukuruna yakin kalin, ortada ince, tuberozitede yeniden kalin
    near_acet = np.exp(-(np.linalg.norm(loop - np.array([0.085, 0.930, 0.0]), axis=1) / 0.025) ** 2)
    near_tub = np.exp(-(np.linalg.norm(loop - np.array([0.066, 0.885, -0.022]), axis=1) / 0.018) ** 2)
    near_sym = np.exp(-(np.linalg.norm(loop - np.array([0.014, 0.926, 0.064]), axis=1) / 0.015) ** 2)
    thick = 0.0048 + 0.0030 * near_acet + 0.0034 * near_tub + 0.0020 * near_sym
    nrm_plane = unit(np.cross(loop[k_ // 4] - loop[0], loop[3 * k_ // 4] - loop[0]))
    tube_loop(m, M(loop), thick * 1.1, thick * 0.85, nrm_plane * np.array([sx, 1, 1]), jw, n=8, power=2.4)
    # --- oturma kemigi dikeni (spina ischiadica) kucuk cikinti
    sp = catmull([[0.090, 0.950, -0.034], [0.089, 0.948, -0.043]], 2)
    r = np.linspace(0.0045, 0.0028, len(sp))
    tube(m, M(sp), r, r, [0, 1, 0], jw, n=6)
    # --- kasik birlesimi tarafi: kasik govdesi (orta hatta dogru kalinlasir)
    sy = catmull([[0.030, 0.934, 0.058], [0.016, 0.928, 0.063], [0.000, 0.926, 0.065]], 3)
    ru = np.linspace(0.0068, 0.0075, len(sy))
    tube(m, M(sy), ru, ru * 0.9, [0, 1, 0], jw, n=8)


def main(src, dst):
    j, b = read_glb(src)
    mats = [mm.get('name') for mm in j['materials']]
    assert 'bone' in mats, "'bone' malzemesi yok: once add_skull.py calistirilmali"
    sk, nodes = j['skins'][0], j['nodes']
    jidx = {nodes[n]['name']: k for k, n in enumerate(sk['joints'])}
    jw = (jidx['Hips'], jidx['Hips'], 0.0)
    m = Mesh()
    sacrum(m, jw)
    hip_bone(m, jw, False)
    hip_bone(m, jw, True)
    # kasik birlesimi (simfiz): iki kasik kemigini ortada birlestiren kisa kalin cubuk
    sy = np.array([[-0.014, 0.927, 0.064], [0.0, 0.926, 0.065], [0.014, 0.927, 0.064]])
    tube(m, catmull(sy, 3), 0.0075, 0.0062, [0, 1, 0], jw, n=10)
    v, f = append_mesh(j, b, m, mats.index('bone'))
    print(f'  kalca kemikleri: {len(v)} vertex, {len(f)} ucgen (sakrum + kuyruk sokumu + 2 kalca kemigi, %100 Hips)')
    write_glb(dst, j, b)
    print(f'yazildi {dst}')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
