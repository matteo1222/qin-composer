"""A small network that hears where a qin string is plucked, which pitch, how it is stopped and on which string.

It learned from random playing on the simulated qin (tools/teach_ear.py), never from a recording. Here it only runs, on
numpy, so that listening needs nothing that composing does not.
"""

from functools import lru_cache
from pathlib import Path

import numpy as np

RATE, HOP = 22050, 256
FRAME = HOP / RATE  # seconds
LOWEST, ROWS = 33, 62  # midi of the first row, one row a semitone
KINDS = ("open", "stopped", "harmonic")
PER_OCTAVE, FIRST_HZ, BINS = 36, 55.0, 264
WINDOWS = ((4096, 8192), (1024, 2048))  # one looks sharply, one quickly
HARMONICS = (0.5, 1, 2, 3, 4, 5, 6, 8)  # each pitch sees its own partials side by side
QUIET = -0.8
CHUNK, OVERLAP = 1200, 96  # frames
DATA = Path(__file__).with_name("data") / "ear.npz"


def _bank(size, padded):
    hz = np.arange(padded // 2 + 1) * RATE / padded
    middle = FIRST_HZ * 2 ** (np.arange(BINS) / PER_OCTAVE)
    width = np.maximum(middle * (2 ** (0.5 / PER_OCTAVE) - 2 ** (-0.5 / PER_OCTAVE)), RATE / size * 0.6)
    bank = np.maximum(0, 1 - abs(hz[None] - middle[:, None]) / width[:, None])
    return (bank / bank.sum(1, keepdims=True)).astype(np.float32)


def spectrum(y, size, padded):
    """Power, frames x bins; frame i is centred on sample i * HOP."""
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(size) / size)
    rows = np.arange(len(y) // HOP + 1) * HOP
    y = np.pad(y, (size // 2, size))
    out = np.empty((len(rows), padded // 2 + 1), np.float32)
    for a in range(0, len(rows), 512):
        part = y[rows[a : a + 512, None] + np.arange(size)] * window
        out[a : a + 512] = np.abs(np.fft.rfft(part, padded, axis=1)) ** 2 / (window.sum() / 2) ** 2
    return out


def look(y):
    """2 x frames x BINS: both spectrograms in dB on a logarithmic scale."""
    return np.stack([10 * np.log10(spectrum(y, *w) @ _bank(*w).T + 1e-10) for w in WINDOWS])


def _stack(x):
    out = []
    for h in HARMONICS:
        k = round(PER_OCTAVE * np.log2(h))
        moved = np.full_like(x, QUIET)
        if k >= 0:
            moved[..., : BINS - k] = x[..., k:]
        else:
            moved[..., -k:] = x[..., :k]
        out.append(moved[..., : 3 * ROWS])
    return np.concatenate(out)


def _slide(x, weights, dilation):
    """Each channel with its own small kernel. x: channels x frames x rows."""
    _, tall, wide = weights.shape
    t, f = tall // 2 * dilation[0], wide // 2 * dilation[1]
    padded = np.pad(x, ((0, 0), (t, t), (f, f)))
    out = np.zeros_like(x)
    for i in range(tall):
        for j in range(wide):
            a, b = i * dilation[0], j * dilation[1]
            out += weights[:, i, j, None, None] * padded[:, a : a + x.shape[1], b : b + x.shape[2]]
    return out


def _mix(x, weights, bias):
    return np.tensordot(weights, x, 1) + bias[:, None, None]


@lru_cache(maxsize=1)
def _weights(path=DATA):
    with np.load(path) as z:
        return {k: z[k].astype(np.float32) for k in z.files}


def _run(x):
    w = _weights()
    x = np.pad(_stack(x), ((0, 0), (1, 1), (1, 1)))
    first, frames = w["first.weight"], x.shape[1] - 2
    y = np.zeros((first.shape[0], frames, ROWS), np.float32) + w["first.bias"][:, None, None]
    for i in range(3):
        for j in range(5):
            y += np.tensordot(first[:, :, i, j], x[:, i : i + frames, j : j + 3 * ROWS : 3][:, :, :ROWS], 1)
    y = np.maximum(y, 0)
    for n, dilation in enumerate(w["dilation"].astype(int)):
        z = _slide(y, w[f"body.{n}.a.weight"][:, 0], dilation) + w[f"body.{n}.a.bias"][:, None, None]
        z = np.maximum(_mix(z, w[f"body.{n}.b.weight"][:, :, 0, 0], w[f"body.{n}.b.bias"]), 0)
        y = y + _mix(z, w[f"body.{n}.c.weight"][:, :, 0, 0], w[f"body.{n}.c.bias"])
    return _mix(y, w["out.weight"][:, :, 0, 0], w["out.bias"])


def hear(y):
    """y: mono at RATE. Returns, 0 to 1: plucked (3 kinds x frames x ROWS), string (7 x frames x ROWS), finger (frames x ROWS)."""
    x = look(y)
    parts = []
    for a in range(0, x.shape[1], CHUNK):
        first, last = max(0, a - OVERLAP), min(x.shape[1], a + CHUNK + OVERLAP)
        part = x[:, first:last]
        near = x[0, max(0, a - 300) : a + CHUNK + 300]  # loudness is judged against the minute around it
        out = _run(np.clip((part - near.max()) / 40 + 1.2, QUIET, 2))
        parts.append(out[:, a - first : a - first + min(CHUNK, x.shape[1] - a)])
    out = np.concatenate(parts, 1)
    string = np.exp(out[3:10] - out[3:10].max(0))
    return 1 / (1 + np.exp(-out[:3])), string / string.sum(0), 1 / (1 + np.exp(-out[10]))
