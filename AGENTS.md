# Working on qin-composer

Run `./check.sh` before every commit. It is the only gate; there is no CI.

## Map

```
text ──parser──> Score ──performance──> Performance ──hands──> Hands ──engine──> forces ──instrument, sound──> recording
                   │                        │                                                                      │
                 check                  timeline                                                                  ear
```

| File in `src/qin` | Owns |
|---|---|
| `score.py` | the words of the notation and what they mean; the tree; canonical text |
| `parser.py` | text to tree, and every message about a mistake |
| `performance.py` | tempo, repeats, loudness, techniques: notes in seconds |
| `check.py` | what a teacher would circle: meter, mode, reach, ending |
| `hands.py` | where the fingers are and how hard they press, plucks |
| `strings.py` | the seven strings: materials, tension, losses |
| `engine.c`, `engine.py` | steps strings, fingers and wood through time |
| `instrument.py` | the wooden body: loads `data/instrument.npz`, forces to sound pressure |
| `luthier/` | computes `data/instrument.npz` from dimensions and wood |
| `sound.py` | threads, room, level, files |
| `ear.py` | listens to a finished recording and compares it with the score |
| `timeline.py` | the performance as JSON |
| `hearing.py` | a small network that hears plucks, pitch, kind and string; runs on numpy, weights in `data/ear.npz` |
| `transcribe.py` | a recording to notes, strings, slides and `.qin` text |
| `compare.py` | a recording against our rendering of its score |
| `cli.py` | the `qin` command |

Every arrow goes one way. `ear.py` must never look at how the sound was made, or it stops being a check.

## Common changes

- **A new technique**: add its word to the right table in `score.py`. A right-hand word is a list of strokes, a left-hand word is a swing or a few small moves, so most need no other code. Add a section to `examples/techniques.qin` and a line to `docs/score.md`.
- **A new kind of word**: a dataclass in `score.py`, a pattern in `parser.py`, a branch in `performance.py`, cases in `tests/test_score.py` for what it means and for the mistake people will make.
- **The sound**: change `hands.py` or `strings.py`, then listen. Numbers cannot tell you whether it is better. The person who owns the repo likes the sound as it is, so ask before changing it.
- **The engine**: `tests/test_physics.py` compares it with textbook physics and with a slow, direct simulation. If the comparison fails, the engine is wrong, not the reference.
- **The qin itself**: change `luthier/shape.py`, run `python -m qin.luthier`, commit the new `instrument.npz`.
- **The 3D picture**: `docs/3d/qin3d.js` draws, `tools/film.py` takes the numbers from the engine, `tools/gif.js` films the README picture.

## Style

- Domain words stay Chinese (徽, 綽, 吟). Everything else is English, plain and short.
- Comments say what the code cannot: units, sources, why. SI units everywhere, semitones and cents for pitch.
- A message about a mistake says where, what, and how to fix it.
- Delete before you add. No options nobody asked for, no fallbacks that hide errors.

## Not in this repo

Scores measured from recordings, scores of modern realisations (打譜), and anything trained on them. Their rights are not ours. Pieces in `examples/` are original.
