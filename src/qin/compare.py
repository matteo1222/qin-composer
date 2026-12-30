"""Holds a recording against our rendering of its score, note by note, with the same ruler for both.

A difference that is the same for every note is the instrument, the microphones or the room (`tone`). So is one that
comes back on every pluck of the same pitch (`body`): a partial that meets a mode of the wood or of the room is loud
each time. Two rooms alone make partials differ by about 6 dB (Schroeder's statistics of reverberant fields), and no
score can change that. What is left belongs to the plucks, and the score can say it better.
"""

import re
from dataclasses import dataclass, field

import numpy as np

from . import hearing, transcribe
from .hearing import FRAME
from .score import LOUDNESS, note_name

LIMITS = {
    "time": 0.03,
    "pitch": 20,
    "slide": 0.35,
    "loudness": 3.0,
    "fade": 8.0,
    "tone": 6.0,
}  # s, cents, semitones, dB, dB/s, dB
UNITS = {"time": "s", "pitch": "cents", "slide": "semitones", "loudness": "dB", "fade": "dB/s", "tone": "dB"}
EDGES = 50 * 2 ** (np.arange(25) / 3)  # third octaves
COUNT = 16  # partials
MATCH = 0.06  # seconds between a pluck in the score and one in the recording


@dataclass
class Pair:
    line: int
    time: float  # in the recording
    name: str
    gaps: dict  # ours minus theirs, for each of LIMITS that could be measured

    @property
    def wrong(self):
        return {k: v for k, v in self.gaps.items() if abs(v) > LIMITS[k]}


@dataclass
class Comparison:
    pairs: list
    missing: list  # plucks in the recording that the score does not have: (seconds, note name, how sure)
    silent: list  # notes of the score that nobody hears in the recording: (line, seconds, note name)
    tone: list  # (Hz, dB): ours minus theirs for every note alike
    spread: float  # dB: mean difference of the partials over time, tone removed
    offset: float  # seconds from our rendering to the recording
    body: float = 0.0  # dB: how far the partials of a pitch are off on every pluck of it
    by_note: dict = field(repr=False, default_factory=dict)

    @property
    def alike(self):
        """Share of all plucks, in either, that agree in everything measured."""
        return sum(not p.wrong for p in self.pairs) / max(1, len(self.pairs) + len(self.missing) + len(self.silent))

    def shares(self):
        found = len(self.pairs) / max(1, len(self.pairs) + len(self.missing) + len(self.silent))
        out = {"found": found}
        for k in LIMITS:
            measured = [p for p in self.pairs if k in p.gaps]
            out[k] = sum(k not in p.wrong for p in measured) / max(1, len(measured))
        return out


def _offset(ours, theirs):
    """Seconds to add to our time: the shift under which most plucks meet."""
    if not len(ours) or not len(theirs):
        return 0.0
    away = (theirs[None] - ours[:, None]).ravel()
    away = away[np.abs(away) < 8]
    votes, edges = np.histogram(away, np.arange(-8, 8.01, 0.02))
    middle = edges[np.convolve(votes, np.ones(3), "same").argmax()] + 0.01
    return float(np.median(away[np.abs(away - middle) < 0.05]))


def _begun(notes, heard, lead):
    """When each note of our own rendering is heard to start: the same ruler as for the recording."""
    late = {}
    for n in notes:
        near = [h.time - n.time - lead for h in heard if abs(h.pitch - n.pitch - n.approach) < 1.6]
        late[id(n)] = min((x for x in near if abs(x) < 0.04), key=abs, default=None)
    usual = float(np.median([x for x in late.values() if x is not None] or [0]))
    return {id(n): n.time + lead + (usual if late[id(n)] is None else late[id(n)]) for n in notes}


