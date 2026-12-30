"""What a .qin score can say: the words of the notation, the tree a text is read into, and its canonical text.

    text --parser.parse--> Score --performance.perform--> Performance --hands, sound--> audio

docs/score.md is the guide for people who write scores. parse(str(score)) == score.
"""

import math
import re
from dataclasses import asdict, dataclass, field
from fractions import Fraction

# ---- vocabulary ---------------------------------------------------------------------------------------------------

STRINGS = "一二三四五六七"
TUNINGS = {
    "正調": "C2 D2 F2 G2 A2 C3 D3",
    "蕤賓": "C2 D2 F2 G2 Bb2 C3 D3",
    "慢角": "C2 D2 E2 G2 A2 C3 D3",
    "慢宮": "B1 D2 E2 G2 A2 B2 D3",
    "淒涼": "C2 Eb2 F2 G2 Bb2 C3 D3",
}
LOUDNESS = {"極輕": 0.27, "最輕": 0.36, "輕": 0.48, "平": 0.70, "重": 0.87, "最重": 1.0}
FINGERS = {"大": "thumb", "食": "index", "中": "middle", "名": "ring", "跪": "bent ring"}

# Right hand. One word can be several strokes on the same string: (stroke, seconds until the next one).
STROKES = "擘 托 抹 挑 勾 剔 打 摘".split()
OUTWARD = {"托", "挑", "剔", "摘"}  # away from the player's palm; the other four pull inwards
COMPOUND = {
    "輪": [("摘", 0.085), ("剔", 0.085), ("挑", 0)],
    "半輪": [("摘", 0.09), ("剔", 0)],
    "雙彈": [("剔", 0.11), ("挑", 0)],
    "疊涓": [("抹", 0.10), ("勾", 0)],
    "背鎖": [("剔", 0.10), ("抹", 0.10), ("挑", 0)],
    "短鎖": [("抹", 0.30), ("勾", 0.30), ("剔", 0.10), ("抹", 0.10), ("挑", 0)],
    "長鎖": [("抹", 0.18), ("挑", 0.18), ("抹", 0.18), ("勾", 0.18), ("剔", 0.10), ("抹", 0.10), ("挑", 0)],
    "潑": [("抹", 0.012), ("勾", 0.012), ("打", 0)],
    "剌": [("摘", 0.012), ("剔", 0.012), ("挑", 0)],
}
SWEEPS = {"滾": ("摘", 0.075), "拂": ("抹", 0.075), "歷": ("挑", 0.11)}  # 滾 and 歷 run from 七 to 一, 拂 the other way

# Left hand.
APPROACH = {"綽": (-1.1, 0.16), "大綽": (-2.2, 0.28), "注": (1.1, 0.18)}  # semitones away at the start, seconds to arrive
SHAKES = {"吟": (0.18, 4.2), "細吟": (0.10, 4.6), "猱": (0.45, 2.5)}  # half swing in semitones, swings per second
NUDGES = {  # small moves away from the stop and back: (seconds after the pluck, share of the way to the next 徽, seconds)
    "撞": [(0.28, 0.33, 0.08), (0.37, 0, 0.08)],
    "雙撞": [(0.28, 0.33, 0.08), (0.37, 0, 0.08), (0.50, 0.33, 0.08), (0.59, 0, 0.08)],
    "反撞": [(0.28, -0.33, 0.08), (0.37, 0, 0.08)],
    "逗": [(0.01, 0.33, 0.08), (0.09, 0, 0.08)],
    "喚": [(0.25, 0.2, 0.12), (0.38, -0.2, 0.16), (0.56, 0, 0.12)],
}
LIFTS = {"爪起": "大", "帶起": "名", "推出": "中"}  # the finger that stops the string plucks it open as it leaves

HUI = [
    0,
    1 / 8,
    1 / 6,
    1 / 5,
    1 / 4,
    1 / 3,
    2 / 5,
    1 / 2,
    3 / 5,
    2 / 3,
    3 / 4,
    4 / 5,
    5 / 6,
    7 / 8,
    1,
]  # share of the string that sounds
HARMONIC = {1: 8, 2: 6, 3: 5, 4: 4, 5: 3, 6: 5, 7: 2, 8: 5, 9: 3, 10: 4, 11: 5, 12: 6, 13: 8}


