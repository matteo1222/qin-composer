# When the notes are right and the sound is not

Render the same notes and measure both recordings with one program. Never judge by one number: a difference is in time, in pitch, or in the space between tones, and each has its own cause.

## What to measure

| Measure | How | It tells you |
|---|---|---|
| Level of each partial 80 ms after the pluck | median over many notes, by third octave | body and microphones: the same for every note |
| Fade of each partial, dB/s, from 0.12 to 0.9 s | straight line through the level, open and stopped notes apart | losses in string, finger and wood |
| Level just before the next pluck | 40 ms before it | what still rings: other strings, the room |
| Sound halfway between two partials | same notes, half a partial higher | room and noise. A real recording is never empty there |
| First 20 ms against 80 ms | above 4 kHz | nail and wood knock |
| Left against right | correlation by third octave | how far the microphones stand |

Compare open strings first. Nothing touches them, so only string, wood and room are left. Then stopped notes: what is new is the finger. Then harmonics.

## What was found so far

| Heard | Measured | Cause |
|---|---|---|
| stopped notes thin and short | partials from 600 Hz to 2 kHz fade twice as fast as on two real qins | the rim of a pressing fingertip was as soft as a touching one (`HARD_RIM`) |
| thin, no majesty | 25 dB less between the partials | room too small and too dry (`--space hall`) |
| everything a little short | open strings fade 5 to 10 dB/s too fast above 1.5 kHz | inner loss of the strings twice too high |
| harmonics dirty | sound that belongs to no partial at +4 dB, a master has -3 dB | nail too sharp, plucked too near the bridge, finger leaves too fast |
| harmonics too bright | partials above 1 kHz 8 dB too loud | a touching finger is soft all over (`SOFT_RIM`) |
| soft and loud alike | five times the force gives 5 dB | the nail hooked equally deep at every force |
| knocks before stopped notes | a bang 20 dB below the note, 100 ms early | the finger let go and pressed again within one step |
| rough, buzzing end of long notes | hiss that never fades | finger and wood solved one sample apart |

## What was tried and did not help

Two real recordings agree that our qin is about 10 dB too loud from 500 to 1000 Hz, and too soft around 250 Hz.

| Idea | Test | Result |
|---|---|---|
| the microphones stand too near | sound sent into the whole room instead of to two microphones | changes at most 4 dB, and at 1000 Hz the wrong way: no |
| other wood, lacquer, losses, rests | 5000 qins, 17 constants of material, against every partial of one recording | mean difference 7.9 dB, at best 7.4, and every search ended at another wood: no |

Partials of one pitch are off by 5 to 6 dB on every pluck of it, up or down. Two rooms, or two places in one room, differ by as much. So that part cannot be won without the room of the recording. What a search on third octaves promised (4.9 to 3.0 dB) was not there when the piece was rendered (4.5 dB): always test on the finished sound. The next suspect is geometry, not material: hollow, 納音, and the thickness of the face.

## Rules

- One physical cause at a time, on single notes first, then on a whole piece.
- Test on a second real recording before you change the instrument. One player's room is not the qin.
- Print where the package was imported from when you test a changed copy.
- What a recording cannot separate (this wood or that microphone) stays "unknown". An equaliser fitted to one record copies that record. It does not explain it, so it does not go into the instrument.
