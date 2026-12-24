# The simulated guqin (`qin/physics.py`)

`sound.py` draws each partial. `physics.py` steps seven strings through time and lets the sound come out of the motion. A 400 s piece takes about 75 s on 4 CPU cores.

| What you hear | What is simulated |
|---|---|
| ring and decay | tension, stiffness and two losses per string, in two directions of swing |
| 強撥 | the nail lands on the string, drags across its winding for about 22 ms, slips in jerks and lets go (`nail` = click, scratch, slip, air, darkness; `slip` = when and how deep; `contact`, `csd` = how long); tension rises with a wide swing, so a hard pluck starts sharp; a very wide swing hits the board (煞音) |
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

## The attack (measured on seven open strings and 138 song notes, Freesound RafaelCaro 176266 and 176265, CC BY 4.0)

- A real pluck has two stages. The nail touches the string, then lets go about 23 ms later (open strings 9 to 26 ms; song notes, median 13 ms). Between the two there is a click and a scratch, 8 to 13 dB below the release above 4 kHz. Before this the simulation had only the release.
- Between 2 and 6 kHz the old simulation repeated one identical pulse every period (unevenness of the period envelope 1.07; real 0.27). Longer ringing high body modes, irregular slips and dense first reflections (`ROOM['early']`) bring it to about 0.3.
- Band levels in the contact and in the first 160 ms are mostly within 5 dB of the recording; the worst are 8 to 14 kHz at the release, 6 to 8 dB weak, and 2 to 4 kHz just before it, up to 11 dB strong.
- Price at that time (later fixed, see the next section): on 22 song notes held out from the fit, single partials are off by 9.6 dB (9.1 before) and their decay by 10.3 dB/s (8.6 before). Real against real gives 3.7 and 7.7.
- The room seed was picked from 160 on the calibration half. That nail noise falls as the finger turns from nail to flesh is an estimate.

## Tone of single partials, stopped notes, diffuse sound

- A listener still told every real note apart: the simulation was foggy and thin. The fog was the added first reflections, louder than the direct sound; they are now 6 dB below it. The thinness was 180 to 350 Hz, about 4 dB weak.
- `eq` in body.json is the real level of single partials against the simulated one, from 22 open and 22 stopped notes of the song. On notes left out of the fit the partials are off by 4.8 dB for open strings (9.6 before) and 7.5 dB for stopped notes. It fades out between 3 and 7 kHz, where partials are too few.
- The finger on a stopped string now damps the high partials more (`flesh` .0003 to .0022).
- Eleven passages kept out of the `eq` fit, compared in seven bands and six stretches of time: 7.1 dB off before, 6.0 after. Slides are worst (7 dB), open strings best (4 dB). These passages guided the choice of `flesh`, so they are not a clean test of it.