def semitones(hui):
    """A place on the board as semitones above the open string. 7.9 = 七徽九分, and a player's ear corrects small errors.
    7.94 = 七徽九分四厘 is a place somebody measured, so it is exact."""
    i = int(hui)
    share = HUI[i] + (HUI[min(i + 1, 14)] - HUI[i]) * (hui - i)
    exact = -12 * math.log2(share)
    in_tune = abs(exact - round(exact)) < 0.45 and abs(10 * hui - round(10 * hui)) < 1e-6
    return float(round(exact)) if in_tune else exact


def hui_at(place):
    """The other way: semitones above the open string to 徽分厘."""
    share = 2 ** (-place / 12)
    i = max(k for k in range(1, 14) if HUI[k] <= max(share, HUI[1]))
    hui = i + (share - HUI[i]) / (HUI[i + 1] - HUI[i])
    if abs(semitones(round(hui, 1)) - place) < 0.02:
        return round(hui, 1)
    hui = round(hui, 2)
    return round(hui + 0.01, 2) if abs(10 * hui - round(10 * hui)) < 1e-6 else hui  # 7.90 would read as 7.9


def midi(name):
    """C2 = 36. C2-12 is 12 cents lower."""
    m = re.fullmatch(r"([A-G])([#b]?)(\d)([+-]\d+)?", name)
    if not m:
        raise ValueError(name)
    whole = 12 * (int(m[3]) + 1) + dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]
    return whole + int(m[4]) / 100 if m[4] else whole


