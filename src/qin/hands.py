"""What both hands do to the strings: a Performance becomes finger positions, pressures and plucks."""

from dataclasses import dataclass

import numpy as np

from .engine import RATE, ROW
from .score import LIFTS, OUTWARD
from .strings import LENGTH, SHARP_PLACES, STEEL
from .strings import string as string_of

STRIKE = 0.008  # seconds from the first touch of 罨 to full pressure
LEAD = 0.5  # seconds before the first note, so that the first finger can arrive
RUB, RUB_SPEED = 1.5e-6, 0.35  # metres the winding lifts a finger that slides this fast (m/s) or faster; slow ones are silent
# Damping of the fingertip's rim against its middle. Pressed flesh is hard: real stopped notes ring almost as long as open ones.
# A finger that only touches is soft all over, and takes the shine off a harmonic.
HARD_RIM, SOFT_RIM = 0.03, 0.4
FIRM, RESTING = 7.0, 0.3  # newtons: a finger that stops the string, a finger that only quiets it


@dataclass(frozen=True)
class Touch:
    """One kind of fingertip. SI units."""

    tip: float
    stiffness: float
    damping: float
    friction: float
    mass: float
    arm: float
    arm_damping: float
    rough: float
    width: float


NAIL = Touch(0.00025, 1.4e5, 1.2, 0.27, 0.005, 1500, 4.5, 1.1e-5, 0.0004)
NAIL_AND_FLESH = Touch(0.00045, 7e4, 2.0, 0.33, 0.008, 1400, 6.0, 1.3e-5, 0.0005)
NAIL_EDGE = Touch(0.0004, 8e4, 2.0, 0.27, 0.005, 1500, 6.0, 8e-6, 0.0008)  # 泛音: rounder, so the scrape stays out


@dataclass(frozen=True)
class Pluck:
    string: int
    start: int  # sample
    nail: tuple  # place and Touch, then direction, in the order engine.c reads them
    path: np.ndarray  # rows x (across, height, lean)


@dataclass(frozen=True)
class Hands:
    motion: (
        np.ndarray
    )  # 6 x 7 x rows: place m, press N, stiffness N/m, damping Ns/m, rub m, damping at the edge of the fingertip Ns/m
    plucks: list
    seconds: float


def intonation(string, semitones, strings=STEEL):
    """How far (in semitones) a finger must move back to sound in tune."""
    return np.interp(np.asarray(semitones, float), SHARP_PLACES, strings.sharp[string]) / 100


def place_of(string, semitones, strings=STEEL):
    """Metres from the bridge."""
    p = np.asarray(semitones, float)
    return LENGTH * 2.0 ** (-(p - intonation(string, p, strings)) / 12)


def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def arrive(x):
    """A slide into a note starts fast and settles slowly."""
    return 1 - (1 - np.clip(x, 0, 1)) ** 2.2


def pluck(
    string, tension, time, x, force, touch=NAIL_AND_FLESH, outward=False, speed=0.7, lean=(0.12, 1.05), depth=1.0, strings=STEEL
):
    """The nail lands beside the string, drags it until the force is reached, leans and lets go at `time`."""
    side = 1 if outward else -1
    pull = force / (tension * (1 / x + 1 / (LENGTH - x)))
    reach = pull + force / touch.arm
    lasts = 0.012 + reach / speed
    t = np.arange(int((lasts + 0.05) / ROW) + 3) * ROW
    u = np.clip(t / lasts, 0, 1)
    start = -side * (touch.tip + strings.diameter[string] / 2 + 0.0008)
    across = start + side * (reach + 0.0035) * u**1.25 + side * np.clip(t - lasts, 0, 0.03) * speed * 1.2
    # A light stroke also hooks the string less deeply. With one depth for all, soft and loud sound alike.
    height = -(0.0003 + 0.001325 * force / 3) * depth + 0.10 * np.clip(t - lasts - 0.004, 0, 1)
    leaning = lean[0] + (lean[1] - lean[0]) * np.clip((t / lasts - 0.35) / 0.65, 0, 1) ** 1.5
    nail = (
        x,
        touch.tip,
        touch.stiffness,
        touch.damping,
        touch.friction,
        touch.mass,
        touch.arm,
        touch.arm_damping,
        touch.rough,
        touch.width,
        side,
    )
    return Pluck(string, int((time - lasts) * RATE), nail, np.stack([across, height, leaning], 1))


