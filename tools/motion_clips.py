"""Duruş ve el klipleri: anahtar poz sistemi (+ zamana bağlı salınım) ile üretilir.

Her klip: süre T, anahtar pozlar [(u, poz)], kolları IK ile süren taraflar, isteğe bağlı post(sp, t, u).
Poz: motion_engine.pose() girdisi (leğen c/pl, omurga sp, boyun nk, kafa hd, ayaklar fL/fR, kollar aL/aR veya rL/rR).
"""
import math
from motion_engine import neutral, arm_rest_reach
from motion_gait import curve, sstep

FPS = 30
TAU = 2 * math.pi
H0 = 0.945


def S(rig=None, ik=(), **kw):
    s = neutral("fk")
    s["c"] = [0, H0, 0]
    s["sp"] = [2, 0, 0]
    s["pl"] = [2, 0, 0]
    for k, v in kw.items():
        s[k] = list(v)
    for side in "LR":
        if side in ik:
            s.pop("a" + side, None)
            if "r" + side not in s or s["r" + side] is None:
                s["r" + side] = arm_rest_reach(rig, side)
        else:
            s.pop("r" + side, None)
    return s


def flat(sp, ik):
    v = []
    for k in ("c", "pl", "sp", "nk", "hd", "fL", "fR"): v += list(sp[k])
    for side in "LR":
        v += list(sp["r" + side]) if side in ik else list(sp["a" + side])
    return v


def unflat(v, ik):
    sp = {}; i = 0
    for k, n in (("c", 3), ("pl", 3), ("sp", 3), ("nk", 3), ("hd", 3), ("fL", 8), ("fR", 8)):
        sp[k] = v[i:i + n]; i += n
    for side in "LR":
        n = 7 if side in ik else 4
        sp[("r" if side in ik else "a") + side] = v[i:i + n]; i += n
    return sp


def build(rig, T, keys, ik=(), post=None):
    """keys: [(u, poz)] ; döndürür poz listesi (N+1 kare, ilk=son ise döngü kapalı)"""
    N = round(T * FPS)
    vs = [(u, flat(p, ik)) for u, p in sorted(keys, key=lambda x: x[0])]
    if vs[0][0] > 0: vs.insert(0, (0.0, vs[0][1]))
    if vs[-1][0] < 1: vs.append((1.0, vs[-1][1]))
    nch = len(vs[0][1])
    out = []
    for k in range(N + 1):
        u = k / N
        v = [curve([(a, b[c]) for a, b in vs], u) for c in range(nch)]
        sp = unflat(v, ik)
        if post: post(sp, k / FPS, u, T)
        out.append(sp)
    return out


def hold(a, b, u0, u1, f):
    """u0..u1 arası a->b geçişi için yardımcı (0..1 ağırlık)"""
    return sstep((f - u0) / max(u1 - u0, 1e-6))


