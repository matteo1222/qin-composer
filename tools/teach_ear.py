"""Teaches the network in src/qin/hearing.py to hear a qin, from nothing but the simulated one.

    python tools/teach_ear.py play 300      # random pieces with known answers, about 5 a minute and core
    python tools/teach_ear.py learn 40      # minutes
    python tools/teach_ear.py save          # writes src/qin/data/ear.npz
    python tools/teach_ear.py test          # hears the examples; the numbers in docs/verification.md

Needs torch. The pieces are random playing, so that the ear knows the instrument and no repertoire. Real recordings differ
in wood, room, microphones and noise, so each time a piece is heard it goes through another tone curve, room and noise.
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from scipy.signal import fftconvolve, resample_poly
from torch import nn

from qin import hearing, sound, transcribe
from qin.hands import LEAD, _path
from qin.hearing import FRAME, HARMONICS, HOP, KINDS, LOWEST, QUIET, RATE, ROWS
from qin.parser import parse
from qin.performance import Note, Performance, perform
from qin.score import HARMONIC, HUI, TUNINGS, midi

WORK = Path("build/ear")
CLIP = int(RATE * 8.2) // HOP * HOP
WIDTH, DILATION = 48, [(1, 1), (2, 1), (4, 1), (8, 1), (1, 2), (4, 12), (1, 1)]
KERNEL = [(5, 3), (5, 3), (5, 5), (5, 3), (3, 7), (5, 3), (5, 3)]


# ---- pieces with known answers --------------------------------------------------------------------------------------


def random_piece(r, seconds=24.0):
    """Runs of open, stopped or harmonic notes at one pace, a left hand that wanders, now and then a chord or a sweep."""
    names = list(TUNINGS.values())[r.integers(len(TUNINGS))] if r.random() < 0.6 else TUNINGS["正調"]
    written = [midi(n) for n in names.split()]
    strings = tuple(s + r.normal(0, 0.12) for s in written)
    scale = {(written[3] + k) % 12 for k in (0, 2, 5, 7, 9)} | {written[2] % 12}
    notes, hushes, t, left, hand, figure = [], [], 0.15, 0, r.uniform(3, 14), None
    while t < seconds:
        if left <= 0:
            mode, left = r.choice(3, p=[0.22, 0.6, 0.18]), r.integers(4, 16)
            pace, loud = np.exp(r.uniform(np.log(0.12), np.log(1.3))), r.uniform(0.25, 0.85)
            figure = None
            if r.random() < 0.35:  # one string again and again, or two or three in turn, up to ten notes a second
                figure = [int(x) for x in r.permutation(7)[: r.integers(1, 4)]]
                pace, left = float(np.exp(r.uniform(np.log(0.09), np.log(0.3)))), r.integers(8, 32)
        left -= 1
        gap = max(0.07, float(pace * r.choice([0.5, 1, 1.5, 2, 3], p=[0.12, 0.63, 0.08, 0.12, 0.05])))
        s = figure[left % len(figure)] if figure else int(r.integers(7))
        base = dict(loudness=float(np.clip(loud + r.normal(0, 0.13), 0.15, 1)), seconds=gap)
        base["stroke"] = "挑" if s > 4 or r.random() < 0.25 else str(r.choice(["勾", "抹", "剔"]))
        if mode == 2:
            hui = int(r.choice([7, 9, 5, 10, 4, 12, 6, 13], p=[0.3, 0.22, 0.12, 0.14, 0.06, 0.1, 0.04, 0.02]))
            up = 12 * np.log2(HARMONIC[hui])
            notes.append(Note(t, s, "harmonic", -12 * np.log2(HUI[hui]), strings[s] + up, finger="大", **base))
        elif r.random() < (0.85 if mode == 0 else 0.25):
            sweep = r.random() < 0.05
            for i, x in enumerate(range(s, 7) if sweep else [s]):
                notes.append(Note(t + i * 0.08, x, "open", 0.0, strings[x], **base))
            if not sweep and r.random() < 0.08:
                x = (s + int(r.integers(1, 7))) % 7
                notes.append(Note(t, x, "open", 0.0, strings[x], chord=True, **base))
        else:
            hand = float(np.clip(hand + r.normal(0, 2.2), 0.8, 26))
            near = [p for p in range(1, 29) if (written[s] + p) % 12 in scale and abs(p - hand) < 5] or [round(hand)]
            hand = float(
                near[r.integers(len(near))] if not figure or r.random() < 0.3 else min(near, key=lambda p: abs(p - hand))
            )
            hand += r.normal(0, 0.25) if r.random() < 0.12 else 0
            hand = float(np.clip(hand, 0.8, 28))
            more = dict(finger="大", moves=[])
            if gap > 0.3 and r.random() < 0.3:
                more["approach"] = float(r.choice([-1, 1], p=[0.65, 0.35]) * r.uniform(0.4, 2.6))
                more["approach_in"] = float(r.uniform(0.07, min(0.45, 0.7 * gap)))
            place, what = hand, r.random()
            if gap > 0.45 and what < 0.35:
                at = r.uniform(0.2, 0.5) * gap
                while at < gap - 0.12 and len(more["moves"]) < 3:
                    hand = float(np.clip(hand + r.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5]), 0.8, 28))
                    takes = float(min(r.uniform(0.08, 0.3), gap - at))
                    more["moves"].append([float(at), hand, takes])
                    at += takes + r.uniform(0.05, 0.4)
            elif gap > 0.4 and what < 0.6:
                more["shake"] = (float(r.uniform(0.08, 0.5)), float(r.uniform(2, 5.5)))
            both = r.random() < 0.12  # 撮: an open string plucked with the stopped one
            notes.append(Note(t, s, "stopped", place, strings[s] + place, chord=both, **base, **more))
            if both:
                x = (s + int(r.integers(1, 7))) % 7
                notes.append(Note(t, x, "open", 0.0, strings[x], chord=True, **base))
        if r.random() < 0.01:
            hushes.append(t + 0.9 * gap)
        t += gap
    return Performance("", strings, sorted(notes, key=lambda n: n.time), hushes, [], seconds + 1)


def play(count):
    WORK.mkdir(parents=True, exist_ok=True)
    first = len(list(WORK.glob("*.json")))

    def one(i):
        r = np.random.default_rng(1000 + i)
        piece = random_piece(r)
        y = resample_poly(sound.simulate(piece, float(np.exp(r.uniform(-0.35, 0.6))), jobs=1).mean(1), 1, 2)
        rows = []
        for n in piece.notes:
            path = _path(n, min(n.seconds, 3))[::29] + piece.open_strings[n.string] if n.kind == "stopped" else None
            rows.append([n.time + 0.5, n.pitch, KINDS.index(n.kind), n.string, None if path is None else path.round(2).tolist()])
        np.save(WORK / f"{i}.npy", (y / np.percentile(abs(y), 99.9) * 0.25).clip(-1, 1).astype(np.float32))
        (WORK / f"{i}.json").write_text(json.dumps(rows))

    with ThreadPoolExecutor() as pool:
        list(pool.map(one, range(first, first + count)))


# ---- the network ------------------------------------------------------------------------------------------------------


class Block(nn.Module):
    def __init__(self, kernel, dilation):
        super().__init__()
        pad = tuple(k // 2 * d for k, d in zip(kernel, dilation))
        self.a = nn.Conv2d(WIDTH, WIDTH, kernel, padding=pad, dilation=dilation, groups=WIDTH)
        self.b, self.c = nn.Conv2d(WIDTH, 2 * WIDTH, 1), nn.Conv2d(2 * WIDTH, WIDTH, 1)

    def forward(self, x):
        return x + self.c(F.relu(self.b(self.a(x))))


class Net(nn.Module):
    """hearing._run is the same thing on numpy."""

    def __init__(self):
        super().__init__()
        self.first = nn.Conv2d(2 * len(HARMONICS), WIDTH, (3, 5), stride=(1, 3), padding=(1, 1))
        self.body = nn.ModuleList(Block(k, d) for k, d in zip(KERNEL, DILATION))
        self.out = nn.Conv2d(WIDTH, 11, 1)
        with torch.no_grad():
            self.out.bias[:3], self.out.bias[10] = -5, -4  # most of the time nothing is plucked

    def forward(self, x):
        x = F.relu(self.first(x))
        for block in self.body:
            x = block(x)
        return self.out(x)


# ---- learning ---------------------------------------------------------------------------------------------------------


def _somewhere_else(y, r):
    """The same playing through another qin's tone, another room, another recorder."""
    hz = np.maximum(np.fft.rfftfreq(len(y), 1 / RATE), 20)
    knots = np.linspace(np.log(40), np.log(11000), r.integers(5, 14))
    curve = np.cumsum(r.normal(0, r.uniform(0, 3.5), len(knots))) + r.normal(0, 4, len(knots))
    curve += np.linspace(0, r.uniform(-14, 8), len(knots)) - curve.mean()
    y = np.fft.irfft(np.fft.rfft(y) * 10 ** (np.interp(np.log(hz), knots, curve.clip(-26, 20)) / 20), len(y))
    if r.random() < 0.8:
        lasts = r.uniform(0.3, 3.2)
        t = np.arange(int(RATE * min(lasts, 2.5))) / RATE
        tail = r.normal(size=len(t)) * np.exp(-6.9 * t / lasts) * (t > r.uniform(0.002, 0.03))
        y = y + 10 ** (r.uniform(-30, -8) / 20) * fftconvolve(y, tail / np.sqrt((tail**2).sum()))[: len(y)]
    noise = np.fft.irfft(np.fft.rfft(r.normal(size=len(y))) * (hz / 300) ** -r.uniform(0, 1), len(y))
    return y + noise / noise.std() * y.std() * 10 ** (r.uniform(-65, -28) / 20)


