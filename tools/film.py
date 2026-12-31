"""Films the simulation for docs/3d: where the string, the nail, the finger, the wood and the air are, every 0.18 ms.

    python tools/film.py --modes /tmp/modes.pkl

The first run computes the modes of the wood (a few minutes) and keeps them in that file. Nothing is drawn by hand: the
string and the wood come out of engine.c, the air out of luthier/radiation.py.
"""

import argparse
import base64
import json
import pickle
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from qin import hands, sound
from qin.engine import HOLD, RATE, Film
from qin.instrument import DATA, instrument, wood
from qin.luthier import build, modes, radiation, shape
from qin.luthier import elements as el
from qin.luthier.table import SURFACE
from qin.performance import read
from qin.strings import LENGTH, STEEL, string

HERE = Path(__file__).resolve().parent.parent
NOTES = {"open": "散三*3", "stopped": "大9三*3", "harmonic": "泛9三*3"}
STRING = 2
EVERY = 8  # samples between two pictures
BEFORE, AFTER = 0.024, 0.088  # seconds around the moment the nail lets go
AROUND = 0.23  # seconds of movement from which the air is computed
PARTIALS, AIR_HZ = 120, 1300
WOOD_HZ = (100, 1500)  # below 100 Hz the qin only sways on its feet, which would hide how it bends
CELL = 0.05
AIR_X, AIR_Z = np.arange(-0.40, 1.601, CELL), np.arange(SURFACE + 0.025, 0.90, CELL)


def packed(a, bits=16):
    """Whole numbers and one scale for every last-axis entry."""
    a = np.asarray(a, float)
    scale = np.abs(a).reshape(-1, a.shape[-1]).max(0) + 1e-30
    top = 2 ** (bits - 1) - 1
    whole = np.round(a / scale * top).astype(f"<i{bits // 8}")
    return dict(shape=a.shape, bits=bits, scale=(scale / top).tolist(), data=base64.b64encode(whole.tobytes()).decode())


def signed_like(m, qin):
    """A mode has no sign of its own. Give these modes the signs of the ones in instrument.npz."""
    ends, _ = build.under_strings(m)
    n, a = qin.coupled, len(np.load(DATA)["air_w"])
    sign = np.sign((ends[:, :n] * qin.ends[:, :n]).sum(0))
    assert np.allclose(ends[:, :n] * sign, qin.ends[:, :n], atol=1e-3 * np.abs(ends).max()), "these are the modes of another qin"
    air = np.sign((m.coupling[:n, :a] * sign[:, None] * np.load(DATA)["coupling"]).sum(0))
    return sign, air


def skin(m, sign, bends):
    """The outside of the body as triangles, and how every corner moves in each mode."""
    whole = el.areas(m.points, m.outside).sum(1)
    whole /= np.linalg.norm(whole, axis=1)[:, None]
    side = np.abs(whole).argmax(1) * 2 + (whole[np.arange(len(whole)), np.abs(whole).argmax(1)] > 0)
    corners, triangles = {}, []
    for tile, s in zip(m.outside, side):
        at = [corners.setdefault((int(node), int(s)), len(corners)) for node in tile]
        square = np.array(at).reshape(3, 3)
        for i in range(2):
            for j in range(2):
                a, b, c, d = square[i, j], square[i + 1, j], square[i + 1, j + 1], square[i, j + 1]
                triangles += [(a, b, c), (a, c, d)]
    nodes = np.array([node for node, _ in corners])
    p, t = m.points[nodes], np.array(triangles)
    normal = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    outward = np.repeat(whole, 8, 0)
    wrong = (normal * outward).sum(1) < 0
    t[wrong] = t[wrong][:, ::-1]
    sides = np.array([s for _, s in corners])
    return p, t, sides, m.move[nodes][:, :, bends] * sign[bends]


