"""From a score on disk to a recording and back: the ear hears only the recording."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from qin import ear, sound
from qin.performance import read

EXAMPLES = sorted(Path(__file__).parent.parent.glob("examples/*.qin"))


def qin(*args, text=None, cwd=None):
    return subprocess.run([sys.executable, "-m", "qin.cli", *args], input=text, capture_output=True, text=True, cwd=cwd)


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_every_note_is_heard_and_in_tune(path):
    performance = read(path.read_text())
    recording = sound.record(performance)
    verdict = ear.listen(recording, performance)
    assert not verdict.problems, "\n".join(map(str, verdict.problems))
    long_enough = [n for n in performance.notes if n.seconds > 0.4]
    assert len(verdict.measured) >= 0.5 * len(long_enough)

    # and the ear is awake: move every note of the score a semitone and it objects to nearly all of them
    wrong = replace(performance, notes=[replace(n, pitch=n.pitch + 1) for n in performance.notes])
    heard = ear.listen(recording, wrong)
    assert len(heard.problems) >= 0.95 * len(heard.measured)


def test_a_missing_note_is_noticed():
    performance = read("速 60\n散一 散三 散五 -*2")
    recording = sound.record(read("速 60\n散一 散三 - -*2"))
    assert [n.name for n in ear.listen(recording, performance).problems] == ["A2"]


def test_a_day_with_the_command_line(tmp_path):
    assert qin("new", "song.qin", "--title", "秋思", cwd=tmp_path).returncode == 0
    assert qin("new", "song.qin", cwd=tmp_path).returncode == 1, "must not overwrite"
    assert qin("check", "song.qin", "--strict", cwd=tmp_path).returncode == 0
    assert qin("fmt", "--check", "song.qin", cwd=tmp_path).returncode == 0

    done = qin("render", "song.qin", "-o", "song.wav", "--verify", cwd=tmp_path)
    assert done.returncode == 0 and done.stdout == ""
    assert (tmp_path / "song.wav").stat().st_size > 1_000_000

    shown = json.loads(qin("show", "song.qin", "--json", cwd=tmp_path).stdout)
    assert shown["title"] == "秋思" and shown["notes"][0]["pitch"] == 36
    heard = json.loads(qin("verify", "song.qin", "--json", cwd=tmp_path).stdout)
    assert heard["problems"] == 0 and len(heard["notes"]) == len(shown["notes"])


def test_mistakes_reach_the_person():
    done = qin("check", "-", text="散一 大九勾三\n")
    assert done.returncode == 1 and done.stdout == ""
    assert "<stdin>:1:4: error" in done.stderr and "大9勾三" in done.stderr


@pytest.mark.parametrize(
    "args, code, words",
    [
        ("", 2, ""),
        ("chek", 2, "Did you mean check?"),
        ("render", 2, "qin render --help"),
        ("check none.qin", 1, "qin new none.qin"),
        (f"render {EXAMPLES[0]} -o x.doc", 1, ".wav, .mp3"),
        (f"render {EXAMPLES[0]} -s 無", 1, "The sections are"),
    ],
)
def test_wrong_use_is_explained(args, code, words):
    done = qin(*args.split())
    assert done.returncode == code and words in done.stderr


@pytest.mark.parametrize("command", ["new", "check", "fmt", "show", "render", "play", "verify", "reverse", "compare"])
def test_every_command_has_examples(command):
    for args in ((command, "--help"), ("help", command)):
        assert "Examples:\n  qin " + command in qin(*args).stdout
