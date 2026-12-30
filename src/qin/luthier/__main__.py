"""Command line of the luthier."""

import argparse

from ..instrument import DATA
from .build import build

parser = argparse.ArgumentParser(prog="python -m qin.luthier", description="Compute a qin from its dimensions and materials.")
parser.add_argument("-o", "--output", default=str(DATA), help="where to write (default: the qin that `qin render` plays)")
parser.add_argument("--ring", type=float, default=1.0, help="how freely wood and air ring; 2 halves their losses (default 1)")
parser.add_argument("--modes", type=int, default=900, help="modes of the wood (default 900, up to about 9 kHz)")
args = parser.parse_args()
build(args.output, args.ring, args.modes)