def take(note, qin):
    p = read(f"速 60\n{note}\n")
    h = hands.play(p)
    engine = instrument(tuple(440 * 2 ** ((m - 69) / 12) for m in p.open_strings))
    start = int((hands.LEAD - 0.03) * RATE) // EVERY * EVERY
    film = Film(start, EVERY, int(AROUND * RATE / EVERY))
    pull = engine.run(h.motion, h.plucks, start + film.frames * EVERY + HOLD, film=film)
    assert np.isfinite(pull).all()
    return p, h, film


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modes", default="modes.pkl", help="where to keep the modes of the wood")
    args = parser.parse_args()
    if not Path(args.modes).exists():
        Path(args.modes).write_bytes(pickle.dumps(modes.solve(shape.mesh())))
    m, qin = pickle.loads(Path(args.modes).read_bytes()), wood()
    sign, air_sign = signed_like(m, qin)
    n, a = qin.coupled, len(air_sign)
    bends = np.flatnonzero((m.hz > WOOD_HZ[0]) & (m.hz < WOOD_HZ[1]))

    takes = {name: take(note, qin) for name, note in NOTES.items()}
    moved, speed = {}, {}
    for name, (_, _, f) in takes.items():
        z = (f.wood[:, 0] + 1j * f.wood[:, 1])[:, : len(qin.rate)]
        moved[name] = (z @ qin.shape_out.T).real
        speed[name] = np.c_[(z @ (qin.shape_out * qin.rate).T).real * sign, (z @ qin.flow_out.T).real * air_sign]

    # The air: how strong every tile of the outside sounds, at a few frequencies; then the way from there to every point.
    centre, normal, area, velocity = radiation._patches(m)
    velocity = np.c_[velocity[:, :n], velocity[:, len(m.hz) : len(m.hz) + a]]
    source = centre - normal * np.minimum(0.013, 0.6 * np.sqrt(area))[:, None]
    sources = (source, source * [1, 1, -1] + [0, 0, 2 * SURFACE])
    grid = np.array([[x, 0, z] for z in AIR_Z for x in AIR_X])
    away = [np.linalg.norm(grid[:, None] - s[None], axis=2) for s in sources]
    apart = [np.linalg.norm(centre[:, None] - s[None], axis=2) for s in sources]
    slant = [((centre[:, None] - s[None]) * normal[:, None]).sum(2) for s in sources]
    frames = takes["open"][2].frames
    fade = np.ones(frames)
    fade[-250:] = np.cos(np.linspace(0, np.pi / 2, 250)) ** 2
    size = 2 * frames
    spectrum = {k: np.fft.rfft(v * fade[:, None], size, axis=0) for k, v in speed.items()}
    hz = np.fft.rfftfreq(size, EVERY / RATE)
    knots = np.r_[20, 40, 70, 100, np.arange(150, AIR_HZ + 200, 90)]

    def strengths(f):
        w, k, push = 2 * np.pi * f, 2 * np.pi * f / modes.SOUND_SPEED, 0
        for d, c in zip(apart, slant):
            push = push + (1j * k + 1 / d) * np.exp(-1j * k * d) / (4 * np.pi * d) * c / d
        return np.linalg.solve((push / (1j * w * modes.AIR_DENSITY)).astype(np.complex64), velocity.astype(np.complex64)) / (
            1j * w
        )

    known = [strengths(f) for f in knots]
    print("air: sources solved", flush=True)
    air = {k: np.zeros((len(hz), len(grid)), complex) for k in takes}
    for i in np.flatnonzero((hz > 25) & (hz < AIR_HZ)):
        j = min(np.searchsorted(knots, hz[i]), len(knots) - 1)
        u = (hz[i] - knots[j - 1]) / (knots[j] - knots[j - 1])
        strength = (known[j - 1] * (1 - u) + known[j] * u) * (2j * np.pi * hz[i])
        k = 2 * np.pi * hz[i] / modes.SOUND_SPEED
        way = sum(np.exp(-1j * k * d) / (4 * np.pi * d) for d in away).astype(np.complex64)
        soft = np.cos(np.pi / 2 * hz[i] / AIR_HZ) ** 2
        for name in takes:
            air[name][i] = soft * (way @ (strength @ spectrum[name][i]))
    print("air: done", flush=True)

    p, triangles, sides, move = skin(m, sign, bends)
    bridge, ys, nut, nut_ys = shape.string_ends()
    crown = shape.height(bridge) + shape.CROWN - shape.fall(bridge) * (ys / (shape.width(bridge) / 2)) ** 2
    end = shape.height(nut) - shape.fall(nut) * (nut_ys / (shape.width(nut) / 2)) ** 2 + 0.0009
    first = int((0.03 - BEFORE) * RATE / EVERY)
    last = first + int((BEFORE + AFTER) * RATE / EVERY)
    out = dict(
        step=EVERY / RATE, before=BEFORE, length=LENGTH, string=STRING, diameter=STEEL.diameter,
        strings=[[bridge, float(y), float(c), nut, float(ny), float(e)] for y, c, ny, e in zip(ys, crown, nut_ys, end)],
        points=np.round(p, 5).ravel().tolist(), triangles=triangles.ravel().tolist(), sides=sides.tolist(),
        move=packed(move, 8), hz=np.round(m.hz[bends], 1).tolist(), table=SURFACE,
        holes=dict(where=shape.HOLES, half=shape.HOLE_HALF_WIDTH),
        air=dict(x=[AIR_X[0], AIR_X[-1], len(AIR_X)], z=[AIR_Z[0], AIR_Z[-1], len(AIR_Z)]), notes={},
    )  # fmt: skip
    k = string(STRING, 87.31).k[:PARTIALS]
    for name, (performance, h, f) in takes.items():
        pluck, at = h.plucks[0], (f.first + np.arange(first, last) * EVERY) / HOLD
        path = np.stack([np.interp(at - pluck.start / HOLD, np.arange(len(pluck.path)), c) for c in pluck.path.T], 1)
        row = at.astype(int)
        q = f.strings[first:last, STRING, :, :PARTIALS]
        field = np.fft.irfft(air[name], size, axis=0)[first:last]
        x = np.linspace(0, LENGTH, 400)
        swing = q @ np.sin(k[:, None] * x)
        bent = moved[name][first:last][:, bends]
        far = np.abs(np.einsum("tm,pkm->tpk", bent[::4], move[::7])).max()
        out["notes"][name] = dict(
            score=NOTES[name].split("*")[0],
            partials=packed(q.reshape(len(q), -1)),
            wood=packed(bent),
            air=packed(field[::2, :, None], 8),
            nail=np.round(np.c_[f.nails[first:last], path[:, 2]], 6).tolist(),
            nail_x=pluck.nail[0],
            finger=[float(h.motion[0, STRING, row[len(row) // 2]]), np.round(h.motion[1, STRING, row], 2).tolist()],
            string_mm=round(1e3 * float(np.abs(swing).max()), 2),
            wood_um=round(1e6 * float(far), 2),
            air_pa=round(float(np.abs(field).max()), 3),
        )
        print(name, {k: v for k, v in out["notes"][name].items() if k.endswith(("_mm", "_um", "_pa", "_x"))}, len(q), q.shape)
        with tempfile.TemporaryDirectory() as folder:
            sound.write(f"{folder}/a.wav", sound.record(performance)[int(0.45 * RATE) : int(4.4 * RATE)])
            subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-i", f"{folder}/a.wav", "-ac", "1", "-b:a", "80k", f"{folder}/a.mp3"],
                check=True,
            )
            out["notes"][name]["sound"] = base64.b64encode(Path(f"{folder}/a.mp3").read_bytes()).decode()
    out["k"] = k.tolist()
    text = "// Written by tools/film.py. Metres and seconds.\nconst FILM = " + json.dumps(out, separators=(",", ":")) + ";\n"
    target = HERE / "docs" / "3d" / "film.js"
    target.parent.mkdir(exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"wrote {target}, {len(text) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
