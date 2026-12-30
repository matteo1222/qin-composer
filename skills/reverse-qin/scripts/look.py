"""A picture of a recording with its score on top, as an expert would see it in Sonic Visualiser.

    python look.py take.mp3 take.qin --from 0:10 --to 0:20 -o look.png     # the score is optional

Needs: pip install librosa matplotlib soundfile, and qin (this repository). Look at 5 to 12 seconds at a time.
Upper picture: every semitone over time. A pluck is a sharp left edge on a ladder of partials; a slide bends the whole
ladder; a harmonic has few rungs and no slide; the lines are what the score says. Lower picture: how much new sound starts.
"""

import argparse

import librosa
import librosa.display
import matplotlib as mpl
import numpy as np

mpl.use("Agg")
import matplotlib.pyplot as plt

from qin import sound
from qin.compare import _offset
from qin.hands import _path
from qin.performance import read
from qin.score import note_name

STRINGS = "一二三四五六七"


def seconds(text):
    return sum(float(x) * 60**i for i, x in enumerate(reversed(text.split(":"))))


parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("recording")
parser.add_argument("score", nargs="?")
parser.add_argument("--from", dest="start", type=seconds, default=0.0)
parser.add_argument("--to", dest="end", type=seconds)
parser.add_argument("--begins", type=seconds, help="second of the recording where the score's first beat falls (default: found)")
parser.add_argument("-o", "--output", default="look.png")
args = parser.parse_args()

y, rate = sound.load(args.recording)
y = librosa.resample(y.mean(1), orig_sr=rate, target_sr=22050)
end = min(args.end or args.start + 10, len(y) / 22050)
onsets = librosa.onset.onset_strength(y=y, sr=22050, hop_length=128)
piece = y[int(args.start * 22050) : int(end * 22050)]
levels = librosa.amplitude_to_db(
    abs(librosa.cqt(piece, sr=22050, hop_length=128, fmin=librosa.note_to_hz("B1"), n_bins=5 * 36, bins_per_octave=36)),
    ref=np.max,
)
figure, (top, low) = plt.subplots(2, 1, figsize=(16, 10), height_ratios=[6, 1], sharex=True)
times = args.start + np.arange(levels.shape[1]) * 128 / 22050
top.pcolormesh(times, 35 + np.arange(5 * 36) / 3, levels, vmin=-60, vmax=0, cmap="magma", shading="nearest")
top.set_yticks(range(36, 95, 2), [note_name(m) for m in range(36, 95, 2)], fontsize=8)
top.set_ylim(35, 94)
top.grid(alpha=0.15)
if args.score:
    played = read(open(args.score, encoding="utf-8").read())  # noqa: SIM115
    notes = [n for n in played.notes if n.stroke]
    found = librosa.onset.onset_detect(onset_envelope=onsets, sr=22050, hop_length=128, units="time")
    shift = args.begins if args.begins is not None else _offset(np.array([n.time for n in notes]), found)
    for n in notes:
        t = n.time + shift
        if args.start <= t < end:
            path = played.open_strings[n.string] + _path(n, min(n.seconds, end - t)) if n.kind == "stopped" else [n.pitch] * 2
            colour = {"open": "#7fd4ff", "stopped": "#8dff8d", "harmonic": "#ffffff"}[n.kind]
            top.plot(np.linspace(t, min(t + n.seconds, end), len(path)), path, color=colour, lw=1.4)
            top.plot([t, t], [n.pitch - 0.8, n.pitch + 0.8], color=colour, lw=2.5)
            top.text(t, n.pitch + 1, f"{n.string + 1}", color=colour, fontsize=9)
            low.axvline(t, color="#2a9d2a", lw=1)
    top.set_title(
        f"score starts at {shift:.2f} s. Blue: open, green: stopped, white: harmonic; the number is the string", fontsize=10
    )
low.plot(np.arange(len(onsets)) * 128 / 22050, onsets, color="black", lw=0.8)
low.set_xlim(args.start, end)
low.set_ylabel("new sound")
low.set_xlabel("seconds in the recording")
figure.tight_layout()
figure.savefig(args.output, dpi=110)
print(f"Wrote {args.output}")