class _Left:
    """The left hand on one string, row by row."""

    def __init__(self, string, rows, sustain):
        self.string = string
        self.place = np.full(rows, 0.6 * LENGTH)
        self.press = np.zeros(rows)
        self.stiffness = np.full(rows, 9e3)
        self.damping = np.full(rows, 0.75 / sustain)
        self.rows = rows

    def row(self, time):
        return int(np.clip(time / ROW, 0, self.rows - 1))

    def rest(self, start, end, place=None, press=RESTING, damping=6.0, stiffness=1500.0):
        """A soft finger that only quiets the string."""
        a, b = self.row(start), self.row(end)
        self.press[a:b], self.damping[a:b], self.stiffness[a:b] = press, damping, stiffness
        if place is not None:
            self.place[a:b] = place

    def hold(self, start, places):
        """Press firmly from `start`, at a place for every row."""
        a = self.row(start)
        b = min(self.rows, a + len(places))
        self.place[a:b], self.press[a:b] = places[: b - a], FIRM


def _path(note, seconds):
    """Semitones above the open string from the pluck on: 綽注, 吟猱 and the slides after it."""
    t = np.arange(max(1, int(seconds / ROW))) * ROW
    p = np.full(len(t), float(note.place))
    if note.approach:
        p += note.approach * (1 - (arrive if note.stroke else ease)(t / max(note.approach_in, 0.02)))
    here = note.place
    for at, to, within in note.moves:
        p += (to - here) * ease((t - at) / within)
        here = to
    shake = note.shake or ((0.10, 3.6) if seconds > 0.6 and not note.moves and note.stroke not in (None, "掐起") else None)
    if shake:
        width, rate = shake
        p += width * np.sin(2 * np.pi * rate * t - 1.2) * ease((t - 0.16) / 0.25) * np.exp(-0.4 * t) * (1 - ease((t - 2.5) / 2))
    return p


