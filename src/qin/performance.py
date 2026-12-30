"""What the two hands do in a score, note by note, in seconds. Tempo, repeats, loudness and technique end up here."""

import math
from dataclasses import dataclass, field
from fractions import Fraction

from .parser import parse
from .score import (
    APPROACH,
    COMPOUND,
    HARMONIC,
    LIFTS,
    LOUDNESS,
    NUDGES,
    SHAKES,
    SWEEPS,
    Group,
    Hold,
    Hush,
    LeftOnly,
    Mark,
    Mistake,
    ScoreError,
    Shake,
    Slide,
    Sweep,
    Tone,
    semitones,
)  # fmt: skip


@dataclass
class Note:
    """One thing that happens on one string. `stroke` is None when the right hand does nothing (走 and 罨)."""

    time: float  # seconds
    string: int  # 0-6
    kind: str  # open, stopped, harmonic, carried (走: slides on without a pluck)
    place: float  # semitones above the open string where the finger is; 0 = open
    pitch: float  # midi number that sounds
    stroke: str | None
    loudness: float  # 0-1
    finger: str = ""
    seconds: float = 0  # written length
    approach: float = 0  # semitones away from the place at the start
    approach_in: float = 0  # seconds to arrive
    moves: list = field(default_factory=list)  # [seconds after the start, semitones above the open string, seconds]
    shake: tuple = ()  # (semitones, swings per second)
    chord: bool = False
    bar: int = 0
    line: int = 0
    column: int = 0
    part: int = 0  # which one of several joined by +

    @property
    def end_place(self):
        return self.moves[-1][1] if self.moves else self.place


@dataclass(frozen=True)
class PlayedBar:
    start: float  # seconds
    section: str
    line: int


@dataclass
class Performance:
    title: str
    open_strings: tuple
    notes: list
    hushes: list  # seconds at which the palm falls on all strings
    bars: list
    seconds: float


def _expand(score):
    """Sections with 段 x = y filled in and repeats written out."""
    known = {}
    for section in score.sections:
        lines = known[section.same_as] if section.same_as else section.lines
        known[section.name] = lines
        bars, start = [], 0
        for bar in (b for line in lines for b in line):
            if bar.opens:
                start = len(bars)
            bars.append(bar)
            if bar.closes:
                bars += bars[start:] * (bar.closes - 1)
                start = len(bars)
        yield section, bars


class _Tempo:
    """Beats to seconds. 漸慢 and 漸快 change the tempo at every beat, until the next tempo mark or the end of the section."""

    def __init__(self, bpm):
        self.base = self.now = bpm
        self.ramp = None

    def new_section(self):
        self.now, self.ramp = self.base, None

    def mark(self, m, beats_left):
        if m.word == "速":
            self.base = self.now = m.value
            self.ramp = None
        elif m.word == "原速":
            self.now, self.ramp = self.base, None
        else:
            goal = m.value or self.now * (0.6 if m.word == "漸慢" else 1.5)
            self.ramp = (goal / self.now) ** (1 / max(1.0, float(beats_left)))

    def seconds(self, beats):
        if not self.ramp or self.ramp == 1:
            return float(beats) * 60 / self.now
        rate = math.log(self.ramp)
        start, self.now = self.now, self.now * self.ramp ** float(beats)
        return 60 / rate * (1 / start - 1 / self.now)


def _loud(word):
    return float(word[1:]) / 100 if word.startswith("力") else LOUDNESS[word]


def _flatten(items, scale=Fraction(1)):
    for item in items:
        if isinstance(item, Group):
            inner = sum((i.beats for i in item.items if not isinstance(i, Mark)), Fraction(0)) or 1
            yield from _flatten(item.items, scale * item.beats / inner)
        elif isinstance(item, Mark):
            yield item, Fraction(0)
        else:
            yield item, item.beats * scale


def _timeline(score):
    """(seconds, length, loudness, beat, bar number) for every beat, and the bars."""
    beats, bars, clock, tempo, level = [], [], 0.0, _Tempo(score.tempo), LOUDNESS["平"]
    for section, written in _expand(score):
        flat = [(item, length, b) for b, bar in enumerate(written) for item, length in _flatten(bar.items)]
        starts, hairpin = {}, None
        tempo.new_section()
        for i, (item, length, b) in enumerate(flat):
            starts.setdefault(b, clock)
            if isinstance(item, Mark):
                if item.word in ("速", "原速", "漸慢", "漸快"):
                    ahead = 0
                    for other, more, _ in flat[i + 1 :]:
                        if isinstance(other, Mark) and other.word in ("速", "原速", "漸慢", "漸快"):
                            break
                        ahead += more
                    tempo.mark(item, ahead)
                elif item.word in ("漸強", "漸弱"):
                    ahead, goal = 0, None
                    for other, more, _ in flat[i + 1 :]:
                        if isinstance(other, Mark) and (other.word in LOUDNESS or other.word.startswith("力")):
                            goal = _loud(other.word)
                            break
                        ahead += more
                    goal = goal or min(1.0, max(0.27, level + (0.25 if item.word == "漸強" else -0.25)))
                    hairpin = (level, goal, float(ahead) or 1.0, 0.0)
                else:
                    level, hairpin = _loud(item.word), None
                continue
            seconds = tempo.seconds(length)
            if hairpin:
                start, goal, over, done = hairpin
                level = start + (goal - start) * min(1, done / over)
                hairpin = (start, goal, over, done + float(length))
            beats.append((clock, seconds, level, item, len(bars) + b))
            clock += seconds
        for b, bar in enumerate(written):
            bars.append(PlayedBar(starts.get(b, clock), section.name, bar.line))
    return beats, bars, clock


