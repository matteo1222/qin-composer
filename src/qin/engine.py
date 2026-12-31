"""Builds engine.c on first use, fills its tables, and runs it. The physics is in engine.c and docs/physics.md."""

import ctypes as ct
import hashlib
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np

from .strings import LENGTH, MOST, board_gap

RATE = 44100
HOLD = 16  # samples per row of hand motion
ROW = HOLD / RATE  # seconds
CHANNELS = 16
PARTIALS, WOOD_MODES, RIM_SHAPES = MOST, 112, 16
GRID, GRID_STEP = 4481, 0.00025
BOARD_POINTS = 97  # places along the string where the board's shapes are known
NEAR_X = np.linspace(0.03, 1.09, 48)
FLAGS = ["-O3", "-ffast-math", "-fPIC", "-shared"]


class EngineError(Exception):
    """The engine cannot be built or was given tables that do not fit."""


class Nail(ct.Structure):
    _fields_ = [
        (n, ct.c_float)
        for n in ("x", "tip", "stiffness", "damping", "friction", "mass", "arm", "arm_damping", "rough", "width", "side")
    ]


class Pluck(ct.Structure):
    _fields_ = [("string", ct.c_int), ("start", ct.c_int), ("rows", ct.c_int), ("nail", Nail), ("path", ct.POINTER(ct.c_float))]


class Film(ct.Structure):
    """Pictures of the moving parts: from sample `first`, one every `every` samples."""

    _fields_ = [("first", ct.c_int), ("every", ct.c_int), ("frames", ct.c_int)] + [
        (n, ct.POINTER(ct.c_float)) for n in ("_strings", "_wood", "_nails")
    ]

    def __init__(self, first, every, frames):
        self.strings = np.zeros((frames, 7, 2, PARTIALS), np.float32)  # up, across
        self.wood = np.zeros((frames, 2, WOOD_MODES), np.float32)  # real, imaginary
        self.nails = np.zeros((frames, 2), np.float32)  # across, up
        super().__init__(first, every, frames, _floats(self.strings), _floats(self.wood), _floats(self.nails))


def cache_dir() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "qin"


def _build() -> Path:
    source = Path(__file__).with_name("engine.c")
    compiler = os.environ.get("CC") or next((c for c in ("cc", "clang", "gcc") if shutil.which(c)), None)
    if compiler is None:
        hint = "xcode-select --install" if sys.platform == "darwin" else "sudo apt install gcc"
        raise EngineError(f"no C compiler found. Install one, for example: {hint}")
    key = hashlib.sha256(source.read_bytes() + compiler.encode() + os.uname().machine.encode()).hexdigest()[:16]
    library = cache_dir() / f"engine-{key}.so"
    if library.exists():
        return library
    library.parent.mkdir(parents=True, exist_ok=True)
    partial = library.with_suffix(f".{os.getpid()}.tmp")
    for native in (["-march=native"], ["-mcpu=native"], []):
        done = subprocess.run([compiler, *FLAGS, *native, str(source), "-o", str(partial), "-lm"], capture_output=True, text=True)
        if done.returncode == 0:
            partial.replace(library)
            return library
    raise EngineError(f"{compiler} could not build the engine:\n{done.stderr.strip()}")


_library = None
_lock = threading.Lock()


def library():
    global _library
    with _lock:
        if _library is None:
            lib = ct.CDLL(str(_build()))
            floats = ct.POINTER(ct.c_float)
            lib.engine_new.restype = ct.c_void_p
            lib.engine_free.argtypes = [ct.c_void_p]
            lib.engine_free.restype = None
            lib.engine_put.argtypes = [ct.c_void_p, ct.c_char_p, ct.c_int, floats, ct.c_int]
            lib.engine_put_grid.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, floats]
            lib.engine_partials.argtypes = lib.engine_shapes.argtypes = None
            lib.engine_run.argtypes = [
                ct.c_void_p,
                ct.c_float,
                ct.c_int,
                ct.c_int,
                floats,
                ct.c_int,
                ct.POINTER(Pluck),
                ct.c_int,
                floats,
                ct.POINTER(Film),
            ]
            _library = lib
    return _library


def _floats(a):
    return a.ctypes.data_as(ct.POINTER(ct.c_float))


def _roughness():
    """Surface of a nail or a fingertip, one step = 4 micrometres."""
    spectrum = np.fft.rfft(np.random.default_rng(3).normal(size=4096))
    spectrum /= (1 + (np.arange(len(spectrum)) / 500) ** 2) ** 0.6
    profile = np.fft.irfft(spectrum)
    return profile / profile.std()


