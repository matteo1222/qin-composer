"""Listens to a finished recording and compares it with the score, knowing nothing about how the sound was made."""

from dataclasses import dataclass

import numpy as np
from scipy.signal import butter, sosfilt

from .engine import RATE
from .hands import LEAD
from .score import note_name

IN_TUNE = 30  # cents
HEARD = -55  # dB below the loudest note
STEADY = 0.14  # seconds a pitch must stand still to be measured,
PERIODS = 25  # and that many periods, or a low note cannot be told from its neighbours
PARTIALS = 6
PLUCKED = 3.5  # dB of highs that a pluck adds,
NEW = 6  # or dB by which it raises the partials of its note; a missing note does neither
ALONE = 0.3  # seconds without another pluck before, or the two cannot be told apart


@dataclass(frozen=True)
class Heard:
    line: int
    time: float
    name: str
    cents: float | None  # None: moves too fast or is covered by other notes
    decibels: float
    problem: str = ""


@dataclass(frozen=True)
class Verdict:
    notes: list

    @property
    def problems(self):
        return [n for n in self.notes if n.problem]

    @property
    def measured(self):
        return [n for n in self.notes if n.cents is not None]


def _still(note, until):
    """The longest stretch in which the finger stands still: start, end (seconds after the pluck), semitones."""
    if note.moves:
        first = note.moves[0][0]
        last = note.moves[-1][0] + note.moves[-1][2]
        before, after = (max(0.06, note.approach_in), first), (max(0.06, last), until)
        if after[1] - after[0] > before[1] - before[0]:
            return *after, note.moves[-1][1] - note.place
        return *before, 0.0
    return max(0.06, note.approach_in + 0.02 if note.approach else 0), until, 0.0


def _pitch(after, before, hz):
    """Cents away from `hz`. Strings still ringing can cover a new note, and a new note can be weaker than the old one on
    the same string, so listen both to everything and to what was added. A wrong note is wrong both ways."""
    offsets = np.arange(-120, 121, 10)
    t = np.arange(len(after)) / RATE
    windows = np.stack([after, before]) * np.hanning(len(after))
    turn = np.exp(-2j * np.pi * hz * np.outer(2 ** (offsets / 1200), t))
    floor = 1e-3 * np.abs(turn @ windows[0]).max() + 1e-12
    one, whole, added = turn.copy(), 0, 0  # sums of logarithms: all the partials must be there, not one strong one
    for _ in range(PARTIALS):
        now, old = np.abs(windows @ one.T)
        whole = whole + np.log(now + floor)
        added = added + np.log(np.maximum(now - old, 0) + floor)
        one *= turn
    return float(min(offsets[np.argmax(whole)], offsets[np.argmax(added)], key=abs))


def _plucked(y, highs, onset, hz):
    """Did somebody pluck here? The nail leaves with a burst of highs, and the partials of the note jump up."""

    def energy(a, b):
        return highs[max(0, int((onset + a) * RATE)) : int((onset + b) * RATE)].mean() + 1e-14

    burst = 10 * np.log10(max(energy(t, t + 0.01) for t in (-0.02, -0.01, 0, 0.01)) / energy(-0.07, -0.035))
    size, a = int(0.2 * RATE), int((onset + 0.01) * RATE)
    b = a - int(0.03 * RATE) - size
    if burst > PLUCKED or b < 0 or a + size > len(y):
        return True
    turn = np.exp(-2j * np.pi * hz * np.outer(np.arange(1, 13), np.arange(size) / RATE)) * np.hanning(size)
    now, old = np.abs(turn @ y[a : a + size]), np.abs(turn @ y[b : b + size])
    return np.sort(20 * np.log10((now + 1e-9) / (old + 1e-9)))[-3] > NEW


def listen(y, performance, lead=LEAD):
    """y: samples or samples x 2 at 44.1 kHz whose first note falls `lead` seconds in."""
    y = np.asarray(y, float)
    y = y.mean(1) if y.ndim > 1 else y
    highs = sosfilt(butter(4, [2500, 9000], "band", fs=RATE, output="sos"), y) ** 2
    notes, out = performance.notes, []
    starts = np.array([n.time for n in notes])
    levels = []
    for n in notes:
        a = int((n.time + lead) * RATE)
        levels.append(20 * np.log10(np.sqrt(np.mean(y[a : a + RATE // 5] ** 2) + 1e-20)))
    loudest = max(levels, default=0)
    for n, decibels in zip(notes, levels):
        later = starts[starts > n.time + 0.03]
        stop = [h for h in performance.hushes if h > n.time]
        until = min([n.time + 0.6, performance.seconds + 1, *later[:1], *stop[:1]]) - n.time - 0.01
        together = np.sum(np.abs(starts - n.time) < 0.03) > 1
        alone = not np.any((starts < n.time - 0.001) & (starts > n.time - ALONE))
        a, b, bent = _still(n, until)
        hz = 440 * 2 ** ((n.pitch + bent - 69) / 12)
        cents, problem = None, ""
        if decibels - loudest < HEARD:
            problem = f"cannot be heard, {loudest - decibels:.0f} dB below the loudest note"
        elif (
            n.stroke and n.stroke != "掐起" and alone and not _plucked(y, highs, n.time + lead, 440 * 2 ** ((n.pitch - 69) / 12))
        ):
            problem = "nobody plucks it"
        elif not together and b - a >= max(STEADY, PERIODS / hz):
            i, long = int((n.time + lead + a) * RATE), int((b - a) * RATE)
            j = max(0, int((n.time + lead - 0.03) * RATE) - long)
            cents = _pitch(y[i : i + long], y[j : j + long], hz)
            if abs(cents) > IN_TUNE:
                problem = f"{cents:+.0f} cents out of tune"
        out.append(
            Heard(n.line, round(n.time + lead, 2), note_name(n.pitch + bent), cents, round(decibels - loudest, 1), problem)
        )
    return Verdict(out)
