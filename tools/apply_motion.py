"""Adim 1: yuruyus klipleri (Walk, SlowWalk, FastWalk) kaynak klip yerine biyomekanik olarak uretilir.
Kullanim (repo kokunden):  python3 tools/retarget_anims.py && python3 tools/apply_motion.py
Diger 80 klip eski haliyle kalir."""
import sys, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from retarget_anims import read, write, add, gc, ROOT, OUT
from motion_engine import Rig, pose, MOVING
from motion_gait import steady_plan, gait_frames

FPS = 30
# ad: (periyot sn, hiz m/sn, basma orani, ekstra parametreler)
CLIPS = {
    "Walk":     (1.00, 1.10, 0.62, {}),
    "SlowWalk": (1.25, 0.80, 0.66, dict(ka=48.0, lean=1.0)),
    "FastWalk": (0.88, 1.40, 0.58, dict(ka=62.0, lean=5.0, ek=22.0)),
}


def make_clip(rig, name, T, v, beta, extra):
    P = dict(Hc=0.93, fmax=0.995, zoff=0.10)
    P.update(extra)
    steps = steady_plan(T, v, beta, drift=0.06)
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
        for cname, (T, v, beta, extra) in CLIPS.items():
            times, rot, pos = make_clip(rig, cname, T, v, beta, extra)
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
    print("HAREKET ADIM 1 TAMAM: Walk, SlowWalk, FastWalk yenilendi")


if __name__ == "__main__":
    main()
