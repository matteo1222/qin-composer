"""A 仲尼式 qin in numbers. Metres, kilograms, seconds. x runs from the head to the tail, y across, z up.

Outline and thicknesses follow a luthier's published plan (huain.com 2119, 大納音). Change them here to build another qin.
"""

from dataclasses import dataclass

import numpy as np

from ..strings import LENGTH

BRIDGE = 0.085  # x of the crown of the 岳山
CROWN = 0.0195  # height of the 岳山 over the face
BACK = 0.010  # thickness of the back
HOLES = [(0.455, 0.675), (0.925, 1.035)]  # 龍池 and 鳳沼, from and to
HOLE_HALF_WIDTH = 0.0125
HOLE_EDGES = [(0.40, 0.72), (0.90, 1.06)]  # where the mesh lines follow the edges of the holes
HOLLOW = (0.125, 1.150)
FEET = [(0.815, -0.045), (0.815, 0.045)]  # 雁足
PADS = [(0.03, -0.06), (0.03, 0.06)]  # soft rests under the head


def width(x):
    return np.interp(
        x,
        [0, 0.06, 0.12, 0.17, 0.24, 0.30, 0.34, 0.55, 0.74, 0.78, 1.00, 1.03, 1.12, 1.22],
        [0.170, 0.178, 0.165, 0.142, 0.150, 0.186, 0.193, 0.186, 0.172, 0.158, 0.154, 0.156, 0.146, 0.135],
    )


def height(x):
    """Outer height on the middle line, back included."""
    return np.interp(x, [0, 0.10, 0.30, 0.60, 1.0, 1.22], [0.0385, 0.0455, 0.050, 0.049, 0.046, 0.043])


def fall(x):
    """How much lower the arched face is at its edges."""
    return np.interp(x, [0, 0.1, 0.3, 1.0, 1.22], [0.010, 0.013, 0.015, 0.014, 0.011])


def face(x, v):
    """Thickness of the face; v runs from -1 to 1 across it."""
    middle = np.interp(
        x,
        [0, 0.10, 0.12, 0.17, 0.24, 0.33, 0.36, 0.42, 0.60, 0.66, 0.74, 0.88, 0.90, 0.94, 1.03, 1.06, 1.10, 1.22],
        [
            0.026,
            0.026,
            0.018,
            0.017,
            0.018,
            0.019,
            0.022,
            0.031,
            0.031,
            0.022,
            0.018,
            0.018,
            0.020,
            0.027,
            0.027,
            0.020,
            0.016,
            0.018,
        ],
    )
    edge = np.interp(x, [0, 0.10, 0.2, 0.3, 1.1, 1.22], [0.022, 0.022, 0.013, 0.0125, 0.0122, 0.016])
    return middle + (edge - middle) * np.clip((abs(v) - 0.35) / 0.45, 0, 1) ** 1.2


@dataclass(frozen=True)
class Timber:
    """Directions: along the grain, across it, through the board."""

    density: float
    stiffness: tuple  # Pa: along, across, through
    shear: tuple  # Pa: along-across, along-through, across-through
    loss: tuple  # along, across, in shear

    def elasticity(self):
        """Stress from strain, in the order xx yy zz xy xz yz."""
        along, across, through = self.stiffness
        s = np.zeros((6, 6))
        s[0, 0], s[1, 1], s[2, 2] = 1 / along, 1 / across, 1 / through
        s[0, 1] = s[1, 0] = -0.45 / along
        s[0, 2] = s[2, 0] = -0.37 / along
        s[1, 2] = s[2, 1] = -0.42 * 0.6 / max(across, through)
        s[3, 3], s[4, 4], s[5, 5] = (1 / g for g in self.shear)
        return np.linalg.inv(s)


