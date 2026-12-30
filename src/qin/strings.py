"""The seven strings: materials, tension, and how each standing wave rings and fades."""

from dataclasses import dataclass

import numpy as np

LENGTH = 1.12  # metres from the bridge (岳山) to the tail (龍齦)
OPEN_HZ = (65.41, 73.42, 87.31, 98.0, 110.0, 130.81, 146.83)  # 正調: C2 D2 F2 G2 A2 C3 D3
FASTEST, MOST = 19000, 192  # Hz, and how many partials the engine has room for; the rest nobody hears

STEEL_DENSITY, NYLON_DENSITY = 7850.0, 1140.0
STEEL_E, NYLON_E = 195e9, 4.6e9

# Diameters: middle of the ranges in patent CN111844323A. A steel rope inside, nylon wound around it.
DIAMETER = np.array([1.35, 1.25, 1.15, 1.05, 0.95, 0.85, 0.75]) * 1e-3
CORE = np.array([0.45, 0.38, 0.30, 0.21, 0.12, 0.0, 0.0]) * 1e-3
WINDING = np.array([0.42, 0.40, 0.36, 0.33, 0.30, 0.26, 0.22]) * 1e-3  # width of one turn

# Fitted to seven open strings of a real qin (RafaelCaro, freesound 176266, CC BY 4.0):
SOFT_WINDING = np.array([0.2, 0.22, 0.5, 0.62, 0.75, 0.75, 0.5])  # share of the nylon that resists bending
BEND_LOSS = np.array([0.011, 0.012, 0.015, 0.017, 0.020, 0.024, 0.026])
STRETCH_LOSS = np.array([4.0, 4.0, 4.0, 3.8, 3.0, 3.0, 3.0]) * 1e-4


@dataclass(frozen=True)
class String:
    diameter: float
    winding: float
    mass: float  # kg per metre
    tension: float  # N
    stretch: float  # N per unit of strain
    k: np.ndarray  # wave numbers
    w: np.ndarray  # angular frequencies
    loss: np.ndarray  # 1/s


def string(index: int, hz: float, sustain: float = 1.0) -> String:
    """String `index` (0 = 一弦) tuned to `hz`. `sustain` 2 halves the loss inside the string."""
    d, core = DIAMETER[index], CORE[index]
    steel, nylon = core**2 * np.pi / 4, (d**2 - core**2) * np.pi / 4
    mass = steel * STEEL_DENSITY + nylon * NYLON_DENSITY
    tension = mass * (2 * LENGTH * hz) ** 2
    bending = (d**4 - core**4) * NYLON_E * SOFT_WINDING[index] + core**4 * STEEL_E * 0.28
    bending *= np.pi / 64
    k = np.arange(1, 400) * np.pi / LENGTH
    w = np.sqrt(tension / mass * k**2 * (1 + bending * k**2 / tension))
    kept = np.flatnonzero(w < 2 * np.pi * FASTEST)[:MOST]
    k, w = k[kept], w[kept]
    f = w / 2 / np.pi
    air = (2 * np.pi * 1.81e-5 + 2 * np.pi * d * np.sqrt(np.pi * 1.81e-5 * 1.2 * f)) / (2 * mass)
    inside = np.pi * f * (STRETCH_LOSS[index] + BEND_LOSS[index] * bending * k**2 / tension) / sustain
    stretch = steel * STEEL_E * 0.55 + nylon * NYLON_E
    return String(d, WINDING[index], mass, tension, stretch, k, w, air + inside)


def board_gap(x):
    """Height of an open string over the board: a finger's room at the bridge, a sheet of paper at the tail."""
    return 0.0009 + 0.0135 * (1 - np.asarray(x, float) / LENGTH) ** 1.25
