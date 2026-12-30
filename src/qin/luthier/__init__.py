"""Builds a qin from its dimensions and materials: data/instrument.npz comes from here and from nowhere else.

    shape      dimensions, wood, lacquer -> a mesh
    elements   finite elements: a mesh -> stiffness, mass, loss
    modes      the ways the wood and the enclosed air like to move
    radiation  how those movements push the air of the room, up to two microphones
    table      the board the qin stands on
    build      puts them together into what the player needs

Rebuild with `python -m qin.luthier` (about 15 minutes, 6 GB of memory).
"""
