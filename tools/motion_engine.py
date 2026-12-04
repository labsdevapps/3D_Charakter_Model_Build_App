"""Hareket motoru: iskelet (rig), ileri kinematik, 2 kemikli IK ve poz birleştirme.

Tüm hareketler hedef modelin (MakeHuman iskeleti) kendi kemikleri üzerinde, dünya (karakter) eksenlerinde
üretilir. Eksenler: +X karakterin solu, +Y yukarı, +Z ileri. Açılar derece.
Yalnızca standart Python gerekir.
"""
import math
from retarget_anims import (read, align_rest, world_pose, qm, qi, qn, qr, q_from_to,
                            vsub, vadd, vdot, vcross, vnorm, I)

D2R = math.pi / 180.0


def qax(ax, deg):
    a = deg * D2R * 0.5
    s = math.sin(a)
    n = math.sqrt(sum(v * v for v in ax)) or 1.0
    return [ax[0] / n * s, ax[1] / n * s, ax[2] / n * s, math.cos(a)]


def RX(d): return qax((1, 0, 0), d)
def RY(d): return qax((0, 1, 0), d)
def RZ(d): return qax((0, 0, 1), d)


def euler(pitch, yaw, roll):
    """yaw (Y) * roll (Z) * pitch (X). pitch>0: yukarı bakan eksen öne eğilir."""
    return qm(qm(RY(yaw), RZ(roll)), RX(pitch))


def vscale(a, k): return [a[0] * k, a[1] * k, a[2] * k]


def signed_angle(a, b, axis):
    return math.atan2(vdot(axis, vcross(a, b)), vdot(a, b))


def perp(v, d):
    return vsub(v, vscale(d, vdot(v, d)))


FOOT_PTS = [(0, -0.066, -0.060), (0, -0.066, 0.120), (0, -0.068, 0.175), (0, 0.02, 0.07), (0, 0.04, -0.01)]

MOVING = ["root", "spine05", "spine04", "spine03", "spine02", "spine01", "neck01", "neck02", "neck03", "head", "jaw",
          "upperarm01.L", "lowerarm01.L", "wrist.L", "upperarm01.R", "lowerarm01.R", "wrist.R",
          "upperleg01.L", "lowerleg01.L", "foot.L", "upperleg01.R", "lowerleg01.R", "foot.R"]
SPINE = ["spine05", "spine04", "spine03", "spine02", "spine01"]
SPINE_W = [.12, .18, .24, .24, .22]
NECK = ["neck01", "neck02", "neck03"]
NECK_W = [.3, .4, .3]


