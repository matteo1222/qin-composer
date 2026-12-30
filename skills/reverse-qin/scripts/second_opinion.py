"""Asks two tools that have nothing to do with this instrument what they hear, and lists where they disagree with a score.

    python second_opinion.py take.mp3 take.qin --from 0:10 --to 0:50

Needs: pip install librosa mir_eval onnxruntime pretty_midi resampy && pip install --no-deps basic-pitch, and qin.

- Basic Pitch (Spotify) finds notes of any instrument. It hears many partials as notes, so what it finds alone proves
  little. What it does not find is worth a look.
- pYIN follows one voice. It says "nothing" in chords and is an octave off at times. Where it gives a steady pitch and the
  score says another, the score is probably wrong.

A disagreement is a question, not an answer. Go and look (look.py).
"""

import argparse
import os
import tempfile

import librosa
import numpy as np
import soundfile

from qin import sound
from qin.compare import _offset
from qin.performance import read
from qin.score import note_name


def seconds(text):
    return sum(float(x) * 60**i for i, x in enumerate(reversed(text.split(":"))))


def basic_pitch(y, rate):
    import basic_pitch
    from basic_pitch.inference import predict

    model = os.path.join(os.path.dirname(basic_pitch.__file__), "saved_models", "icassp_2022", "nmp.onnx")
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "take.wav")
        soundfile.write(path, y, rate)
        _, _, events = predict(
            path, model, onset_threshold=0.6, frame_threshold=0.35, minimum_frequency=60, maximum_frequency=1400
        )
    return sorted((e[0], e[2], e[3]) for e in events)


parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("recording")
parser.add_argument("score")
parser.add_argument("--from", dest="start", type=seconds, default=0.0)
parser.add_argument("--to", dest="end", type=seconds)
parser.add_argument("--begins", type=seconds, help="second of the cut where the score's first beat falls (default: found)")
args = parser.parse_args()

y, rate = sound.load(args.recording)
y = y[int(args.start * rate) : int(args.end * rate) if args.end else None]
y = librosa.resample(y.mean(1), orig_sr=rate, target_sr=22050)
score = [n for n in read(open(args.score, encoding="utf-8").read()).notes if n.stroke]  # noqa: SIM115
heard = basic_pitch(y, 22050)
shift = args.begins if args.begins is not None else _offset(np.array([n.time for n in score]), np.array([e[0] for e in heard]))
line, _, _ = librosa.pyin(y, fmin=60, fmax=1200, sr=22050, hop_length=256)

score = [n for n in score if 0 <= n.time + shift < len(y) / 22050]
print(f"The score's first beat falls at {shift:.2f} s of the cut. Times below count from the start of the cut.\n")
questions = 0
for n in score:
    t, says = n.time + shift, []
    here = [e for e in heard if abs(e[0] - t) < 0.07]
    if not any(abs(e[1] - n.pitch - n.approach) <= 1 for e in here):
        says.append("Basic Pitch has no such note" + (f", but {', '.join(note_name(e[1]) for e in here)}" if here else ""))
    steady = min(n.moves[0][0] if n.moves else n.seconds, 0.5)
    part = line[int((t + 0.06 + n.approach_in) * 22050 / 256) : int((t + steady) * 22050 / 256)]
    part = part[~np.isnan(part)]
    if len(part) > 8 and np.ptp(12 * np.log2(part)) < 0.4:
        pitch = float(librosa.hz_to_midi(np.median(part)))
        if abs(pitch - n.pitch) > 0.4 and min(abs(abs(pitch - n.pitch) - x) for x in (12, 19, 24)) > 0.3:
            says.append(f"pYIN hears {note_name(pitch)} ({pitch - n.pitch:+.1f} semitones)")
    if says:
        questions += 1
        print(f"  {t:7.2f} s  line {n.line:<4} {note_name(n.pitch):4} {n.kind:9} {'; '.join(says)}")
strong = [e for e in heard if e[2] > 0.5 and not any(abs(n.time + shift - e[0]) < 0.07 for n in score)]
for t, pitch, level in strong:
    print(f"  {t:7.2f} s  not in the score: {note_name(pitch)} (Basic Pitch, strength {level:.2f})")
print(f"\n{questions} of {len(score)} notes questioned, {len(strong)} plucks that only Basic Pitch hears.")