TIMBER = {
    "tung": Timber(275, (5.6e9, 0.42e9, 0.62e9), (0.40e9, 0.50e9, 0.055e9), (0.0062, 0.019, 0.017)),  # the face
    "catalpa": Timber(420, (8.2e9, 0.72e9, 1.0e9), (0.62e9, 0.78e9, 0.11e9), (0.0070, 0.020, 0.018)),  # the back
    "rosewood": Timber(850, (12e9, 1.6e9, 2.2e9), (1.0e9, 1.3e9, 0.4e9), (0.006, 0.016, 0.015)),  # the 岳山
}


@dataclass(frozen=True)
class Lacquer:
    """Raw lacquer with deer-horn ash (鹿角霜): a hard skin over the whole outside. Without it the qin sounds like a box."""

    stiffness: float = 8.0e9
    thickness: float = 0.0012
    loss: float = 0.07
    weight: float = 1.90  # per square metre
    poisson: float = 0.3


@dataclass
class Mesh:
    points: np.ndarray  # nodes x 3, nodes laid out as a block of `size`
    size: tuple
    wood: np.ndarray  # cells x 3 (index along x, y, z)
    timber: np.ndarray  # name for every wood cell
    air: np.ndarray  # cells x 3


def _with_middles(edges):
    out = np.zeros(2 * len(edges) - 1)
    out[::2], out[1::2] = edges, (edges[1:] + edges[:-1]) / 2
    return out


def mesh():
    """Bricks with 27 nodes in four layers: back, walls and air, face, 岳山."""
    along = [*np.linspace(0, 0.0805, 5), 0.0895, 0.107, HOLLOW[0]]
    for mark in (*HOLES[0], *HOLES[1], HOLLOW[1], 1.205, 1.22):
        step = 0.015 if mark == 1.22 else 0.0185
        along += list(np.linspace(along[-1], mark, max(1, round((mark - along[-1]) / step)) + 1)[1:])
    along = np.array(along)
    across = np.array([-1, -0.87, -0.62, -0.38, -0.15, 0.15, 0.38, 0.62, 0.87, 1])

    xs, vs = _with_middles(along), _with_middles(across)
    points = np.zeros((len(xs), len(vs), 9, 3))
    for i, x in enumerate(xs):
        by_hole = any(a < x < b for a, b in HOLE_EDGES)
        for j, v in enumerate(vs):
            y = v * width(x) / 2
            if abs(abs(v) - 0.15) < 1e-9 and by_hole:
                y = np.sign(v) * HOLE_HALF_WIDTH
            outer = height(x) - fall(x) * v * v
            inner = max(outer - face(x, v), BACK + 0.004)
            crown = height(x) + CROWN
            z = [0, BACK / 2, BACK, (BACK + inner) / 2, inner, (inner + outer) / 2, outer, (outer + crown) / 2, crown]
            points[i, j, :, 0], points[i, j, :, 1], points[i, j, :, 2] = x, y, z

    wood, timber, air = [], [], []
    last = len(across) - 2
    for a, x in enumerate((along[:-1] + along[1:]) / 2):
        for b in range(last + 1):
            if not (b == last // 2 and any(p < x < q for p, q in HOLES)):
                wood.append((a, b, 0))
                timber.append("catalpa")
            if HOLLOW[0] < x < HOLLOW[1] and 0 < b < last:
                air.append((a, b, 1))
            else:
                wood.append((a, b, 1))
                timber.append("tung")
            wood.append((a, b, 2))
            timber.append("tung")
            if abs(x - BRIDGE) < 0.004:
                wood.append((a, b, 3))
                timber.append("rosewood")
    return Mesh(points.reshape(-1, 3), points.shape[:3], np.array(wood), np.array(timber), np.array(air))


def string_ends():
    """Where the seven strings leave the 岳山 and reach the 龍齦: x, y at the bridge, x, y at the nut."""
    return BRIDGE, np.linspace(0.057, -0.057, 7), BRIDGE + LENGTH, np.linspace(0.030, -0.030, 7)
