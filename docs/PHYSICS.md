# The simulated guqin (`qin/physics.py`)

`sound.py` draws each partial. `physics.py` steps seven strings through time and lets the sound come out of the motion. A 400 s piece takes about 75 s on 4 CPU cores.

| What you hear | What is simulated |
|---|---|
| ring and decay | tension, stiffness and two losses per string, in two directions of swing |
| 強撥 | the finger pushes the string aside and lets go; the nail crosses the winding first (`scrape`); tension rises with a wide swing, so a hard pluck starts sharp; a very wide swing hits the board (煞音) |
| 綽, 注, 吟, 猱 | the holding point moves along the string; winding ridges pass under the finger and push the string and the board (`rub`) |
| 泛音 | a light touch at a node, nothing else |
| body, other strings answering | all strings end on one bridge that drives 48 body modes and is moved by them |
| box and microphone colour | one smooth curve for the whole instrument (`CURVE`) with the box resonances on it, one value a semitone (`FINE`), then a room |

## How it was fitted

A master's recording of one piece and our render of the same notes went through the same measurement (174 notes of .55 s or longer). Only the numbers were kept, not the audio. Mean absolute difference from the recording:

| | `sound.py` | `physics.py` |
|---|---|---|
| level of the partials (dB, thirds of an octave) | 12.9 | 3.9 |
| attack, first 120 ms, by octave (dB) | 14.1 | 3.0 |
| attack above 2 kHz (dB) | 24.4 | 3.8 |
| decay of the partials (dB/s) | 22.0 | 12.5 |
| sound between the partials (dB) | 21.2 | 11.3 |

`CURVE` and the losses were fitted on this same recording, so the table shows the fit, not a test on unseen music.

Still different: the recording has about 7 to 10 dB more sound between the partials, some of it other strings, room and recording noise that were not separated. The body has invented modes under a fitted curve, not the measured modes of one instrument.
