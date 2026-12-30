"""From a score to a stereo recording: play it on the instrument, put it in a room, write the file."""

import io
import os
import shutil
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

from . import hands as hands_
from .engine import HOLD, RATE
from .instrument import DATA, instrument, wood
from .strings import STEEL

RUN_UP = 3.0  # seconds a slice plays before it is heard, so that strings already ringing are ringing
SLICE = 20.0  # shortest slice worth a thread
JOIN = 0.03  # seconds of cross-fade
PEAK = 0.85
LAND = 200  # rows of hand motion, 70 ms


def simulate(performance, sustain=1.0, jobs=None, progress=None, strings=STEEL, qin=DATA):
    """Pressure at the two microphones, before the room: samples x 2, starting hands.LEAD seconds before the first note."""
    hands = hands_.play(performance, sustain, strings=strings)
    engine = instrument(tuple(440 * 2 ** ((m - 69) / 12) for m in performance.open_strings), sustain, strings, qin)
    total, join = int(hands.seconds * RATE), int(JOIN * RATE)
    count = max(1, min(jobs or os.cpu_count() or 1, int(hands.seconds / SLICE)))
    edges = [total * i // count // HOLD * HOLD for i in range(count)] + [total]
    out = np.zeros((total, 2), np.float32)
    done = []

    def part(i):
        first = max(0, edges[i] - int(RUN_UP * RATE) // HOLD * HOLD)
        last = min(total, edges[i + 1] + join)
        row = first // HOLD
        plucks = [hands_.Pluck(p.string, p.start - first, p.nail, p.path) for p in hands.plucks if first <= p.start < last]
        motion = hands.motion[:, :, row : row + (last - first) // HOLD + 3].copy()
        motion[1, :, :LAND] *= np.linspace(0, 1, LAND)  # fingers that already press at the cut come down first
        heard = wood(qin).radiate(engine.run(motion, plucks, last - first))[edges[i] - first :]
        ramp = np.linspace(0, 1, join, dtype=np.float32)[:, None]
        if i:
            heard[:join] *= ramp
        if i + 1 < count:
            heard[-join:] *= ramp[::-1]
        done.append(i)
        if progress:
            progress(len(done), count)
        return edges[i], heard

    with ThreadPoolExecutor(count) as pool:
        for start, heard in pool.map(part, range(count)):
            out[start : start + len(heard)] += heard
    return out


@lru_cache(maxsize=1)
def _room():
    """A quiet study, 5.2 x 4.1 x 2.8 m: mirror images of the qin in the walls. Highs die first."""
    size, qin = np.array([5.2, 4.1, 2.8]), np.array([2.4, 1.5, 0.8])
    ears = np.array([[2.25, 2.5, 1.5], [2.65, 2.5, 1.5]])
    n, rng = int(0.75 * RATE), np.random.default_rng(1)
    volume, walls = size.prod(), 2 * (size[0] * size[1] + size[1] * size[2] + size[0] * size[2])
    mirror = np.sqrt(1 - min(0.161 * volume / (walls * 0.42), 0.9))
    a = np.arange(-14, 15)
    image = np.stack(np.meshgrid(a, a, a, indexing="ij"), -1).reshape(-1, 3)
    order = np.abs(image).sum(1)
    image, order = image[(order > 0) & (order <= 30)], order[(order > 0) & (order <= 30)]
    where = np.where(image % 2 == 0, image * size + qin, image * size + size - qin)
    where = where + rng.normal(size=where.shape) * 0.02 * np.minimum(order, 8)[:, None]
    out = np.zeros((n, 2))
    for m in range(2):
        distance = np.linalg.norm(where - ears[m], axis=1) - 1.0
        t = distance / 343 * RATE
        level = mirror**order / (distance + 1) * rng.choice([-1, 1], len(order), p=[0.25, 0.75])
        near = t < n - 2
        i = t[near].astype(int)
        f = t[near] - i
        np.add.at(out[:, m], i, level[near] * (1 - f))
        np.add.at(out[:, m], i + 1, level[near] * f)
    low = sosfilt(butter(1, 2500, fs=RATE, output="sos"), out, axis=0)
    fade = np.exp(-np.arange(n) / RATE / 0.12)[:, None]
    return out * fade + low * (1 - fade)


@lru_cache(maxsize=1)
def _hall():
    """A small stone hall, 2.8 s, as a diffuse tail: in every octave noise that dies at that octave's pace."""
    n, rng = int(3 * RATE), np.random.default_rng(3)
    noise = rng.normal(size=(n, 2))
    noise[: int(0.015 * RATE)] = 0  # the first wall is 5 m away
    spectrum, hz = np.fft.rfft(noise, axis=0), np.maximum(np.fft.rfftfreq(n, 1 / RATE), 1)
    out, t = np.zeros((n, 2)), np.arange(n)[:, None] / RATE
    for middle in 62.5 * 2.0 ** np.arange(9):
        octave = np.exp(-0.5 * (np.log2(hz / middle) / 0.42) ** 2)[:, None]
        lasts = 2.8 * min(1.1, (1000 / middle) ** 0.35 if middle > 500 else 1.1 if middle < 200 else 1)
        out += np.fft.irfft(spectrum * octave, n, axis=0) * np.exp(-6.9 * t / lasts)
    return 0.25 * out / np.sqrt((out**2).sum(0))


SPACES = {"hall": (_hall, 0.35), "study": (_room, 1.0)}  # the echoes, and how far apart left and right are (1 = at the strings)


def in_room(dry, amount=0.8, space="hall"):
    """In the hall the microphones stand back, so both hear more of the same."""
    echoes, width = SPACES[space]
    middle = dry.mean(1, keepdims=True)
    direct = middle + width * (dry - middle)
    if not amount:
        return direct
    tail = [fftconvolve(middle[:, 0], echoes()[:, m])[: len(dry)] for m in range(2)]
    return direct + amount * np.stack(tail, 1).astype(np.float32)


def level(y):
    """Bring the piece to one loudness and turn single peaks down smoothly instead of clipping them."""
    y = y / (np.percentile(np.abs(y), 99.95) + 1e-12) * 0.7
    block = RATE // 100
    peaks = np.array([np.abs(y[i : i + block]).max() for i in range(0, len(y), block)])
    need = np.minimum(1, PEAK / np.maximum(peaks, 1e-9))
    pad = np.pad(need, 6, mode="edge")
    need = np.convolve(np.array([pad[i : i + 13].min() for i in range(len(need))]), np.hanning(9) / np.hanning(9).sum(), "same")
    need[:4], need[-4:] = need[4] if len(need) > 8 else 1, need[-5] if len(need) > 8 else 1
    gain = np.interp(np.arange(len(y)), (np.arange(len(need)) + 0.5) * block, need)
    return np.clip(y * gain[:, None], -0.99, 0.99).astype(np.float32)


def record(performance, sustain=1.0, room=0.8, jobs=None, progress=None, strings=STEEL, qin=DATA, space="hall"):
    """The finished piece: samples x 2 at 44.1 kHz."""
    dry = simulate(performance, sustain, jobs, progress, strings, qin)
    dry = sosfilt(butter(2, 20, "high", fs=RATE, output="sos"), dry, axis=0)  # a finger that leans on the board is no sound
    y = level(in_room(dry, room, space))
    fade = min(len(y), int(2.5 * RATE))
    y[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None] ** 2
    return y


def can_write(path):
    """Raises before the rendering starts, not after."""
    kind = os.path.splitext(path)[1].lower()
    if kind not in (".wav", ".mp3", ".m4a", ".ogg", ".flac"):
        raise OSError(f"cannot write {path}: the name must end in .wav, .mp3, .m4a, .ogg or .flac")
    if kind != ".wav" and not shutil.which("ffmpeg"):
        raise OSError(f"writing {kind} needs ffmpeg; use a .wav name or install ffmpeg")
    if not os.path.isdir(os.path.dirname(path) or "."):
        raise OSError(f"cannot write {path}: there is no folder {os.path.dirname(path)}")


def load(path):
    """Samples x channels, and the rate, of any recording. All but 16 bit .wav needs ffmpeg."""
    if not os.path.exists(path):
        raise OSError(f"there is no {path}")
    if not shutil.which("ffmpeg"):
        try:
            with wave.open(path, "rb") as f:
                if f.getsampwidth() != 2:
                    raise wave.Error
                data = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, f.getnchannels())
                return data.astype(np.float32) / 32768, f.getframerate()
        except (wave.Error, EOFError):
            raise OSError(f"cannot read {path}: only 16 bit .wav works without ffmpeg") from None
    command = ["ffmpeg", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-"]
    done = subprocess.run(command, capture_output=True, check=False)
    if done.returncode or not done.stdout:
        raise OSError(f"cannot read {path}: {done.stderr.decode(errors='replace').strip().splitlines()[-1:] or 'no sound in it'}")
    return np.frombuffer(done.stdout, "<f4").reshape(-1, 2), RATE


def wav_bytes(y):
    """16 bit stereo."""
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setparams((2, 2, RATE, 0, "NONE", ""))
        f.writeframes((y * 32767).astype("<i2").tobytes())
    return out.getvalue()


def write(path, y):
    can_write(path)
    if path.lower().endswith(".wav"):
        with open(path, "wb") as f:
            f.write(wav_bytes(y))
    else:
        quality = [] if path.lower().endswith(".flac") else ["-b:a", "224k"]
        command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "wav", "-i", "-", *quality, path]
        subprocess.run(command, input=wav_bytes(y), check=True)
