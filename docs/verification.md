# How it knows it is right

There are three questions, and a different tool answers each.

**Is the score well made?** `qin check` reads the text. Errors are things that have no meaning or that hands cannot do. Warnings are things a teacher would circle.

**Did the recording come out right?** `qin verify` renders the score and then forgets how. It gets the finished sound and the list of notes, and for every note asks:

1. Can it be heard at all, within 55 dB of the loudest note?
2. Did somebody pluck? A nail leaves the string with a burst of highs, and the partials of the note jump up.
3. If the pitch stands still for 25 periods (at least 0.14 s), is it within 30 cents?

**Is the instrument right?** `tests/test_physics.py` asks for textbook physics: open strings and stopped notes in tune, a touched string that keeps only the partials with a node under the finger, energy that only falls. It also compares single notes with a slow, direct simulation (see [physics.md](physics.md)).

## What the ear catches

Measured on five of the examples:

- No false alarms on 463 notes.
- With the whole score moved by a semitone, it objects to at least 95% of the notes it measures. The tests insist on this.
- With 20 notes left out of three examples, it missed 5. Most of those were one note of a chord whose other note was played.

It measures the pitch of about half the notes. The others move too fast, are too short, or sound together with another. It does not judge beauty. Only a listener can.

## A recording back to a score

`qin reverse` is marked on pieces with known answers, rendered with other woods, rooms and strings than the ear learned from. A pluck counts as heard within 50 ms and half a semitone.

| | heard | false | string right | kind right |
|---|---|---|---|---|
| Six examples, network and ladder of partials only (`tools/teach_ear.py test`) | 82% of 1036 | 45 | 85% | 96% |
| 風過千山, the fast one among them | 78% of 624 | 23 | 81% | 96% |
| Thirteen pieces of up to 50 s, string and kind both right: first look | 91% of 556 | | 92% | |
| The same after trying each note on other strings | 91% of 556 | | 95% | |

On a real recording (梅花三弄, RafaelCaro, [freesound 176265](https://freesound.org/s/176265/), the first 59 s) nobody has written down the strings, so only the notes can be checked. A person looking at the spectrogram counts 31 plucks. All are heard, with 2 to 4 more that are doubtful. Fast figures are the weak point: below 0.15 s a note the ear misses one in four.

`qin compare` on that recording: time, pitch, slides and tone within the limits for 91 to 100% of the plucks, loudness for 85%, fade for 67% (with `--sustain 1.7`). The fade is what is still different.

### Does the skill help an agent?

Agents of the same model got the same request and recording, a synthetic piece they had never seen, in separate folders. They were marked against the hidden score (`mir_eval`, note onsets and pitches, F1).

| | notes | string right | kind right |
|---|---|---|---|
| Two new pieces: a general set of audio tools, no `reverse`, no skill | 0.92 | 71% | 77% |
| The same two: commands and skill | 0.96 | 86% | 91% |
| The same two: `qin reverse` alone, no agent | 0.95 | 88% | 91% |
| Three other pieces: commands, no skill | 0.97 | 93% | 96% |
| The same three: commands and skill | 0.97 | 90% | 96% |

So the commands help. The words of the skill do not raise the score further: an agent repairs about as much as it breaks. They were cut for that reason, and what agents kept building by hand (play a doubtful note on another string, compare) became part of `qin reverse`. One agent per piece, so differences of a few percent mean nothing.
