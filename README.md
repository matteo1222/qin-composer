<p align="center">
  <img src="docs/hero.jpg" alt="qin-composer: a guqin in front of ink mountains">
</p>
<p align="center"><sub>The mountains follow the loudness of <a href="examples/fengguo.qin">風過千山</a>, one range for each octave. The gold lines are how the computed wood moves at 4477 Hz.</sub></p>
<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776ab?style=flat-square">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green?style=flat-square">
</p>

# Qin

Qin is a small tool for writing guqin (古琴) music as text and hearing it on a simulated instrument.

A score reads the way [減字譜](docs/score.md) is spoken: `綽大9勾三吟` is one note. The sound is not sampled. It is [computed](docs/physics.md) from the wood, the strings and the two hands. When a score or a recording is wrong, `qin` says where, so a person or an AI can fix it and try again.

## Inside one note

<p align="center">
  <img src="docs/physics.gif" alt="One plucked note in slow motion: the nail pulls the string, the bend runs along it, the wood ripples, and pressure waves leave through the air">
</p>

This is the simulation itself, drawn from its own numbers every 0.2 milliseconds:

1. **The nail** drags the string about 3 mm aside, leans over and slips off.
2. **The string** does not just spring back. The bend runs to the far end and home again, 87 times a second. That is the pitch.
3. **The wood** is shaken at both ends of the string and moves by about a hundredth of a millimetre. Each gold line in the picture is half a thousandth.
4. **The air** is pushed by the wood, and that pressure is what you hear.

After cloning, open [docs/3d/index.html](docs/3d/index.html) in a browser. There you can turn the qin by hand, stop time, hear the note, and compare an open string, a stopped one and a harmonic. [docs/physics.md](docs/physics.md) explains the rest.

## Getting started

Install from source (it needs Python 3.11 and a C compiler, which `xcode-select --install` or `apt install gcc` gives you):

```bash
git clone https://github.com/matteo1222/qin-composer
cd qin-composer
pip install -e .
```

Write a first score and play it:

```bash
qin new song.qin
qin play song.qin
```

Then open `song.qin` in an editor. This is a whole piece:

```
曲名 小曲
主音 F
速 60

段 一
散一 散三 綽大9勾三吟 - | 大7.9六 大9六 名10六猱*2
漸慢 泛7六 泛9七 散三+大10六*2
```

[docs/score.md](docs/score.md) explains the notation in five minutes. `examples/` has pieces, and `examples/techniques.qin` has one short section for each technique:

```bash
qin play examples/techniques.qin --section 吟
```

## Commands

```bash
qin check song.qin               # mistakes, with line, column and a hint
qin fmt song.qin                 # one canonical way to write everything
qin show song.qin                # every note: when, how, which pitch
qin render song.qin -o song.mp3  # write a recording
qin verify song.qin              # listen to the recording, compare it with the score
qin reverse take.mp3 -o take.qin # a recording of a real qin, back to a score
qin compare take.mp3 take.qin    # what is still different, note by note
```

`qin help render` lists the options, such as `--sustain` for longer ringing, `--strings silk` for 絲弦, `--space study` for a small room instead of a hall, and `--room` for how much of it you hear. `check`, `show` and `verify` have `--json`, and `-` reads a score from standard input. [docs/timeline.md](docs/timeline.md) describes the JSON for games and animation.

## How it knows it is right

`qin verify` hears only the finished recording. It measures the pitch of every note that stands still long enough, notices notes that nobody plucked, and exits with 1 if anything is wrong. The tests also move every note of the examples by a semitone and expect the ear to object to at least 95% of them. [docs/verification.md](docs/verification.md) says what it can and cannot hear.

## From a recording to a score

`qin reverse` listens to a real qin and writes what was played: when, which pitch, slides, 吟猱, how loud. `qin compare` renders that score, measures both sounds with the same ruler and names the largest gaps, so they can be fixed one by one. The ear is a small network that learned only from random playing on the simulated qin, so no recording is in it.

An agent can do this for you: see [Skills](#skills).

## Skills

A skill is a folder of instructions and scripts that a coding agent, such as Claude Code, reads when a task calls for it. This repository has one:

| Skill | What it does |
|---|---|
| [reverse-qin](skills/reverse-qin/SKILL.md) | Turns a recording of a real guqin into a `.qin` score, checks the doubtful notes, and says what is measured, what is inferred and what is still unknown |

After [installing `qin`](#getting-started), link the skill to where your agent looks for skills. For Claude Code, from this folder:

```bash
mkdir -p ~/.claude/skills
ln -s "$PWD/skills/reverse-qin" ~/.claude/skills/reverse-qin
pip install librosa matplotlib soundfile mir_eval onnxruntime pretty_midi resampy
pip install --no-deps basic-pitch
```

The two `pip` lines are for its pictures and for the second opinion of [Basic Pitch](https://github.com/spotify/basic-pitch) and pYIN. Then ask in your own words:

```
Reverse the first 40 seconds of take.mp3 into a .qin score.
Why does my rendering of take.qin sound different from take.mp3?
```

The agent needs no ears. It works from numbers and from spectrograms with the score drawn on top. On two test pieces that it had never seen, an agent with the skill and its commands chose the right string for 86% of the notes, and one with only general audio tools for 71%. [docs/verification.md](docs/verification.md#does-the-skill-help-an-agent) has the whole test, and where the skill did not help.

## Where this is going

The goal is an AI that composes very good guqin music. The score is made for it to write, `check` and `verify` are made for it to learn from, and one processor core plays 5 to 10 seconds of music a second. [docs/roadmap.md](docs/roadmap.md) has the plan.

## Development

```bash
pip install -e . --group dev
./check.sh
```

`./check.sh` runs everything that must hold before a change goes in: formatting, lint, the example scores and the tests. It takes about a minute. [AGENTS.md](AGENTS.md) is a map of the code for people and for coding agents.

## License

MIT

How fast the strings lose their sound was fitted to [open strings recorded by RafaelCaro](https://freesound.org/people/RafaelCaro/sounds/176266/) (CC BY 4.0). No recording is in this repository.
