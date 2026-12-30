"""Reads .qin text into a Score. Finds every mistake in one go, each with its place and, when we can guess, a hint."""

import difflib
import re
from fractions import Fraction

from .score import (
    COMPOUND,
    HARMONIC,
    HEADERS,
    LIFTS,
    LOUDNESS,
    NUDGES,
    SHAKES,
    STRINGS,
    STROKES,
    TUNINGS,
    Bar,
    Beat,
    Group,
    Hold,
    Hush,
    LeftOnly,
    Mark,
    Mistake,
    Score,
    ScoreError,
    Section,
    Shake,
    Slide,
    Sweep,
    Tone,
    Where,
    midi,
)  # fmt: skip

_NUM = r"\d+(?:\.\d+)?|\.\d+"
_HUI = r"\d+(?:\.\d+)?"
_S = f"[{STRINGS}]"
_WORDS = "|".join(sorted([*COMPOUND, *STROKES], key=len, reverse=True))
_SHAKE = "|".join(sorted(NUDGES, key=len, reverse=True))
_YIN = "|".join(sorted(SHAKES, key=len, reverse=True))
_LOUD = "|".join(sorted(LOUDNESS, key=len, reverse=True)) + r"|力\d+"
_TONE = re.compile(
    rf"(?:(?P<approach>大綽|綽|注)(?P<by>{_NUM})?(?:~(?P<time>{_NUM}))?)?(?P<left>[散泛大食中名跪])(?P<hui>{_HUI})?"
    rf"(?:(?P<stroke>{_WORDS})(?:@(?P<gap>{_NUM}))?)?(?P<string>{_S})(?P<after>(?:{_SHAKE}|(?:{_YIN})(?:{_NUM})?(?:~(?:{_NUM}))?|[上下]{_HUI}(?:@(?:{_NUM}))?(?:~(?:{_NUM}))?)*)(?P<loud>{_LOUD})?"
)
_AFTER = re.compile(
    rf"(?P<word>[上下])(?P<hui>{_HUI})(?:@(?P<at>{_NUM}))?(?:~(?P<time>{_NUM}))?|(?P<yin>{_YIN})(?P<by>{_NUM})?(?:~(?P<rate>{_NUM}))?|{_SHAKE}"
)
_LEFT = re.compile(
    rf"(?:(?P<lift>爪起|帶起|推出)|(?P<pinch>掐起)(?P<pinch_hui>{_HUI})(?:@(?P<gap>{_NUM}))?"
    rf"|(?P<walk>走)(?P<walk_hui>{_HUI})(?P<walk_string>{_S})?|(?P<strike>罨)(?P<finger>[大中名])?(?P<strike_hui>{_HUI})(?P<strike_string>{_S}))(?P<loud>{_LOUD})?"
)
_SWEEP = re.compile(rf"(?P<word>[滾拂歷])(?P<first>{_S})(?P<last>{_S})(?:@(?P<gap>{_NUM}))?(?P<loud>{_LOUD})?")
_MARK = re.compile(rf"(?P<loud>{_LOUD})|(?P<hairpin>漸強|漸弱)|(?P<tempo>速|漸慢|漸快)(?P<value>{_NUM})?|(?P<back>原速)")
_TOKEN = re.compile(r"\|:|:\|\d*|\||\[|\]|[^\s|\[\]]+(?=:\|)|[^\s|\[\]]+")
_CHINESE_HUI = re.compile(r"([大食中名跪泛])(十[一二三]?|[一二三四五六七八九])(?=[^\s]*[一二三四五六七])")


def _float(x):
    return None if x is None else float(x)


def _part(text):
    """One word of a bar without its length. Returns None when it is not one."""
    if text == "-":
        return Hold()
    if text == "伏":
        return Hush()
    if m := _TONE.fullmatch(text):
        after = tuple(
            Slide(a["word"], float(a["hui"]), _float(a["at"]), _float(a["time"]))
            if a["word"]
            else Shake(a["yin"], _float(a["by"]), _float(a["rate"]))
            if a["yin"] and (a["by"] or a["rate"])
            else a[0]
            for a in _AFTER.finditer(m["after"])
        )
        return Tone(m["left"], STRINGS.index(m["string"]), _float(m["hui"]), m["stroke"], _float(m["gap"]),
                    m["approach"], _float(m["by"]), _float(m["time"]), after, m["loud"])  # fmt: skip
    if m := _LEFT.fullmatch(text):
        if m["lift"]:
            return LeftOnly(m["lift"], loud=m["loud"])
        if m["pinch"]:
            return LeftOnly("掐起", float(m["pinch_hui"]), gap=_float(m["gap"]), loud=m["loud"])
        if m["walk"]:
            s = m["walk_string"]
            return LeftOnly("走", float(m["walk_hui"]), None if s is None else STRINGS.index(s), loud=m["loud"])
        return LeftOnly("罨", float(m["strike_hui"]), STRINGS.index(m["strike_string"]), m["finger"] or "", loud=m["loud"])
    if m := _SWEEP.fullmatch(text):
        return Sweep(m["word"], STRINGS.index(m["first"]), STRINGS.index(m["last"]), _float(m["gap"]), m["loud"])
    return None


