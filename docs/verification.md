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