def play(performance, sustain=1.0, tail=3.0, seed=4, strings=STEEL):
    """Performance to Hands. Times shift by LEAD."""
    rng = np.random.default_rng(seed)
    seconds = LEAD + performance.seconds + tail
    rows = int(seconds / ROW) + 4
    notes = performance.notes
    stops = [(n.time, float(place_of(n.string, n.place, strings)), n.string) for n in notes if n.kind in ("stopped", "carried")]
    motion, plucks = np.zeros((6, 7, rows)), []

    for s in range(7):
        hz = 440 * 2 ** ((performance.open_strings[s] - 69) / 12)
        tension = string_of(s, hz, sustain, strings).tension
        left = _Left(s, rows, sustain)
        mine = [n for n in notes if n.string == s]
        held = None  # place in metres while a finger stops this string
        free_at = 0.0  # when that finger last moved
        for i, n in enumerate(mine):
            t = n.time + LEAD
            until = mine[i + 1].time + LEAD if i + 1 < len(mine) else seconds
            before = mine[i - 1].time + LEAD if i else 0.0
            hushed = [h + LEAD for h in performance.hushes]
            if any(before < h < t for h in hushed):
                held = None  # after 伏 the finger comes down anew
            until = min([until, *(h for h in hushed if h > t)])
            if n.kind in ("stopped", "carried"):
                # one left hand: a stop far away on another string takes the finger from this one
                far = [
                    T + LEAD
                    for T, x, other in stops
                    if other != s
                    and n.time + 0.03 < T < until - LEAD - 0.02
                    and abs(x - float(place_of(s, n.end_place, strings))) > 0.10
                ]
                off = max(min(far) - 0.05, t + 0.12) if far else until
                places = place_of(s, _path(n, off - t), strings)
                if n.kind == "stopped" and held is not None and n.stroke:
                    travel = min(0.10, 0.5 * max(0.0, t - free_at))
                    a, b = left.row(t - travel), left.row(t)
                    u = np.arange(b - a) * ROW / max(travel, 0.01)
                    left.place[a:b] = held + (places[0] - held) * ease((u - 0.2) / 0.6)
                    # it lightens and presses again within the way; at once would knock on the wood
                    left.press[a:b] = FIRM * (1 - 0.75 * ease(u / 0.3) * ease((1 - u) / 0.3))
                elif n.stroke or (n.kind == "carried" and held is None):
                    land = min(0.055, 0.5 * (t - before))  # the flesh quiets the string, then presses
                    left.rest(t - land, t - 0.4 * land, places[0], damping=4.0)
                    a, b = left.row(t - 0.6 * land), left.row(t)
                    left.place[a:b], left.damping[a:b], left.stiffness[a:b] = places[0], 4.0, 1500.0
                    left.press[a:b] = RESTING + (FIRM - RESTING) * ease(np.arange(b - a) / max(1, b - a))
                elif n.kind == "stopped":  # 罨: the finger strikes the string onto the wood
                    a, b = left.row(t - STRIKE), left.row(t)
                    left.place[a:b] = places[0]
                    left.press[a:b] = 0.5 + 2.5 * n.loudness
                left.hold(t, places)
                held, free_at = float(places[-1]), t + max([a + d for a, _, d in n.moves], default=0.0)
                if far:
                    left.rest(off, off + 0.05, held)
                    held = None
            elif held is not None:
                if n.stroke not in ("爪起", "帶起", "推出"):
                    left.rest(t - 0.03, t - 0.012, held)
                    left.press[left.row(t - 0.012) :] = 0
                else:
                    left.press[left.row(t + 0.004) :] = 0
                held = None
            elif i and t - before < 3.5 and n.stroke and n.kind == "open":
                # the plucking finger touches a ringing string just before it plays it again
                left.rest(max(t - 0.055, before + 0.05), t - 0.016, 0.10, press=0.25, damping=5.0)
            if n.kind == "harmonic":
                left.press[left.row(t - 0.04) :] = 0
                # A touch, not a press, for fourteen swings of the open string: shorter and the open string sounds through,
                # longer and the finger eats the high partials that make a harmonic clear. It leaves slowly, without a tick.
                off = t + 14 / hz
                a, b = left.row(t - 0.11), left.row(off)
                ramp = np.minimum(1, np.minimum(np.arange(b - a) * ROW / 0.03, np.arange(b - a)[::-1] * ROW / 0.08))
                left.rest(t - 0.11, off, LENGTH * 2 ** (-n.place / 12), press=0.2 * ramp, damping=0.3, stiffness=50.0)
            if n.stroke:
                plucks.append(_right(n, t, mine[i - 1] if i else None, tension, rng, strings))
        for hush in performance.hushes:
            t = hush + LEAD
            nxt = min((n.time + LEAD for n in mine if n.time > hush + 0.01), default=seconds)
            left.press[left.row(t) : left.row(max(t + 0.12, nxt - 0.13))] = 0
            left.rest(t, t + 0.16, 0.42, damping=6.0)
        speed = np.abs(np.gradient(left.place)) / ROW
        rub = RUB * np.minimum(1, speed / RUB_SPEED) ** 1.5
        rim = np.where(left.press < 1, SOFT_RIM, HARD_RIM)
        motion[:, s] = left.place, left.press, left.stiffness, left.damping, rub, rim * left.damping
    motion[0] = np.clip(motion[0], 0.05, 1.10)
    return Hands(motion, plucks, seconds)


def _right(n, t, previous, tension, rng, strings):
    by_left = n.stroke in LIFTS or n.stroke == "掐起"
    outward = n.stroke in OUTWARD or (n.chord and n.string >= 4)
    level = n.loudness * (0.75 if by_left else 1.0)
    force = (0.9 + 3.6 * level**1.3) * (1.12 if n.string < 3 else 1.0) * (0.8 if by_left else 1.0)
    if n.stroke == "掐起":
        x = float(place_of(n.string, n.place, strings)) - 0.03
    elif n.stroke in LIFTS and previous:
        x = float(place_of(n.string, previous.end_place, strings)) - 0.02
    else:
        x = float(np.clip(rng.normal(0.058 if n.stroke == "挑" else 0.062, 0.007), 0.045, 0.085))
        if n.kind == "harmonic":
            x += 0.05  # further from the bridge: less of the open string and of the wood's knock beside the harmonic
    soft = by_left or n.stroke in ("勾", "抹", "打")
    lean = (0.12 + rng.normal() * 0.03, 1.05 + rng.normal() * 0.05)
    when = t + (0 if n.chord else rng.normal() * 0.002)
    touch = NAIL_EDGE if n.kind == "harmonic" else NAIL_AND_FLESH if soft else NAIL
    return pluck(n.string, tension, when, x, force, touch, outward, 0.45 + 0.6 * level, lean, strings=strings)
