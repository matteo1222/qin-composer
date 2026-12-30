"""The `qin` command.

Data goes to stdout, messages to stderr. Exit codes: 0 fine, 1 something is wrong with the score or the sound, 2 wrong usage.
"""

import argparse
import contextlib
import dataclasses
import difflib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from . import __version__
from .check import check
from .parser import parse
from .performance import perform
from .score import STRINGS, TUNINGS, ScoreError, midi, note_name

STARTER = """曲名 {title}
定弦 {tuning}
速 60

段 一
散一 散三 大9勾三 -
散六+散三*2 綽大9勾四吟*2
"""

MAIN_HELP = """\
Write music for the guqin and hear it on a simulated instrument.

Examples:
  qin new song.qin                 start a score
  qin check song.qin               find mistakes
  qin play song.qin                listen
  qin render song.qin -o song.mp3  write a recording

Commands:
  new      start a score from a template
  check    find mistakes in scores, and things a player cannot do
  fmt      rewrite scores in canonical form
  show     print every note: when, how, which pitch
  render   write a recording
  play     render and listen
  verify   render, then listen to the sound and compare every note with the score
  reverse  listen to a recording of a real qin and write its score
  compare  hold a score against a recording, note by note

Options:
  -h, --help     show help; also `qin help COMMAND`
  --version      show the version

The notation is explained in https://github.com/matteo1222/qin-composer/blob/main/docs/score.md
"""


class Failure(Exception):
    """Something the user can fix. Printed without a traceback."""


# ---- talking to the terminal --------------------------------------------------------------------------------------


def _colour(stream):
    return stream.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"


def _paint(text, code, stream):
    return f"\033[{code}m{text}\033[0m" if _colour(stream) else text


def say(text):
    print(text, file=sys.stderr)