def measure(sound, finger, pitch, kind, time, until, settle=0.0, moves_at=None):
    """Pitch in fine steps, path, and the partials every other frame: what one note is. Only a stopped note has a path."""
    a = round(time / FRAME)
    out = {}
    last = max(a + 8, min(round(until / FRAME) - 2, a + 90))
    fine = pitch + np.arange(-0.6, 0.61, 0.01)
    if last - a > 14:
        begin = a + 6 + round(settle / FRAME)
        end = min(last, last if moves_at is None else round((time + moves_at) / FRAME), begin + 16)
        if end - begin > 6:
            fit = transcribe._clearest(sound, sound.sharp, begin, end, fine).mean(0)
            out["pitch"] = float(fine[fit.argmax()])
    if kind == "stopped" and until - time > 0.3:
        heard = transcribe.Heard(time, "stopped", pitch, 0.0, until=until)
        out["path"] = transcribe.trace(sound, heard, finger)
    frames = np.arange(a + 4, last, 2)
    out["partials"] = 20 * np.log10(sound.partials(sound.quick, frames, [out.get("pitch", pitch)], COUNT)[:, 0] + 1e-7)
    return out


def _fade(partials):
    """dB per second of the strongest partials."""
    if len(partials) < 14:
        return None
    strong = np.argsort(partials[:4].mean(0))[-5:]
    t = np.arange(len(partials)) * 2 * FRAME
    return float(np.median([-np.polyfit(t, partials[:, k], 1)[0] for k in strong]))


def compare(recording, rate, ours, our_rate, performance, lead):
    """`ours` is a rendering of `performance` whose first beat falls `lead` seconds in."""
    a, b = transcribe.mono(ours, our_rate), transcribe.mono(recording, rate)
    ear_a, ear_b = hearing.hear(a), hearing.hear(b)
    finger_a, finger_b = ear_a[2], ear_b[2]
    heard = transcribe.listen(b, ear=ear_b)
    A, B = transcribe.Sound(a), transcribe.Sound(b)
    notes = [n for n in performance.notes if n.stroke]
    starts = np.array([n.time for n in notes])
    plucks = np.array([h.time for h in heard])
    shift = _offset(starts, plucks)
    begun = _begun(notes, transcribe.listen(a, ear=ear_a), lead)

    free, pairs, silent, raw = set(range(len(heard))), [], [], []
    for n in notes:
        t = n.time + shift
        near = [i for i in free if abs(heard[i].time - t) < MATCH and abs(heard[i].pitch - (n.pitch + n.approach)) < 2.6]
        if not near:
            near = [i for i in free if abs(heard[i].time - t) < MATCH / 2]
        if not near:
            silent.append((n.line, round(t, 2), note_name(n.pitch)))
            continue
        i = min(near, key=lambda i: abs(heard[i].time - t) + 0.02 * abs(heard[i].pitch - n.pitch))
        free.discard(i)
        later = starts[starts > n.time + 0.03]
        until = min(later.min(initial=performance.seconds) - n.time, 3.0)
        settle = n.approach_in + 0.03 if n.approach else 0.0
        about = (settle, n.moves[0][0] if n.moves else None)
        x = measure(A, finger_a, n.pitch, n.kind, begun[id(n)], begun[id(n)] + until, *about)
        y = measure(B, finger_b, n.pitch, n.kind, heard[i].time, heard[i].time + until, *about)
        raw.append((n, heard[i], x, y))

    hz = [440 * 2 ** ((n.pitch - 69) / 12) * np.arange(1, COUNT + 1) for n, *_ in raw]
    early = [x["partials"][:4].mean(0) - y["partials"][:4].mean(0) for _, _, x, y in raw]
    loud = [y["partials"][:4].mean(0) > y["partials"][:4].mean(0).max() - 40 for *_, y in raw]
    band = [np.clip(np.searchsorted(EDGES, f) - 1, 0, len(EDGES) - 1) for f in hz]
    tone = np.zeros(len(EDGES))
    if raw:
        every, where = np.concatenate([e[k] for e, k in zip(early, loud)]), np.concatenate([b[k] for b, k in zip(band, loud)])
        known = [i for i in range(len(EDGES)) if (where == i).sum() > 4]
        if known:
            tone = np.interp(np.arange(len(EDGES)), known, [np.median(every[where == i]) for i in known])

    # what comes back on every pluck of a pitch; three plucks are needed to know it
    left = [np.where(k, e - tone[b_], np.nan) for e, b_, k in zip(early, band, loud)]
    left = [v - np.nanmedian(v) for v in left]
    same, body = {}, {}
    for (n, *_), v in zip(raw, left):
        same.setdefault((n.string, n.kind, round(n.pitch, 1)), []).append(v)
    for key, all_ in same.items():
        if len(all_) >= 3:
            body[key] = np.nan_to_num(np.nanmedian(np.where(np.isnan(all_), 0, all_), 0))

    spread, by_note = [], {}
    for (n, h, x, y), b_, k in zip(raw, band, loud):
        gaps = {"time": round(begun[id(n)] - lead + shift - h.time, 3)}
        if "pitch" in x and "pitch" in y:
            gaps["pitch"] = round(100 * (x["pitch"] - y["pitch"]))
        if "path" in x and "path" in y:
            m = min(len(x["path"]), len(y["path"]))
            gaps["slide"] = round(float(np.sqrt(np.mean((x["path"][:m] - y["path"][:m]) ** 2))), 2)
        m = min(len(x["partials"]), len(y["partials"]))
        difference = (x["partials"][:m] - y["partials"][:m] - tone[b_])[:, k]
        power = lambda z: 10 * np.log10((10 ** ((z[:4] - 0) / 10)).sum(1).mean())  # noqa: E731
        gaps["loudness"] = round(float(power(x["partials"][:, k] - tone[b_][k]) - power(y["partials"][:, k])), 1)
        always = body.get((n.string, n.kind, round(n.pitch, 1)))
        if always is not None:
            playing = difference[:4].mean(0) - always[k]
            gaps["tone"] = round(float(np.abs(playing - np.median(playing)).mean()), 1)
        fades = _fade(x["partials"][:m]), _fade(y["partials"][:m])
        if None not in fades:
            gaps["fade"] = round(fades[0] - fades[1], 1)
        spread.append(np.abs(np.clip(difference, -30, 30)).mean())
        pair = Pair(n.line, round(h.time, 2), note_name(n.pitch), gaps)
        pairs.append(pair)
        by_note[id(n)] = pair
    steady = round(float(np.mean([np.abs(v).mean() for v in body.values()])), 1) if body else 0.0
    missing = [(round(heard[i].time, 2), note_name(heard[i].pitch), round(heard[i].sure, 2)) for i in sorted(free)]
    starts_late = np.median([p.gaps["time"] for p in pairs]) if pairs else 0  # the shift was found on the score's own times
    for p in pairs:
        p.gaps["time"] = round(float(p.gaps["time"] - starts_late), 3)
    curve = [(round(float(f * 2 ** (1 / 6))), round(float(t), 1)) for f, t in zip(EDGES, tone - np.median(tone))]
    return Comparison(
        pairs, missing, silent, curve, round(float(np.mean(spread)), 2) if spread else 0.0, shift - lead, steady, by_note
    )


