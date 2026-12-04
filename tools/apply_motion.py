"""Adim 3: yuruyus, kosu, yan adim ve yuruyus turleri kaynak klip yerine biyomekanik olarak uretilir.
Kullanim (repo kokunden):  python3 tools/retarget_anims.py && python3 tools/apply_motion.py
Diger klipler eski haliyle kalir."""
import sys, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from retarget_anims import read, write, add, gc, ROOT, OUT
from motion_engine import Rig, pose, MOVING
from motion_gait import steady_plan, gait_frames
from motion_clips import generate

FPS = 30
# ad: (periyot sn, hiz m/sn, basma orani, govde/kol parametreleri, adim parametreleri)
W = dict(drift=0.06)
CLIPS = {
    "Walk":     (1.00, 1.10, 0.62, {}, W),
    "SlowWalk": (1.25, 0.80, 0.66, dict(ka=48.0, lean=1.0), W),
    "FastWalk": (0.88, 1.40, 0.58, dict(ka=62.0, lean=5.0, ek=22.0), W),
    "WalkBack": (1.20, -0.70, 0.66, dict(Hc=0.93, zoff=0.10, ka=30.0, lean=0.0, pp=2.0),
                 dict(drift=0.05, hs=-14, to=8, lift=0.07, sm=-3)),
    "Jog":      (0.78, 2.20, 0.42, dict(Hc=0.93, zoff=0.12, flight_bounce=0.05, lean=6, ka=75, e0=70, ek=15, a0=0, abd=5),
                 dict(lift=0.16, drift=0.08, hs=14, to=-32, sm=3)),
    "LightRun": (0.72, 2.50, 0.39, dict(Hc=0.935, zoff=0.13, flight_bounce=0.06, lean=7, ka=80, e0=75, ek=13, a0=0, abd=5),
                 dict(lift=0.17, drift=0.08, hs=13, to=-33, sm=3.5)),
    "Run":      (0.68, 2.80, 0.36, dict(Hc=0.94, zoff=0.14, flight_bounce=0.07, lean=8, ka=85, e0=80, ek=12, a0=0, abd=5),
                 dict(lift=0.17, drift=0.08, hs=12, to=-35, sm=4)),
    "Sprint":   (0.52, 5.00, 0.28, dict(Hc=0.92, zoff=0.18, flight_bounce=0.07, lean=14, ka=100, e0=85, ek=10, a0=0, abd=4),
                 dict(lift=0.28, drift=0.08, hs=8, to=-40, sm=6)),
    "March":    (0.90, 1.00, 0.60, dict(Hc=0.94, zoff=0.08, ka=80, lean=0, e0=60, ek=20, a0=0, abd=5),
                 dict(lift=0.30, drift=0.04, hs=6, to=-20, sm=-8)),
    "Sneak":    (1.40, 0.50, 0.70, dict(Hc=0.86, zoff=0.06, ka=25, lean=10, e0=25, ek=6, head=3),
                 dict(lift=0.06, drift=0.03, hs=6, to=-18, sm=1)),
    "HalfCrouchWalk": (1.10, 0.80, 0.66, dict(Hc=0.80, zoff=0.06, ka=35, lean=14, e0=35),
                 dict(lift=0.08, drift=0.04, hs=8, to=-20)),
    "CrouchWalk": (1.25, 0.60, 0.68, dict(Hc=0.68, zoff=0.04, ka=25, lean=22, e0=40, kneeout=4, pp=8),
                 dict(lift=0.07, drift=0.03, hs=6, to=-15)),
    "Waddle":   (1.15, 0.80, 0.64, dict(kappa=0.9, kr=150, spr=0.9, Hc=0.93, zoff=0.08, ka=40, abd=14),
                 dict(toe=16, x=0.12, drift=0.05)),
    "BounceWalk": (0.95, 1.15, 0.60, dict(Hc=0.90, bounce=0.08, zoff=0.10, ka=70, lean=3),
                 dict(lift=0.16, drift=0.06, hs=8, to=-42, sm=5)),
    "TipWalk":  (1.05, 0.90, 0.64, dict(Hc=0.96, zoff=0.08, ka=40, lean=0),
                 dict(po=-38, hs=0, to=-12, lift=0.10, drift=0.05, sm=-10)),
    "HeelWalk": (1.05, 0.90, 0.64, dict(Hc=0.93, zoff=0.08, ka=40, lean=0),
                 dict(po=18, hs=10, to=4, lift=0.10, drift=0.05, sm=12)),
    "LimpWalk": (1.25, 0.80, 0.70, dict(Hc=0.93, zoff=0.08, ka=35, trunk_roll=10, lean=4),
                 dict(betaR=0.52, liftR=0.05, lift=0.10, drift=0.05)),
    "ShortStep": (0.70, 0.70, 0.62, dict(Hc=0.94, zoff=0.05, ka=25),
                 dict(lift=0.07, drift=0.03, hs=8, to=-18)),
    "CrossWalk": (1.00, 1.10, 0.62, dict(Hc=0.93, zoff=0.10, kappa=0.15, ka=45),
                 dict(x=0.025, toe=2, drift=0.06)),
    "SideL":    (1.00, 0.0, 0.62, dict(Hc=0.93, zoff=0.0, vx=0.5, ka=15, a0=0, abd=10, pp=2, lean=0, kappa=0.15),
                 dict(vx=0.5, toe=0, drift=0.0, hs=0, to=0, lift=0.08, sm=0)),
    "SideR":    (1.00, 0.0, 0.62, dict(Hc=0.93, zoff=0.0, vx=-0.5, ka=15, a0=0, abd=10, pp=2, lean=0, kappa=0.15),
                 dict(vx=-0.5, toe=0, drift=0.0, hs=0, to=0, lift=0.08, sm=0)),
    "SideRun":  (0.70, 0.0, 0.40, dict(Hc=0.93, zoff=0.0, vx=-0.8, ka=40, e0=70, ek=10, abd=12, flight_bounce=0.04, lean=5, kappa=0.15),
                 dict(vx=-0.8, toe=0, drift=0.0, hs=0, to=0, lift=0.16, sm=0)),
}


