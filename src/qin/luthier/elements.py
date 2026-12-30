"""Finite elements: bricks with 27 nodes, in which movement is a parabola along every edge."""

import numpy as np
import scipy.sparse as sp

GAUSS, WEIGHT = np.array([-np.sqrt(0.6), 0, np.sqrt(0.6)]), np.array([5, 8, 5]) / 9


def _parabolas(s):
    """Three shape functions on -1..1 and their slopes."""
    return np.array([s * (s - 1) / 2, 1 - s * s, s * (s + 1) / 2]), np.array([s - 0.5, -2 * s, s + 0.5])


def _brick():
    values, slopes, weights = [], [], []
    for a, wa in zip(GAUSS, WEIGHT):
        for b, wb in zip(GAUSS, WEIGHT):
            for c, wc in zip(GAUSS, WEIGHT):
                (n1, d1), (n2, d2), (n3, d3) = _parabolas(a), _parabolas(b), _parabolas(c)
                values.append(np.einsum("i,j,k->ijk", n1, n2, n3).ravel())
                slopes.append([np.einsum("i,j,k->ijk", *f).ravel() for f in ((d1, n2, n3), (n1, d2, n3), (n1, n2, d3))])
                weights.append(wa * wb * wc)
    return np.array(values), np.array(slopes), np.array(weights)


def _tile():
    values, slopes, weights = [], [], []
    for a, wa in zip(GAUSS, WEIGHT):
        for b, wb in zip(GAUSS, WEIGHT):
            (n1, d1), (n2, d2) = _parabolas(a), _parabolas(b)
            values.append(np.outer(n1, n2).ravel())
            slopes.append([np.outer(d1, n2).ravel(), np.outer(n1, d2).ravel()])
            weights.append(wa * wb)
    return np.array(values), np.array(slopes), np.array(weights)


BRICK, BRICK_SLOPE, BRICK_WEIGHT = _brick()
TILE, TILE_SLOPE, TILE_WEIGHT = _tile()


def nodes_of(cells, size):
    """The 27 node numbers of every cell."""
    three = np.arange(3)
    a = 2 * cells[:, 0, None, None, None] + three[None, :, None, None]
    b = 2 * cells[:, 1, None, None, None] + three[None, None, :, None]
    c = 2 * cells[:, 2, None, None, None] + three[None, None, None, :]
    return ((a * size[1] + b) * size[2] + c).reshape(len(cells), 27)


def matrix(blocks, nodes, size):
    """Sparse matrix from one small matrix for every element."""
    n = nodes.shape[1]
    rows, columns = np.repeat(nodes, n, 1).ravel(), np.tile(nodes, (1, n)).ravel()
    return sp.csc_matrix((blocks.ravel(), (rows, columns)), shape=(size, size))


def directions(nodes):
    """Three unknowns (x, y, z) for every node."""
    return (nodes[:, :, None] * 3 + np.arange(3)).reshape(len(nodes), -1)


def slopes(points, nodes):
    """Volume at every Gauss point, and the slopes of the shape functions along x, y, z."""
    jacobian = np.einsum("gdn,enk->egdk", BRICK_SLOPE, points[nodes])
    slope = np.einsum("egdk,gkn->egdn", np.linalg.inv(jacobian), BRICK_SLOPE)
    return np.linalg.det(jacobian) * BRICK_WEIGHT[None], slope


