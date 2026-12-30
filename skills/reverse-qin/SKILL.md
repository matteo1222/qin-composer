---
name: reverse-qin
description: Turn a recording of a real guqin into a .qin score that plays back like it. Use when someone gives a qin recording and wants its notes, fingering, timing or dynamics, wants to know why a rendering sounds different from a real performance, or says "reverse qin" or 反推.
---

# Reverse qin

Recording in, `.qin` score out, and a list of what is still different. The computer measures, you decide what the measurements mean, and the instrument proves you right or wrong.

Three kinds of statement, never mixed:

- **Measured**: time, pitch, the path of a slide, loudness, how fast a partial fades. `qin reverse` and `qin compare` give these.
- **Inferred**: which string, which finger, which 指法. Two strings can hold the same note, so say how you know: the network's vote, the reach of the hand, a printed 減字譜.
- **Unknown**: what you could not settle. It stays in the ledger as unknown. It never becomes a quiet guess.

## 1. Before you start

- Whose recording is it? Read its source page and write down piece, player and licence. A title can be wrong.
- A score measured from somebody's performance belongs with the recording. If the licence does not allow copies, keep both out of public places.
- Look for a printed 減字譜 of the same piece (神奇秘譜 and other old books are public domain). It settles strings and 指法 that no ear can.
- Start with 20 to 60 seconds, not the whole piece.

## 2. First draft

```
qin reverse take.mp3 -o take.qin --from 0:10 --to 0:50 --json take.json
```

Every pluck with exact times (`速 60`, one beat is one second), string, place in 徽分厘, slides, 吟猱, loudness. Check the tuning first: one wrong open string makes every note on it wrong. If you know it, pass `--tuning`.

The command listens, then plays every note on each string that could hold it and keeps the string that sounds most like the recording. A minute of music takes a minute or two (`--quick` skips the trying).

**This draft is good. Protect it.** On recordings with known answers at a moderate pace it finds 95 plucks of 100, and the right string for 90 to 95 of those. In fast figures, under 0.15 s a note, it misses one in four: look there. Agents who went over it by hand came out where they began: as many new mistakes as repairs. So settle the doubtful notes, with evidence, and leave the rest.

## 3. The doubtful notes

Only these lists tell you where to look:

1. notes that `qin reverse` prints as unsure;
2. the largest gaps, plucks "not in the score" and notes "not heard" from `qin compare take.mp3 take.qin --from 0:10 --to 0:50`;
3. what two tools that share nothing with this one ask about, Basic Pitch and pYIN: `python scripts/second_opinion.py take.mp3 take.qin --from 0:10 --to 0:50`.

`qin compare` hears with the same ear that wrote the draft. "Found 100%" from it proves nothing about notes that ear missed. The third list and your eyes do.

For a doubtful moment, make a picture of the 3 to 6 seconds around it and open it:

```
python scripts/look.py take.mp3 take.qin --from 0:12 --to 0:17 -o look.png
```

It is the spectrogram an expert reads in Sonic Visualiser, with the score on top. You need no ears for this. A pluck is a sharp left edge on a whole ladder of partials. A slide bends every rung. A harmonic has few rungs.

| Before you | you need |
|---|---|
| add a pluck | a sharp edge on three rungs or more that no other note at that moment explains. A string that swells without an edge only rings along: strings answer each other, by 30 dB and more |
| take one out | no new edge on its rungs, or every rung belongs to another note at that moment (12, 19, 24 or 28 semitones below it). Two notes of one pitch in one chord, or within 0.15 s, are often one pluck |
| change the pitch | the lowest rung lies elsewhere, or pYIN is steady elsewhere |
| change the string or the kind | a printed 減字譜, or a hand that cannot reach. The sound has been tried already |
| change a slide | the ladder bends where the score has it flat, or the other way round |

One change at a time, then `qin compare` again. Not better: take it back. `--fix take.qin` sets the loudness, once, at the very end.

Other gaps `qin compare` names: one string always off in pitch is tuned differently (`G2-8` in 定弦). A slide has a start and a length: `上7.94@0.3~0.12`, `綽1.2~0.18`, `吟0.25~3.1`. A note that fades too slowly may have been stopped by hand (`伏`). What is the same for every note, or for every pluck of a pitch, is the instrument, the microphones or the room, and no business of the score.

## 4. The ledger

Keep `take.ledger.tsv` next to the score, one row for each doubtful note, also for those you left alone:

```
seconds	what	kind	evidence	result
12.40	散六, not 大9四	inferred	ladder of a thin string; fade 11 dB/s, 大9四 would be 24	fade gap 13 to 2
18.02	撮 or two plucks?	unknown	two bursts 22 ms apart	left as 撮
```

## 5. When every note is right and it still sounds different

Then the difference is in the sound, not in the score. Read [references/sound.md](references/sound.md): what to measure, which physical cause to look for, and which causes were already found. Do not hide a physical difference with loudness or an equaliser.

## 6. When the notation cannot say it

If the recording does something `docs/score.md` has no word for, say so, and extend the language: vocabulary in `score.py`, reading in `parser.py`, meaning in `performance.py`, a test in `tests/test_score.py`, a line in `docs/score.md`. Prefer the word players already use.

## 7. Done means

- `qin check take.qin` has no errors, and every warning is either fixed or explained in the ledger.
- Every pluck is in the score or in the ledger.
- Two rounds in a row brought nothing.
- The report says: how many plucks agree and in what, the three largest gaps left and why they are left, what is inferred, what is unknown, and where the score, the ledger and the rendering are.

`qin compare` hears the recording with the same ear that wrote the draft. What that ear cannot hear is missing from both, so "found 100%" is no proof. Listen to both recordings, or hold the score against a printed one, before you say that nothing is missing.

Never report a similarity without saying of what. "95% of the plucks are within 20 cents" is a result. "95% similar" is not.
