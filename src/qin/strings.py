"""The seven strings: materials, tension, and how each standing wave rings and fades."""

from dataclasses import dataclass

import numpy as np

LENGTH = 1.12  # metres from the bridge (岳山) to the tail (龍齦)
OPEN_HZ = (65.41, 73.42, 87.31, 98.0, 110.0, 130.81, 146.83)  # 正調: C2 D2 F2 G2 A2 C3 D3
FASTEST, MOST = 19000, 192  # Hz, and how many partials the engine has room for; the rest nobody hears

SHARP_PLACES = (0, 2, 5, 9, 14, 21, 31)  # semitones above the open string


@dataclass(frozen=True)
class StringSet:
    """Seven strings of one kind: a core, and a skin wound around it. Metres, kilograms, pascals. First number = 一弦."""

    diameter: tuple
    core: tuple
    winding: tuple  # width of one turn
    density: tuple  # core, skin
    stiffness: tuple  # core, skin
    core_bends: float  # share of the core's stiffness that resists bending; strands slide over each other
    core_stretches: float
    skin_bends: tuple  # share of the skin that resists bending
    bend_loss: tuple
    stretch_loss: tuple
    lift: tuple  # cents the wood raises each string, so a player tunes it that much lower
    sharp: tuple  # cents a stopped string is too high, by string and SHARP_PLACES: a player's ear moves the finger back


# 鋼絲尼龍弦, what most players use today. Diameters: middle of the ranges in patent CN111844323A.
# Shares and losses are fitted to seven open strings of a real qin (RafaelCaro, freesound 176266, CC BY 4.0).
STEEL = StringSet(
    diameter=(1.35e-3, 1.25e-3, 1.15e-3, 1.05e-3, 0.95e-3, 0.85e-3, 0.75e-3),
    core=(0.45e-3, 0.38e-3, 0.30e-3, 0.21e-3, 0.12e-3, 0, 0),
    winding=(0.42e-3, 0.40e-3, 0.36e-3, 0.33e-3, 0.30e-3, 0.26e-3, 0.22e-3),
    density=(7850, 1140),
    stiffness=(195e9, 4.6e9),
    core_bends=0.28,
    core_stretches=0.55,
    skin_bends=(0.2, 0.22, 0.5, 0.62, 0.75, 0.75, 0.5),
    bend_loss=(0.0055, 0.006, 0.0075, 0.0085, 0.010, 0.012, 0.013),
    stretch_loss=(2.0e-4, 2.0e-4, 2.0e-4, 1.9e-4, 1.5e-4, 1.5e-4, 1.5e-4),
    lift=(7.2, 4.2, 2.1, 1.4, 1.1, 0.3, 0.3),
    sharp=(
        (10, 10, 11, 18, 34, 63, 132),
        (8, 8, 10, 15, 27, 50, 105),
        (5, 6, 8, 12, 20, 36, 75),
        (4, 5, 6, 10, 15, 27, 56),
        (3, 4, 5, 8, 12, 20, 42),
        (2, 4, 4, 6, 9, 15, 30),
        (2, 3, 4, 6, 8, 13, 26),
    ),
)

# 絲弦: twisted silk set in glue. Diameters: the standard gauge on silkqin.com/03qobj/silk.htm.
# Density, stiffness and losses are estimates from silk fibre, not yet fitted to a recording.
SILK = StringSet(
    diameter=(1.65e-3, 1.50e-3, 1.35e-3, 1.20e-3, 1.10e-3, 1.02e-3, 0.85e-3),
    core=(0, 0, 0, 0, 0, 0, 0),
    winding=(0.30e-3, 0.30e-3, 0.28e-3, 0.26e-3, 0.45e-3, 0.42e-3, 0.38e-3),
    density=(1200, 1200),
    stiffness=(7e9, 7e9),
    core_bends=0,
    core_stretches=0,
    skin_bends=(0.15, 0.15, 0.17, 0.18, 0.25, 0.25, 0.25),
    bend_loss=(0.035, 0.035, 0.035, 0.035, 0.035, 0.035, 0.035),
    stretch_loss=(9e-4, 9e-4, 9e-4, 9e-4, 9e-4, 9e-4, 9e-4),
    lift=(4.4, 2.3, 1.3, 1.0, 0.7, 0.2, 0.2),
    sharp=(
        (0, 7, 10, 16, 29, 49, 99),
        (0, 7, 9, 14, 25, 41, 85),
        (0, 6, 7, 11, 18, 31, 64),
        (0, 5, 6, 9, 15, 25, 53),
        (0, 5, 6, 8, 13, 22, 45),
        (0, 4, 5, 7, 10, 18, 38),
        (0, 4, 4, 6, 9, 16, 32),
    ),
)

STRINGS = {"steel": STEEL, "silk": SILK}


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


def _bending(index, strings):
    d, core = strings.diameter[index], strings.core[index]
    skin = (d**4 - core**4) * strings.stiffness[1] * strings.skin_bends[index]
    return (skin + core**4 * strings.stiffness[0] * strings.core_bends) * np.pi / 64


def _mass(index, strings):
    d, core = strings.diameter[index], strings.core[index]
    return np.pi / 4 * (core**2 * strings.density[0] + (d**2 - core**2) * strings.density[1])


def stiffness(index: int, hz: float, strings: StringSet = STEEL) -> float:
    """B: partial k of the open string is sharp by the factor sqrt(1 + B k²)."""
    return _bending(index, strings) * (np.pi / LENGTH) ** 2 / (_mass(index, strings) * (2 * LENGTH * hz) ** 2)


def string(index: int, hz: float, sustain: float = 1.0, strings: StringSet = STEEL) -> String:
    """String `index` (0 = 一弦) tuned to `hz`. `sustain` 2 halves the loss inside the string."""
    d, core = strings.diameter[index], strings.core[index]
    inner, outer = core**2 * np.pi / 4, (d**2 - core**2) * np.pi / 4
    mass = _mass(index, strings)
    tension = mass * (2 * LENGTH * hz) ** 2
    bending = _bending(index, strings)
    k = np.arange(1, 400) * np.pi / LENGTH
    w = np.sqrt(tension / mass * k**2 * (1 + bending * k**2 / tension))
    kept = np.flatnonzero(w < 2 * np.pi * FASTEST)[:MOST]
    k, w = k[kept], w[kept]
    f = w / 2 / np.pi
    air = (2 * np.pi * 1.81e-5 + 2 * np.pi * d * np.sqrt(np.pi * 1.81e-5 * 1.2 * f)) / (2 * mass)
    inside = np.pi * f * (strings.stretch_loss[index] + strings.bend_loss[index] * bending * k**2 / tension) / sustain
    stretch = inner * strings.stiffness[0] * strings.core_stretches + outer * strings.stiffness[1]
    return String(d, strings.winding[index], mass, tension, stretch, k, w, air + inside)


def board_gap(x):
    """Height of an open string over the board: a finger's room at the bridge, a sheet of paper at the tail."""
    return 0.0009 + 0.0135 * (1 - np.asarray(x, float) / LENGTH) ** 1.25