class Rig:
    def __init__(self, body_path, src):
        j, b = read(body_path)
        sd, sb = src
        align_rest(j, sd)
        self.j = j
        ns = j["nodes"]
        self.n = len(ns)
        self.name = [n.get("name", "") for n in ns]
        self.idx = {nm: i for i, nm in enumerate(self.name) if nm}
        self.par = [-1] * self.n
        for i, n in enumerate(ns):
            for c in n.get("children", []):
                self.par[c] = i
        self.lq = [qn(n.get("rotation", I)) for n in ns]
        self.lt = [list(n.get("translation", [0, 0, 0])) for n in ns]
        self.wq, self.wp, _ = world_pose(ns)
        g = self.idx
        self.root = g["root"]
        self.C0 = [(self.wp[g["upperleg01.L"]][k] + self.wp[g["upperleg01.R"]][k]) / 2 for k in range(3)]
        self.limb = {}
        for s in "LR":
            for kind, (a, bn, c) in {"leg": ("upperleg01", "lowerleg01", "foot"), "arm": ("upperarm01", "lowerarm01", "wrist")}.items():
                A, B, Cc = g[f"{a}.{s}"], g[f"{bn}.{s}"], g[f"{c}.{s}"]
                r1 = vsub(self.wp[B], self.wp[A]); r2 = vsub(self.wp[Cc], self.wp[B])
                self.limb[(kind, s)] = dict(a=A, b=B, c=Cc, l1=math.sqrt(vdot(r1, r1)), l2=math.sqrt(vdot(r2, r2)),
                                            r1=vnorm(r1), r2=vnorm(r2))
        self.leg_len = self.limb[("leg", "L")]["l1"] + self.limb[("leg", "L")]["l2"]
        self.reach_rest = {s: vsub(self.wp[g[f"wrist.{s}"]], self.wp[g[f"upperarm01.{s}"]]) for s in "LR"}
        self.hip_h = self.wp[g["upperleg01.L"]][1]
        self.ankle_h = self.wp[g["foot.L"]][1]

    def solve(self, loc, wt, rootpos):
        nw, ps = {}, {}

        def W(i):
            if i in nw: return nw[i]
            p = self.par[i]
            if i in wt: q = wt[i]
            elif p >= 0: q = qn(qm(W(p), loc.get(i, self.lq[i])))
            else: q = loc.get(i, self.lq[i])
            nw[i] = q
            return q

        def P(i):
            if i in ps: return ps[i]
            if i == self.root: v = list(rootpos)
            else:
                p = self.par[i]
                v = vadd(P(p), qr(W(p), self.lt[i])) if p >= 0 else list(self.lt[i])
            ps[i] = v
            return v
        return W, P

    def ik(self, kind, side, hip, tgt, pole, fsign, W=None):
        L = self.limb[(kind, side)]
        l1, l2 = L["l1"], L["l2"]
        v = vsub(tgt, hip)
        d = math.sqrt(vdot(v, v)) or 1e-6
        dmax = (l1 + l2) * 0.9995
        dmin = abs(l1 - l2) + 1e-4
        dd = min(max(d, dmin), dmax)
        u = vscale(v, 1.0 / d)
        p = perp(pole, u)
        if vdot(p, p) < 1e-8:
            p = perp([0, 0, 1], u)
        p = vnorm(p)
        ca = max(-1, min(1, (l1 * l1 + dd * dd - l2 * l2) / (2 * l1 * dd)))
        a = math.acos(ca)
        k = vadd(hip, vadd(vscale(u, l1 * ca), vscale(p, l1 * math.sin(a))))
        end = vadd(hip, vscale(u, dd))
        d1 = vnorm(vsub(k, hip)); d2 = vnorm(vsub(end, k))
        out = []
        for rest_dir, nd, bone in ((L["r1"], d1, L["a"]), (L["r2"], d2, L["b"])):
            q0 = q_from_to(rest_dir, nd)
            c = perp(qr(q0, [0, 0, 1]), nd)
            t = perp(vscale(p, fsign), nd)
            if vdot(c, c) > 1e-10 and vdot(t, t) > 1e-10:
                ang = signed_angle(vnorm(c), vnorm(t), nd)
                q0 = qm(qax(nd, ang / D2R), q0)
            out.append(qn(qm(q0, self.wq[bone])))
        return out[0], out[1], k, end, d1, d2


def contact_y(R):
    return max(-qr(R, list(p))[1] for p in FOOT_PTS)


def foot_rot(pitch, yaw, roll):
    return qn(qm(qm(RY(yaw), RX(-pitch)), RZ(roll)))


def neutral(arm="fk"):
    s = dict(c=[0, 0.955, 0], pl=[0, 0, 0], sp=[0, 0, 0], nk=[0, 0, 0], hd=[0, 0, 0],
             fL=[0.116, 0, 0, 0, 0, 0, 0, 0], fR=[-0.116, 0, 0, 0, 0, 0, 0, 0])
    if arm == "fk":
        s["aL"] = [3, 5, 0, 10]; s["aR"] = [3, 5, 0, 10]
    else:
        s["rL"] = None; s["rR"] = None
    return s