# ---------------------------------------------------------------- klipler
def clip_defs(rig):
    D = {}
    R_ = lambda **k: S(rig, ("R",), **k)
    both = lambda **k: S(rig, ("L", "R"), **k)

    # ---- Idle: nefes, ağırlık aktarımı, kafa/omuz mikro hareketi (4 sn, döngü)
    def idle_post(sp, t, u, T):
        w = TAU * u
        br = math.sin(w)                       # 1 nefes / 4 sn
        sw = math.sin(w * 0.5 + 0.6)           # ağırlık aktarımı (2 periyot/8 sn yerine yarım hız -> T boyunca 1 tam periyot)
        sp["sp"][0] += 0.9 * br
        sp["c"][1] += 0.004 * br
        sp["c"][0] += 0.012 * math.sin(w)
        sp["pl"][2] += 1.2 * math.sin(w)
        sp["sp"][2] -= 0.8 * math.sin(w)
        sp["sp"][1] += 0.8 * math.sin(w + 1.2)
        sp["nk"][1] += 1.6 * math.sin(w + 2.0)
        sp["hd"][0] += 0.8 * math.sin(w + 0.5)
        sp["aL"][0] += 1.2 * br; sp["aR"][0] += 1.2 * br
        sp["aL"][1] += 0.8 * br; sp["aR"][1] += 0.8 * br
        sp["aL"][3] += 1.5 * math.sin(w + 1.0); sp["aR"][3] += 1.5 * math.sin(w + 2.5)
    D["Idle"] = (4.0, [(0, S(rig)), (1, S(rig))], (), idle_post)

    # ---- Wave: sağ el yukarı, 4 salınım (2.6 sn)
    up = R_(rR=[-0.10, 0.27, 0.12, 0.0, -0.5, -1.0, -0.3], aL=[3, 5, 0, 10], sp=[1, -4, 0], hd=[0, 6, 0])
    def wave_post(sp, t, u, T):
        w = sstep((u - 0.2) / 0.1) * (1 - sstep((u - 0.8) / 0.1))
        sp["rR"][0] += -0.07 * math.sin(TAU * 4 * (u - 0.2)) * w
        sp["rR"][3] += 18 * math.sin(TAU * 4 * (u - 0.2)) * w
    D["Wave"] = (2.6, [(0, R_()), (0.22, up), (0.78, up), (1, R_())], ("R",), wave_post)

    # ---- Eat: sağ el tabaktan ağza 3 kez (5 sn)
    plate = R_(rR=[0.10, -0.26, 0.30, 0.0, -0.6, -1.0, -0.2], aL=[28, 8, 0, 70], sp=[8, 0, 0], hd=[8, 0, 0])
    mouth = R_(rR=[0.19, 0.17, 0.10, 0.0, -0.6, -1.0, -0.2], aL=[28, 8, 0, 70], sp=[8, 0, 0], hd=[2, 0, 0], nk=[-2, 0, 0])
    keys = [(0, R_()), (0.10, plate), (0.22, mouth), (0.30, plate), (0.42, mouth), (0.50, plate), (0.62, mouth),
            (0.70, plate), (0.82, R_(aL=[28, 8, 0, 70], sp=[4, 0, 0])), (1, R_())]
    def eat_post(sp, t, u, T):
        # çiğneme
        w = sstep((u - 0.1) / 0.05) * (1 - sstep((u - 0.9) / 0.05))
        sp["hd"][0] += 1.2 * math.sin(TAU * 7 * u) * w
    D["Eat"] = (5.0, keys, ("R",), eat_post)

    # ---- Drink: bardak ağza, kafa geri (4 sn)
    cup = R_(rR=[0.12, -0.12, 0.28, 0.0, -0.6, -1.0, -0.2], aL=[5, 6, 0, 12], sp=[2, 0, 0])
    sip = R_(rR=[0.19, 0.15, 0.10, 40.0, -0.6, -1.0, -0.2], aL=[5, 6, 0, 12], hd=[-14, 0, 0], nk=[-6, 0, 0], sp=[-1, 0, 0])
    D["Drink"] = (4.0, [(0, R_()), (0.22, cup), (0.38, sip), (0.62, sip), (0.78, cup), (1, R_())], ("R",), None)

    # ---- Handshake: sağ el öne, 3 sıkma (3 sn)
    reach = R_(rR=[0.10, -0.12, 0.43, 0.0, -0.6, -1.0, -0.2], sp=[5, -6, 0], hd=[0, -4, 0], aL=[3, 5, 0, 10])
    def hs_post(sp, t, u, T):
        w = sstep((u - 0.3) / 0.05) * (1 - sstep((u - 0.7) / 0.05))
        sp["rR"][1] += 0.045 * math.sin(TAU * 3 * (u - 0.3) / 0.4 * 0.4 / 0.4 * 0.4) * w
    D["Handshake"] = (3.0, [(0, R_()), (0.25, reach), (0.75, reach), (1, R_())], ("R",), hs_post)

    # ---- Sit: ayakta -> oturuş (sandalyesiz), sonda duruş korunur (2 sn)
    seat = S(rig, c=[0, 0.50, -0.30], pl=[6, 0, 0], sp=[6, 0, 0], nk=[-2, 0, 0], hd=[-2, 0, 0],
             fL=[0.12, 0.10, 0, 0, 0, 0, 0, 0], fR=[-0.12, 0.10, 0, 0, 0, 0, 0, 0], aL=[40, 8, 0, 55], aR=[40, 8, 0, 55])
    pre = S(rig, c=[0, 0.90, -0.08], pl=[14, 0, 0], sp=[8, 0, 0], aL=[18, 6, 0, 30], aR=[18, 6, 0, 30])
    D["Sit"] = (2.0, [(0, S(rig)), (0.25, pre), (0.8, seat), (1, seat)], (), None)
    D["StandUp"] = (2.0, [(0, seat), (0.2, seat), (0.5, S(rig, c=[0, 0.74, -0.16], pl=[22, 0, 0], sp=[14, 0, 0], fL=[0.12, 0.10, 0, 0, 0, 0, 0, 0],
                                                    fR=[-0.12, 0.10, 0, 0, 0, 0, 0, 0], aL=[30, 8, 0, 40], aR=[30, 8, 0, 40])),
                        (0.8, pre), (1, S(rig))], (), None)

    # ---- Crouch: çömelme (1.8 sn, son poz korunur)
    cr = S(rig, c=[0, 0.52, -0.22], pl=[26, 0, 0], sp=[22, 0, 0], nk=[-12, 0, 0], hd=[-10, 0, 0],
           fL=[0.15, 0.0, 0, 0, 8, 0, 6, 0], fR=[-0.15, 0.0, 0, 0, -8, 0, -6, 0], aL=[50, 12, 0, 40], aR=[50, 12, 0, 40])
    D["Crouch"] = (1.8, [(0, S(rig)), (0.7, cr), (1, cr)], (), None)

    # ---- Kneel: tek diz üstü (2.2 sn, son poz korunur)
    kn = S(rig, c=[0, 0.64, 0.03], pl=[4, 0, 0], sp=[4, 0, 0], nk=[-3, 0, 0],
           fL=[0.13, 0.30, 0, 0, 5, 0, 0, 0], fR=[-0.11, -0.28, 0.0, -70, 0, 0, 0, 0],
           aL=[35, 8, 0, 70], aR=[20, 8, 0, 20])
    D["Kneel"] = (2.2, [(0, S(rig)), (0.25, S(rig, c=[0, 0.90, 0.05], pl=[8, 0, 0], sp=[6, 0, 0], fL=[0.13, 0.28, 0, 0, 5, 0, 0, 0], fR=[-0.11, -0.2, 0, 0, 0, 0, 0, 0])),
                        (0.75, kn), (1, kn)], (), None)

    # ---- DoorOpen / DoorClose
    handle = R_(rR=[-0.05, -0.38, 0.45, 0.0, -0.6, -1.0, -0.3], sp=[3, -8, 0], hd=[0, -6, 0])
    turn = R_(rR=[-0.05, -0.38, 0.45, 60.0, -0.6, -1.0, -0.3], sp=[3, -8, 0], hd=[0, -6, 0])
    pull = R_(rR=[-0.12, -0.34, 0.15, 60.0, -0.6, -1.0, -0.3], sp=[-4, -14, 0], hd=[0, -8, 0], c=[0, H0, -0.10],
              fL=[0.116, -0.02, 0, 0, 0, 0, 0, 0], fR=[-0.116, -0.12, 0, 0, 0, 0, 0, 0])
    D["DoorOpen"] = (3.2, [(0, R_()), (0.2, handle), (0.32, turn), (0.62, pull), (0.74, pull), (0.9, R_(sp=[2, 0, 0])), (1, R_())], ("R",), None)
    push = R_(rR=[-0.05, -0.30, 0.52, 0.0, -0.6, -1.0, -0.3], sp=[9, -6, 0], c=[0, H0, 0.04], hd=[-3, -4, 0])
    D["DoorClose"] = (2.6, [(0, R_()), (0.25, S(rig, ("R",), rR=[-0.05, -0.20, 0.40, 0.0, -0.6, -1.0, -0.3], sp=[4, -6, 0])),
                            (0.5, push), (0.7, push), (1, R_())], ("R",), None)

    # ---- PickUp: eğilip nesneyi al, göğse getir; PutDown: tersi
    low = both(c=[0, 0.58, -0.20], pl=[34, 0, 0], sp=[26, 0, 0], nk=[-18, 0, 0], hd=[-12, 0, 0],
               fL=[0.14, 0.0, 0, 0, 5, 0, 5, 0], fR=[-0.14, 0.0, 0, 0, -5, 0, -5, 0],
               rL=[0.04, -0.40, 0.34, 0.0, 0.5, -1.0, -0.3], rR=[0.04, -0.40, 0.34, 0.0, -0.5, -1.0, -0.3])
    chest = both(c=[0, H0, 0.0], sp=[0, 0, 0], rL=[-0.02, -0.15, 0.30, 0.0, 0.5, -1.0, -0.3], rR=[0.02, -0.15, 0.30, 0.0, -0.5, -1.0, -0.3])
    mid = both(c=[0, 0.75, -0.12], pl=[20, 0, 0], sp=[14, 0, 0], fL=[0.14, 0.0, 0, 0, 3, 0, 3, 0], fR=[-0.14, 0.0, 0, 0, -3, 0, -3, 0],
               rL=[0.0, -0.28, 0.32, 0.0, 0.5, -1.0, -0.3], rR=[0.0, -0.28, 0.32, 0.0, -0.5, -1.0, -0.3])
    D["PickUp"] = (3.0, [(0, both()), (0.35, low), (0.45, low), (0.7, mid), (0.88, chest), (1, chest)], ("L", "R"), None)
    D["PutDown"] = (3.0, [(0, chest), (0.12, chest), (0.3, mid), (0.55, low), (0.65, low), (0.85, mid), (1, both())], ("L", "R"), None)

    # ---- Push: iki el öne, gövde eğik, 2 itiş (3 sn)
    pu = both(c=[0, 0.92, 0.05], pl=[10, 0, 0], sp=[16, 0, 0], hd=[-8, 0, 0],
              fL=[0.116, 0.30, 0, 0, 0, 0, 0, 0], fR=[-0.116, -0.28, 0, 4, 0, 0, 0, 0],
              rL=[0.0, -0.20, 0.42, 0.0, 0.5, -1.0, 0.0], rR=[0.0, -0.20, 0.42, 0.0, -0.5, -1.0, 0.0])
    pu2 = both(c=[0, 0.90, 0.12], pl=[14, 0, 0], sp=[22, 0, 0], hd=[-10, 0, 0],
               fL=[0.116, 0.30, 0, 0, 0, 0, 0, 0], fR=[-0.116, -0.28, 0, 8, 0, 0, 0, 0],
               rL=[0.0, -0.20, 0.42, 0.0, 0.5, -1.0, 0.0], rR=[0.0, -0.20, 0.42, 0.0, -0.5, -1.0, 0.0])
    D["Push"] = (3.0, [(0, both()), (0.15, pu), (0.35, pu2), (0.5, pu), (0.7, pu2), (0.85, pu), (1, both())], ("L", "R"), None)

    # ---- Defend: kollar yüz/gövde önünde siper (2 sn)
    g = both(c=[0, 0.84, -0.02], pl=[6, 0, 0], sp=[10, 0, 0], nk=[8, 0, 0], hd=[6, 0, 0],
             fL=[0.12, 0.20, 0, 0, 10, 0, 0, 0], fR=[-0.12, -0.22, 0, 0, -10, 0, 0, 0],
             rL=[-0.05, 0.12, 0.28, 0.0, 0.3, -1.0, 0.0], rR=[0.05, 0.12, 0.28, 0.0, -0.3, -1.0, 0.0])
    brace = both(c=[0, 0.82, -0.05], pl=[8, 0, 0], sp=[14, 0, 0], nk=[10, 0, 0], hd=[8, 0, 0],
                 fL=[0.12, 0.20, 0, 0, 10, 0, 0, 0], fR=[-0.12, -0.24, 0, 0, -10, 0, 0, 0],
                 rL=[-0.08, 0.14, 0.24, 0.0, 0.3, -1.0, 0.0], rR=[0.08, 0.14, 0.24, 0.0, -0.3, -1.0, 0.0])
    D["Defend"] = (2.0, [(0, both()), (0.22, g), (0.5, brace), (0.65, g), (0.82, g), (1, both())], ("L", "R"), None)

    # ---- Attack: sağ yumruk (1.4 sn)
    stance = both(c=[0, 0.90, 0.0], pl=[3, -12, 0], sp=[6, 8, 0], hd=[2, 0, 0],
                  fL=[0.13, 0.28, 0, 0, 20, 0, 0, 0], fR=[-0.13, -0.22, 0, 0, 55, 0, 0, 0],
                  rL=[-0.08, 0.10, 0.28, 0.0, 0.3, -1.0, 0.0], rR=[0.0, 0.10, 0.22, 0.0, -0.3, -1.0, 0.0])
    wind = both(c=[0, 0.88, -0.04], pl=[3, -28, 0], sp=[6, 22, 0], hd=[2, 0, 0],
                fL=[0.13, 0.28, 0, 0, 20, 0, 0, 0], fR=[-0.13, -0.22, 0, 0, 55, 0, 0, 0],
                rL=[-0.08, 0.10, 0.28, 0.0, 0.3, -1.0, 0.0], rR=[-0.10, 0.06, 0.08, 0.0, -0.3, -1.0, 0.0])
    hit = both(c=[0, 0.89, 0.07], pl=[6, 22, 0], sp=[10, -26, 0], hd=[2, -4, 0],
               fL=[0.13, 0.28, 0, 0, 20, 0, 0, 0], fR=[-0.13, -0.22, 0, 0, 55, 0, 0, 0],
               rL=[-0.08, 0.10, 0.28, 0.0, 0.3, -1.0, 0.0], rR=[-0.02, 0.16, 0.58, 0.0, -0.3, -1.0, 0.0])
    D["Attack"] = (1.4, [(0, both()), (0.2, stance), (0.4, wind), (0.52, hit), (0.62, hit), (0.82, stance), (1, both())], ("L", "R"), None)

    # ---- Hit: darbe alıp geri sendele (1.6 sn)
    ht = S(rig, c=[0, 0.92, -0.10], pl=[-6, 0, 0], sp=[-14, 6, 0], nk=[-14, 0, 0], hd=[-18, -4, 0],
           fL=[0.116, 0.06, 0, 0, 0, 0, 0, 0], fR=[-0.116, -0.12, 0, 0, 0, 0, 0, 0], aL=[-10, 28, 0, 35], aR=[-8, 30, 0, 35])
    ht2 = S(rig, c=[0, 0.90, -0.06], pl=[8, 0, 0], sp=[14, 0, 0], nk=[8, 0, 0], hd=[6, 0, 0],
            fL=[0.116, 0.0, 0, 0, 0, 0, 0, 0], fR=[-0.116, -0.12, 0, 0, 0, 0, 0, 0], aL=[20, 12, 0, 45], aR=[20, 12, 0, 45])
    D["Hit"] = (1.6, [(0, S(rig)), (0.12, ht), (0.28, ht), (0.55, ht2), (0.8, S(rig, c=[0, 0.94, -0.03], fR=[-0.116, -0.12, 0, 0, 0, 0, 0, 0], fL=[0.116, 0.0, 0, 0, 0, 0, 0, 0])), (1, S(rig))], (), None)

    # ---- Dizzy: sendeleme, kafa/gövde çember (3 sn, döngü)
    def dz_post(sp, t, u, T):
        w = TAU * u
        sp["c"][0] += 0.04 * math.sin(w); sp["c"][2] += 0.03 * math.cos(w)
        sp["pl"][2] += 5 * math.sin(w); sp["sp"][2] += -7 * math.sin(w)
        sp["sp"][0] += 5 * math.cos(w); sp["nk"][2] += 9 * math.sin(w + 0.8)
        sp["hd"][0] += 8 * math.cos(w + 0.5); sp["hd"][1] += 14 * math.sin(w * 2)
        sp["aL"][1] += 18 + 14 * math.sin(w + 1.5); sp["aR"][1] += 18 + 14 * math.sin(w + 4.0)
        sp["aL"][0] += 10 * math.cos(w); sp["aR"][0] += 10 * math.cos(w + 3)
        sp["c"][1] -= 0.015 + 0.01 * math.sin(w * 2)
    base = S(rig, fL=[0.16, 0.02, 0, 0, 8, 0, 0, 0], fR=[-0.16, -0.02, 0, 0, -8, 0, 0, 0], aL=[10, 35, 0, 25], aR=[10, 35, 0, 25])
    D["Dizzy"] = (3.0, [(0, base), (1, base)], (), dz_post)

    # ---- Balance: kollar yanda, tek ayak üstünde sallanır (4 sn, döngü)
    bal = S(rig, c=[-0.07, 0.935, 0.0], pl=[1, 0, 4], sp=[1, 0, -3],
            fL=[0.10, 0.18, 0.28, -10, 4, 0, 4, 0], fR=[-0.04, 0.0, 0, 0, 0, 0, 0, 0],
            aL=[0, 78, 0, 15], aR=[0, 78, 0, 15])
    def bal_post(sp, t, u, T):
        w = TAU * u
        sp["c"][0] += 0.012 * math.sin(w * 2)
        sp["pl"][2] += 2 * math.sin(w * 2 + 0.5); sp["sp"][2] += -2 * math.sin(w * 2 + 0.5)
        sp["aL"][1] += 9 * math.sin(w * 3); sp["aR"][1] += -9 * math.sin(w * 3 + 0.8)
        sp["aL"][0] += 4 * math.sin(w * 2 + 1); sp["aR"][0] += 4 * math.sin(w * 2 + 2)
        sp["fL"][3] += 3 * math.sin(w * 2)
    D["Balance"] = (4.0, [(0, bal), (1, bal)], (), bal_post)

    # ---- Talk: konuşma (6 sn, döngü): çene hareketi, kafa vurguları, iki elle jestler
    PH = [(0.03, 0.22), (0.27, 0.45), (0.52, 0.62), (0.68, 0.90)]
    def env(u):
        return max(sstep((u - a) / 0.015) * (1 - sstep((u - b) / 0.015)) for a, b in PH)
    t_rest = both(rL=[-0.12, -0.28, 0.28, 0.0, 0.3, -1.0, 0.0], rR=[0.12, -0.28, 0.28, 0.0, -0.3, -1.0, 0.0],
                  sp=[3, 0, 0], hd=[0, 0, 0])
    def talk_post(sp, t, u, T):
        e_ = env(u); w = TAU * u
        syl = 0.5 + 0.5 * math.sin(TAU * 27 * u)                 # ~4.5 hece/sn
        amp = 0.55 + 0.45 * math.sin(TAU * 5 * u + 1.0)            # hece şiddeti değişir
        sp["jw"] = 3.0 * e_ + 11.0 * e_ * syl * amp                # çene açıklığı (derece)
        sp["hd"][0] += e_ * (3.0 * math.sin(TAU * 9 * u) - 1.0)    # vurgularda baş sallama
        sp["hd"][1] += 5 * math.sin(w) * (0.4 + e_)
        sp["nk"][1] += 3 * math.sin(w + 0.7)
        sp["sp"][1] += 2.5 * math.sin(w + 1.3)
        sp["sp"][0] += 0.8 * math.sin(TAU * 1.0 * u)
        sp["c"][0] += 0.010 * math.sin(w); sp["pl"][2] += 1.0 * math.sin(w)
        g1 = e_ * (0.5 + 0.5 * math.sin(TAU * 4 * u))              # sağ el vurgusu
        g2 = e_ * (0.5 + 0.5 * math.sin(TAU * 4 * u + 2.4))        # sol el (kaymış)
        sp["rR"][1] += 0.16 * g1; sp["rR"][2] += 0.06 * g1; sp["rR"][0] += -0.03 * g1; sp["rR"][3] += 40 * g1
        sp["rL"][1] += 0.12 * g2; sp["rL"][2] += 0.05 * g2; sp["rL"][0] += 0.03 * g2; sp["rL"][3] -= 40 * g2
        sp["rR"][1] += 0.01 * math.sin(w * 2); sp["rL"][1] += 0.01 * math.sin(w * 2 + 1)
    D["Talk"] = (6.0, [(0, t_rest), (1, t_rest)], ("L", "R"), talk_post)

    # =====================================================================================
    # Düzeltilen klipler (kaynak klipteki hatalı duruşlar yerine motor ile üretilir)
    # =====================================================================================
    def feet(lz=0.0, rz=0.0, ll=0.0, rl=0.0, lp=0, rp=0, lx=0.116, rx=-0.116, lk=0, rk=0, ly=0, ry=0):
        return dict(fL=[lx, lz, ll, lp, ly, 0, lk, 0], fR=[rx, rz, rl, rp, ry, 0, rk, 0])

    # ---- Crouch: çömelme (1.8 sn, son poz korunur) -- kalça dizlerin üstünde, gövde dik, eller dizlerde
    cr = S(rig, c=[0, 0.55, -0.13], pl=[22, 0, 0], sp=[14, 0, 0], nk=[-8, 0, 0], hd=[-6, 0, 0],
           fL=[0.15, 0.0, 0, 0, 12, 0, 8, 0], fR=[-0.15, 0.0, 0, 0, -12, 0, -8, 0], aL=[45, 14, 0, 35], aR=[45, 14, 0, 35])
    D["Crouch"] = (1.8, [(0, S(rig)), (0.7, cr), (1, cr)], (), None)

    # ---- Climb: yerinde merdiven tırmanma (2.4 sn, döngü): çapraz el-ayak, gövde hafif öne eğik
    def cl_state(side_up):
        a, b = ("L", "R") if side_up == "L" else ("R", "L")       # a: eli yukarıda, bacağı yerde
        sg = {"L": 1, "R": -1}
        hi = [sg[a] * 0.12, 0.40, 0.22, 0.0, sg[a] * 0.3, -1.0, 0.0]
        lo = [sg[b] * 0.12, 0.00, 0.25, 0.0, sg[b] * 0.3, -1.0, 0.0]
        kw = dict(c=[0, 0.94, 0.03], pl=[8, 0, 0], sp=[8, 0, 0], hd=[-8, 0, 0], nk=[-6, 0, 0])
        kw["r" + a] = hi; kw["r" + b] = lo
        kw["f" + b] = [sg[b] * 0.13, 0.20, 0.30, -8, 0, 0, 0, 0]  # bu bacak çıtaya basmak için yukarıda
        kw["f" + a] = [sg[a] * 0.13, 0.02, 0.0, 0, 0, 0, 0, 0]
        return S(rig, ("L", "R"), **kw)
    cA, cB = cl_state("L"), cl_state("R")
    def cl_post(sp, t, u, T):
        sp["c"][1] += 0.03 * abs(math.sin(TAU * u * 2 + 0.3))
        sp["sp"][2] += 3 * math.sin(TAU * u * 2); sp["pl"][2] += 2 * math.sin(TAU * u * 2)
        sp["c"][0] += 0.015 * math.sin(TAU * u * 2)
    D["Climb"] = (2.4, [(0, cA), (0.5, cB), (1, cA)], ("L", "R"), cl_post)

    # ---- Prone: yüzüstü sürünme (2.4 sn, döngü): gövde yerde, kollar sırayla öne, bacaklar sırayla çekilir
    def pr_state(side_arm):
        a, b = ("L", "R") if side_arm == "L" else ("R", "L")   # a: kolu önde uzanmış, b: bacağı çekilmiş
        sg = {"L": 1, "R": -1}
        kw = dict(c=[0, 0.135, 0.0], pl=[86, 0, 0], sp=[-18, 0, 0], nk=[-18, 0, 0], hd=[-4, 0, 0])
        kw["r" + a] = [sg[a] * 0.10, 0.50, 0.12, 0.0, sg[a] * 0.4, 0.2, 1.0]
        kw["r" + b] = [sg[b] * 0.28, 0.12, 0.08, 0.0, sg[b] * 0.4, 0.2, 1.0]
        kw["f" + a] = [sg[a] * 0.10, -0.78, 0.02, -180, 0, 0, 0, 0]
        kw["f" + b] = [sg[b] * 0.22, -0.52, 0.06, -180, 0, 0, sg[b] * 90, 0]
        return S(rig, ("L", "R"), **kw)
    pA, pB = pr_state("L"), pr_state("R")
    D["Prone"] = (2.4, [(0, pA), (0.5, pB), (1, pA)], ("L", "R"), None)

    # ---- FwdJump: ileri atlama (1.4 sn): çömel, kolları salla, itiş, havada topla, dizleri kırarak in
    def jump(T, deep, apex, lean, arm_up):
        st = S(rig, c=[0, H0, 0], aL=[3, 5, 0, 10], aR=[3, 5, 0, 10])
        cq = S(rig, c=[0, 0.62 - deep, -0.14], pl=[26, 0, 0], sp=[16, 0, 0], nk=[-12, 0, 0], hd=[-8, 0, 0],
               fL=[0.12, 0.0, 0, 0, 0, 0, 0, 0], fR=[-0.12, 0.0, 0, 0, 0, 0, 0, 0], aL=[-45, 12, 0, 15], aR=[-45, 12, 0, 15])
        to = S(rig, c=[0, 1.03, 0.04], pl=[lean, 0, 0], sp=[6, 0, 0], nk=[0, 0, 0], hd=[-6, 0, 0],
               fL=[0.12, 0.0, 0.10, -40, 0, 0, 0, 0], fR=[-0.12, 0.0, 0.10, -40, 0, 0, 0, 0], aL=[arm_up, 14, 0, 12], aR=[arm_up, 14, 0, 12])
        ap = S(rig, c=[0, 1.05 + apex, 0.10], pl=[lean * 0.6, 0, 0], sp=[4, 0, 0], hd=[-4, 0, 0],
               fL=[0.12, 0.18, 0.42 + apex, -10, 0, 0, 0, 0], fR=[-0.12, 0.18, 0.42 + apex, -10, 0, 0, 0, 0],
               aL=[arm_up * 0.7, 18, 0, 25], aR=[arm_up * 0.7, 18, 0, 25])
        ld = S(rig, c=[0, 1.00, 0.12], pl=[10, 0, 0], sp=[8, 0, 0], hd=[-4, 0, 0],
               fL=[0.12, 0.26, 0.03, 8, 0, 0, 0, 0], fR=[-0.12, 0.26, 0.03, 8, 0, 0, 0, 0], aL=[55, 14, 0, 20], aR=[55, 14, 0, 20])
        ab = S(rig, c=[0, 0.64 - deep * 0.5, 0.0], pl=[28, 0, 0], sp=[18, 0, 0], nk=[-14, 0, 0], hd=[-10, 0, 0],
               fL=[0.12, 0.26, 0, 0, 0, 0, 0, 0], fR=[-0.12, 0.26, 0, 0, 0, 0, 0, 0], aL=[50, 14, 0, 30], aR=[50, 14, 0, 30])
        rs = S(rig, c=[0, 0.90, 0.0], pl=[10, 0, 0], sp=[6, 0, 0], fL=[0.12, 0.26, 0, 0, 0, 0, 0, 0], fR=[-0.12, 0.26, 0, 0, 0, 0, 0, 0],
               aL=[20, 8, 0, 20], aR=[20, 8, 0, 20])
        return [(0, st), (0.16, cq), (0.26, cq), (0.33, to), (0.48, ap), (0.60, ld), (0.70, ab), (0.86, rs), (1, S(rig))]
    D["FwdJump"] = (1.4, jump(1.4, 0.0, 0.0, 14, 150), (), None)
    D["LongJump"] = (1.9, jump(1.9, 0.04, 0.08, 20, 165), (), None)

    # ---- StepOver: engelin üstünden adım atma (1.8 sn): sağ diz yukarı, öne uzan, bas, ağırlık aktar, geri dön
    so0 = S(rig)
    so1 = S(rig, c=[0, 0.94, 0.02], pl=[6, 0, 0], sp=[6, 0, 0], fL=[0.12, 0, 0, 0, 0, 0, 0, 0],
            fR=[-0.12, 0.16, 0.34, -15, 0, 0, 0, 0], aL=[8, 12, 0, 15], aR=[20, 10, 0, 25])
    so2 = S(rig, c=[0, 0.94, 0.10], pl=[8, 0, 0], sp=[8, 0, 0], fL=[0.12, 0, 0, 0, 0, 0, 0, 0],
            fR=[-0.12, 0.46, 0.36, -5, 0, 0, 0, 0], aL=[10, 12, 0, 15], aR=[26, 10, 0, 25])
    so3 = S(rig, c=[0, 0.93, 0.20], pl=[8, 0, 0], sp=[8, 0, 0], fL=[0.12, 0, 0, 0, 0, 0, 0, 0],
            fR=[-0.12, 0.50, 0.0, 8, 0, 0, 0, 0], aL=[12, 12, 0, 15], aR=[18, 10, 0, 20])
    D["StepOver"] = (2.4, [(0, so0), (0.12, so1), (0.24, so2), (0.34, so3), (0.46, so3), (0.56, so2), (0.68, so1), (0.82, so0), (1, so0)], (), None)

    # ---- Pivot: yerinde 90 derece pivot dönüş ve geri (1.6 sn)
    pv1 = S(rig, c=[0, 0.93, 0.0], pl=[3, 55, 0], sp=[3, -20, 0], hd=[0, -10, 0],
            fL=[0.12, 0.0, 0.0, 0, 55, 0, 55, 0], fR=[-0.12, 0.05, 0.02, -10, 55, 0, 55, 0], aL=[14, 14, 0, 25], aR=[22, 16, 0, 30])
    pv2 = S(rig, c=[0, 0.935, 0.0], pl=[2, 90, 0], sp=[2, -8, 0], hd=[0, 0, 0],
            fL=[0.12, 0.0, 0.0, 0, 90, 0, 90, 0], fR=[-0.12, 0.0, 0.0, 0, 90, 0, 90, 0], aL=[8, 10, 0, 18], aR=[8, 10, 0, 18])
    D["Pivot"] = (1.6, [(0, S(rig)), (0.25, pv1), (0.45, pv2), (0.55, pv2), (0.75, pv1), (1, S(rig))], (), None)

    # ---- Recover: sendeledikten sonra toparlanma (1.7 sn): öne düş, adımla yakala, kolları aç, doğrul
    rc1 = S(rig, c=[0, 0.90, 0.06], pl=[16, 0, 0], sp=[12, 0, 0], nk=[-8, 0, 0], hd=[-8, 0, 0],
            fL=[0.116, 0.0, 0.0, 0, 0, 0, 0, 0], fR=[-0.116, 0.30, 0.0, 0, 0, 0, 0, 0], aL=[40, 40, 0, 20], aR=[45, 45, 0, 20])
    rc2 = S(rig, c=[0, 0.92, 0.14], pl=[8, 0, 0], sp=[6, 0, 0], hd=[-3, 0, 0],
            fL=[0.116, 0.0, 0.0, 0, 0, 0, 0, 0], fR=[-0.116, 0.30, 0.0, 0, 0, 0, 0, 0], aL=[25, 45, 0, 20], aR=[28, 48, 0, 20])
    rc3 = S(rig, c=[0, 0.945, 0.15], fL=[0.116, 0.30, 0.0, 0, 0, 0, 0, 0], fR=[-0.116, 0.30, 0.0, 0, 0, 0, 0, 0])
    D["Recover"] = (1.7, [(0, S(rig)), (0.15, rc1), (0.35, rc2), (0.55, rc2), (0.8, rc3), (1, S(rig, c=[0, H0, 0.15], fL=[0.116, 0.30, 0, 0, 0, 0, 0, 0], fR=[-0.116, 0.30, 0, 0, 0, 0, 0, 0]))], (), None)

    # =====================================================================================
    # Yer hareketleri: Fall, Death, Roll, Crawl (kaynak klipler "havada oturma" pozunda bozuktu)
    # =====================================================================================
    def arms(sp_x, hy, hz, el=-0.3):
        return dict(rL=[sp_x, hy, hz, 0.0, 0.3, -1.0, 0.0], rR=[-sp_x, hy, hz, 0.0, -0.3, -1.0, 0.0])

    def prone_end(zc, arms_r=(0.30, 0.45, 0.10)):
        ax, ay, az = arms_r
        return S(rig, ("L", "R"), c=[0, 0.14, zc], pl=[86, 0, 0], sp=[-14, 0, 0], nk=[-14, 0, 0], hd=[-4, 0, 0],
                 fL=[0.10, zc - 0.80, 0.02, -180, 0, 0, 0, 0], fR=[-0.10, zc - 0.80, 0.02, -180, 0, 0, 0, 0],
                 rL=[ax, ay, az, 0.0, 0.4, 0.2, 1.0], rR=[-ax, ay, az, 0.0, -0.4, 0.2, 1.0])

    st_ik = both()

    # ---- Fall: öne takılıp düşme (1.8 sn, yüzüstü yerde kalır)
    f1 = both(c=[0, 0.92, 0.10], pl=[16, 0, 0], sp=[12, 0, 0], hd=[-6, 0, 0],
              fL=[0.116, 0.0, 0, 0, 0, 0, 0, 0], fR=[-0.116, 0.26, 0.0, 0, 0, 0, 0, 0], **arms(0.14, 0.10, 0.42))
    f2 = both(c=[0, 0.72, 0.30], pl=[46, 0, 0], sp=[12, 0, 0], hd=[-10, 0, 0],
              fL=[0.116, -0.10, 0.14, -30, 0, 0, 0, 0], fR=[-0.116, 0.22, 0.0, 0, 0, 0, 0, 0], **arms(0.15, 0.12, 0.50))
    f3 = both(c=[0, 0.40, 0.48], pl=[76, 0, 0], sp=[-4, 0, 0], hd=[-8, 0, 0],
              fL=[0.10, -0.25, 0.18, -60, 0, 0, 0, 0], fR=[-0.10, -0.15, 0.10, -60, 0, 0, 0, 0], **arms(0.22, 0.38, 0.30))
    D["Fall"] = (1.8, [(0, both()), (0.14, f1), (0.32, f2), (0.50, f3), (0.70, prone_end(0.45)), (1, prone_end(0.45))],
                 ("L", "R"), None)

    # ---- Death: dizler bükülür, diz çöker, gövde öne yığılır (2.2 sn, yerde kalır)
    d1 = both(c=[0, 0.82, 0.0], pl=[6, 0, 0], sp=[10, 0, 0], nk=[8, 0, 0], hd=[10, 0, 0],
              fL=[0.116, 0.0, 0, 0, 0, 0, 0, 0], fR=[-0.116, -0.04, 0, 0, 0, 0, 0, 0])
    d2 = both(c=[0, 0.62, 0.0], pl=[6, 0, 0], sp=[14, 0, 0], nk=[12, 0, 0], hd=[14, 0, 0],
              fL=[0.13, -0.30, 0.0, -70, 0, 0, 0, 0], fR=[-0.13, -0.30, 0.0, -70, 0, 0, 0, 0])
    d3 = both(c=[0, 0.46, 0.14], pl=[40, 0, 0], sp=[8, 0, 0], nk=[8, 0, 0], hd=[8, 0, 0],
              fL=[0.13, -0.32, 0.0, -70, 0, 0, 0, 0], fR=[-0.13, -0.32, 0.0, -70, 0, 0, 0, 0], **arms(0.20, 0.0, 0.40))
    D["Death"] = (2.2, [(0, both()), (0.2, d1), (0.42, d2), (0.62, d3), (0.85, prone_end(0.35, (0.34, 0.10, 0.20))),
                        (1, prone_end(0.35, (0.34, 0.10, 0.20)))], ("L", "R"), None)

    # ---- Crawl: dört ayak üzerinde sürünme (2.0 sn, döngü): çapraz el-diz
    def cw_state(a):
        b = "R" if a == "L" else "L"
        sg = {"L": 1, "R": -1}
        kw = dict(c=[0, 0.50, 0.0], pl=[80, 0, 0], sp=[-6, 0, 0], nk=[-18, 0, 0], hd=[-8, 0, 0])
        kw["r" + a] = [sg[a] * 0.15, 0.12, 0.47, 0.0, sg[a] * 1.0, 0.0, -0.5]    # ön el ileri
        kw["r" + b] = [sg[b] * 0.15, -0.04, 0.50, 0.0, sg[b] * 1.0, 0.0, -0.5]   # arka el geride
        kw["f" + a] = [sg[a] * 0.10, -0.45, 0.02, -180, 0, 0, 0, 0]                # a eli ileri -> ters diz geride
        kw["f" + b] = [sg[b] * 0.10, -0.25, 0.06, -180, 0, 0, 0, 0]                # b dizi öne çekili
        return S(rig, ("L", "R"), **kw)
    def cw_post(sp, t, u, T):
        sp["c"][1] += 0.015 * math.sin(TAU * u * 2)
        sp["sp"][2] += 3 * math.sin(TAU * u)
    D["Crawl"] = (2.0, [(0, cw_state("L")), (0.5, cw_state("R")), (1, cw_state("L"))], ("L", "R"), cw_post)

    # ---- Roll: öne takla (2.2 sn): çömel, eller yerde, gövde 360 derece döner, ayağa kalk
    def roll_key(c, pitch, sp_, nk, ft, ar):
        return both(c=c, pl=[pitch, 0, 0], sp=[sp_, 0, 0], nk=[nk, 0, 0], hd=[nk * 0.5, 0, 0], fL=ft[0], fR=ft[1], **ar)
    def feet2(z, lift, p=0):
        return ([0.12, z, lift, p, 0, 0, 0, 0], [-0.12, z, lift, p, 0, 0, 0, 0])
    r0 = both()
    r1 = roll_key([0, 0.58, 0.10], 40, 30, 20, feet2(0.0, 0.0), arms(0.18, -0.05, 0.50))
    r2 = roll_key([0, 0.40, 0.45], 100, 50, 30, feet2(0.05, 0.10, -30), arms(0.20, 0.0, 0.30))
    r3 = roll_key([0, 0.52, 0.70], 190, 55, 30, feet2(0.30, 0.55, -20), arms(0.20, 0.0, 0.30))
    r4 = roll_key([0, 0.42, 0.95], 280, 45, 25, feet2(0.80, 0.0, 0), arms(0.20, 0.10, 0.35))
    r5 = roll_key([0, 0.62, 0.95], 335, 20, 5, feet2(0.80, 0.0, 0), arms(0.14, 0.05, 0.40))
    r6 = both(c=[0, H0, 0.95], pl=[362, 0, 0], fL=[0.116, 0.80, 0, 0, 0, 0, 0, 0], fR=[-0.116, 0.80, 0, 0, 0, 0, 0, 0])
    D["Roll"] = (2.2, [(0, r0), (0.14, r1), (0.32, r2), (0.48, r3), (0.64, r4), (0.80, r5), (1, r6)], ("L", "R"), None)

    return D


def generate(rig):
    out = {}
    for name, (T, keys, ik, post) in clip_defs(rig).items():
        out[name] = (T, build(rig, T, keys, ik, post), ik)
    return out
