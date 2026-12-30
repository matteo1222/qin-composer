"""Everything together: what the strings feel (mode shapes under them) and what the microphones hear (a response for every
place where a string or a finger touches the wood)."""

from itertools import pairwise

import numpy as np

from ..engine import BOARD_POINTS, CHANNELS, RATE
from ..strings import LENGTH
from . import modes, radiation, shape, table

COUPLED = 2600  # Hz: below this, wood and air are solved together
HIGHEST = 14000  # Hz of the response
BLOCK = 1 << 17
TAPS, FADE, ADVANCE = 66150, 8000, 2000  # length of the response, its fade at the end, room for what arrives early


def under_strings(m):
    """Mode shapes at the bridge (string by string: up, across, along), at the nut (up, across), and along the board."""
    points = m.points.reshape(*m.size, 3)
    move = m.move.reshape(*m.size, 3, -1)
    along = points[:, 0, 0, 0]

    def at(x, y, layer, axis):
        i = int(np.clip(np.searchsorted(along, x) - 1, 0, m.size[0] - 2))
        a, total = (x - along[i]) / (along[i + 1] - along[i]), 0
        for row, part in ((i, 1 - a), (i + 1, a)):
            ys = points[row, :, layer, 1]
            j = int(np.clip(np.searchsorted(ys, y) - 1, 0, m.size[1] - 2))
            b = (y - ys[j]) / (ys[j + 1] - ys[j])
            total = total + part * ((1 - b) * move[row, j, layer, axis] + b * move[row, j + 1, layer, axis])
        return total

    crown, face = 8, 6  # layers of the mesh
    bridge, ys, nut, nut_ys = shape.string_ends()
    ends = [at(bridge, y, crown, axis) for y in ys for axis in (2, 1, 0)] + [
        at(nut, y, face, axis) for y in nut_ys for axis in (2, 1)
    ]
    places = np.arange(BOARD_POINTS) / (BOARD_POINTS - 1)
    board = [
        [at(shape.BRIDGE + np.clip(p * LENGTH, 0.012, LENGTH - 0.002), y + (z - y) * p, face, 2) for p in places]
        for y, z in zip(ys, nut_ys)
    ]
    return np.array(ends), np.array(board)


def losses(m, power, ring):
    """Decay per second of every mode of wood and of air: inside the material, through the walls, and as sound."""
    count, w, air_w = len(m.hz), 2 * np.pi * m.hz, 2 * np.pi * m.air_hz
    sound = np.array([np.interp(hz, radiation.FREQUENCIES, power[:, i]) for i, hz in enumerate(np.r_[m.hz, m.air_hz])])
    return (m.loss / ring + sound[:count] / w) * w / 2, 0.5 * (sound[count:] / air_w**2 + air_w / (6 * ring))


def responses(m, inputs, pressure, w, loss, air_w, air_loss, n, a):
    """Pressure at the microphones per newton on each input. `n` modes of wood and `a` of air are coupled."""
    total, count = n + a, len(w)
    z = np.zeros((2 * total, 2 * total))
    z[:total, total:] = np.eye(total)
    z[total:, :total] = -np.diag(np.r_[w[:n], air_w[:a]] ** 2)
    damp = np.diag(np.r_[2 * loss[:n], 2 * air_loss[:a]])
    damp[:n, n:] += m.coupling[:n, :a]
    damp[n:, :n] -= m.coupling[:n, :a].T
    z[total:, total:] = -damp
    rate, right = np.linalg.eig(z)
    push = np.linalg.inv(right)[:, total : total + n] @ inputs[:, :n].T
    flow = np.concatenate([right[total : total + n], right[n:total]])  # speed of the wood; flow in the holes
    feet = inputs[-len(shape.FEET) :]
    speed = np.concatenate([feet[:, :n], np.zeros((len(feet), a))], 1) @ np.concatenate(
        [right[total : total + n], np.zeros((a, 2 * total))]
    )

    hz = np.fft.rfftfreq(BLOCK, 1 / RATE)
    heard = np.zeros((2, len(inputs), len(hz)), np.complex64)
    foot = np.zeros((len(feet), len(inputs), len(hz)), np.complex64)
    grid = radiation.FREQUENCIES
    for start in range(0, int(np.sum(hz < HIGHEST)), 512):
        f = hz[start : start + 512]
        s = 2j * np.pi * f[:, None]
        i = np.clip(np.searchsorted(grid, f) - 1, 0, len(grid) - 2)
        u = np.clip((f - grid[i]) / (grid[i + 1] - grid[i]), 0, 1)[:, None, None]
        field = pressure[i] * (1 - u) + pressure[i + 1] * u
        low = 1 / (s - rate[None])
        high = s / (w[None, n:] ** 2 + 2 * loss[None, n:] * s + s**2)
        from_low = np.concatenate([field[:, :, :n], field[:, :, count : count + a]], 2) @ flow.astype(np.complex64)
        ear = np.einsum("fme,fe,ei->fmi", from_low, low, push, optimize=True)
        ear += np.einsum("fme,fe,ie->fmi", field[:, :, n:count], high, inputs[:, n:], optimize=True)
        move = np.einsum("ke,fe,ei->fki", speed, low, push, optimize=True)
        move += np.einsum("ke,fe,ie->fki", feet[:, n:], high, inputs[:, n:], optimize=True)
        heard[:, :, start : start + 512], foot[:, :, start : start + 512] = ear.transpose(1, 2, 0), move.transpose(1, 2, 0)
    heard[:, :, hz >= HIGHEST] = 0
    return hz, heard, foot