def make_clip(rig, name, T, v, beta, extra, plan):
    P = dict(Hc=0.93, fmax=0.995, zoff=0.10, T=T)
    P.update(extra)
    steps = steady_plan(T, v, beta, **plan)
    N = round(T * FPS); dt = T / N
    frames = gait_frames(rig, steps, 0.0, N, dt, P)
    g = rig.idx
    times = [k * dt for k in range(N + 1)]
    rot = {n: [] for n in MOVING}; pos = []
    for sp in frames:
        out, rp = pose(rig, sp)
        for n in MOVING: rot[n].append(out[n])
        pos.append(rp)
    return times, rot, pos


def add_clip(j, b, rig, cname, times, frames):
    rot = {n: [] for n in MOVING}; pos = []
    for sp in frames:
        out, rp = pose(rig, sp)
        for n in MOVING: rot[n].append(out[n])
        pos.append(rp)
    tacc = add(j, b, [[t] for t in times], "SCALAR", True)
    chans, samps = [], []
    for n in MOVING:
        samps.append({"input": tacc, "output": add(j, b, rot[n], "VEC4"), "interpolation": "LINEAR"})
        chans.append({"sampler": len(samps) - 1, "target": {"node": rig.idx[n], "path": "rotation"}})
    samps.append({"input": tacc, "output": add(j, b, pos, "VEC3"), "interpolation": "LINEAR"})
    chans.append({"sampler": len(samps) - 1, "target": {"node": rig.root, "path": "translation"}})
    names = [a["name"] for a in j["animations"]]
    clip = {"name": cname, "channels": chans, "samplers": samps}
    if cname in names: j["animations"][names.index(cname)] = clip
    else: j["animations"].append(clip)   # yeni klip (kaynakta yok)


def main():
    sd = read(ROOT / "tools/character.glb")
    total = 0
    for name in ("male", "female"):
        rig = Rig(str(ROOT / f"tools/body_models/{name}.glb"), sd)
        path = OUT / f"{name}_animated.glb"
        j, b = read(path)
        total = 0
        for cname, (T, v, beta, extra, plan) in CLIPS.items():
            times, rot, pos = make_clip(rig, cname, T, v, beta, extra, plan)
            fr = None
            N = round(T * FPS); dt = T / N
            P = dict(Hc=0.93, fmax=0.995, zoff=0.10, T=T); P.update(extra)
            fr = gait_frames(rig, steady_plan(T, v, beta, **plan), 0.0, N, dt, P)
            add_clip(j, b, rig, cname, times, fr); total += 1
        for cname, (T, frames, ik) in generate(rig).items():
            N = len(frames) - 1
            add_clip(j, b, rig, cname, [k * T / N for k in range(N + 1)], frames); total += 1
        b = gc(j, b)
        write(path, j, b)
        print(path.name, len(j["animations"]), "klip,", path.stat().st_size, "byte")
    print("HAREKET TAMAM: %d klip yenilendi" % total)


if __name__ == "__main__":
    main()