def _answers(rows, start, frames):
    plucked, finger = np.zeros((3, frames, ROWS), np.float32), np.zeros((frames, ROWS), np.float32)
    string = np.full((frames, ROWS), -1)
    for time_, pitch, kind, s, path in rows:
        at, row = (time_ - start) / FRAME, round(pitch - LOWEST)
        for i in range(int(at) - 1, int(at) + 3):
            near = 1 - abs(i - at) / 1.6
            if 0 <= i < frames and near > 0:
                plucked[kind, i, row] = max(plucked[kind, i, row], near)
                if near > 0.3:
                    string[i, row] = s
        for m, p in enumerate(path or []):
            i, row = round(at + 0.01 * m / FRAME), round(p - LOWEST)
            if 0 <= i < frames and 0 <= row < ROWS:
                finger[i, row] = 1
    return plucked, string, finger


def _batch(pieces, r, size=4):
    seen, answers = [], []
    for i in r.choice(len(pieces), size):
        y, rows = pieces[i]
        a = int(r.integers(0, max(1, len(y) - CLIP))) // HOP * HOP
        clip = np.pad(y[a : a + CLIP], (0, max(0, a + CLIP - len(y))))
        x = hearing.look(_somewhere_else(clip, r))
        x = np.clip((x - x[0].max()) / 40 + 1.2, QUIET, 2).astype(np.float32)
        seen.append(hearing._stack(x))
        answers.append(_answers(rows, a / RATE, x.shape[1]))
    return torch.tensor(np.stack(seen)), *(torch.tensor(np.stack(a)) for a in zip(*answers))


