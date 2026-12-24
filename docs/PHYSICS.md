# The simulated guqin (`qin/physics.py`)

`sound.py` draws each partial. `physics.py` steps seven strings through time and lets the sound come out of the motion. A 400 s piece takes about 75 s on 4 CPU cores.

| What you hear | What is simulated |
|---|---|
| ring and decay | tension, stiffness and two losses per string, in two directions of swing |
| 強撥 | the finger pushes the string aside and lets go; the nail crosses the winding first (`scrape`); tension rises with a wide swing, so a hard pluck starts sharp; a very wide swing hits the board (煞音) |
| 綽, 注, 吟, 猱 | the holding point moves along the string; winding ridges pass under the finger and push the string and the board (`rub`) |
| 泛音 | a light touch at a node, nothing else |
| body, other strings answering | all strings end on one bridge that drives the body modes and is moved by them |
| the box | 79 modes in `body.json`: bridge motion and radiation of a real guqin, then a room |

## Where the numbers come from

* **Bridge motion** (how much the box gives, and so how fast it takes energy from the strings): the admittance curve of guqin A in C. Waltham, Y. Lan and E. Koster, *Vibroacoustics of the Guqin*, ISMA 2014, figure 4, read from the figure and refitted as modes to 850 Hz (mean difference 1.7 dB). Modes above 1.2 kHz are spread at random with about the density the paper gives. The box is far stiffer than the invented one used before.
* **String losses** (`s0`, `s1` for each string): seven open strings recorded close up by RafaelCaro, [Guqin-open-strings](https://freesound.org/people/RafaelCaro/sounds/176266/), CC BY 4.0.
* **Radiation of each mode** (`r`): fitted to the partials of those seven notes and of 28 open notes in [Guqin-song](https://freesound.org/people/RafaelCaro/sounds/176265/), same player and, by its tuning and date, the same guqin, CC BY 4.0. The fitted curve is weak below 400 Hz, climbs until about 1 kHz and is flat above. The paper, on another guqin and with another method, also found weak sound below 400 to 600 Hz (it stops at 1.2 kHz).

No recording is stored here, only fitted numbers.

## Test on notes that were not used

22 other open notes of Guqin-song. Partials within 45 dB of the note, mean absolute difference from the typical real note:

| | before (`CURVE`, `FINE`) | now | real notes, one half against the other |
|---|---|---|---|
| level of the partials (dB) | 11.0 | 9.1 | 3.7 |
| decay of the partials (dB/s) | 10.5 | 8.6 | 7.7 |

It is the same guqin as the calibration notes, so this does not show how well it fits other instruments.

Still different: the level of single partials; the first 60 ms are about 5 dB too strong in several octaves; stopped notes, slides and harmonics were not compared with a recording yet; how the box answers a push across the strings (`side`) is a guess.