def stand_on_table(hz, heard, foot):
    """The feet push the table and the table pushes back. Returns the response without the feet as inputs."""
    k = np.flatnonzero((hz > 20) & (hz < 2400))
    strings = heard.shape[1] - len(shape.FEET)
    give, sound = table.respond(hz[k], radiation.MICROPHONES)
    own = foot[:, strings:][:, :, k].transpose(2, 0, 1)
    pad = (2j * np.pi * hz[k] / (table.PAD * (1 + 1j * table.PAD_LOSS)))[:, None, None] * np.eye(len(shape.FEET))
    force = np.linalg.solve(own + give + pad, foot[:, :strings][:, :, k].transpose(2, 0, 1))
    change = (sound - heard[:, strings:][:, :, k].transpose(2, 0, 1)) @ force
    heard = heard[:, :strings]
    heard[:, :, k] += (change * np.clip((2400 - hz[k]) / 400, 0, 1)[:, None, None]).transpose(1, 2, 0)
    return heard


def tame(hz, heard):
    """Above 6 kHz the tiles are too coarse for the wavelength: keep the detail, but no more energy than at 4 to 6 kHz.
    Below the lowest string there is nothing to hear."""
    energy, edges = np.abs(heard) ** 2, np.geomspace(6000, HIGHEST, 9)
    limit = energy[:, :, (hz > 4000) & (hz < 6000)].mean(2)
    for a, b in pairwise(edges):
        k = np.flatnonzero((hz >= a) & (hz < b))
        heard[:, :, k] *= np.minimum(1, np.sqrt(limit / np.maximum(energy[:, :, k].mean(2), 1e-30)))[:, :, None]
    x = (hz / 48) ** 6
    return heard * (x / (1 + x)).astype(np.float32)


def compress(hz, heard):
    """84 places touch the wood, but the microphones cannot tell most of them apart: 16 mixtures say it all."""
    weighted = (heard / np.maximum(hz, 60)).transpose(1, 0, 2).reshape(heard.shape[1], -1)
    mix = np.linalg.eigh((weighted @ weighted.conj().T).real)[1][:, ::-1][:, :CHANNELS].astype(np.float32)
    response = np.fft.irfft(np.einsum("ir,mif->mrf", mix, heard), axis=2)
    response = np.roll(response, ADVANCE, axis=2)[:, :, :TAPS] * np.minimum(1, np.arange(TAPS)[::-1] / FADE)
    scale = np.abs(response).max(2)
    return mix, (response / scale[:, :, None]).astype(np.float16), scale.astype(np.float32)


def build(path, ring=1.0, count=900, say=print):
    """Computes a qin and writes it to `path`. `ring` 2 halves the losses in wood and air."""
    m = modes.solve(shape.mesh(), count)
    say(f"{count} modes of wood up to {m.hz[-1]:.0f} Hz; the qin weighs {m.weight:.2f} kg")
    pressure, power = radiation.solve(m)
    say("sound field done")
    ends, board = under_strings(m)
    loss, air_loss = losses(m, power, ring)
    n, a = int(np.sum(m.hz < COUPLED)), int(np.sum(m.air_hz < COUPLED))
    feet = np.array([m.move[modes.nearest(m.points, m.used, x, y), 2] for x, y in shape.FEET])
    inputs = np.concatenate([ends, board[3][::2], feet])  # the board line under string 4 stands for all seven
    w, air_w = 2 * np.pi * m.hz, 2 * np.pi * m.air_hz
    hz, heard, foot = responses(m, inputs, pressure, w, loss, air_w, air_loss, n, a)
    mix, response, scale = compress(hz, tame(hz, stand_on_table(hz, heard, foot)))
    np.savez_compressed(
        path, w=w, loss=loss, air_w=air_w[:a], air_loss=air_loss[:a], coupling=m.coupling[:n, :a],
        ends=ends.astype(np.float32), board=board[:, :, :n].astype(np.float32),
        mix=mix, response=response, response_scale=scale,
    )  # fmt: skip
    say(f"wrote {path}")
