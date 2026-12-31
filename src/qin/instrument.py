"""The wooden body: what the strings feel at their ends and what two microphones hear.

`data/instrument.npz` is computed by `python -m qin.luthier` from dimensions and material constants.
"""

from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np
import scipy.fft

from .engine import RIM_SHAPES, Engine
from .strings import LENGTH, OPEN_HZ, STEEL, string

DATA = Path(__file__).with_name("data") / "instrument.npz"
SETTLE = 2000  # samples by which the response is delayed so that nothing falls before time zero
COMMON_MOVES = 12  # movements of bridge and tail kept out of 35; the rest hold 1e-5 of the energy


class Wood:
    """Modes of wood and enclosed air, turned into first-order modes that the engine can rotate."""

    def __init__(self, path=DATA):
        with np.load(path) as z:
            self.w, self.loss, air_w, air_loss, coupling = (
                z[k].astype(float) for k in ("w", "loss", "air_w", "air_loss", "coupling")
            )
            ends, board = z["ends"].astype(float), z["board"].astype(float)
            self.mix = z["mix"]
            self.response = z["response"].astype(np.float32) * z["response_scale"][:, :, None]
        self.ends = ends
        n = self.coupled = coupling.shape[0]
        total = n + coupling.shape[1]

        move = np.zeros((2 * total, 2 * total))
        move[:total, total:] = np.eye(total)
        move[total:, :total] = -np.diag(np.r_[self.w[:n], air_w] ** 2)
        damp = np.diag(np.r_[2 * self.loss[:n], 2 * air_loss])
        damp[:n, n:] += coupling
        damp[n:, :n] -= coupling.T
        move[total:, total:] = -damp
        rate, right = np.linalg.eig(move)
        left = np.linalg.inv(right)
        pairs, real = np.flatnonzero(rate.imag > 1e-6), np.flatnonzero(abs(rate.imag) <= 1e-6)
        pick = np.r_[pairs, real]
        self.rate = rate[pick]
        read = right[:n, pick] * np.r_[np.full(len(pairs), 2.0), np.ones(len(real))]
        write = left[pick, total : total + n].T
        self.shape_out, self.flow_out = read, right[n:total, pick] * (read[0] / right[0, pick])  # for pictures: tools/film.py

        u, _, _ = np.linalg.svd(ends[:, :n] / np.sqrt(self.w[:n]), full_matrices=False)
        self.rim = np.zeros((len(ends), RIM_SHAPES))
        self.rim[:, :COMMON_MOVES] = u[:, :COMMON_MOVES]
        shapes = self.rim.T @ ends[:, :n]
        self.rim_out, self.rim_in = shapes @ read, shapes @ write
        self.board_out, self.board_in = board @ read, board @ write

    def pull(self, i, plane, s):
        """How the many stiff high modes of the wood bend and damp each partial of string `i`: its complex rate."""
        n = self.coupled
        w, loss = self.w[n:], self.loss[n:]
        ends = self.ends[[3 * i + plane, 21 + 2 * i + plane], n:]
        gain = 2 * s.tension**2 * s.k**2 / (s.mass * LENGTH)
        rate = -s.loss + 1j * np.sqrt(s.w**2 - s.loss**2)
        for _ in range(3):
            give = ((ends**2)[:, None] / (w**2 + 2 * loss * rate[:, None] + rate[:, None] ** 2)).sum((0, 2))
            rate = -s.loss + 1j * np.sqrt(s.w**2 - gain * give - s.loss**2 + 0j)
        return rate

    @cached_property
    def spectra(self):
        size = scipy.fft.next_fast_len(1 << 17, True)
        return size, scipy.fft.rfft(self.response, size, axis=2)

    def radiate(self, forces):
        """Forces on the wood (samples x CHANNELS) to pressure at the two microphones (samples x 2)."""
        size, spectra = self.spectra
        step = size - self.response.shape[2] + 1
        forces = np.concatenate([forces, np.repeat(forces[-1:], SETTLE, 0)])
        out = np.zeros((len(forces) + size, 2), np.float32)
        for a in range(0, len(forces), step):
            block = scipy.fft.rfft(forces[a : a + step], size, axis=0)
            for m in range(2):
                out[a : a + size, m] += scipy.fft.irfft(np.einsum("fc,cf->f", block, spectra[m]), size)
        return out[SETTLE : len(forces)]


@lru_cache(maxsize=2)
def wood(path=DATA):
    return Wood(path)


@lru_cache(maxsize=4)
def instrument(open_hz=OPEN_HZ, sustain=1.0, strings=STEEL, path=DATA):
    """The qin strung and tuned: an Engine."""
    tuned = [hz / 2 ** (cents / 1200) for hz, cents in zip(open_hz, strings.lift)]
    return Engine(wood(path), [string(i, hz, sustain, strings) for i, hz in enumerate(tuned)])