def solid(points, nodes, timber, kinds):
    """Stiffness, its lossy part and mass of the wood, and what it weighs."""
    size, count = 3 * len(points), len(nodes)
    volume, g = slopes(points, nodes)
    strain = np.zeros((count, 27, 6, 81))
    x, y, z = (slice(i, None, 3) for i in range(3))
    for row, column, axis in ((0, x, 0), (1, y, 1), (2, z, 2), (3, x, 1), (3, y, 0), (4, x, 2), (4, z, 0), (5, y, 2), (5, z, 1)):
        strain[:, :, row, column] = g[:, :, axis]
    stiff, lossy, heavy = (np.zeros((count, 81, 81)) for _ in range(3))
    pairs, weight = np.einsum("gn,gm->gnm", BRICK, BRICK), 0
    for name, wood in kinds.items():
        e = np.flatnonzero(timber == name)
        elasticity = wood.elasticity()
        along, across, shear = wood.loss
        loss = np.sqrt([along, across, across, shear, shear, shear])
        for law, out in ((elasticity, stiff), (elasticity * np.outer(loss, loss), lossy)):
            stress = np.einsum("egai,ab->egbi", strain[e], law)
            out[e] = np.einsum("egbi,egbj,eg->eij", stress, strain[e], volume[e], optimize=True)
        mass = wood.density * np.einsum("eg,gnm->enm", volume[e], pairs)
        weight += wood.density * volume[e].sum()
        for d in range(3):
            heavy[np.ix_(e, np.arange(d, 81, 3), np.arange(d, 81, 3))] = mass
    unknowns = directions(nodes)
    return *(matrix(m, unknowns, size) for m in (stiff, lossy, heavy)), weight


def faces(cells, size):
    """Every outer face of a set of cells: (9 nodes with the normal pointing out, the cell on the other side)."""
    inside, out, three = {tuple(int(i) for i in c) for c in cells}, [], range(3)
    for cell in inside:
        a, b, c = (2 * i for i in cell)
        for axis in range(3):
            for side in (-1, 1):
                other = list(cell)
                other[axis] += side
                if tuple(other) in inside:
                    continue
                k = 1 + side
                corner = {
                    0: lambda j, m: (a + k, b + j, c + m),  # noqa: B023 used at once
                    1: lambda j, m: (a + m, b + k, c + j),  # noqa: B023
                    2: lambda j, m: (a + j, b + m, c + k),  # noqa: B023
                }[axis]
                at = [corner(j, m) if side > 0 else corner(m, j) for j in three for m in three]
                out.append(([(i * size[1] + j) * size[2] + m for i, j, m in at], tuple(other)))
    return out


def areas(points, tiles):
    """Area as a vector along the normal, at every Gauss point of every tile."""
    edge = np.einsum("gdn,fnk->fgdk", TILE_SLOPE, points[tiles])
    return np.cross(edge[:, :, 0], edge[:, :, 1]) * TILE_WEIGHT[None, :, None]


def skin(points, tiles, lacquer):
    """Stiffness and mass of a thin skin on some faces, and its area."""
    edge = np.einsum("gdn,fnk->fgdk", TILE_SLOPE, points[tiles])
    first, second = edge[:, :, 0], edge[:, :, 1]
    normal = np.cross(first, second)
    dA = np.linalg.norm(normal, axis=2)
    e1 = first / np.linalg.norm(first, axis=2)[..., None]
    e2 = np.cross(normal / dA[..., None], e1)
    dot = lambda p, q: np.einsum("fgk,fgk->fg", p, q)  # noqa: E731
    jacobian = np.stack([np.stack([dot(t, e1), dot(t, e2)], -1) for t in (first, second)], -2)
    slope = np.einsum("fgbd,gdn->fgbn", np.linalg.inv(jacobian), TILE_SLOPE)
    strain = np.zeros((len(tiles), 9, 3, 27))
    for k in range(3):
        strain[:, :, 0, k::3] = slope[:, :, 0] * e1[:, :, k, None]
        strain[:, :, 1, k::3] = slope[:, :, 1] * e2[:, :, k, None]
        strain[:, :, 2, k::3] = slope[:, :, 1] * e1[:, :, k, None] + slope[:, :, 0] * e2[:, :, k, None]
    nu, area = lacquer.poisson, dA * TILE_WEIGHT
    law = np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]]) * lacquer.stiffness * lacquer.thickness / (1 - nu**2)
    stiff = np.einsum("fgai,ab,fgbj,fg->fij", strain, law, strain, area, optimize=True)
    heavy = lacquer.weight * np.einsum("fg,gn,gm->fnm", area, TILE, TILE)
    mass = sp.kron(matrix(heavy, tiles, len(points)), sp.eye(3), format="csc")
    return matrix(stiff, directions(tiles), 3 * len(points)), mass, area.sum()
