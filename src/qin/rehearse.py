"""Which string was it? Play the note on every string that could hold it, and keep the one that sounds like the recording.

The ear and the ladder of partials (transcribe.py) give a first guess. Where several strings are possible, this does what a
player would do with a qin on the table: try them, listen for the colour of the attack and for how each partial dies away.
"""

from dataclasses import replace

import numpy as np

from . import transcribe
from .compare import COUNT, EDGES, measure
from .hands import LEAD

RIVALS = 4  # strings to try for one note, the first guess included
WORSE = 7.0  # a choice this much behind the best is not tried
TONE, DYING = 1.0, 0.5  # what one dB of difference weighs, fitted on 556 plucks of thirteen pieces with known strings


def _unlike(ours, theirs, band, tone):
    """How different two plucks are: the balance of the partials, and how much each has lost half way through."""
    m = min(len(ours), len(theirs))
    if m < 4:
        return 0.0
    ours, theirs = ours[:m] - tone[band], theirs[:m]
    x, y = ours[:4].mean(0), theirs[:4].mean(0)
    weight = np.clip(y - y.max() + 40, 0, None) + 1e-6
    gap = x - y
    out = TONE * np.average(np.minimum(np.abs(gap - np.average(gap, weights=weight)), 15), weights=weight)
    if m >= 10:
        late = slice(m // 2 - 3, m // 2 + 3) if m > 16 else slice(m - 5, m)
        lost = (x - ours[late].mean(0)) - (y - theirs[late].mean(0))
        out += DYING * np.average(np.minimum(np.abs(lost), 20), weights=weight)
    return float(out)


def _curve(pairs):
    """What microphones and room do to every note alike, in third octaves."""
    gaps, bands = [], []
    for x, y, band in pairs:
        x, y = x[:4].mean(0), y[:4].mean(0)
        loud = y > y.max() - 40
        gaps.extend((x - y)[loud])
        bands.extend(band[loud])
    gaps, bands = np.array(gaps), np.array(bands)
    known = [i for i in range(len(EDGES)) if (bands == i).sum() > 4]
    if not known:
        return np.zeros(len(EDGES))
    return np.interp(np.arange(len(EDGES)), known, [np.median(gaps[bands == i]) for i in known])


def rehearse(recording, rate, heard, strings, play, tell=lambda done, of: None):
    """`heard` from transcribe.listen, `play` turns score text into (sound, rate). Returns the notes with their strings."""
    y = transcribe.mono(recording, rate)
    seconds = len(y) / transcribe.RATE
    first = transcribe.hands_for(heard, strings)
    before = {n.time: n for n in heard}
    rivals = []
    for n in first:
        options = sorted(transcribe._choices(before[n.time], strings), key=lambda c: c[3])
        near = [c[:3] for c in options if c[3] < options[0][3] + WORSE and (c[0], c[2]) != (n.string, n.kind)]
        rivals.append([(n.string, n.place, n.kind), *near][:RIVALS])

    def takes():
        """Scores in which every second note at most is changed, so that each is tried among its true neighbours."""
        yield first, range(len(first))
        for turn in range(1, RIVALS):
            for half in (0, 1):
                notes, changed = list(first), []
                for i in range(half, len(first), 2):
                    if turn >= len(rivals[i]):
                        continue
                    s, place, kind = rivals[i][turn]
                    if any(abs(m.time - first[i].time) < 0.05 and m.string == s for m in first[max(0, i - 7) : i + 8]):
                        continue
                    notes[i] = replace(first[i], string=s, place=place, kind=kind)
                    changed.append(i)
                if changed:
                    yield notes, changed

    def partials(sound, n, late):
        until = n.time + min(n.until - n.time, 3.0)
        return measure(sound, None, n.pitch, None, n.time + late, until + late)["partials"]

    recorded = transcribe.Sound(y)
    theirs = [partials(recorded, n, 0) for n in first]
    hz = [440 * 2 ** ((n.pitch - 69) / 12) * np.arange(1, COUNT + 1) for n in first]
    band = [np.clip(np.searchsorted(EDGES, f) - 1, 0, len(EDGES) - 1) for f in hz]
    tone, tried = None, [{} for _ in first]
    plan = list(takes())
    for done, (notes, changed) in enumerate(plan):
        tell(done, len(plan))
        ours = transcribe.mono(*play(transcribe.write(notes, strings, seconds)))
        sound = transcribe.Sound(ours)
        played = {i: partials(sound, notes[i], LEAD) for i in changed}
        if tone is None:
            tone = _curve([(played[i], theirs[i], band[i]) for i in played])
        for i, p in played.items():
            tried[i][notes[i].string, notes[i].kind] = _unlike(p, theirs[i], band[i], tone)
    again = [replace(before[n.time], tried=t) for n, t in zip(first, tried)]
    return transcribe.hands_for(again, strings)