def note_name(pitch):
    p = round(pitch)
    return "C C# D Eb E F F# G Ab A Bb B".split()[p % 12] + str(p // 12 - 1)


# ---- mistakes -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mistake:
    line: int
    column: int
    message: str
    hint: str = ""
    width: int = 1


class ScoreError(Exception):
    def __init__(self, mistakes, text=""):
        self.mistakes, self.lines = mistakes, text.splitlines()
        super().__init__("\n".join(f"{m.line}:{m.column}: {m.message}" for m in mistakes))


# ---- what is written ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Where:
    line: int
    column: int
    width: int = 1


@dataclass(frozen=True)
class Tone:
    """One note as a 減字 writes it: 綽大9勾三吟."""

    left: str  # 散 泛 大 食 中 名 跪
    string: int  # 0-6
    hui: float | None = None
    stroke: str | None = None
    gap: float | None = None  # seconds between the strokes of a compound
    approach: str | None = None
    approach_by: float | None = None  # semitones
    approach_in: float | None = None  # seconds
    after: tuple = ()  # Slide, Shake or a word from SHAKES or NUDGES
    loud: str | None = None

    def __str__(self):
        a = f"{self.approach or ''}{_n(self.approach_by)}{_n(self.approach_in, '~')}"
        r = f"{self.stroke or ''}{_n(self.gap, '@')}"
        return f"{a}{self.left}{_n(self.hui)}{r}{STRINGS[self.string]}{''.join(map(str, self.after))}{self.loud or ''}"


@dataclass(frozen=True)
class Slide:
    word: str  # 上 or 下
    hui: float
    at: float | None = None  # share of the note after which it starts
    seconds: float | None = None

    def __str__(self):
        return f"{self.word}{_n(self.hui)}{_n(self.at, '@')}{_n(self.seconds, '~')}"


@dataclass(frozen=True)
class Shake:
    """吟0.25~3.1: half a swing in semitones, swings per second."""

    word: str  # from SHAKES
    by: float | None = None
    rate: float | None = None

    def __str__(self):
        return f"{self.word}{_n(self.by)}{_n(self.rate, '~')}"


@dataclass(frozen=True)
class LeftOnly:
    """The left hand alone: 爪起 帶起 推出, 掐起10, 走7.9, 罨大9三."""

    word: str
    hui: float | None = None
    string: int | None = None
    finger: str = ""
    gap: float | None = None
    loud: str | None = None

    def __str__(self):
        string = "" if self.string is None else STRINGS[self.string]
        return f"{self.word}{self.finger}{_n(self.hui)}{string}{_n(self.gap, '@')}{self.loud or ''}"


@dataclass(frozen=True)
class Sweep:
    word: str
    first: int
    last: int
    gap: float | None = None
    loud: str | None = None

    def __str__(self):
        return f"{self.word}{STRINGS[self.first]}{STRINGS[self.last]}{_n(self.gap, '@')}{self.loud or ''}"


@dataclass(frozen=True)
class Hush:
    def __str__(self):
        return "伏"


@dataclass(frozen=True)
class Hold:
    def __str__(self):
        return "-"


@dataclass(frozen=True)
class Beat:
    """Things that start together and the beats they take."""

    parts: tuple
    beats: Fraction = Fraction(1)
    where: Where = field(default=Where(0, 0), compare=False)

    def __str__(self):
        return "+".join(map(str, self.parts)) + _times(self.beats)


@dataclass(frozen=True)
class Group:
    """[a b c]: several beats squeezed into one."""

    items: tuple
    beats: Fraction = Fraction(1)
    where: Where = field(default=Where(0, 0), compare=False)

    def __str__(self):
        return f"[{' '.join(map(str, self.items))}]{_times(self.beats)}"


@dataclass(frozen=True)
class Mark:
    """A direction that takes no time: 輕, 漸強, 速72, 漸慢40, 原速."""

    word: str
    value: float | None = None
    where: Where = field(default=Where(0, 0), compare=False)

    def __str__(self):
        return f"{self.word}{_n(self.value)}"


@dataclass(frozen=True)
class Bar:
    items: tuple
    opens: bool = False  # |:
    closes: int = 0  # :| or :|3, how many times in all
    line: int = field(default=0, compare=False)

    @property
    def beats(self):
        return sum((i.beats for i in self.items if not isinstance(i, Mark)), Fraction(0))


@dataclass(frozen=True)
class Section:
    name: str
    lines: tuple = ()  # each a tuple of bars, as the author broke them
    same_as: str = ""
    line: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Score:
    title: str = ""
    composer: str = ""
    tuning: str = "正調"
    tonic: str = ""
    extra: tuple = ()  # allowed notes outside the tuning's own
    meter: int = 0
    tempo: float = 60
    sections: tuple = ()
    comments: tuple = field(default=(), compare=False)  # (line of output it stands before, text)

    @property
    def open_strings(self):
        return tuple(midi(n) for n in TUNINGS.get(self.tuning, self.tuning).split())

    def __str__(self):
        return format_score(self)


def _n(x, lead=""):
    return "" if x is None else f"{lead}{x:g}"


def _times(beats):
    if beats == 1:
        return ""
    return f"*{beats}" if beats.denominator in (1, 3, 6, 7) else f"*{float(beats):g}"


# ---- canonical text -----------------------------------------------------------------------------------------------

HEADERS = {"曲名": "title", "作者": "composer", "定弦": "tuning", "主音": "tonic", "變音": "extra", "拍": "meter", "速": "tempo"}


def format_score(score):
    """Canonical text: one way to write each thing. Comments on their own line stay, comments after notes do not."""
    out, comments = [], list(score.comments)

    def comment(section, line):
        while comments and (comments[0][0], comments[0][1]) <= (section, line):
            out.append(f"# {comments.pop(0)[2]}".rstrip())

    comment(0, 0)
    values = dict(asdict(score), extra=" ".join(score.extra), tempo=_n(score.tempo), meter=score.meter or "")
    out += [f"{word} {values[key]}" for word, key in HEADERS.items() if values[key]]
    for i, section in enumerate(score.sections, 1):
        out += ["", f"段 {section.name}" + (f" = {section.same_as}" if section.same_as else "")]
        for j, bars in enumerate(section.lines):
            comment(i, j)
            text = ""
            for k, bar in enumerate(bars):
                text += "|: " if bar.opens else "| " if k and not bars[k - 1].closes else ""
                text += " ".join(map(str, bar.items)) + " "
                text += f":|{bar.closes if bar.closes > 2 else ''} " if bar.closes else ""
            out.append(text.rstrip())
        comment(i, len(section.lines))
    comment(10**9, 0)
    return "\n".join(out) + "\n"