def _loss(out, plucked, string, finger):
    guess = out[:, :3]
    weight = torch.where(plucked > 0, 25 * plucked + 1, 1 + 6 * torch.sigmoid(guess).detach() ** 2)
    known = string >= 0
    return (
        20 * (F.binary_cross_entropy_with_logits(guess, plucked, reduction="none") * weight).mean()
        + 0.3 * F.cross_entropy(out[:, 3:10].permute(0, 2, 3, 1)[known], string[known])
        + F.binary_cross_entropy_with_logits(out[:, 10], finger, pos_weight=torch.tensor(4.0))
    )


def learn(minutes, rate=3e-3):
    r = np.random.default_rng()
    pieces = [(np.load(p.with_suffix(".npy")), json.loads(p.read_text())) for p in sorted(WORK.glob("*.json"))]
    net = Net()
    if (WORK / "net.pt").exists():
        net.load_state_dict(torch.load(WORK / "net.pt"))
    adam = torch.optim.AdamW(net.parameters(), rate, weight_decay=1e-3)
    start, losses, said = time.time(), [], 0
    while (done := (time.time() - start) / 60 / minutes) < 1:
        for group in adam.param_groups:
            group["lr"] = rate * min(1, (len(losses) + 1) / 60) * (0.02 + 0.49 * (1 + np.cos(np.pi * done)))
        x, *answers = _batch(pieces, r)
        loss = _loss(net(x), *answers)
        adam.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        adam.step()
        losses.append(float(loss))
        if done * minutes > said + 3:
            said += 3
            print(f"{said} min, {len(losses)} steps, loss {np.mean(losses[-60:]):.3f}", flush=True)
            torch.save(net.state_dict(), WORK / "net.pt")
    torch.save(net.state_dict(), WORK / "net.pt")


