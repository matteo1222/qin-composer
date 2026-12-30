"""Can it be played, and does it stay in its mode? Things a teacher would circle on a score that parses."""

import re
from dataclasses import dataclass
from itertools import pairwise

from .score import Mistake, midi, note_name

HAND_SPAN = 0.12  # share of the string one left hand can cover
HAND_SPEED = 1.6  # shares of the string per second
OUT_OF_MODE = 0.3  # share of notes; nine master recordings stay under 0.21


@dataclass(frozen=True)
class Report:
    errors: list
    warnings: list
    facts: dict


def _where(semitones):
    return 1 - 2 ** (-semitones / 12)


def check(score, performance):
    errors, warnings, notes = [], [], performance.notes

    def add(to, line, message, hint=""):
        to.append(Mistake(line, 1, message, hint))

    if score.meter:
        bars = [bar for s in score.sections for line in s.lines for bar in line]
        for i, bar in enumerate(bars):
            pickup = i in (0, len(bars) - 1)
            if bar.beats != score.meter and not (pickup and bar.beats < score.meter):
                hint = "- holds one more beat, *2 is two beats, [ ] puts several notes in one"
                add(warnings, bar.line, f"this bar has {float(bar.beats):g} beats, the score says {score.meter}", hint)

    mode = {round(m) % 12 for m in score.open_strings} | {midi(n + "2") % 12 for n in score.extra}
    strange = set()
    for i, n in enumerate(notes):
        ends = [n.pitch] if n.kind == "harmonic" else [n.pitch, score.open_strings[n.string] + n.end_place]
        for p in dict.fromkeys(ends):
            cents = p - score.open_strings[n.string] % 1  # a qin tuned low as a whole is in tune
            if n.kind != "harmonic" and abs(cents - round(cents)) > 0.3:
                add(warnings, n.line, f"the note at {n.time:.1f} s falls between two semitones", "is the 徽 right?")
            elif round(p) % 12 not in mode:
                strange.add(i)
                name = re.sub(r"\d", "", note_name(p))
                add(warnings, n.line, f"{name} is not in the mode", f"if you mean it, add this at the top: 變音 {name}")
    share = len(strange) / max(1, len(notes))
    if share > OUT_OF_MODE:
        add(errors, notes[min(strange)].line, f"{share:.0%} of the notes are not in the mode", "is 定弦 right?")

    held = [n for n in notes if n.kind in ("stopped", "carried")]
    for a, b in pairwise(held):
        far = abs(_where(b.place) - _where(a.end_place))
        apart = b.time - a.time
        if apart < 0.01 and far > HAND_SPAN:
            add(errors, b.line, "one left hand cannot reach these two places together", "make one of them 散 or 泛")
        elif apart >= 0.01 and a.string != b.string and far / apart > HAND_SPEED and far > 0.08:
            hint = "put a 散 between them, or find the note nearer by on another string"
            add(warnings, b.line, f"the left hand would cross {far:.0%} of the string in {apart:.2f} s", hint)

    if score.tonic and notes:
        last = [n for n in notes if n.time > notes[-1].time - 0.05]
        final = {round(score.open_strings[n.string] + n.end_place if n.moves else n.pitch) % 12 for n in last}
        if midi(score.tonic + "2") % 12 not in final:
            add(warnings, last[-1].line, f"the last note is not the tonic {score.tonic}")

    kinds = [n.kind for n in notes]
    facts = dict(
        seconds=round(performance.seconds, 1), notes=len(notes), bars=len(performance.bars),
        open=kinds.count("open"), stopped=kinds.count("stopped") + kinds.count("carried"), harmonic=kinds.count("harmonic"),
        lowest=note_name(min((n.pitch for n in notes), default=0)), highest=note_name(max((n.pitch for n in notes), default=0)),
        out_of_mode=round(share, 3),
    )  # fmt: skip
    return Report(errors, list(dict.fromkeys(warnings)), facts)
