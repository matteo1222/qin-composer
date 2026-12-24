# qin-composer 古琴作曲模型

An open, Suno-like composition model for the guqin (古琴) that writes **減字譜 (jianzipu) tablature** and renders it to audio.

Status: research prototype. A small composing model is trained and writes playable pieces with fingering (`examples/stage2`); what it still lacks is a listener's judgement and a real instrument's timbre. How it works and how it was measured: [docs/MODEL.md](docs/MODEL.md).

## Why symbolic first

The same pitch can be played on several strings, at several 徽 positions, stopped or as a harmonic, so fingering cannot be reliably recovered from audio. An end-to-end audio model (Suno, ACE-Step, YuE) therefore cannot give you trustworthy jianzipu. Instead:

1. A language model writes a `.qin` text score ([format](docs/FORMAT.md)). It carries everything a jianzipu glyph carries, plus rhythm.
2. A parser and a music checker reject unplayable or out-of-mode scores.
3. A physical-model synth (partials, body, sympathetic strings, room) renders audio. Later, an ACE-Step 1.5 LoRA may refine timbre.

## Stages

| Stage | What | State |
|---|---|---|
| 0 | Zero-shot: an LLM writes `.qin` directly | done (`examples/zero-shot`) |
| 1 | Constrained generation: write → parse → check → rewrite | done (`examples/stage1`) |
| 2 | A composing model trained on real pieces, plus a critic that keeps the best drafts | first version done (`examples/stage2`) |
| 2b | Learn the listener's taste from A/B picks (`tools/learn_taste.py`) | needs picks |
| 3 | Optional audio model (ACE-Step 1.5) that re-voices the synth (`tools/timbre.py`) | tried and set aside: the listener preferred the plain synth |

## Data plan

- **Fingering**: public-domain historical scores (e.g. 神奇秘譜 1425, 梅庵琴譜 1931) read with [JZ-Glyph](https://aclanthology.org/2026.acl-long.1356.pdf), then checked by hand.
- **Rhythm**: the [CSMT Guqin Dataset](https://github.com/lukewys/Guqin-Dataset) (71 pieces, MusicXML from 簡譜). It has no fingering, so `qin/fingering.py` works one out. The dataset states no license and most of its pieces are modern realisations (打譜), so neither the converted scores nor the trained weights are in this repo; `tools/csmt2qin.py` rebuilds them from a clone.
- No copyrighted recordings are redistributed. Rights of each source are checked before it enters the corpus.

## Use

```bash
pip install numpy scipy
python qin/qinpu.py examples/stage1/zuiyue.qin        # parse; lists every note
python qin/qincheck.py examples/stage1/zuiyue.qin     # music checks (mode, one left hand, ending)
python qin/tojzp.py examples/stage1/zuiyue.qin        # 文字譜 (the words each 減字 glyph abbreviates)
cd qin && QIN=../examples/stage1/zuiyue.qin python sound.py ../zuiyue.wav   # render audio
python qin/physics.py examples/stage1/zuiyue.qin zuiyue.wav            # same score on the simulated instrument (needs numba)
```

Train and compose (CPU is enough, about 10 minutes):

```bash
pip install torch
git clone https://github.com/lukewys/Guqin-Dataset ../Guqin-Dataset
python tools/csmt2qin.py ../Guqin-Dataset corpus && python tools/retune.py corpus/pieces.json corpus/retuned.json
python tools/train.py corpus/retuned.json model.pt --d 128 --layers 4 --ctx 384 --steps 1800      # add --all for the final model
python tools/compose.py model.pt drafts --plan first_h,mid_n,mid_n@2,last_n --bars 7,10 --drafts 100 --pieces corpus/pieces.json
```

## License

Code: MIT. Example scores in `examples/` are original compositions, CC BY 4.0.
