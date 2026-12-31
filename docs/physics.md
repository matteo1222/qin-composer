# How the sound is made

Nothing is sampled and nothing is learned. A nail pulls a string aside and lets go. The string swings, pulls on the wood, the wood pushes the air, and the air reaches two microphones 40 cm above the strings.

## One note, step by step

1. **The nail** (`hands.py`) comes down beside the string, drags it sideways and leans until it slips off. The nail has a mass, a stiffness, friction and a rough surface. The small scrape before the note comes from that.
2. **The string** (`strings.py`) is steel wound with nylon, 1.12 m long. Any movement of a string is a sum of about 150 standing waves, its partials. Each has a pitch and a loss: air, bending, stretching.
3. **The left hand** presses the string onto the board with a soft fingertip. The finger has give and damping, but flesh that is pressed hard is stiff: on real recordings a stopped note rings almost as long as an open one. When it slides, skin runs over the winding and you hear it. The string also lies on the board behind the finger, and the finger's pad rests on it in front.
4. **The wood** (`luthier/`) is a tung face, a catalpa back, a rosewood 岳山 and a hard skin of lacquer and deer-horn ash. Its shape follows a luthier's plan. Finite elements give 900 ways in which it likes to move, and 180 for the air inside. The feet stand on a table that moves too.
5. **The air of the room** (`luthier/radiation.py`) turns the movement of the outside surface, and of the air in 龍池 and 鳳沼, into pressure at the microphones.
6. **The room** (`sound.py`) is a small stone hall that rings for 2.8 seconds, a noise tail that dies at its own pace in every octave, with the microphones a few steps back. `--space study` is a quiet room of 5 by 4 metres: mirror images of the qin in its walls.

Strings ring because others are played, a loud string goes slightly sharp, and a string can slap the board. None of that is programmed. It follows from the equations.

## The moving picture

`docs/3d/index.html` shows one note in three dimensions, and `docs/physics.gif` is filmed from that page. Both draw numbers taken from the running engine: `python tools/film.py` writes them to `docs/3d/film.js`, and `node tools/gif.js` makes the GIF. The page enlarges the movement so that you can see it and says by how much. Three things are drawn differently from the simulation: the slow sway of the whole qin on its feet (below 100 Hz) is left out, the hands are only a sketch around the nail and the fingertip, and weak waves in the air are shown stronger than they are.

## What was measured, what was chosen

Everything about the wood comes from dimensions and tables of materials. The result has been compared with published measurements of real qin (Waltham, ISMA 2014).

Four things come from recordings of real qin: how much of the winding resists bending, the losses in the strings and in the fingertip, and where players pluck (4 to 8 cm from the 岳山).

Known weak points: against two real recordings the body is about 10 dB too loud from 500 to 1000 Hz ([what was tried](../skills/reverse-qin/references/sound.md)), the attack above 4 kHz is thinner than on a real qin, and strings 一 and 五 match a real one less well than the others.

## The step through time

`engine.c` moves everything forward 44100 times a second.

A partial left alone turns through a fixed angle and fades by a fixed factor. So the engine turns it by exactly that. No error builds up however long it rings. Forces only nudge the turning.

Contacts are the hard part, because a nail or a fingertip on a string is stiff. At every step the engine asks how far the string would move by itself and how much it gives per newton, and solves for the force that makes both sides agree. Contacts on one string are solved together, and the wood under the finger gives way too. That keeps energy from appearing out of nowhere. A touched string takes two steps per sample.

The wood below 2.6 kHz and the air inside it are 103 coupled modes, stepped like the strings. Higher modes of the wood are too stiff to move much, so they only change the pitch and the loss of each partial a little.

## Where the speed comes from

The first version was a direct one. It stepped every partial of every string, and 900 modes of wood, 88200 times a second in double precision. It took 4.5 seconds of one core for a second of music. The engine here takes 0.1 to 0.2, depending on how long fingers stay on the strings. It is the same physics with the waste removed:

- Exact turning instead of a recursion that needs small steps.
- Free strings take one step per sample, silent partials none.
- The 35 places where strings pull on the wood really make about 12 different movements. The 84 places that touch the wood reach the microphones as 16 streams.
- Sixteen partials at a time in single precision.

`tests/reference.npz` holds two notes from the first version, an open string 三 and a stopped string 六. `tests/test_physics.py` plays them again and compares: levels within 3.5 dB in every audible band up to 3.5 kHz at four moments, and the waveforms themselves.

## Building another qin

Change the numbers in `luthier/shape.py`, then:

```bash
python -m qin.luthier -o my-qin.npz
```

It takes about 15 minutes. `--ring 2` halves the losses in the wood and the air, for a more resonant qin. To play it, write to the default place by leaving out `-o`.
