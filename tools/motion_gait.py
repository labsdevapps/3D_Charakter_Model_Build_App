"""Adım planlayıcı tabanlı yürüyüş / koşu üreticisi (ayaklar yerde kaymaz, leğen IK erişiminden hesaplanır)."""
import math
from motion_engine import neutral, foot_rot, contact_y

INF = 1e9


def sstep(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def minjerk(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * u * (10 - 15 * u + 6 * u * u)


def curve(keys, x):
    if x <= keys[0][0]: return keys[0][1]
    if x >= keys[-1][0]: return keys[-1][1]
    for i in range(len(keys) - 1):
        if keys[i][0] <= x <= keys[i + 1][0]:
            x0, y0 = keys[i]; x1, y1 = keys[i + 1]
            h = x1 - x0; t = (x - x0) / h
            ym = keys[i - 1][1] if i > 0 else y0
            yp = keys[i + 2][1] if i + 2 < len(keys) else y1
            xm = keys[i - 1][0] if i > 0 else x0 - h
            xp = keys[i + 2][0] if i + 2 < len(keys) else x1 + h
            m0 = (y1 - ym) / (x1 - xm) * h if i > 0 else (y1 - y0)
            m1 = (yp - y0) / (xp - x0) * h if i + 2 < len(keys) else (y1 - y0)
            t2 = t * t; t3 = t2 * t
            return (2 * t3 - 3 * t2 + 1) * y0 + (t3 - 2 * t2 + t) * m0 + (-2 * t3 + 3 * t2) * y1 + (t3 - t2) * m1
    return keys[-1][1]


def pchip(xs, ys):
    n = len(xs)
    if n == 1: return lambda x: ys[0]
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    if n == 2: m = [d[0], d[0]]
    else:
        for i in range(1, n - 1):
            if d[i - 1] * d[i] > 0:
                w1 = 2 * h[i] + h[i - 1]; w2 = h[i] + 2 * h[i - 1]
                m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
        m[0] = d[0]; m[-1] = d[-1]

    def f(x):
        if x <= xs[0]: return ys[0] + m[0] * (x - xs[0])
        if x >= xs[-1]: return ys[-1] + m[-1] * (x - xs[-1])
        lo, hi = 0, n - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if xs[mid] <= x: lo = mid
            else: hi = mid
        t = (x - xs[lo]) / h[lo]; t2 = t * t; t3 = t2 * t
        return (2 * t3 - 3 * t2 + 1) * ys[lo] + (t3 - 2 * t2 + t) * h[lo] * m[lo] + (-2 * t3 + 3 * t2) * ys[lo + 1] + (t3 - t2) * h[lo] * m[lo + 1]
    return f


def smooth(a, sigma):
    if sigma <= 0.01: return list(a)
    r = int(sigma * 3) + 1
    ker = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-r, r + 1)]
    s = sum(ker); ker = [k / s for k in ker]
    n = len(a); out = []
    for i in range(n):
        v = 0.0
        for k, w in zip(range(-r, r + 1), ker):
            v += a[min(max(i + k, 0), n - 1)] * w
        out.append(v)
    return out


def stance_pitch(s, u):
    hs, to, po = s["hs"], s["to"], s["po"]
    return curve([(0, hs), (0.12, 0.0), (0.45, 0.0), (0.75, to * 0.45), (1.0, to)], u) + po


def make_step(td, tu, z, x=0.105, yaw=0.0, drift=0.12, lift=0.10, hs=12, to=-28, po=0.0, sm=2.0):
    return dict(td=td, tu=tu, z=z, x=x, yaw=yaw, drift=drift, lift=lift, hs=hs, to=to, po=po, sm=sm)


def foot_state(st, t, slope=0.0):
    n = len(st)
    if t < st[0]["td"]:
        s = st[0]; return s["z"], s["x"], s["yaw"], 0.0, stance_pitch(s, 0.3)
    for i, s in enumerate(st):
        if s["td"] <= t <= s["tu"]:
            if s["td"] < -INF / 2 or s["tu"] > INF / 2: u = 0.3
            else: u = (t - s["td"]) / max(s["tu"] - s["td"], 1e-6)
            z = s["z"] + s["drift"] * sstep((u - 0.55) / 0.45)
            return z, s["x"], s["yaw"], 0.0, stance_pitch(s, u)
        if i + 1 < n and s["tu"] < t < st[i + 1]["td"]:
            nx = st[i + 1]
            u = (t - s["tu"]) / (nx["td"] - s["tu"])
            e = minjerk(u)
            z0 = s["z"] + s["drift"]; z1 = nx["z"]
            z = z0 + (z1 - z0) * e
            ss = sstep(u)
            x = s["x"] + (nx["x"] - s["x"]) * ss
            yaw = s["yaw"] + (nx["yaw"] - s["yaw"]) * ss
            lift = nx["lift"] * math.sin(math.pi * (u ** 0.8))
            p0 = stance_pitch(s, 1.0); p1 = stance_pitch(nx, 0.0)
            mid = nx["po"] + nx["sm"]
            pitch = curve([(0, p0), (0.3, 0.5 * p0 + 0.5 * mid), (0.65, mid), (1, p1)], u)
            return z, x, yaw, lift, pitch
    s = st[-1]
    return s["z"], s["x"], s["yaw"], 0.0, stance_pitch(s, 0.3)