def _wide(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def _pad(text, width):
    return text + " " * max(0, width - _wide(text))


class Progress:
    """A line that says how far the rendering is, only when someone is watching."""

    def __init__(self, quiet, title):
        self.on, self.title, self.start = not quiet and sys.stderr.isatty(), title, time.time()
        self(0, 1)

    def __call__(self, done, count):
        if self.on:
            print(f"\r\033[KPlaying {self.title} ... {100 * done // count}%", end="", file=sys.stderr, flush=True)

    def finish(self):
        if self.on:
            print("\r\033[K", end="", file=sys.stderr, flush=True)
        return time.time() - self.start


# ---- scores in, mistakes out ---------------------------------------------------------------------------------------


def _read(name):
    if name == "-":
        return sys.stdin.read()
    path = Path(name)
    if path.is_dir():
        raise Failure(f"{name} is a folder. To take every score in it: {name.rstrip('/')}/*.qin")
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        near = sorted(p.name for p in path.parent.glob("*.qin")) if path.parent.is_dir() else []
        there = f" There is {', '.join(near[:5])}." if near else f" To start one: qin new {name}"
        raise Failure(f"There is no {name}.{there}") from None
    except UnicodeDecodeError:
        raise Failure(f"{name} is not UTF-8 text.") from None


def _show_mistakes(name, text, mistakes, kind):
    """file:line:column: error: message, the line itself with a mark under the place, and a hint."""
    lines = text.splitlines()
    for m in sorted(mistakes, key=lambda m: (m.line, m.column)):
        tag = _paint(kind, 31 if kind == "error" else 33, sys.stderr)
        say(f"{name}:{m.line}:{m.column}: {tag}: {m.message}")
        if kind == "error" and 0 < m.line <= len(lines):
            line = lines[m.line - 1]
            before = _wide(line[: m.column - 1])
            say(f"  {line}\n  {' ' * before}{'^' * max(1, _wide(line[m.column - 1 : m.column - 1 + m.width]))}")
        if m.hint:
            say(f"  hint: {m.hint}")


def _load(name):
    """Score and performance, or the mistakes printed and exit code 1."""
    text = _read(name)
    try:
        score = parse(text)
        return score, perform(score, text)
    except ScoreError as e:
        _show_mistakes("<stdin>" if name == "-" else name, text, e.mistakes, "error")
        raise SystemExit(1) from None


def _only(score, names):
    """The same piece with only these sections."""
    known = {s.name: s for s in score.sections}
    for name in names:
        if name not in known:
            raise Failure(f"There is no section 「{name}」. The sections are: {' '.join(known)}")
    sections = [known[n] if not known[n].same_as else dataclasses.replace(known[known[n].same_as], name=n) for n in names]
    return dataclasses.replace(score, sections=tuple(sections))


# ---- commands ------------------------------------------------------------------------------------------------------


def new(args):
    path = Path(args.file)
    if path.exists() and not args.force:
        raise Failure(f"{args.file} already exists. To replace it, add --force.")
    path.write_text(STARTER.format(title=args.title or path.stem, tuning=args.tuning), encoding="utf-8")
    if not args.quiet:
        say(f"Wrote {args.file}. Next: qin play {args.file}")


def check_scores(args):
    results, bad = [], False
    for name in args.files:
        text, title = _read(name), "<stdin>" if name == "-" else name
        errors, warnings, facts = [], [], {}
        try:
            score = parse(text)
            report = check(score, perform(score, text))
            errors, warnings, facts = report.errors, report.warnings, report.facts
        except ScoreError as e:
            errors = e.mistakes
        bad |= bool(errors) or (args.strict and bool(warnings))
        plain = {k: [dataclasses.asdict(m) for m in v] for k, v in dict(errors=errors, warnings=warnings).items()}
        results.append(dict(file=title, **plain, facts=facts))
        if args.json:
            continue
        _show_mistakes(title, text, errors, "error")
        _show_mistakes(title, text, warnings, "warning")
        if not errors and not args.quiet:
            kinds = ", ".join(f"{facts[k]} {k}" for k in ("open", "stopped", "harmonic") if facts[k])
            say(f"{title}: fine. {facts['notes']} notes ({kinds}), {facts['seconds']} s, {facts['lowest']} to {facts['highest']}")
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return int(bad)


def fmt(args):
    changed = 0
    for name in args.files:
        text = _read(name)
        try:
            tidy = str(parse(text))
        except ScoreError as e:
            _show_mistakes("<stdin>" if name == "-" else name, text, e.mistakes, "error")
            return 1
        if name == "-":
            sys.stdout.write(tidy)
        elif tidy != text:
            changed += 1
            if not args.check:
                Path(name).write_text(tidy, encoding="utf-8")
            if not args.quiet:
                say(f"{'Would change' if args.check else 'Changed'} {name}")
    return int(bool(changed and args.check))


HOW = {"open": "散", "harmonic": "泛"}


def _how(n):
    """A note in words, for reading along: 左手 徽 右手 弦."""
    left = HOW.get(n.kind) or n.finger
    return f"{left}{n.stroke or ('走' if n.kind == 'carried' else '罨')}{STRINGS[n.string]}"


def show(args):
    score, performance = _load(args.file)
    if args.section:
        performance = perform(_only(score, args.section))
    if args.json:
        from .timeline import timeline

        json.dump(timeline(performance), sys.stdout, ensure_ascii=False, indent=2 if sys.stdout.isatty() else None)
        print()
        return
    for n in performance.notes:
        moves = " ".join(f"{note_name(performance.open_strings[n.string] + to)}@{at:.2f}" for at, to, _ in n.moves)
        how = f"{_pad(_how(n), 10)}{note_name(n.pitch):4}"
        print(f"{n.time:8.2f}  {n.bar + 1:4d}  {how}  {round(100 * n.loudness):3d}  {moves}".rstrip())


def _record(args, performance, title):
    from . import sound
    from .strings import STRINGS

    progress = Progress(args.quiet, title)
    y = sound.record(performance, args.sustain, args.room, args.jobs, progress, STRINGS[args.strings], space=args.space)
    return y, progress.finish()


def render(args):
    from . import sound

    if args.output is None:
        args.output = "-" if args.file == "-" else str(Path(args.file).with_suffix(".wav"))
    if args.output == "-" and sys.stdout.isatty():
        raise Failure("A recording is not something to print on a terminal. Name a file: -o song.wav")
    if args.output != "-":
        sound.can_write(args.output)
    score, performance = _load(args.file)
    if args.section:
        performance = perform(_only(score, args.section))
    y, took = _record(args, performance, score.title or args.file)
    if args.output == "-":
        sys.stdout.buffer.write(sound.wav_bytes(y))
    else:
        sound.write(args.output, y)
        if not args.quiet:
            say(f"Wrote {args.output}, {len(y) / sound.RATE:.0f} s of music in {took:.1f} s.")
    if args.verify:
        return _report(args, args.output, y, performance)


PLAYERS = [["afplay"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error"], ["paplay"], ["aplay", "-q"]]


def play(args):
    from . import sound

    player = next((p for p in PLAYERS if shutil.which(p[0])), None)
    if not player:
        names = ", ".join(p[0] for p in PLAYERS)
        raise Failure(f"Found nothing that plays sound ({names}). Write a file instead: qin render {args.file}")
    score, performance = _load(args.file)
    if args.section:
        performance = perform(_only(score, args.section))
    y, _ = _record(args, performance, score.title or args.file)
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "qin.wav")
        sound.write(path, y)
        with contextlib.suppress(KeyboardInterrupt):
            return subprocess.run([*player, path], check=False).returncode and 1


def _report(args, name, y, performance):
    from .ear import listen

    verdict = listen(y, performance)
    if getattr(args, "json", False):
        notes = [dataclasses.asdict(n) for n in verdict.notes]
        print(json.dumps(dict(file=name, notes=notes, problems=len(verdict.problems)), ensure_ascii=False))
    else:
        for n in verdict.problems:
            say(f"{name}: {_paint('wrong', 31, sys.stderr)}: {n.name} at {n.time:.2f} s, line {n.line}: {n.problem}")
        if not args.quiet:
            say(
                f"{name}: heard {len(verdict.notes)} notes, measured the pitch of {len(verdict.measured)}, "
                f"{len(verdict.problems) or 'none'} wrong."
            )
    return int(bool(verdict.problems))


def verify(args):
    bad = 0
    for name in args.files:
        score, performance = _load(name)
        y, _ = _record(args, performance, score.title or name)
        bad |= _report(args, name, y, performance)
    return bad


def _minutes(text):
    """1:05.5 or 65.5 to seconds."""
    try:
        *minutes, seconds = text.split(":")
        return float(seconds) + 60 * (int(minutes[0]) if minutes else 0)
    except (ValueError, IndexError):
        raise argparse.ArgumentTypeError(f"{text} is not a time like 1:05 or 65") from None


def _recording(args):
    from . import sound

    y, rate = sound.load(args.recording)
    start, stop = args.start or 0, args.stop or len(y) / rate
    part = y[int(start * rate) : int(stop * rate)]
    if len(part) < 0.5 * rate:
        raise Failure(f"{args.recording} has {len(y) / rate:.0f} s of sound, nothing between {start:g} s and {stop:g} s.")
    return part, rate


def reverse(args):
    from . import sound, transcribe
    from .strings import STRINGS as KINDS

    if args.output != "-" and Path(args.output).exists() and not args.force:
        raise Failure(f"{args.output} already exists. To replace it, add --force.")
    y, rate = _recording(args)
    notes = transcribe.listen(y, rate)
    if not notes:
        raise Failure(f"Heard no plucked string in {args.recording}.")
    if args.tuning:
        try:
            strings = tuple(midi(n) for n in TUNINGS.get(args.tuning, args.tuning).split())
        except ValueError:
            strings = ()
        if len(strings) != 7:
            raise Failure(f"--tuning is a name ({', '.join(TUNINGS)}) or seven notes: C2 D2 F2 G2 A2 C3 D3")
    else:
        strings = transcribe.tuning_of(notes)
    if args.quick:
        notes = transcribe.hands_for(notes, strings)
    else:
        from .rehearse import rehearse

        def play(text):
            return sound.record(
                perform(parse(text), text), args.sustain, args.room, args.jobs, None, KINDS[args.strings], space=args.space
            ), sound.RATE

        progress = Progress(args.quiet, "Trying other strings")
        notes = rehearse(y, rate, notes, strings, play, progress)
        progress.finish()
    text = transcribe.write(notes, strings, len(y) / rate, args.title or Path(args.recording).stem)
    for _ in range(args.rounds):
        text = _refit(args, text, y, rate)[0]
    if args.output == "-":
        sys.stdout.write(text)
    else:
        Path(args.output).write_text(text, encoding="utf-8")
    if args.json:
        rows = [dict(time=round(n.time, 3), note=note_name(n.pitch), pitch=round(n.pitch, 2), kind=n.kind, string=n.string + 1,
                     place=round(n.place, 2), decibels=round(n.decibels, 1), sure=n.sure) for n in notes]  # fmt: skip
        Path(args.json).write_text(json.dumps(dict(open_strings=strings, notes=rows), ensure_ascii=False, indent=1), "utf-8")
    if not args.quiet:
        unsure = [n for n in notes if n.sure < 0.6]
        say(f"Heard {len(notes)} notes on {transcribe.tuning_name(strings)}, {len(unsure)} of them unsure.")
        for n in unsure[:12]:
            say(f"  {n.time:7.2f} s  {note_name(n.pitch):4} {n.kind:9} string {STRINGS[n.string]}  sure {n.sure:.0%}")
        if args.output != "-":
            say(f"Wrote {args.output}. Next: qin compare {args.recording} {args.output}")


def _refit(args, text, y, rate):
    from . import compare as compare_
    from . import sound
    from .hands import LEAD
    from .strings import STRINGS as KINDS

    performance = perform(parse(text), text)
    ours = sound.record(performance, args.sustain, args.room, args.jobs, None, KINDS[args.strings], space=args.space)
    found = compare_.compare(y, rate, ours, sound.RATE, performance, LEAD)
    return compare_.refit(text, performance, found), found


def compare(args):
    from .compare import LIMITS, UNITS

    if args.recording.endswith(".qin"):  # given the other way round
        args.recording, args.file = args.file, args.recording
    text = _read(args.file)
    _load(args.file)  # prints mistakes
    y, rate = _recording(args)
    better, found = _refit(args, text, y, rate)
    if args.fix:
        Path(args.fix).write_text(better, encoding="utf-8")
    if args.json:
        plain = {k: getattr(found, k) for k in ("missing", "silent", "tone", "body", "spread", "offset")}
        pairs = [dict(line=p.line, time=p.time, note=p.name, gaps=p.gaps, wrong=list(p.wrong)) for p in found.pairs]
        print(json.dumps(dict(alike=round(found.alike, 3), shares=found.shares(), notes=pairs, **plain), ensure_ascii=False))
        return
    total = len(found.pairs) + len(found.missing) + len(found.silent)
    print(f"{found.alike:.0%} of {total} plucks agree in everything. The partials differ by {found.spread:.1f} dB on average.\n")
    for k, share in found.shares().items():
        gaps = [abs(p.gaps[k]) for p in found.pairs if k in p.gaps]
        middle = f"half are within {sorted(gaps)[len(gaps) // 2]:g} {UNITS[k]}, the limit is {LIMITS[k]:g}" if gaps else ""
        print(f"  {k:9} {share:4.0%}  {middle}".rstrip())
    print("\nThe largest gaps, ours minus the recording:")
    worst = sorted(found.pairs, key=lambda p: -sum(abs(v) / LIMITS[k] for k, v in p.wrong.items()))
    for p in worst[: args.number]:
        if p.wrong:
            print(
                f"  line {p.line:<4} {p.time:7.2f} s  {p.name:4} "
                + ", ".join(f"{k} {v:+g} {UNITS[k]}" for k, v in p.wrong.items())
            )
    for time_, name, sure in found.missing[: args.number]:
        print(f"  not in the score: {name} at {time_:.2f} s (sure {sure:.0%})")
    for line, time_, name in found.silent[: args.number]:
        print(f"  line {line:<4} {time_:7.2f} s  {name:4} is not heard in the recording")
    print("\nThe same for every note, so the instrument, microphones or room:")
    print("  " + "  ".join(f"{hz} Hz {db:+.0f}" for hz, db in found.tone[2:20:2]) + "  dB")
    if found.body:
        print(f"  The partials of a pitch are off by {found.body:.1f} dB on every pluck of it. Two rooms alone make about 6 dB.")
    if args.fix and not args.quiet:
        say(f"Wrote {args.fix} with every loudness moved to where the recording has it.")


# ---- arguments ------------------------------------------------------------------------------------------------------


class _Arguments(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"{message[0].upper()}{message[1:]}.\nFor help: {self.prog} --help\n")


def _between(low, high):
    def convert(text):
        value = float(text)
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"{text} is not between {low} and {high}")
        return value

    convert.__name__ = "number"
    return convert


def _arguments():
    main = _Arguments(prog="qin", add_help=False, usage=argparse.SUPPRESS)
    main.add_argument("-h", "--help", action="store_true")
    main.add_argument("--version", action="version", version=f"qin {__version__}")
    commands = main.add_subparsers(dest="command", parser_class=_Arguments, metavar="COMMAND")

    def command(name, run, about, examples, many=False):
        text = "Examples:\n" + "\n".join(f"  {e}" for e in examples)
        c = commands.add_parser(
            name, prog=f"qin {name}", description=f"{about}\n\n{text}", formatter_class=argparse.RawDescriptionHelpFormatter
        )
        c.set_defaults(run=run)
        c.add_argument("-q", "--quiet", action="store_true", help="print only problems")
        if many:
            c.add_argument("files", nargs="+", metavar="FILE", help="a .qin score, or - for standard input")
        elif name != "new":
            if name in ("reverse", "compare"):
                c.add_argument("recording", metavar="RECORDING", help="any sound file; all but .wav needs ffmpeg")
            if name == "reverse":
                return c
            c.add_argument("file", metavar="FILE", help="a .qin score, or - for standard input")
        return c

    def sounds(c):
        c.add_argument(
            "--sustain", type=_between(0.5, 3), default=1.0, metavar="X", help="how long strings ring, 0.5 to 3 (default 1)"
        )
        c.add_argument("--strings", choices=["steel", "silk"], default="steel", help="鋼絲尼龍弦 or 絲弦 (default steel)")
        c.add_argument("--space", choices=["hall", "study"], default="hall", help="where the qin is heard (default hall)")
        c.add_argument(
            "--room",
            type=_between(0, 2),
            default=0.8,
            metavar="X",
            help="how much of the space is heard, 0 is none (default 0.8)",
        )
        c.add_argument("-j", "--jobs", type=int, metavar="N", help="threads (default: all cores)")

    def sections(c):
        c.add_argument("-s", "--section", action="append", metavar="NAME", help="only this 段; repeat for more")

    c = command("new", new, "Start a score from a template.", ["qin new song.qin", "qin new song.qin --title 秋思 --tuning 蕤賓"])
    c.add_argument("file", metavar="FILE", help="the score to write")
    c.add_argument("--title", help="曲名 (default: the file name)")
    names = ", ".join(TUNINGS)
    c.add_argument("--tuning", default="正調", choices=list(TUNINGS), metavar="NAME", help=f"定弦: {names} (default 正調)")
    c.add_argument("-f", "--force", action="store_true", help="replace the file if it exists")

    about = "Find mistakes in scores, and things a player cannot do.\nErrors make the exit code 1, warnings do not."
    c = command("check", check_scores, about, ["qin check song.qin", "qin check --json examples/*.qin"], many=True)
    c.add_argument("--strict", action="store_true", help="treat warnings as errors")
    c.add_argument("--json", action="store_true", help="print the result as JSON")

    c = command("fmt", fmt, "Rewrite scores in canonical form.", ["qin fmt song.qin", "qin fmt - < song.qin"], many=True)
    c.add_argument("--check", action="store_true", help="change nothing, exit with 1 if a file would change")

    about = "Print every note: seconds, bar, how it is played, pitch, loudness, slides."
    c = command("show", show, about, ["qin show song.qin", "qin show song.qin --json > song.json"])
    c.add_argument("--json", action="store_true", help="the timeline with finger positions, for programs")
    sections(c)

    about = "Write a recording. The format follows the name: .wav, or .mp3 .m4a .ogg .flac with ffmpeg."
    c = command("render", render, about, ["qin render song.qin", "qin render song.qin -s 泛音 -o part.mp3"])
    c.add_argument(
        "-o", "--output", metavar="FILE", help="where to write, - for standard output (default: the score's name with .wav)"
    )
    c.add_argument("--verify", action="store_true", help="listen to the result as `qin verify` does")
    sections(c)
    sounds(c)

    c = command("play", play, "Render and listen.", ["qin play song.qin", "qin play song.qin -s 泛音 --sustain 1.5"])
    sections(c)
    sounds(c)

    about = "Render, then listen to the sound and compare every note with the score.\n"
    about += "The exit code is 1 if a note is out of tune or cannot be heard."
    c = command("verify", verify, about, ["qin verify song.qin", "qin verify examples/*.qin"], many=True)
    c.add_argument("--json", action="store_true", help="print what was heard as JSON, one line for each score")
    sounds(c)

    def hears(c):
        c.add_argument("--from", dest="start", type=_minutes, metavar="M:SS", help="start here in the recording")
        c.add_argument("--to", dest="stop", type=_minutes, metavar="M:SS", help="stop here")

    about = "Listen to a recording of a qin and write down what was played.\n"
    about += "When, how high and how loud is measured; which string and finger is a guess, and the unsure ones are listed."
    c = command(
        "reverse", reverse, about, ["qin reverse take.mp3 -o take.qin", "qin reverse take.mp3 -o part.qin --from 0:30 --to 1:00"]
    )
    c.add_argument("-o", "--output", default="-", metavar="FILE", help="the score to write (default: print it)")
    c.add_argument("--title", help="曲名 (default: the recording's name)")
    c.add_argument("--tuning", metavar="NOTES", help="定弦, a name or seven notes (default: found by ear)")
    c.add_argument(
        "--quick", action="store_true", help="do not try each note on other strings (4 times faster, more wrong strings)"
    )
    c.add_argument("--rounds", type=int, default=2, metavar="N", help="times to render, compare and correct loudness (default 2)")
    c.add_argument("--json", metavar="FILE", help="also write what was measured for every note")
    c.add_argument("-f", "--force", action="store_true", help="replace the file if it exists")
    hears(c)
    sounds(c)

    about = "Render a score and hold it against a recording, note by note, with the same ruler for both."
    c = command("compare", compare, about, ["qin compare take.mp3 take.qin", "qin compare take.mp3 take.qin --fix better.qin"])
    c.add_argument("--fix", metavar="FILE", help="write the score again with every loudness corrected")
    c.add_argument("-n", "--number", type=int, default=15, metavar="N", help="how many gaps to list (default 15)")
    c.add_argument("--json", action="store_true", help="print everything as JSON")
    hears(c)
    sounds(c)
    return main, list(commands.choices)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["help"]:
        argv = [*argv[1:2], "--help"]
    arguments, commands = _arguments()
    if not argv or argv[0] in ("-h", "--help"):
        print(MAIN_HELP, end="")
        return 0 if argv else 2
    if not argv[0].startswith("-") and argv[0] not in commands:
        near = difflib.get_close_matches(argv[0], commands, 1)
        say(f"There is no command {argv[0]}.{f' Did you mean {near[0]}?' if near else ''}\nFor help: qin --help")
        return 2
    args = arguments.parse_args(argv)
    try:
        code = args.run(args) or 0
        sys.stdout.flush()
        return code
    except BrokenPipeError:  # `qin show song.qin | head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except (Failure, OSError) as e:
        say(f"{_paint('error', 31, sys.stderr)}: {e}")
        return 1
    except KeyboardInterrupt:
        say("\nStopped.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
