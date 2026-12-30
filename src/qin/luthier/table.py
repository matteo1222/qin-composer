"""The table under the qin: an elm board that the two 雁足 shake and that gives off sound of its own."""

import numpy as np

from .shape import FEET

SURFACE = -0.034  # z of its top
X, Y, THICKNESS = (0.10, 1.38), (-0.24, 0.24), 0.024
DENSITY, ALONG, ACROSS, LOSS = 620.0, 10.5e9, 0.95e9, 0.035
PAD, PAD_LOSS = 6.0e5, 0.18  # thin hard pads under the feet, N/m
AIR_DENSITY, SOUND_SPEED = 1.204, 343.0


def modes(highest=2500):
    """(half waves along, half waves across, radians per second). The ends rest on the frame, the long edges are free."""
    a, b, mass = X[1] - X[0], Y[1] - Y[0], DENSITY * THICKNESS
    along, across = ALONG * THICKNESS**3 / 12, ACROSS * THICKNESS**3 / 12
    twist, out = 0.55 * np.sqrt(along * across), []
    for i in range(1, 30):
        for j in range(9):
            kx, ky = i * np.pi / a, {0: 0.0, 1: 0.55 * np.pi / b}.get(j, (j - 0.5) * np.pi / b)
            w = np.sqrt((along * kx**4 + 2 * twist * kx**2 * ky**2 + across * ky**4) / mass)
            if w < 2 * np.pi * highest:
                out.append((i, j, w))
    return out


def _shape(i, j, x, y):
    u, v = (np.asarray(x) - X[0]) / (X[1] - X[0]), (np.asarray(y) - Y[0]) / (Y[1] - Y[0])
    across = {0: 1.0 + 0 * v, 1: np.sqrt(3) * (1 - 2 * v)}.get(j, np.sqrt(2) * np.cos(j * np.pi * v))
    return np.sin(i * np.pi * u) * across


def respond(hz, microphones):
    """Speed at each foot (frequency, foot, foot) and pressure at each microphone (frequency, microphone, foot) per newton."""
    found = modes()
    a, b = X[1] - X[0], Y[1] - Y[0]
    x, y = np.meshgrid(X[0] + (np.arange(32) + 0.5) * a / 32, Y[0] + (np.arange(12) + 0.5) * b / 12, indexing="ij")
    x, y, patch = x.ravel(), y.ravel(), a * b / 384
    whole = np.array([_shape(i, j, x, y) for i, j, _ in found])
    feet = np.array([[_shape(i, j, *foot) for foot in FEET] for i, j, _ in found])
    w = np.array([w for *_, w in found])
    s = 2j * np.pi * hz[:, None]
    speed = s / (w**2 * (1 + 1j * LOSS) + s * s) / (DENSITY * THICKNESS * a * b / 2)
    heard = np.zeros((len(hz), len(microphones), len(FEET)), complex)
    edge = np.minimum(np.minimum(x - X[0], X[1] - x), np.minimum(y - Y[0], Y[1] - y))
    for m, ear in enumerate(microphones):
        top = np.sqrt((x - ear[0]) ** 2 + (y - ear[1]) ** 2 + (SURFACE - ear[2]) ** 2)
        under = top + 2 * edge + 0.05  # the underside pushes the other way and comes round the edge
        for start in range(0, len(hz), 1024):
            q = slice(start, start + 1024)
            k = 2 * np.pi * hz[q, None] / SOUND_SPEED
            reach = np.exp(-1j * k * (top - 1)) / top - np.exp(-1j * k * (under - 1)) / under
            field = (reach * AIR_DENSITY / (2 * np.pi) * patch) @ whole.T
            heard[q, m] = np.einsum("fm,fm,mi->fi", field * s[q], speed[q], feet)
    return np.einsum("fm,mi,mj->fij", speed, feet, feet), heard
