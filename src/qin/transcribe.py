"""From a recording of a qin to a .qin score.

    recording --hearing.hear--> plucks --trace--> pitch over time --hands_for--> strings and places --write--> score

What a recording shows (when, how high, how the pitch moves, how loud) is measured. What it cannot show (which of two
strings that hold the same note, which finger) is an inference: `Heard.sure` says how far to trust it.
"""

import math
from dataclasses import dataclass, field, replace
from itertools import pairwise

import numpy as np
from scipy.signal import resample_poly

from . import hearing
from .hearing import FRAME, KINDS, LOWEST, RATE, ROWS
from .score import HARMONIC, HUI, TUNINGS, hui_at, midi, note_name
from .strings import stiffness

MAYBE = 0.12  # the network suspects a pluck. Then the sound is asked too:
# weights of: the network's log odds, dB the partials rise, a surer pluck whose partial this could be, its level against the
# seconds around it, the same note just before; bias. Fitted on our own examples, no recording among them.
JUDGE = (1.85, 0.09, -2.958, 0.139, -0.865, 0.56)
SURE = 0.45
PARTIAL_OF = (12, 19, 24, 28, 31, 34, 36)  # semitones from a string to its partials
TOGETHER = 0.03  # seconds: closer plucks are one 撮
HIGHEST, NEAREST = 31.0, 0.7  # semitones above the open string that a finger can stop
STILL = 0.3  # semitones: a smaller move is no slide
PARTIALS = 12
STIFF = np.geomspace(1e-6, 3e-3, 60)  # stiffness B: partial k of a string is sharp by the factor sqrt(1 + B k²)
LADDER = 6.0  # what the ladder of partials weighs against the network's vote for a string
CLOSE, STEP = 0.8, 0.05  # semitones: how far around the network's pitch to look, and how finely


@dataclass
class Heard:
    time: float  # seconds into the recording
    kind: str
    pitch: float  # midi, where the finger first stands still; for a harmonic, what sounds
    decibels: float  # its partials, against the loudest note
    path: np.ndarray = field(default=None, repr=False)  # midi, one value every FRAME seconds from `time` on
    ladder: np.ndarray | None = None  # how well a string of each stiffness in STIFF fits its partials
    votes: np.ndarray = field(default=None, repr=False)  # how much each string looks like the one
    tried: dict = field(default_factory=dict, repr=False)  # (string, kind): how unlike the recording it sounds, from rehearse.py
    until: float = 0.0
    string: int = -1
    place: float = 0.0  # semitones above the open string
    sure: float = 1.0


