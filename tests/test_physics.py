"""The instrument against textbook physics, and against a slow, direct simulation of the same equations."""

import numpy as np
import pytest

from qin import hands
from qin.engine import HOLD, RATE, EngineError
from qin.instrument import instrument, wood
from qin.performance import read
from qin.score import TUNINGS, midi
from qin.sound import simulate
from qin.strings import LENGTH, OPEN_HZ, SILK, STEEL, string

SECONDS = 1.6
LOSSY = 0.5  # the slow simulation had strings with twice the inner loss, and a softer rim to the finger
STRUNG = tuple(hz * 2 ** (cents / 1200) for hz, cents in zip(OPEN_HZ, STEEL.lift))  # as the slow simulation was strung


def play(index, stop=None, press=7.0, force=4.0, brush=False):
    """One pluck at 0.2 s, 6 cm from the bridge; a finger may hold the string at `stop` metres from the bridge."""
    rows = int(SECONDS * RATE) // HOLD + 3
    motion = np.zeros((6, 7, rows))
    motion[0], motion[2], motion[3], motion[5] = 0.5, 9e3, 1.5, 0.3
    if stop:
        t = np.arange(rows) * HOLD / RATE
        end = 0.25 if brush else 1.5
        motion[0, index], motion[4, index] = stop, 1.5e-6
        motion[1, index] = press * np.clip((t - 0.05) / 0.02, 0, 1) * np.clip((end - t) / 0.012, 0, 1) * (t < end)
        if brush:
            motion[2, index], motion[3, index], motion[5, index] = 900, 2.5, 0.5
    pluck = hands.pluck(index, string(index, OPEN_HZ[index]).tension, 0.2, 0.06, force, speed=0.8)
    return wood().radiate(instrument(STRUNG, LOSSY).run(motion, [pluck], int(SECONDS * RATE)))[:, 0]


def loudest_near(y, hz, start=0.3, seconds=1.0):
    part = y[int(start * RATE) : int((start + seconds) * RATE)]
    size = 1 << 19
    spectrum = np.abs(np.fft.rfft(part * np.hanning(len(part)), size))
    f = np.fft.rfftfreq(size, 1 / RATE)
    near = np.flatnonzero(abs(f / hz - 1) < 0.04)
    best = near[np.argmax(spectrum[near])]
    return f[best], spectrum[best]


def cents(a, b):
    return 1200 * np.log2(a / b)


@pytest.mark.parametrize("index", range(7))
def test_open_strings_are_in_tune(index):
    assert abs(cents(loudest_near(play(index), 2 * OPEN_HZ[index])[0], 2 * OPEN_HZ[index])) < 12


@pytest.mark.parametrize("semitones", [5, 7, 12, 19])
def test_a_finger_shortens_the_string(semitones):
    y = play(5, stop=float(hands.place_of(5, semitones)))
    hz = OPEN_HZ[5] * 2 ** (semitones / 12)
    assert abs(cents(loudest_near(y, hz)[0], hz)) < 15


@pytest.mark.parametrize("tuning", [*TUNINGS.values(), "C2 C2 F2 G2 A2 C3 D3"])
def test_every_tuning_can_be_strung(tuning):
    hz = tuple(440 * 2 ** ((midi(n) - 69) / 12) for n in tuning.split())
    out = instrument(hz).run(np.zeros((6, 7, 300)), [hands.pluck(1, string(1, hz[1]).tension, 0.03, 0.06, 4.0)], 4000)
    assert np.isfinite(out).all() and np.ptp(out) > 0


@pytest.mark.parametrize("item", ["大9三", "名10六", "大7.9六", "大6.4四"])
def test_a_held_note_dies_away(item):
    """A finger that stays put adds nothing: no hiss from the winding, no buzz from the board."""
    y = simulate(read(f"速30\n{item}*4 -")).mean(1)
    second = [np.abs(np.fft.rfft(y[int(t * RATE) : int(t * RATE) + RATE] * np.hanning(RATE)))[1000:8000] for t in (0.4, 7)]
    assert 20 * np.log10(np.linalg.norm(second[1]) / np.linalg.norm(second[0])) < -45


def _peaks(item, hz, partials):
    """Frequency and level of the loudest thing near each partial of `hz`."""
    y = simulate(read(f"速30\n{item}*2 -"), jobs=1).mean(1)[int(0.7 * RATE) : int(1.9 * RATE)]
    power = np.abs(np.fft.rfft(y * np.hanning(len(y)), 1 << 18)) ** 2
    f = np.fft.rfftfreq(1 << 18, 1 / RATE)
    near = [np.flatnonzero(abs(f - hz * n) < 0.03 * hz) for n in partials]
    best = np.array([k[np.argmax(power[k])] for k in near])
    return f[best], 10 * np.log10(power[best])