def steady_plan(T, v, beta, off=0.5, nstep=14, x=0.105, toe=6.0, drift=0.12, lift=0.10, hs=12, to=-28, po=0.0,
                sm=2.0, liftR=None, betaR=None, vx=0.0):
    steps = {"L": [], "R": []}
    betaR = beta if betaR is None else betaR
    for side in "LR":
        b = beta if side == "L" else betaR
        sg = 1 if side == "L" else -1
        lf = lift if (side == "L" or liftR is None) else liftR
        ph = 0.0 if side == "L" else off
        for m in range(-4, nstep):
            td = (m + ph) * T
            tu = td + b * T
            tm = 0.5 * (td + tu)
            z = v * tm - drift * 0.35 * (1 if v >= 0 else -1)
            steps[side].append(make_step(td, tu, z, x=sg * x + vx * tm, yaw=sg * toe, drift=drift * (1 if v >= 0 else -1),
                                         lift=lf, hs=hs, to=to, po=po, sm=sm))
    return steps


def pelvis_path(steps):
    ts, zs = [], []
    for side in "LR":
        for s in steps[side]:
            ts.append(0.5 * (s["td"] + s["tu"])); zs.append(s["z"])
    pairs = sorted(zip(ts, zs))
    xs, ys = [], []
    for t, z in pairs:
        if xs and t - xs[-1] < 1e-4: continue
        xs.append(t); ys.append(z)
    return pchip(xs, ys)


DEFAULT = dict(
    Hc=0.962, fmax=0.985, bounce=0.0, kappa=0.33, flight_bounce=0.0,
    ka=55.0, a0=3.0, abd=6.0, e0=14.0, ek=14.0,
    kp=14.0, kt=16.0, kr=115.0,
    lean=3.0, pp=3.0, head=0.0, spr=0.65, sway_sig=0.07, H_sig=0.04,
    kyaw=0.6, crouch_knee=0.0, trunk_roll=0.0, zoff=0.0, vx=0.0, T=1.0,
)


def gait_frames(rig, steps, t0, N, dt, P=None, slope=0.0):
    p = dict(DEFAULT); p.update(P or {})
    pad = int(0.8 / dt)
    idxs = list(range(-pad, N + 1 + pad))
    times = [t0 + k * dt for k in idxs]
    zp_f = pelvis_path(steps)
    zp = [zp_f(t) + p["zoff"] for t in times]
    F = {"L": [], "R": []}
    for side in "LR":
        for t, zpp in zip(times, zp):
            zg, x, yaw, lift, pitch = foot_state(steps[side], t)
            F[side].append([zg - zpp, x - p["vx"] * t, yaw, lift, pitch])

    def instance(side, t):
        for s in steps[side]:
            if s["td"] <= t <= s["tu"]: return True
        return False
    ins = {s: [1.0 if instance(s, t) else 0.0 for t in times] for s in "LR"}
    xs_raw = []; last = 0.0
    for i, t in enumerate(times):
        c = ins["L"][i] + ins["R"][i]
        if c > 0:
            last = (ins["L"][i] * F["L"][i][1] + ins["R"][i] * F["R"][i][1]) / c
        xs_raw.append(last)
    xp = [p["kappa"] * v for v in smooth(xs_raw, p["sway_sig"] / dt)]
    flight = smooth([1.0 if (ins["L"][i] + ins["R"][i]) == 0 else 0.0 for i in range(len(times))], 0.06 / dt)
    Fy = {"L": [], "R": []}
    for side in "LR":
        for i in range(len(times)):
            zr, x, yaw, lift, pitch = F[side][i]
            Rr = foot_rot(pitch, yaw, 0.0)
            Fy[side].append(slope * zr + contact_y(Rr) + lift)
    maxL = p["fmax"] * rig.leg_len
    Hraw = []
    for i in range(len(times)):
        Hd = p["Hc"] + p["bounce"] * 0.5 * (1.0 - math.cos(4 * math.pi * times[i] / p["T"])) - p["flight_bounce"] * (1.0 - flight[i])
        b = Hd
        for side, sg in (("L", 1), ("R", -1)):
            zr, x, *_ = F[side][i]
            dx = x - (xp[i] + sg * 0.111); dz = zr
            r2 = maxL * maxL - dx * dx - dz * dz
            b = min(b, Fy[side][i] + math.sqrt(max(r2, 0.0)))
        Hraw.append(b)
    H = smooth(Hraw, p["H_sig"] / dt)
    out = []
    for k in range(N + 1):
        i = k + pad
        sp = neutral("fk")
        dzs = (F["L"][i][0] - F["R"][i][0]) * 0.5
        pyaw = -p["kp"] * dzs
        syaw = (p["kt"] + p["kp"]) * dzs
        proll = p["kr"] * xp[i]
        sroll = -p["spr"] * proll + p["trunk_roll"] * (xp[i] / max(abs(p["kappa"] * 0.105), 1e-6))
        sp["c"] = [xp[i], H[i], 0.0]
        sp["pl"] = [p["pp"], pyaw, proll]
        sp["sp"] = [p["lean"], syaw, sroll]
        hy = -(pyaw + syaw); hr = -(proll + sroll); hp = -(p["lean"] + p["pp"])
        sp["nk"] = [0.35 * hp + p["head"] * 0.5, 0.5 * hy, 0.45 * hr]
        sp["hd"] = [0.45 * hp + p["head"] * 0.5, 0.4 * hy, 0.4 * hr]
        for side in "LR":
            zr, x, yaw, lift, pitch = F[side][i]
            sp["f" + side] = [x, zr, lift, pitch, yaw, 0.0, p["kyaw"] * yaw + (p.get("kneeout", 0.0) * (1 if side == "L" else -1)), slope * zr]
        for side, other in (("L", "R"), ("R", "L")):
            dz = (F[side][i][0] - F[other][i][0]) * 0.5
            flex = p["a0"] - p["ka"] * dz
            el = p["e0"] + p["ek"] * sstep((flex - p["a0"] + 8) / 30.0)
            sp["a" + side] = [flex, p["abd"], 0.0, el]
        out.append(sp)
    return out