class _Hands:
    """Turns written parts into notes, remembering what the left hand holds."""

    def __init__(self, open_strings):
        self.open, self.notes, self.hushes, self.mistakes = open_strings, [], [], []

    def last(self, test):
        return next((n for n in reversed(self.notes) if test(n)), None)

    def note(self, base, string, kind, place, stroke, **more):
        pitch = self.open[string] + (12 * math.log2(more.pop("partial")) if kind == "harmonic" else place)
        self.notes.append(Note(string=string, kind=kind, place=place, pitch=pitch, stroke=stroke, **base, **more))
        return self.notes[-1]

    def tone(self, t, base, seconds, chord):
        kind = {"散": "open", "泛": "harmonic"}.get(t.left, "stopped")
        place = 0.0 if t.hui is None else semitones(t.hui)
        stroke = t.stroke or ("挑" if t.string >= 5 else "勾")
        strokes = COMPOUND.get(stroke, [(stroke, 0)])
        if t.gap:
            shortest = min(g for _, g in strokes if g)
            strokes = [(s, g * t.gap / shortest) for s, g in strokes]
        finger = {"散": "", "泛": "名" if (t.hui or 0) >= 10 else "大"}.get(t.left, t.left)
        more = dict(finger=finger, chord=chord)
        if kind == "harmonic":
            more["partial"] = HARMONIC[int(t.hui)]
        delay = 0.0
        for s, gap in strokes[:-1]:
            self.note(dict(base, time=base["time"] + delay), t.string, kind, place, s, **more)
            delay += gap
        if t.approach:
            by, within = APPROACH[t.approach]
            if t.approach_by is not None:
                by = math.copysign(t.approach_by, by)
            if delay == 0:
                more.update(approach=by, approach_in=t.approach_in or min(within, 0.6 * seconds))
        moves = []
        for a in t.after:
            if isinstance(a, Slide):
                moves.append([(0.5 if a.at is None else a.at) * seconds, semitones(a.hui), a.seconds])
            elif isinstance(a, Shake):
                width, rate = SHAKES[a.word]
                more["shake"] = (a.by or width, a.rate or rate)
            elif a in SHAKES:
                more["shake"] = SHAKES[a]
            else:
                moves += [[at, semitones(max(t.hui - share, 1)) if share else place, s] for at, share, s in NUDGES[a]]
        here = place
        for i, (at, to, within) in enumerate(moves):
            room = moves[i + 1][0] - at if i + 1 < len(moves) else max(0.08, seconds - at)
            moves[i][2] = min(within or 0.12 + 0.045 * abs(to - here), max(room, 0.08))
            here = to
        self.note(dict(base, time=base["time"] + delay), t.string, kind, place, strokes[-1][0], moves=moves, **more)

    def left_only(self, p, base, where):
        def refuse(message):
            self.mistakes.append(Mistake(where.line, where.column, message, "", where.width))

        if p.word in LIFTS:
            held = self.last(lambda n: n.kind in ("stopped", "carried"))
            if held is None:
                return refuse(f"{p.word} needs a stopped note before it")
            self.note(base, held.string, "open", 0.0, p.word, finger=held.finger)
        elif p.word == "走":
            held = self.last(lambda n: n.kind in ("stopped", "carried") if p.string is None else n.string == p.string)
            if held is None or held.kind not in ("stopped", "carried"):
                return refuse("走 needs a finger that already stops this string")
            place = semitones(p.hui)
            away = held.end_place - place
            self.note(
                base, held.string, "carried", place, None, finger=held.finger, approach=away, approach_in=0.10 + 0.045 * abs(away)
            )
        elif p.word == "罨":
            self.note(base, p.string, "stopped", semitones(p.hui), None, finger=p.finger or "大")
        else:
            held = self.last(lambda n: n.kind == "stopped" and n.finger == "大")
            if held is None:
                return refuse("掐起 needs a note stopped by the thumb (大) before it")
            time = held.time + p.gap if p.gap is not None else base["time"]
            self.note(dict(base, time=time), held.string, "stopped", semitones(p.hui), "掐起", finger="名")

    def beat(self, start, seconds, level, item, bar):
        for i, part in enumerate(item.parts):
            loud = getattr(part, "loud", None)
            base = dict(time=start, loudness=_loud(loud) if loud else level, seconds=seconds, bar=bar)
            base.update(line=item.where.line, column=item.where.column, part=i)
            if isinstance(part, Tone):
                self.tone(part, base, seconds, len(item.parts) > 1)
            elif isinstance(part, LeftOnly):
                self.left_only(part, base, item.where)
            elif isinstance(part, Sweep):
                stroke, gap = SWEEPS[part.word]
                step = 1 if part.last > part.first else -1
                for k, s in enumerate(range(part.first, part.last + step, step)):
                    self.note(dict(base, time=start + k * (part.gap or gap)), s, "open", 0.0, stroke)
            elif isinstance(part, Hush):
                self.hushes.append(start)
            elif isinstance(part, Hold) and self.notes and len(item.parts) == 1:
                last = self.notes[-1].time
                for n in self.notes[-7:]:
                    if last - n.time < 0.01:
                        n.seconds = start + seconds - n.time


def perform(score, text=""):
    """Every note with its time in seconds. Raises ScoreError when the left hand is asked for the impossible."""
    beats, bars, seconds = _timeline(score)
    hands = _Hands(score.open_strings)
    for beat in beats:
        hands.beat(*beat)
    if hands.mistakes:
        raise ScoreError(hands.mistakes, text)
    notes = sorted(hands.notes, key=lambda n: n.time)
    return Performance(score.title, score.open_strings, notes, hands.hushes, bars, seconds)


def read(text):
    """Text to Performance."""
    return perform(parse(text), text)