def _wrong_with(part):
    """What a well-formed word still gets wrong, or None."""
    if isinstance(part, Tone):
        places = [part.hui] if part.hui is not None else []
        places += [a.hui for a in part.after if isinstance(a, Slide)]
        if part.left == "散":
            if part.hui is not None:
                return "散 is the open string and takes no 徽", f"write 散{STRINGS[part.string]}"
            if part.after or part.approach:
                return "散 has no left hand to shake or slide", "stop the string first: 大9勾三吟"
        elif part.hui is None:
            return f"「{part.left}」 needs a 徽", f"for example {part.left}9{STRINGS[part.string]}"
        if part.left == "泛":
            if part.hui not in HARMONIC:
                return "a harmonic sounds only on a whole 徽", "for example 泛7三 or 泛9六"
            if part.after or part.approach:
                return "the finger only brushes a harmonic, it cannot shake or slide", ""
        if part.gap is not None and part.stroke not in COMPOUND:
            return "@ belongs to words that are several strokes, like 輪 and 短鎖", ""
    elif isinstance(part, LeftOnly):
        places = [part.hui] if part.hui is not None else []
    elif isinstance(part, Sweep):
        up = part.last > part.first
        if part.first == part.last or up != (part.word == "拂"):
            right = f"{part.word}{STRINGS[part.last]}{STRINGS[part.first]}"
            return f"「{part.word}」 runs the other way", f"滾 and 歷 go from 七 to 一, 拂 from 一 to 七: {right}"
        return None
    else:
        return None
    if any(not 1 <= h < 14 for h in places):
        return "徽 go from 1 to 13.9", ""
    return None


def _guess(word):
    if m := _CHINESE_HUI.match(word):
        value = {"十": 10, "十一": 11, "十二": 12, "十三": 13}.get(m[2]) or " 一二三四五六七八九".index(m[2])
        return f"write the 徽 in digits: {m[1]}{value}{word[m.end() :]}"
    if re.search(r"\d+$", word) and re.match("[散泛大食中名跪]", word):
        return "end with the string: 一 to 七"
    if m := re.fullmatch(rf"([散泛大食中名跪](?:{_HUI})?)({_S})({_WORDS})(.*)", word):
        return f"the right hand comes before the string: {m[1]}{m[3]}{m[2]}{m[4]}"
    words = [*COMPOUND, *STROKES, *SHAKES, *NUDGES, *LIFTS, *LOUDNESS, "漸強", "漸弱", "漸慢", "漸快", "原速", "掐起", "伏"]
    near = difflib.get_close_matches(word, words, 1, 0.5)
    return f"did you mean 「{near[0]}」?" if near else "a note is left hand, 徽, right hand, string: 大9勾三"


