"""How the moving wood and the breathing holes push the air of the room: simple sources just inside the surface, and their
mirror images in the table."""

import numpy as np

from . import elements as el
from .modes import AIR_DENSITY, NECK, SOUND_SPEED
from .table import SURFACE

MICROPHONES = np.array([[0.36, 0.22, 0.42], [0.80, 0.22, 0.42]])  # 40 cm above the strings, on the player's side
FREQUENCIES = np.r_[np.geomspace(40, 1000, 34), np.arange(1060, 4000, 70), np.arange(4000, 12001, 200)]


def _half_sphere(count=160):
    i = np.arange(count) + 0.5
    z, turn = i / count, np.pi * (1 + 5**0.5) * i
    return np.c_[np.sqrt(1 - z**2) * np.cos(turn), np.sqrt(1 - z**2) * np.sin(turn), z]


def _patches(m):
    """Centre, normal, area and outward velocity (per mode of wood, then of air) of every tile of the surface."""
    tiles, count = np.r_[m.outside, m.holes], len(m.outside)
    vector = el.areas(m.points, tiles)
    size = np.linalg.norm(vector, axis=2)
    whole = vector.sum(1)
    area = np.linalg.norm(whole, axis=1)
    normal = whole / area[:, None]
    normal[count:] = [0, 0, -1]  # holes breathe downwards
    share = np.einsum("fg,gn->fn", size / size.sum(1)[:, None], el.TILE)
    centre = np.einsum("fn,fnk->fk", share, m.points[tiles])
    wood = np.einsum("fn,fndm,fd->fm", share, m.move[tiles], normal, optimize=True)
    wood[count:] = 0
    air = np.zeros((len(tiles), m.pressure.shape[1]))
    air[count:] = np.einsum("fn,fnm->fm", share[count:], m.pressure[m.holes]) / (AIR_DENSITY * NECK)
    return centre, normal, area, np.c_[wood, air]


def solve(m, frequencies=FREQUENCIES):
    """Pressure at the microphones (frequency, microphone, mode) and power sent into the room (frequency, mode) per unit
    velocity. The first metre of delay is left out."""
    centre, normal, area, velocity = _patches(m)
    source = centre - normal * np.minimum(0.013, 0.6 * np.sqrt(area))[:, None]
    sources = (source, source * [1, 1, -1] + [0, 0, 2 * SURFACE])
    far, velocity = _half_sphere(), velocity.astype(np.complex64)
    pressure, power = [], []
    for hz in frequencies:
        w, k = 2 * np.pi * hz, 2 * np.pi * hz / SOUND_SPEED
        push = 0
        for s in sources:
            r = centre[:, None] - s[None]
            d = np.linalg.norm(r, axis=2)
            push = push + (1j * k + 1 / d) * np.exp(-1j * k * d) / (4 * np.pi * d) * np.einsum("ijk,ik->ij", r, normal) / d
        strength = np.linalg.solve((push / (1j * w * AIR_DENSITY)).astype(np.complex64), velocity)
        leaving = sum(np.exp(1j * k * (far @ s.T)) for s in sources).astype(np.complex64) @ strength
        power.append((np.abs(leaving) ** 2).mean(0) * 2 * np.pi / (AIR_DENSITY * SOUND_SPEED * (4 * np.pi) ** 2))
        heard = []
        for ear in MICROPHONES:
            d = [np.linalg.norm(ear - s, axis=1) for s in sources]
            heard.append(sum(np.exp(-1j * k * (x - 1)) / (4 * np.pi * x) for x in d).astype(np.complex64) @ strength)
        pressure.append(heard)
    return np.array(pressure), np.array(power)