def mono(y, rate):
    """Any recording to what the ear expects."""
    y = np.asarray(y, float)
    y = y.mean(1) if y.ndim > 1 else y
    g = math.gcd(int(rate), RATE)
    return resample_poly(y, RATE // g, int(rate) // g).astype(np.float32) if rate != RATE else y.astype(np.float32)


class Sound:
    """A recording with its partials within reach."""

    def __init__(self, y):
        self.y, self.seconds = y, len(y) / RATE
        self.sharp = np.sqrt(hearing.spectrum(y, 4096, 8192))
        self.quick = np.sqrt(hearing.spectrum(y, 2048, 8192))

    def partials(self, spectra, frames, pitches, count=PARTIALS):
        """Amplitudes, frames x pitches x partials; zero above half the sampling rate."""
        hz = 440 * 2 ** ((np.asarray(pitches, float) - 69) / 12)
        at = np.outer(hz, np.arange(1, count + 1)) * 8192 / RATE
        low = np.minimum(at.astype(int), spectra.shape[1] - 2)
        part, frames = at - low, np.clip(frames, 0, len(spectra) - 1)
        rows = spectra[frames]
        return np.where(at < 4000, rows[:, low] * (1 - part) + rows[:, low + 1] * part, 0)


def _clearest(sound, spectra, first, last, pitches):
    """How well each pitch fits, frames x pitches: the partials must agree, not one strong one decide."""
    a = sound.partials(spectra, np.arange(first, max(last, first + 1)), pitches)
    floor = 0.003 * a.max() + 1e-9
    trust = 0.8 ** np.arange(a.shape[2])  # a stiff string's high partials are sharp
    return np.log(a + floor) @ (trust / trust.sum())


def trace(sound, note, finger):
    """The pitch of a stopped note while the finger moves: the path that fits both the partials and the network best."""
    first = round(note.time / FRAME) + 2
    last = min(int(note.until / FRAME), first + int(4 / FRAME), len(finger) - 1)
    around = note.pitch + np.arange(-7, 7 + STEP, STEP)
    if last - first < 4:
        return np.full(max(1, last - first), note.pitch)
    fit = _clearest(sound, sound.quick if note.pitch > 45 else sound.sharp, first, last, around)
    fit = fit - fit.max(1, keepdims=True)
    row = np.clip(np.round(around - LOWEST).astype(int), 0, ROWS - 1)
    fit = fit + 0.35 * np.log(finger[first:last][:, row] + 0.02)
    reach = 8  # steps a finger can move in one frame: 35 semitones a second
    best, back = fit[0] - 0.4 * np.abs(around - note.pitch), []
    toll = 0.05 * np.abs(np.arange(-reach, reach + 1))
    for f in fit[1:]:
        padded = np.pad(best, reach, constant_values=-np.inf)
        options = np.stack([padded[i : i + len(best)] for i in range(2 * reach + 1)]) - toll[:, None]
        choice = options.argmax(0)
        back.append(choice - reach)
        best = options[choice, np.arange(len(best))] + f
    i, path = int(best.argmax()), []
    for b in reversed(back):
        path.append(i)
        i = int(np.clip(i + b[i], 0, len(around) - 1))
    path.append(i)
    path = around[path[::-1]]
    return np.r_[path[0], path[0], path]  # the two frames under the nail


def _judge(sound, total, pooled, at):
    """0 to 1 for every suspected pluck: does the sound agree that something new started here?"""
    if not at:
        return []
    around, facts, wide = sound.quick.max(1), [], round(4 / FRAME)
    for t, row in at:
        after, before = (
            sound.partials(sound.quick, np.arange(t + a, t + b), [LOWEST + row], 10)[:, 0].mean(0)
            for a, b in ((4, 10), (-12, -5))
        )
        floor = 0.03 * after.max() + 1e-9
        rise = np.sort(20 * np.log10((after + floor) / (before + floor)))[-3:].mean()
        beside = max((total[u, q] for u, q in at if row - q in PARTIAL_OF and abs(u - t) < 4), default=0.0)
        again = any(total[u, q] > total[t, row] and abs(q - row) <= 1 and 0 < abs(u - t) < 0.08 / FRAME for u, q in at)
        loudest = around[max(0, t - wide) : t + wide].max() + 1e-9
        p = min(pooled[t, row], 0.9999)
        facts.append((math.log(p / (1.0001 - p)), rise, beside, 20 * math.log10(after.max() / loudest + 1e-9), again, 1))
    return 1 / (1 + np.exp(-np.array(facts, float) @ np.array(JUDGE)))


def _ladder(y, note):
    """How well the partials fit a string of each stiffness in STIFF. The partials of a stiff string are a little sharp, the
    twentieth by 2 cents on 七弦 and 12 on 一弦, and four times as much at half the length. No microphone and no room can
    change that, so it tells strings apart that sound alike."""
    first = int((note.time + 0.04) * RATE)
    piece = y[first : first + int(np.clip(note.until - note.time - 0.06, 0.1, 0.9) * RATE)]
    if len(piece) < 0.05 * RATE:
        return np.zeros(len(STIFF))
    size, f = 1 << 17, 440 * 2 ** ((note.pitch - 69) / 12)
    level = np.abs(np.fft.rfft(piece * np.hanning(len(piece)), size))
    k = np.arange(4, 27)
    k = k[k * f < 7000]
    around = np.array([np.median(level[int((q - 0.45) * f * size / RATE) : int((q + 0.45) * f * size / RATE)]) for q in k])
    tuned = 2 ** (np.arange(-4, 4.1, 0.5) / 1200)[:, None, None]
    rung = (tuned * k * f * np.sqrt(1 + STIFF[:, None] * k**2) * size / RATE).round().astype(int)
    height = np.minimum(level[np.minimum(rung, len(level) - 1)] / (around + 1e-9), 60)
    return np.log(height + 0.5).mean(2).max(0)


def listen(y, rate=RATE, ear=None):
    """Every pluck in a recording, in order, with its pitch, its path and how loud it is."""
    y = mono(y, rate)
    sound = Sound(y)
    plucked, strings, finger = ear or hearing.hear(y)
    total = plucked.max(0)
    wide = np.pad(total, ((0, 0), (1, 1)))
    pooled = total + 0.6 * (wide[:, :-2] + wide[:, 2:])  # a note that starts with a slide lies between two rows
    around = np.pad(pooled, ((3, 3), (1, 1)))
    peak = np.max([around[3 + i : 3 + i + len(total), 1 + j : 1 + j + ROWS] for i in range(-3, 4) for j in (-1, 0, 1)], 0)
    at = [(int(t), int(row)) for t, row in zip(*np.nonzero((pooled >= peak) & (pooled > MAYBE)))]
    notes, taken = [], []
    for sure, (t, row) in sorted(zip(_judge(sound, total, pooled, at), at), reverse=True):
        if sure < SURE or any(abs(t - u) < 0.08 / FRAME and abs(row - q) <= 1 for u, q in taken):
            continue  # too doubtful, or the same pluck seen twice
        taken.append((t, row))
        near = total[max(0, t - 1) : t + 2, row]
        when = (t + (near * np.arange(-1, len(near) - 1)).sum() / near.sum() if len(near) == 3 else t) * FRAME
        kind = KINDS[int(plucked[:, t, row].argmax())]
        notes.append(Heard(when, kind, float(LOWEST + row), 0.0, votes=strings[:, t, row], sure=float(sure)))
    notes.sort(key=lambda n: n.time)
    starts = np.array([n.time for n in notes] + [sound.seconds])
    for n in notes:
        n.until = float(starts[starts > n.time + TOGETHER].min(initial=sound.seconds))
        fine = n.pitch + np.arange(-CLOSE, CLOSE + STEP / 5, STEP / 5)
        a = round(n.time / FRAME) + 6
        fit = _clearest(sound, sound.sharp, a, min(round(n.until / FRAME) - 2, a + 16), fine).mean(0)
        n.pitch = float(fine[fit.argmax()])
        n.path = trace(sound, n, finger)  # for every kind: it may turn out to be a stopped note later
        level = sound.partials(sound.quick, np.arange(a, a + 10), [n.pitch])
        n.decibels = float(10 * np.log10((level**2).sum(2).mean() + 1e-12))
        n.ladder = _ladder(y, n)
    loudest = max((n.decibels for n in notes), default=0)
    for n in notes:
        n.decibels -= loudest
    return notes


# ---- which string, which place ------------------------------------------------------------------------------------


def tuning_of(notes):
    """Seven open strings that explain the plucks that sounded open: a known tuning, moved to where this qin stands."""
    opens = [(n.pitch, n.sure) for n in notes if n.kind == "open"] or [(n.pitch, n.sure) for n in notes]
    pitch, weight = np.array(opens).T
    best = None
    for names in [*TUNINGS.values(), "C2 C2 F2 G2 A2 C3 D3"]:
        strings = np.array([midi(n) for n in names.split()], float)
        for shift in np.arange(-3, 3.01, 0.05):
            away = np.abs(pitch[:, None] - strings - shift).min(1)
            score = (weight * np.exp(-((away / 0.12) ** 2))).sum() - 0.02 * weight.sum() * abs(shift)
            if best is None or score > best[0]:
                best = score, strings + shift
    strings = best[1]
    for i, s in enumerate(strings.copy()):  # every string where it really stands
        near = pitch[np.abs(pitch - s) < 0.35]
        if len(near) >= 3:
            strings[i] = np.median(near)
    return tuple(float(round(s, 2)) for s in strings)


def tuning_name(strings):
    """`正調` when it is that, else notes with cents: C2-12."""
    for name, notes in TUNINGS.items():
        if all(abs(midi(n) - s) < 0.03 for n, s in zip(notes.split(), strings)):
            return name
    return " ".join(note_name(s) + (f"{round(100 * (s - round(s))):+d}" if round(100 * (s - round(s))) else "") for s in strings)


NODES = {}  # 泛音: semitones above the open string that sound, and where to touch for them
for _hui, _partial in sorted(HARMONIC.items(), key=lambda x: abs(x[0] - 7)):
    NODES.setdefault(round(12 * math.log2(_partial), 2), _hui)


def _choices(n, strings):
    """(string, place, kind, cost) for every way to play this note. The network's opinion weighs, the pitch decides."""
    votes = -np.log(n.votes + 0.01)
    fits = n.ladder if n.ladder is not None else np.zeros(len(STIFF))
    out = []

    def ladder(s, shorter):
        b = stiffness(s, 440 * 2 ** ((strings[s] - 69) / 12)) * shorter**2
        return LADDER * float(fits.max() - np.interp(np.log(b), np.log(STIFF), fits))

    for s, open_pitch in enumerate(strings):
        up = n.pitch - open_pitch
        if n.kind != "harmonic" and abs(up) < 0.4:
            out.append((s, 0.0, "open", votes[s] + ladder(s, 1) + (0 if n.kind == "open" else 1.5) + 4 * max(0, abs(up) - 0.1)))
        if n.kind != "harmonic" and NEAREST < up < HIGHEST:
            out.append(
                (
                    s,
                    up,
                    "stopped",
                    votes[s] + ladder(s, 2 ** (up / 12)) + (0 if n.kind == "stopped" else 2.5) + 0.03 * max(0, up - 14),
                )
            )
        for sounds, hui in NODES.items():
            if abs(up - sounds) < 0.35:
                place = -12 * math.log2(HUI[hui])
                rare = 0.15 * abs(hui - 7) / 3 + (0.8 if hui in (1, 13, 6, 8, 11, 3) else 0)
                out.append(
                    (s, place, "harmonic", votes[s] + ladder(s, 2 ** (sounds / 12)) + rare + (0 if n.kind == "harmonic" else 3.5))
                )
    if n.tried:  # what was not tried is taken to be as bad as the worst that was
        out = [(s, place, kind, cost + n.tried.get((s, kind), max(n.tried.values()))) for s, place, kind, cost in out]
    return out


def hands_for(notes, strings):
    """Gives every note a string and a place, so that one left hand can play them all. Notes no string can hold are dropped."""

    def share(place):
        return 2 ** (-place / 12)

    kept, tables = [], []
    for n in notes:
        options = _choices(n, strings)
        if options:
            kept.append(n)
            tables.append(options)
    if not kept:
        return []
    # state: the choice for this note, remembering where the hand was left by earlier ones
    trail = [[(c[3], None, share(c[1]) if c[2] == "stopped" else None, kept[0].time) for c in tables[0]]]
    for i in range(1, len(kept)):
        now, row = kept[i], []
        together = now.time - kept[i - 1].time < TOGETHER
        for s, place, kind, cost in tables[i]:
            best = None
            for j, (total, _, hand, since) in enumerate(trail[-1]):
                extra = 6.0 if together and tables[i - 1][j][0] == s else 0.0
                if kind == "stopped" and hand is not None:
                    far, free = abs(share(place) - hand), max(now.time - since, 0.05)
                    extra += 5 * far + 2.5 * max(0, far / free - 1.2)
                if best is None or total + extra < best[0]:
                    best = (
                        total + extra,
                        j,
                        share(place) if kind == "stopped" else hand,
                        now.time if kind == "stopped" else since,
                    )
            row.append((best[0] + cost, *best[1:]))
        trail.append(row)
    j = int(np.argmin([x[0] for x in trail[-1]]))
    for i in range(len(kept) - 1, -1, -1):
        s, place, kind, cost = tables[i][j]
        others = [c[3] for c in tables[i] if c[0] != s]
        margin = min(others) - cost if others else 9.0
        kept[i] = replace(
            kept[i], string=s, place=place, kind=kind, sure=round(kept[i].sure * float(1 / (1 + np.exp(-margin))), 2)
        )
        j = trail[i][j][1]
    return kept


# ---- what the finger did ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Motion:
    pitch: float  # where it first stands still
    approach: float = 0.0  # semitones away at the pluck
    approach_in: float = 0.0
    moves: tuple = ()  # (seconds after the pluck, midi, seconds it takes)
    shake: tuple = ()  # (half a swing in semitones, swings per second)


def _legs(path):
    """Travels in one direction: (first frame, last frame). A finger that stops on the way makes two of them."""
    legs, start, turn, up = [], 0, 0, 0
    for i in range(1, len(path)):
        if up * (path[i] - path[turn]) >= 0 and up:
            turn = i
        elif abs(path[i] - path[turn]) > 0.15:
            if up:
                legs.append((start, turn))
            start, turn, up = turn, i, np.sign(path[i] - path[turn])
    if up:
        legs.append((start, turn))
    speed = np.abs(np.gradient(path)) / FRAME
    out = []
    for a, b in legs:
        moving = [i for i in range(a, b + 1) if speed[i] > 1.5]
        for i in moving:
            if out and out[-1][2] == a and i - out[-1][1] <= 4:
                out[-1][1] = i
            else:
                out.append([i, i, a])
    return [(a, b) for a, b, _ in out]


def motion(path):
    """A measured path as stops, slides between them, and a shake."""
    path = np.asarray(path, float)
    if len(path) < 8:
        return Motion(float(np.median(path)))
    window = np.hanning(7)[1:-1] / np.hanning(7).sum()
    smooth = np.convolve(np.pad(path, 2, mode="edge"), window, "valid")
    legs = [(a, b, smooth[min(b + 1, len(path) - 1)] - smooth[max(a - 1, 0)]) for a, b in _legs(smooth)]
    legs = [x for x in legs if abs(x[2]) > 0.2]
    # three or more swings back and forth, none of them wide, are 吟 or 猱 and not slides
    swinging = set()
    for i in range(len(legs) - 2):
        three = legs[i : i + 3]
        turns = all(x[2] * y[2] < 0 and y[0] - x[1] < 0.2 / FRAME for x, y in pairwise(three))
        if turns and max(abs(x[2]) for x in three) < 1.6 and min(abs(x[2]) for x in three) > 0.4 * max(abs(x[2]) for x in three):
            swinging |= {i, i + 1, i + 2}
    slides = [x for i, x in enumerate(legs) if i not in swinging and abs(x[2]) > STILL]
    edges = [0, *(e for a, b, _ in slides for e in (a, b + 1)), len(path)]
    stands = [(min(a, len(path) - 1), max(b, a + 1)) for a, b in zip(edges[::2], edges[1::2])]
    level = [float(np.median(path[a:b])) for a, b in stands]
    approach, within, moves = 0.0, 0.0, []
    for i, (a, b, _) in enumerate(slides):
        if i == 0 and a * FRAME < 0.07 and b * FRAME < 0.7:
            approach, within = float(smooth[0] - level[1]), max(0.04, (b + 1) * FRAME)
            level[0] = level[1]
        else:
            moves.append((a * FRAME, level[i + 1], max(0.05, (b + 1 - a) * FRAME)))
    longest = max(stands, key=lambda s: s[1] - s[0])
    return Motion(level[0], approach, within, tuple(moves), _shake(path, longest))


def _shake(path, stop):
    part = path[stop[0] + 6 : stop[1]]
    if len(part) < 0.45 / FRAME:
        return ()
    x = np.arange(len(part))
    part = part - np.polyval(np.polyfit(x, part, 2), x)
    spectrum = np.abs(np.fft.rfft(part * np.hanning(len(part)), 1024))
    hz = np.fft.rfftfreq(1024, FRAME)
    band = (hz > 1.8) & (hz < 7)
    i = np.flatnonzero(band)[spectrum[band].argmax()]
    width = 4 * spectrum[i] / len(part)
    steady = spectrum[abs(hz - hz[i]) < 1.5].sum() / spectrum[hz < 20].sum()
    return (round(float(width), 2), round(float(hz[i]), 1)) if width > 0.07 and steady > 0.35 else ()


# ---- the score ----------------------------------------------------------------------------------------------------


def _token(n, length, loud):
    from .score import STRINGS

    string = STRINGS[n.string]
    if n.kind == "open":
        return f"散{string}{loud}"
    if n.kind == "harmonic":
        hui = min(range(1, 14), key=lambda h: abs(-12 * math.log2(HUI[h]) - n.place))
        return f"泛{hui}{string}{loud}"
    m = motion(n.path) if n.path is not None else Motion(n.pitch)
    open_pitch = n.pitch - n.place

    def hui(pitch):
        return f"{hui_at(min(max(pitch - open_pitch, NEAREST), HIGHEST)):g}"

    before = f"{'綽' if m.approach < 0 else '注'}{abs(m.approach):.1f}~{m.approach_in:.2f}" if m.approach else ""
    after = f"{'猱' if m.shake[0] > 0.3 else '吟'}{m.shake[0]:g}~{m.shake[1]:g}" if m.shake else ""
    here = m.pitch
    for at, to, within in m.moves:
        if at < length - 0.03 and hui(to) != hui(here):
            after += f"{'上' if to > here else '下'}{hui(to)}@{at / length:.3f}~{min(within, length - at):.2f}"
            here = to
    place = float(hui(m.pitch))
    finger = "名" if place >= 9 and not m.moves else "大"
    return f"{before}{finger}{hui(m.pitch)}{string}{after}{loud}"


def write(notes, strings, seconds, title="", loudness=None):
    """Heard notes as .qin text in free rhythm: one beat is one second."""
    loudness = loudness or [float(np.clip(0.9 * 10 ** (n.decibels / 32), 0.1, 1)) for n in notes]
    lines = [f"曲名 {title}" if title else None, f"定弦 {tuning_name(strings)}", "速 60", "", "段 一"]
    lines = [x for x in lines if x is not None]
    groups = []
    for n, loud in zip(notes, loudness):
        if groups and n.time - groups[-1][0][0].time < TOGETHER and all(n.string != m.string for m, _ in groups[-1]):
            groups[-1].append((n, loud))
        else:
            groups.append([(n, loud)])
    times = [round(g[0][0].time, 2) for g in groups] + [round(max(seconds, groups[-1][0][0].time + 0.5), 2)] if groups else []
    line, started = [f"-*{times[0]:g}"] if times and times[0] > 0 else [], times[0] if times else 0
    for i, g in enumerate(groups):
        length = max(0.01, round(times[i + 1] - times[i], 2))
        line.append("+".join(_token(n, length, f"力{round(100 * loud)}") for n, loud in g) + f"*{length:g}")
        if length > 1.2 or times[i + 1] - started > 6 or i == len(groups) - 1:
            lines += [f"# {int(started // 60)}:{started % 60:04.1f}", " ".join(line)]
            line, started = [], times[i + 1]
    return "\n".join(lines) + "\n"