def save():
    weights = {k: v.numpy().astype(np.float16) for k, v in torch.load(WORK / "net.pt").items()}
    np.savez_compressed(hearing.DATA, dilation=np.array(DILATION), **weights)


def test():
    """The examples have known answers, and the ear never heard them. A stroke of several fingers on one string is one pluck."""
    total = np.zeros(6)
    for path in sorted(Path("examples").glob("*.qin")):
        piece = perform(parse(path.read_text()), path.read_text())
        y = sound.record(piece)
        notes = transcribe.listen(y, sound.RATE)
        heard, played = transcribe.hands_for(notes, transcribe.tuning_of(notes)), []
        for n in piece.notes:
            again = any(m.string == n.string and abs(m.pitch - n.pitch) < 0.5 and n.time - m.time < 0.03 for m in played[-8:])
            if n.stroke and not again:
                played.append(n)
        free, right = set(range(len(heard))), np.zeros(4)
        for n in played:
            near = [i for i in free if abs(heard[i].time - n.time - LEAD) < 0.05 and abs(heard[i].pitch - n.pitch) < 3.5]
            if near:
                h = heard[min(near, key=lambda i: abs(heard[i].time - n.time - LEAD) + 0.02 * abs(heard[i].pitch - n.pitch))]
                free.discard(heard.index(h))
                pitch = transcribe.motion(h.path).pitch if h.kind == "stopped" and h.path is not None else h.pitch
                right += [1, abs(pitch - n.pitch) < 0.35, h.kind == n.kind, h.string == n.string]
        row = np.array([len(played), len(heard), *right])
        total += row
        _say(path.stem, row)
    _say("all", total)


def _say(name, row):
    played, heard, both, pitch, kind, string = row
    print(
        f"{name:12} {played:5.0f} plucks, {both / played:4.0%} heard, {heard - both:.0f} heard that were not there;"
        f" of those heard: pitch {pitch / both:4.0%}, kind {kind / both:4.0%}, string {string / both:4.0%}",
        flush=True,
    )


if __name__ == "__main__":
    what, *rest = sys.argv[1:] or ["help"]
    if what not in ("play", "learn", "save", "test"):
        sys.exit(__doc__)
    {"play": play, "learn": learn, "save": save, "test": test}[what](*map(float if what == "learn" else int, rest))
