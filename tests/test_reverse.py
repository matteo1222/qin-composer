"""Recordings back to scores. Our own pieces have known answers, so the ear can be marked like a pupil."""

import numpy as np
import pytest

from qin import sound, transcribe
from qin.compare import compare, refit
from qin.hands import LEAD
from qin.hearing import FRAME
from qin.performance import read
from qin.rehearse import rehearse
from qin.score import TUNINGS, midi, semitones

PIECE = """定弦 C2-15 D2-15 F2-15 G2-15 A2-15 C3-15 D3-15
速 60
散一*1.2 散三 大9勾三 大7.9勾四上7@0.3~0.2*1.4 散六*0.8 名10勾五*0.7 綽1.5~0.2大9挑六*1.3 散二*0.6 散四 大7挑七*1.2
泛7三*0.8 泛9四*0.8 泛7六 散一+散六*1.5 大9勾二*0.5 大9勾三*0.5 大9勾四*0.5 散五*2
"""


@pytest.fixture(scope="module")
def played():
    performance = read(PIECE)
    return performance, sound.record(performance)


@pytest.fixture(scope="module")
def heard(played):
    notes = transcribe.listen(played[1], sound.RATE)
    strings = transcribe.tuning_of(notes)
    return transcribe.hands_for(notes, strings), strings


def test_the_ear_finds_notes_strings_and_places(played, heard):
    performance, _ = played
    notes, strings = heard
    assert np.allclose(strings, performance.open_strings, atol=0.08)
    right = 0
    for n in performance.notes:
        near = [h for h in notes if abs(h.time - n.time - LEAD) < 0.05 and h.string == n.string and h.kind == n.kind]
        right += any(abs(h.place - n.place) < 0.5 or n.approach or n.moves for h in near)
    assert right >= 0.8 * len(performance.notes) and len(notes) <= 1.15 * len(performance.notes)


def test_what_the_ear_writes_can_be_read_and_agrees(played, heard):
    _, recording = played
    notes, strings = heard
    text = transcribe.write(notes, strings, len(recording) / sound.RATE)
    again = read(text)
    assert len(again.notes) == len(notes)
    found = compare(recording, sound.RATE, sound.record(again), sound.RATE, again, LEAD)
    shares = found.shares()
    assert shares["found"] > 0.9 and shares["pitch"] > 0.9 and shares["time"] > 0.9


def test_a_score_agrees_with_its_own_recording_and_a_wrong_note_does_not(played):
    performance, recording = played
    same = compare(recording, sound.RATE, recording, sound.RATE, performance, LEAD)
    assert same.spread < 2 and sum(bool(p.wrong) for p in same.pairs) <= 1
    changed = read(PIECE.replace("名10勾五", "名9勾五"))
    found = compare(recording, sound.RATE, sound.record(changed), sound.RATE, changed, LEAD)
    assert [p.time for p in found.pairs if "pitch" in p.wrong or "tone" in p.wrong] or found.silent


def test_a_note_played_again_sounds_most_like_itself_on_its_own_string(played):
    performance, recording = played
    notes = transcribe.listen(recording, sound.RATE)
    strings = transcribe.tuning_of(notes)
    tried = rehearse(recording, sound.RATE, notes, strings, lambda text: (sound.record(read(text)), sound.RATE))
    right = []
    for n in performance.notes:
        for h in tried:
            if abs(h.time - n.time - LEAD) < 0.04 and abs(h.pitch - n.pitch) < 0.6 and len(h.tried) > 1:
                right.append(min(h.tried, key=h.tried.get) == (n.string, n.kind))
    assert len(right) >= 8 and sum(right) >= 0.7 * len(right)  # by luck about one in three


def test_loudness_is_moved_to_where_the_recording_has_it(played):
    _, recording = played
    flat = PIECE.replace("大9勾三 ", "大9勾三力20 ", 1)
    guess = read(flat)
    found = compare(recording, sound.RATE, sound.record(guess), sound.RATE, guess, LEAD)
    better = read(refit(flat, guess, found))
    assert better.notes[2].loudness > 0.35
    assert [(n.time, n.pitch) for n in better.notes] == [(n.time, n.pitch) for n in guess.notes]


def _path(*points):
    """Seconds and midi, joined by straight lines."""
    t, p = zip(*points)
    return np.interp(np.arange(0, t[-1], FRAME), t, p)


def test_a_path_becomes_stops_and_slides():
    m = transcribe.motion(_path((0, 48.8), (0.2, 50), (0.6, 50), (0.75, 52), (1.5, 52)))
    assert abs(m.pitch - 50) < 0.1 and abs(m.approach + 1.2) < 0.3 and len(m.moves) == 1
    at, to, within = m.moves[0]
    assert abs(at - 0.6) < 0.05 and abs(to - 52) < 0.1 and abs(within - 0.15) < 0.08
    assert not m.shake


def test_a_path_that_swings_is_a_shake_and_no_slide():
    t = np.arange(0, 1.6, FRAME)
    m = transcribe.motion(50 + 0.3 * np.sin(2 * np.pi * 3.5 * t))
    assert not m.moves and abs(m.shake[0] - 0.3) < 0.08 and abs(m.shake[1] - 3.5) < 0.4


@pytest.mark.parametrize("name", TUNINGS)
def test_a_tuning_is_recognised_wherever_the_qin_stands(name):
    strings = [midi(n) - 0.4 for n in TUNINGS[name].split()]
    notes = [transcribe.Heard(i, "open", s, 0.0) for i, s in enumerate(strings * 3)]
    assert np.allclose(transcribe.tuning_of(notes), strings, atol=0.03)


def test_places_survive_being_written():
    for place in np.arange(0.8, 30, 0.13):
        assert abs(semitones(transcribe.hui_at(place)) - place) < 0.08


def test_a_slide_that_never_arrives_still_has_a_pitch():
    moving = transcribe.motion(np.linspace(50, 53, 12))  # cut off by the next note while the finger travels
    assert np.isfinite([moving.pitch, moving.approach, *(m[1] for m in moving.moves)]).all()
