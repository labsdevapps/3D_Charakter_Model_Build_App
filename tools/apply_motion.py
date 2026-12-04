"""Adim 1-2: yuruyus ve kosu klipleri kaynak klip yerine biyomekanik olarak uretilir.
Kullanim (repo kokunden):  python3 tools/retarget_anims.py && python3 tools/apply_motion.py
Diger klipler eski haliyle kalir."""
import sys, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from retarget_anims import read, write, add, gc, ROOT, OUT
from motion_engine import Rig, pose, MOVING
from motion_gait import steady_plan, gait_frames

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
}


def make_clip(rig, name, T, v, beta, extra, plan):
    P = dict(Hc=0.93, fmax=0.995, zoff=0.10)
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


def main():
    sd = read(ROOT / "tools/character.glb")
    for name in ("male", "female"):
        rig = Rig(str(ROOT / f"tools/body_models/{name}.glb"), sd)
        path = OUT / f"{name}_animated.glb"
        j, b = read(path)
        for cname, (T, v, beta, extra, plan) in CLIPS.items():
            times, rot, pos = make_clip(rig, cname, T, v, beta, extra, plan)
            tacc = add(j, b, [[t] for t in times], "SCALAR", True)
            chans, samps = [], []
            for n in MOVING:
                node = rig.idx[n]
                samps.append({"input": tacc, "output": add(j, b, rot[n], "VEC4"), "interpolation": "LINEAR"})
                chans.append({"sampler": len(samps) - 1, "target": {"node": node, "path": "rotation"}})
            samps.append({"input": tacc, "output": add(j, b, pos, "VEC3"), "interpolation": "LINEAR"})
            chans.append({"sampler": len(samps) - 1, "target": {"node": rig.root, "path": "translation"}})
            anims = [a for a in j["animations"] if a["name"] != cname]
            if len(anims) != len(j["animations"]) - 1: raise SystemExit("Klip bulunamadi: " + cname)
            idx = [a["name"] for a in j["animations"]].index(cname)
            anims.insert(idx, {"name": cname, "channels": chans, "samplers": samps})
            j["animations"] = anims
        b = gc(j, b)
        write(path, j, b)
        print(path.name, len(j["animations"]), "klip,", path.stat().st_size, "byte")
    print("HAREKET ADIM 1 TAMAM: Walk, SlowWalk, FastWalk, WalkBack, Jog, LightRun, Run, Sprint yenilendi")


if __name__ == "__main__":
    main()
