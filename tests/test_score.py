"""The notation: what a text means, and what the writer is told when it means nothing."""

import re
from itertools import pairwise
from pathlib import Path

import pytest

from qin.check import check
from qin.parser import parse
from qin.performance import read
from qin.score import ScoreError, note_name

EXAMPLES = sorted(Path(__file__).parent.parent.glob("examples/*.qin"))


def notes(text):
    return [(round(n.time, 3), n.string + 1, n.kind, note_name(n.pitch)) for n in read("速 60\n" + text).notes]


def mistakes(text):
    with pytest.raises(ScoreError) as e:
        read(text)
    return [(m.line, m.column, m.message, m.hint) for m in e.value.mistakes]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("散三", [(0, 3, "open", "F2")]),
        ("大9勾三", [(0, 3, "stopped", "C3")]),
        ("大7.9六", [(0, 6, "stopped", "A3")]),
        ("泛7三", [(0, 3, "harmonic", "F3")]),
        ("散一 散二 - 散三", [(0, 1, "open", "C2"), (1, 2, "open", "D2"), (3, 3, "open", "F2")]),
        ("散一*1.5 [散二 散三]", [(0, 1, "open", "C2"), (1.5, 2, "open", "D2"), (2, 3, "open", "F2")]),
        ("散一+散六", [(0, 1, "open", "C2"), (0, 6, "open", "C3")]),
        ("|: 散一 :|3", [(0, 1, "open", "C2"), (1, 1, "open", "C2"), (2, 1, "open", "C2")]),
        ("大9六 走10", [(0, 6, "stopped", "G3"), (1, 6, "carried", "F3")]),
        ("大9六 爪起", [(0, 6, "stopped", "G3"), (1, 6, "open", "C3")]),
        ("大9六 掐起10", [(0, 6, "stopped", "G3"), (1, 6, "stopped", "F3")]),
        ("罨大7四", [(0, 4, "stopped", "G3")]),
        ("拂一三@.1", [(0, 1, "open", "C2"), (0.1, 2, "open", "D2"), (0.2, 3, "open", "F2")]),
    ],
)
def test_meaning(text, expected):
    assert notes(text) == expected


def test_words_for_both_hands():
    n = read("速 60\n綽大9剔三吟重").notes[0]
    assert (n.finger, n.stroke, n.loudness) == ("大", "剔", 0.87)
    assert n.approach < 0 and n.approach_in > 0 and n.shake


def test_a_slide_changes_the_pitch():
    n = read("速 60\n大9六上7.9@.5~.3*2").notes[0]
    assert n.moves == [[1.0, 9.0, 0.3]]


def test_what_somebody_measured_is_taken_exactly():
    a, b, c = read("定弦 C2-12 D2 F2 G2 A2 C3 D3\n速 60\n散一 大7.9勾三 大7.94勾三吟0.25~3.1*2").notes
    assert abs(a.pitch - 35.88) < 1e-9
    assert b.place == 9 and 9 < c.place < 9.05
    assert c.shake == (0.25, 3.1)
    assert read("速 60\n大9勾三吟").notes[0].shake != c.shake


def test_measured_words_keep_their_canonical_text():
    text = "定弦 C2-12 D2 F2 G2 A2 C3 D3\n速 60\n\n段 一\n綽1.2~0.18大7.94勾三吟0.25~3.1力63*0.71\n"
    assert str(parse(text)) == text


def test_compound_strokes():
    assert [n.stroke for n in read("大9輪六").notes] == ["摘", "剔", "挑"]


def test_tempo():
    assert read("速 120\n散一 散二").notes[1].time == 0.5
    slowing = [n.time for n in read("速 60\n漸慢 散一 散一 散一 散一").notes]
    steps = [b - a for a, b in pairwise(slowing)]
    assert steps == sorted(steps) and steps[-1] > 1.2


def test_a_section_can_be_played_again():
    assert len(read("段 甲\n散一 散二\n段 乙 = 甲").notes) == 4


@pytest.mark.parametrize(
    "text, line, column, message, hint",
    [
        ("散一 大九勾三", 1, 4, "cannot read 「大九勾三」", "write the 徽 in digits: 大9勾三"),
        ("大9三勾", 1, 1, "cannot read 「大9三勾」", "the right hand comes before the string: 大9勾三"),
        ("散一\n大9", 2, 1, "cannot read 「大9」", "end with the string: 一 to 七"),
        ("大三", 1, 1, "「大」 needs a 徽", "for example 大9三"),
        ("散9三", 1, 1, "散 is the open string and takes no 徽", "write 散三"),
        ("泛7.5三", 1, 1, "a harmonic sounds only on a whole 徽", "for example 泛7三 or 泛9六"),
        ("拂七一", 1, 1, "「拂」 runs the other way", "滾 and 歷 go from 七 to 一, 拂 from 一 to 七: 拂一七"),
        ("[散一 散二", 1, 1, "this [ has no ]", ""),
        ("散一*x", 1, 3, "cannot read the length 「*x」", "for example *2, *1.5 or *1/3"),
        ("走7", 1, 1, "走 needs a finger that already stops this string", ""),
        ("段 甲\n散一\n段 甲\n散二", 3, 1, "there is already a section 「甲」", "to play it again: 段 甲再 = 甲"),
    ],
)
def test_mistakes_say_where_and_how_to_fix(text, line, column, message, hint):
    assert mistakes(text) == [(line, column, message, hint)]


def test_all_mistakes_come_at_once():
    assert [m[0] for m in mistakes("散八\n散一\n大三\n散九")] == [1, 3, 4]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_examples_are_canonical_and_playable(path):
    text = path.read_text()
    score = parse(text)
    assert str(score) == text
    assert parse(str(score)) == score
    report = check(score, read(text))
    assert not report.errors and not report.warnings


def warnings(text):
    report = check(parse(text), read(text))
    return [m.message for m in report.errors + report.warnings]


def test_a_teacher_would_circle():
    assert warnings("拍 3\n散一 散二 散三 | 散一 散二 | 散三 - -") == ["this bar has 2 beats, the score says 3"]
    assert warnings("主音 F\n散一") == ["the last note is not the tonic F"]
    assert "one left hand cannot reach these two places together" in warnings("大12一+大5三")
    assert any("not in the mode" in w for w in warnings("大10.8六"))


def test_the_readme_piece_is_flawless():
    readme = (Path(__file__).parent.parent / "README.md").read_text()
    piece = "曲名" + readme.split("\n曲名", 1)[1].split("```")[0]
    assert warnings(piece) == []


def test_every_word_in_the_guide_means_something():
    guide = (Path(__file__).parent.parent / "docs" / "score.md").read_text()
    for note in re.findall(r"^\| ((?:`[^`]+` ?)+)\|", guide, re.M):
        for word in re.findall(r"`([綽注大散泛罨走掐拂滾歷伏][^`]*)`", note):
            assert parse("大9六 大9三 " + word), word