class _Parser:
    def __init__(self, text):
        self.text, self.mistakes = text, []
        self.header, self.comments = {}, []
        self.sections, self.lines = [], []
        self.section = None

    def wrong(self, line, column, message, hint="", width=1):
        self.mistakes.append(Mistake(line, column, message, hint, max(1, width)))

    def score(self):
        for number, raw in enumerate(self.text.splitlines(), 1):
            body, mark, comment = raw.partition("#")
            if mark and not body.strip():
                self.comments.append((len(self.sections) + bool(self.section), len(self.lines), comment.strip()))
            line = body.rstrip()
            if line.strip():
                self.line(number, line)
        self.close()
        if not self.sections and not self.mistakes:
            self.wrong(1, 1, "there are no notes yet", "for example: 散一 散三 大9勾三 -")
        if self.mistakes:
            raise ScoreError(self.mistakes, self.text)
        return Score(**self.header, sections=tuple(self.sections), comments=tuple(self.comments))

    def close(self):
        if self.section:
            name, same_as, line = self.section
            if same_as and self.lines:
                self.wrong(line, 1, f"section 「{name}」 is a copy of 「{same_as}」 and cannot have notes of its own")
            if self.lines or same_as:
                self.sections.append(Section(name, tuple(self.lines), same_as, line))
            else:
                self.wrong(line, 1, f"section 「{name}」 is empty")
        self.section, self.lines = None, []

    def line(self, number, line):
        text = line.strip()
        column = len(line) - len(line.lstrip()) + 1
        word, _, rest = text.partition(" ")
        rest = rest.strip()
        if word == "段":
            self.close()
            name, equals, same_as = (x.strip() for x in rest.partition("="))
            name = name or str(len(self.sections) + 1)
            if any(s.name == name for s in self.sections):
                self.wrong(number, column, f"there is already a section 「{name}」", f"to play it again: 段 {name}再 = {name}")
            if equals and not any(s.name == same_as for s in self.sections):
                self.wrong(number, column, f"no section 「{same_as}」 before this one")
            self.section = (name, same_as, number)
        elif word in HEADERS and not self.section and not self.lines:
            self.set(HEADERS[word], rest, number, column)
        else:
            if not self.section:
                self.section = ("一", "", number)
            if word == "速" and rest:  # as in the header: 速 72
                line = f"速{rest}" if re.fullmatch(_NUM, rest) else line
            self.lines.append(self.bars(number, line))

    def set(self, key, value, number, column):
        try:
            if not value:
                raise ValueError
            if key == "tuning" and value not in TUNINGS:
                if len(value.split()) != 7:
                    raise ValueError
                [midi(n) for n in value.split()]
            elif key == "tonic":
                midi(value + "2")
            elif key == "extra":
                [midi(n + "2") for n in value.split()]
                value = tuple(value.split())
            elif key == "meter":
                value = int(value)
            elif key == "tempo":
                value = float(value)
                if not 10 <= value <= 400:
                    raise ValueError
        except ValueError:
            example = {
                "tuning": f"a name ({', '.join(TUNINGS)}) or seven notes: C2 D2 F2 G2 A2 C3 D3",
                "tonic": "for example: 主音 F",
                "extra": "for example: 變音 E Bb",
                "meter": "beats in a bar, for example: 拍 4",
                "tempo": "beats per minute, 10 to 400, for example: 速 60",
            }
            what = f"cannot read 「{value}」" if value else "nothing after the header word"
            self.wrong(number, column, what, example.get(key, ""), 2)
        else:
            self.header[key] = value

    def bars(self, number, line):
        bars, items, stack = [], [], []
        opens, ended = False, False

        def flush(closes=0):
            nonlocal items, opens
            if items or opens or closes:
                bars.append(Bar(tuple(items), opens, closes, number))
            items, opens = [], False

        for m in _TOKEN.finditer(line):
            token, column = m[0], m.start() + 1
            ended = False
            if token in ("|", "|:") or token.startswith(":|"):
                if stack:
                    self.wrong(number, stack.pop()[1], "this [ has no ]")
                if token.startswith(":|"):
                    flush(int(token[2:] or 2))
                else:
                    flush()
                opens = token == "|:"
                ended = True
            elif token == "[":
                stack.append((items, column))
                items = []
            elif token == "]":
                if not stack:
                    self.wrong(number, column, "this ] has no [")
                    continue
                inside, (items, start) = items, stack.pop()
                beats = self.length(re.match(rf"\*({_NUM})(/\d+)?", line[m.end() :]))
                if not inside:
                    self.wrong(number, start, "nothing inside [ ]")
                items.append(Group(tuple(inside), beats, Where(number, start, column - start + 1)))
            elif token.startswith("*") and items and isinstance(items[-1], Group) and line[column - 2] == "]":
                if not re.fullmatch(rf"\*({_NUM})(/\d+)?", token):
                    self.wrong(number, column, f"cannot read the length 「{token}」", "for example *2, *1.5 or *1/3", len(token))
            elif item := self.item(token, number, column):
                items.append(item)
        if stack:
            self.wrong(number, stack[-1][1], "this [ has no ]")
        if items or opens or not ended:
            flush()
        return tuple(bars)

    @staticmethod
    def length(m):
        if not m:
            return Fraction(1)
        return Fraction(m[1]) / int((m[2] or "/1")[1:])

    def item(self, token, number, column):
        where = Where(number, column, len(token))
        if m := _MARK.fullmatch(token):
            word = m["loud"] or m["hairpin"] or m["tempo"] or m["back"]
            if word == "速" and not m["value"]:
                return self.wrong(number, column, "速 needs beats per minute", "for example 速72", len(token))
            return Mark(word, _float(m["value"]), where)
        body, star, length = token.partition("*")
        m = re.fullmatch(rf"({_NUM})(/\d+)?", length)
        if star and (not m or not self.length(m)):
            return self.wrong(
                number,
                column + len(body),
                f"cannot read the length 「*{length}」",
                "for example *2, *1.5 or *1/3",
                len(length) + 1,
            )
        parts = []
        for word in body.split("+"):
            part = _part(word)
            if part is None:
                return self.wrong(number, column + body.find(word), f"cannot read 「{word}」", _guess(word), len(word))
            if bad := _wrong_with(part):
                self.wrong(number, column + body.find(word), *bad, len(word))
            parts.append(part)
        strings = [p.string for p in parts if isinstance(p, Tone)]
        if len(strings) != len(set(strings)):
            self.wrong(number, column, "one string cannot play two notes at once", "", len(token))
        return Beat(tuple(parts), self.length(m) if star else Fraction(1), where)


def parse(text):
    """Read a score. Raises ScoreError with every mistake found."""
    return _Parser(text).score()