class Engine:
    """One instrument in one tuning, ready to be played. Safe to run from several threads at once."""

    def __init__(self, wood, strings):
        self._lib = library()
        self._ptr = ct.c_void_p(self._lib.engine_new())
        if not self._ptr:
            raise EngineError("out of memory")
        self._wood(wood)
        for i, s in enumerate(strings):
            self._string(i, s, wood)

    def __del__(self):
        if getattr(self, "_ptr", None):
            self._lib.engine_free(self._ptr)

    def _put(self, name, value, string=-1):
        value = np.ascontiguousarray(value, np.float32).ravel()
        size = self._lib.engine_put(self._ptr, name.encode(), string, _floats(value), value.size)
        if size != value.size:
            raise EngineError(f"table {name}: engine.c holds {size} numbers, got {value.size}")

    def _wood(self, wood):
        rate = np.pad(wood.rate, (0, WOOD_MODES - len(wood.rate)))
        turn = np.exp(rate / RATE)

        def pad(a):
            return np.pad(a, [(0, 0)] * (a.ndim - 1) + [(0, WOOD_MODES - a.shape[-1])])

        for name, value in dict(
            turn=turn, rate=rate, out=pad(wood.rim_out), board_out=pad(wood.board_out), board_in=pad(wood.board_in)
        ).items():
            parts = ("cos", "sin") if name == "turn" else ("re", "im")
            self._put(f"wood.{name}_{parts[0]}", value.real)
            self._put(f"wood.{name}_{parts[1]}", value.imag)
        self._put("wood.in_re", pad(wood.rim_in).real)
        self._put("wood.in_im", pad(wood.rim_in).imag)
        self._put("wood.rim", wood.rim)
        self._put("wood.rim_of", np.pad(wood.rim.T, ((0, 0), (0, 13))))
        cell = (NEAR_X * 96 / LENGTH).astype(int)
        near_out, near_in = pad(wood.board_out[:, cell]), pad(wood.board_in[:, cell])
        for name, value in dict(near_out=near_out, near_rate=near_out * rate, near_in=near_in).items():
            self._put(f"wood.{name}_re", value.real)
            self._put(f"wood.{name}_im", value.imag)
        self._put("wood.near_give", (near_out * rate * near_in).real.sum(-1))
        self._put("engine.mix", wood.mix)
        self._put("engine.near_x", NEAR_X)
        self._put("engine.near_gap", board_gap(NEAR_X))
        self._put("engine.rough", _roughness())
        self._lib.engine_shapes(self._ptr, int(np.count_nonzero(np.abs(wood.rim).sum(0))))

    def _string(self, i, s, wood):
        n, k = len(s.k), s.k
        coarse, fine = 1 / RATE, 0.5 / RATE
        scale = 2 / (s.mass * LENGTH)

        def pad(a):
            return np.pad(a, [(0, 0)] * (a.ndim - 1) + [(0, PARTIALS - n)])

        turn = np.zeros((2, 2, n), complex)
        push = np.zeros((2, n), complex)
        for plane in range(2):
            rate = wood.pull(i, plane, s)
            turn[0, plane], turn[1, plane] = np.exp(rate * coarse), np.exp(rate * fine)
            c, fade = turn[1, plane], np.exp(rate.real * fine)
            jump = (1 - 2 * c.real + fade**2) / np.abs(rate) ** 2
            push[plane] = jump - 1j * jump * c.real / c.imag
        near = np.sin(k * NEAR_X[:, None]) * np.exp(-0.5 * (k * 0.0025) ** 2)
        cross = np.einsum("an,bn,n->ab", near, near, push[0].real) * scale

        j = np.arange(1, 15) * np.pi / LENGTH
        w = j * np.sqrt(s.stretch / s.mass)
        one, two = 2 * np.exp(-w / 120 * coarse) * np.cos(w * coarse), np.exp(-w / 60 * coarse)
        drive = (1 - one + two) / w**2 * (-s.stretch * j / 4 / s.mass)

        tables = dict(
            k=pad(k),
            turn_cos=pad(turn.real),
            turn_sin=pad(turn.imag),
            push_q=pad(push.real),
            push_p=pad(push.imag),
            end_kick=pad(scale * s.tension * k * 2 * np.tan(s.w * coarse / 2) / s.w**2),
            bend=pad(k**2 * coarse / (2 * s.mass * s.w)),
            near_shape=pad(near),
            near_give=np.diag(cross),
            near_cross=cross,
            stretch=np.stack([one, two, drive, s.stretch * j], 1),
            tension=s.tension,
            stiffness=s.stretch,
            thickness=s.diameter,
            scale=scale,
            winding=s.winding,
            reach=(board_gap(NEAR_X) ** 2 / (NEAR_X * (LENGTH - NEAR_X) / 2)).min(),
        )
        for name, value in tables.items():
            self._put(name, value, i)
        self._lib.engine_partials(self._ptr, i, n)
        x = np.arange(GRID)[:, None] * GRID_STEP
        for soft, (behind, width) in enumerate(((0.0, 0.0022), (0.0045, 0.0020))):
            shape = np.sin((x - behind) * k) * np.exp(-0.5 * (k * width) ** 2)
            self._lib.engine_put_grid(self._ptr, i, soft, _floats(np.ascontiguousarray(pad(shape), np.float32)))

    def run(self, hands, plucks, samples, skip=0, film=None):
        """hands: 6 x 7 x rows, as hands.Hands.motion. Returns (samples - skip) x CHANNELS. `film`: a Film to fill."""
        hands = np.ascontiguousarray(hands, np.float32)
        rows = hands.shape[2]
        if hands.shape[:2] != (6, 7) or rows < samples // HOLD + 2:
            raise EngineError(f"hand motion of shape {hands.shape} is too short for {samples} samples")
        if not (hands[0].min() >= 0 and hands[0].max() < LENGTH):
            raise EngineError(f"a finger is off the string: every place must lie between 0 and {LENGTH} m")
        plucks = sorted(plucks, key=lambda p: p.start)
        paths = [np.ascontiguousarray(p.path, np.float32) for p in plucks]
        array = (Pluck * max(1, len(plucks)))(
            *[Pluck(p.string, p.start, len(path), Nail(*p.nail), _floats(path)) for p, path in zip(plucks, paths)]
        )
        out = np.zeros((samples - skip, CHANNELS), np.float32)
        busy = self._lib.engine_run(self._ptr, RATE, samples, skip, _floats(hands), rows, array, len(plucks), _floats(out), film)
        if busy < 0:
            raise EngineError("out of memory")
        if not np.isfinite(out[-1]).all():
            first = int(np.argmin(np.isfinite(out).all(1)))
            raise EngineError(
                f"the simulation blew up {(first + skip) / RATE:.2f} s in; this is a bug in the hands or the engine"
            )
        return out