@pytest.mark.parametrize("item, semitones", [("散一", 0), ("散三", 0), ("大9一", 7.02), ("大7四", 12), ("名10六", 4.98)])
def test_strings_agree_on_the_pitch(item, semitones):
    """Open or stopped, thick or thin, within 4 cents: two strings that play the same note must not beat."""
    hz = OPEN_HZ["一二三四五六七".index(item[-1])] * 2 ** (semitones / 12)
    f, level = _peaks(item, hz, range(1, 7))
    cents = 1200 * np.log2(f / (hz * np.arange(1, 7)))
    assert abs(np.average(cents, weights=10 ** (level / 40))) < 4


@pytest.mark.parametrize("item, node", [("泛7六", 2), ("泛7三", 2), ("泛9六", 3), ("泛10三", 4)])
def test_a_harmonic_hides_the_open_string(item, node):
    _, level = _peaks(item, OPEN_HZ["一二三四五六七".index(item[-1])], range(1, 13))
    kept = np.arange(1, 13) % node == 0
    assert level[~kept].max() < level[kept].max() - 28


@pytest.mark.parametrize("place", [-0.01, LENGTH + 0.1, float("nan")])
def test_a_finger_off_the_string_is_refused(place):
    motion = np.zeros((6, 7, 300))
    motion[0, 3, 100] = place
    with pytest.raises(EngineError, match="off the string"):
        instrument().run(motion, [], 4000)


def test_a_harmonic_keeps_only_the_partials_with_a_node_under_the_finger():
    touched, free = play(5, stop=LENGTH / 2, press=0.1, brush=True), play(5)
    left = [loudest_near(touched, h * OPEN_HZ[5], 0.35)[1] / loudest_near(free, h * OPEN_HZ[5], 0.35)[1] for h in range(1, 7)]
    assert min(left[1::2]) > 0.8 and max(left[0::2]) < 0.25


def test_nothing_rings_forever_or_grows():
    y = play(2)
    energy = [np.mean(y[int(t * RATE) : int((t + 0.2) * RATE)] ** 2) for t in (0.25, 0.6, 1.0, 1.35)]
    assert np.isfinite(y).all() and energy == sorted(energy, reverse=True)


def test_silence_without_hands():
    out = instrument().run(np.zeros((6, 7, 300)), [], 4000)
    assert np.abs(np.diff(out, axis=0)).max() < 1e-6


def test_louder_plucks_are_louder_and_brighter():
    soft, hard = play(6, force=1.0), play(6, force=5.0)
    part = slice(int(0.2 * RATE), int(0.5 * RATE))

    def bright(y):
        s = np.abs(np.fft.rfft(y[part])) ** 2
        f = np.fft.rfftfreq(len(y[part]), 1 / RATE)
        return s[f > 2000].sum() / s.sum()

    assert np.std(hard[part]) > 2.5 * np.std(soft[part]) and bright(hard) > bright(soft)


BANDS = [(50, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 3500)]


@pytest.mark.parametrize(
    "case, index, stop, correlation",
    [("open", 2, None, 0.95), ("stopped", 5, LENGTH * 2 ** (-7 / 12), 0.75)],
    ids=["open", "stopped"],
)
def test_same_sound_as_the_slow_simulation(case, index, stop, correlation):
    """docs/physics.md, "Where the speed comes from", says what the slow one does and how reference.npz was made."""
    with np.load(__file__.replace("test_physics.py", "reference.npz")) as z:
        slow = z[case].astype(float) * z["scale"]
    fast = play(index, stop)

    def levels(y):
        s = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
        f = np.fft.rfftfreq(len(y), 1 / RATE)
        return np.array([10 * np.log10(s[(f > a) & (f < b)].sum()) for a, b in BANDS])

    for start in (0.2, 0.3, 0.6, 1.0):
        part = slice(int(start * RATE), int((start + 0.25) * RATE))
        a, b = levels(fast[part]), levels(slow[part])
        audible = b > b.max() - 50
        assert np.abs(a - b)[audible].max() < 3.5
        assert np.corrcoef(fast[part], slow[part])[0, 1] > correlation


def test_strings_have_real_dimensions():
    tension = [string(i, hz).tension for i, hz in enumerate(OPEN_HZ)]
    assert all(50 < t < 180 for t in tension) and (np.diff(STEEL.diameter) < 0).all()


@pytest.mark.parametrize("item,hz", [("散三", 87.31), ("大9五", 110.0 * 1.5), ("泛7六", 261.63)])
def test_silk_strings_sound_in_tune(item, hz):
    y = simulate(read(f"速30\n{item}*2 -"), strings=SILK)[:, 0]
    peak = loudest_near(y, hz, 0.7)[0]
    assert abs(cents(peak, hz)) < 12
