"""The ways the wood likes to move, the ways the enclosed air likes to move, and how they push each other."""

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import eigsh

from . import elements as el
from . import shape

AIR_DENSITY, SOUND_SPEED = 1.204, 343.0
NECK = shape.BACK + 0.024  # the air in a sound hole moves like a plug: thickness of the back and a little on both sides


@dataclass
class Modes:
    points: np.ndarray
    size: tuple
    used: np.ndarray  # nodes that belong to wood
    hz: np.ndarray
    loss: np.ndarray  # share of the energy lost per radian
    move: np.ndarray  # nodes x 3 x modes, unit modal mass
    air_hz: np.ndarray
    pressure: np.ndarray  # nodes x air modes
    coupling: np.ndarray  # modes x air modes
    outside: np.ndarray  # tiles of the outer surface
    holes: np.ndarray  # tiles that cover 龍池 and 鳳沼
    weight: float


def _lowest(stiff, heavy, nodes, count, near_hz):
    values, shapes = eigsh(stiff[nodes][:, nodes], count, heavy[nodes][:, nodes], sigma=(2 * np.pi * near_hz) ** 2, which="LM")
    order = np.argsort(values)
    return values[order], shapes[:, order]


def nearest(points, used, x, y, z=0.0):
    return int(used[np.argmin(((points[used] - [x, y, z]) ** 2).sum(1))])


def solve(mesh, count=900, lacquer=shape.Lacquer()):  # noqa: B008 frozen
    points, n = mesh.points, len(mesh.points)
    wood, air = el.nodes_of(mesh.wood, mesh.size), el.nodes_of(mesh.air, mesh.size)
    air_cells, wood_cells = ({tuple(int(i) for i in c) for c in cells} for cells in (mesh.air, mesh.wood))
    surface = el.faces(mesh.wood, mesh.size)
    inside = np.array([tile for tile, other in surface if other in air_cells])
    outside = np.array([tile for tile, other in surface if other not in air_cells])

    stiff, lossy, heavy, weight = el.solid(points, wood, mesh.timber, shape.TIMBER)
    hard, extra, area = el.skin(points, outside, lacquer)
    stiff, lossy, heavy = stiff + hard, lossy + hard * lacquer.loss, heavy + extra
    used = np.unique(wood)
    rest = np.zeros(3 * n)  # the feet and pads give a little and swallow a lot
    for x, y in (*shape.FEET, *shape.PADS):
        i = nearest(points, used, x, y)
        rest[3 * i : 3 * i + 3] += [8e3, 8e3, 2.2e4]
    stiff, lossy = stiff + sp.diags(rest, format="csc"), lossy + sp.diags(rest * 0.35, format="csc")

    unknowns = (used[:, None] * 3 + np.arange(3)).ravel()
    squared, shapes = _lowest(stiff, heavy, unknowns, count, 20)
    loss = np.einsum("ij,ij->j", shapes, lossy[unknowns][:, unknowns] @ shapes) / squared
    move = np.zeros((3 * n, count))
    move[unknowns] = shapes
    move = move.reshape(n, 3, count)

    # the air: stiff walls, and holes in which a plug of air swings
    volume, slope = el.slopes(points, air)
    springy = np.einsum("eg,gn,gm->enm", volume, el.BRICK, el.BRICK, optimize=True) / (AIR_DENSITY * SOUND_SPEED**2)
    flowing = np.einsum("egdn,egdm,eg->enm", slope, slope, volume, optimize=True) / AIR_DENSITY
    below = [(tile, other) for tile, other in el.faces(mesh.air, mesh.size) if other[2] == 0]
    holes = np.array([tile for tile, other in below if other not in wood_cells])
    open_area = np.linalg.norm(el.areas(points, holes), axis=2)
    plug = np.einsum("fg,gn,gm->fnm", open_area, el.TILE, el.TILE) / (AIR_DENSITY * NECK)
    flow = el.matrix(flowing, air, n) + el.matrix(plug, holes, n)
    inner = np.unique(air)
    air_squared, air_shapes = _lowest(flow, el.matrix(springy, air, n), inner, max(12, count // 5), 30)
    pressure = np.zeros((n, air_shapes.shape[1]))
    pressure[inner] = air_shapes

    normal = el.areas(points, inside)
    push = np.einsum("gn,fnm->fgm", el.TILE, pressure[inside])
    give = np.einsum("gn,fndm->fgdm", el.TILE, move[inside])
    coupling = np.einsum("fgd,fgdm,fgk->mk", normal, give, push, optimize=True)
    return Modes(
        points=points,
        size=mesh.size,
        used=used,
        hz=np.sqrt(np.abs(squared)) / 2 / np.pi,
        loss=loss,
        move=move.astype(np.float32),
        air_hz=np.sqrt(np.abs(air_squared)) / 2 / np.pi,
        pressure=pressure.astype(np.float32),
        coupling=coupling,
        outside=outside,
        holes=holes,
        weight=weight + lacquer.weight * area,
    )