def arm_rest_reach(rig, side, k=0.975):
    r = rig.reach_rest[side]
    return [r[0] * k, r[1] * k, r[2] * k, 0, (0.35 if side == "L" else -0.35), -0.15, -1.0]


def pose(rig, sp):
    g = rig.idx
    loc, wt = {}, {}
    C = sp["c"]
    Rd = euler(*sp["pl"])
    rootpos = vadd(C, qr(Rd, vsub(rig.wp[rig.root], rig.C0)))
    par = rig.par

    def hier(name, D):
        i = g[name]
        p = par[i]
        loc[i] = qn(qm(qm(qi(rig.wq[p]), D), rig.wq[i]))

    hier("root", Rd)
    ss = sp["sp"]
    for nm, w in zip(SPINE, SPINE_W):
        hier(nm, euler(ss[0] * w, ss[1] * w, ss[2] * w))
    nn = sp["nk"]
    for nm, w in zip(NECK, NECK_W):
        hier(nm, euler(nn[0] * w, nn[1] * w, nn[2] * w))
    hier("head", euler(*sp["hd"]))
    if sp.get("jw"):
        hier("jaw", RX(sp["jw"]))
    W, P = rig.solve(loc, wt, rootpos)

    yaw_pole = sp["pl"][1]
    for s in "LR":
        sg = 1 if s == "L" else -1
        f = sp["f" + s]
        x, z, lift, pitch, yaw, roll, kyaw, gy = f
        R = foot_rot(pitch, yaw, roll)
        y = gy + contact_y(R) + lift
        L = rig.limb[("leg", s)]
        hip = P(L["a"])
        pole = qr(RY(yaw_pole + kyaw), [0, 0, 1])
        q1, q2, kn, an, _, _ = rig.ik("leg", s, hip, [x, y, z], pole, 1)
        wt[L["a"]] = q1; wt[L["b"]] = q2
        wt[L["c"]] = qn(qm(R, rig.wq[L["c"]]))
        A = rig.limb[("arm", s)]
        if "a" + s in sp:
            flex, abd, tw, el = sp["a" + s]
            D = qm(qm(RX(-flex), RZ(sg * abd)), RY(-sg * tw))
            loc[A["a"]] = qn(qm(qm(qi(rig.wq[par[A["a"]]]), D), rig.wq[A["a"]]))
            loc[A["b"]] = qn(qm(qm(qi(rig.wq[par[A["b"]]]), RX(-el)), rig.wq[A["b"]]))
        else:
            r = sp.get("r" + s)
            shoulder = P(A["a"])
            chest = qm(W(g["spine01"]), qi(rig.wq[g["spine01"]]))
            if r is not None:
                tgt = vadd(shoulder, qr(chest, r[:3]))
                pol = qr(chest, r[4:7])
            else:
                w_ = sp["w" + s]
                tgt = w_[:3]; pol = w_[4:7]
                r = w_
            q1, q2, kn, an, d1, d2 = rig.ik("arm", s, shoulder, tgt, pol, -1)
            wt[A["a"]] = q1; wt[A["b"]] = q2
            roll_ = r[3]
            wt[("wr", s)] = (d2, roll_)
    for s in "LR":
        A = rig.limb[("arm", s)]
        key = ("wr", s)
        if key in wt:
            d2, roll_ = wt.pop(key)
            W2, _ = rig.solve(loc, wt, rootpos)
            par_w = W2(par[A["c"]])
            follow = qn(qm(par_w, rig.lq[A["c"]]))
            wt[A["c"]] = qn(qm(qax(d2, roll_), follow))
    W3, P3 = rig.solve(loc, wt, rootpos)
    out = {}
    for nm in MOVING:
        i = g[nm]
        if i in wt:
            p = par[i]
            out[nm] = qn(qm(qi(W3(p)), wt[i])) if p >= 0 else wt[i]
        else:
            out[nm] = loc.get(i, rig.lq[i])
    return out, rootpos