LOUD = re.compile("(" + "|".join(sorted(LOUDNESS, key=len, reverse=True)) + r"|力\d+)?$")
DECIBELS = 12  # what 力10 to 力100 spans on this instrument: a stroke ten times as hard is only so much louder


def refit(text, performance, comparison):
    """The same score with the loudness of every note moved to where the recording has it."""
    wanted = {}
    for n in performance.notes:
        pair = comparison.by_note.get(id(n))
        if pair and "loudness" in pair.gaps:
            wanted.setdefault((n.line, n.column, n.part), []).append((n.loudness, pair.gaps["loudness"]))
    middle = np.median([g for v in wanted.values() for _, g in v]) if wanted else 0
    lines = text.splitlines()
    for (line, column, part), found in sorted(wanted.items(), reverse=True):  # from the right, so that columns stay true
        now, gap = np.mean(found, 0)
        new = np.clip(now * 10 ** (-0.8 * np.clip(gap - middle, -12, 12) / DECIBELS), 0.08, 1)
        before, token = lines[line - 1][: column - 1], lines[line - 1][column - 1 :]
        word = re.match(r"[^\s|\[\]]+", token)[0]
        body, star, length = word.partition("*")
        parts = body.split("+")
        parts[part] = LOUD.sub(f"力{round(100 * new)}", parts[part], count=1)
        lines[line - 1] = before + "+".join(parts) + star + length + token[len(word) :]
    return "\n".join(lines) + "\n"
