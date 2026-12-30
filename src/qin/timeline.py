"""A Performance as plain data: what a game, an animation or a training script needs. See docs/timeline.md."""

from .hands import LEAD, place_of
from .strings import LENGTH


def timeline(performance):
    notes = []
    for n in performance.notes:
        base = performance.open_strings[n.string]
        note = dict(
            time=round(n.time + LEAD, 3),
            string=n.string + 1,
            kind=n.kind,
            stroke=n.stroke,
            finger=n.finger or None,
            pitch=round(n.pitch, 2),
            loudness=round(n.loudness, 2),
            seconds=round(n.seconds, 3),
            section=performance.bars[n.bar].section,
            line=n.line,
        )
        if n.kind != "open":
            note["place"] = _share(n.string, n.place)
        if n.approach:
            note["slide_in"] = dict(place=_share(n.string, n.place + n.approach), seconds=round(n.approach_in, 3))
        if n.moves:
            note["moves"] = [
                dict(
                    time=round(n.time + LEAD + at, 3),
                    place=_share(n.string, to),
                    pitch=round(base + to, 2),
                    seconds=round(within, 3),
                )
                for at, to, within in n.moves
            ]
        if n.shake:
            note["shake"] = dict(semitones=n.shake[0], per_second=n.shake[1])
        notes.append(note)
    return dict(
        title=performance.title,
        seconds=round(performance.seconds + LEAD, 3),
        open_strings=list(performance.open_strings),
        hushes=[round(t + LEAD, 3) for t in performance.hushes],
        notes=notes,
    )


def _share(string, semitones):
    """Where the finger is, as a share of the string: 0 at the bridge (岳山), 1 at the nut (龍齦)."""
    return round(float(place_of(string, semitones)) / LENGTH, 4)
