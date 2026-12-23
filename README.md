# qin-composer 古琴作曲模型

An open, Suno-like composition model for the guqin (古琴) that writes **減字譜 (jianzipu) tablature** and renders it to audio.

Status: research prototype, stage 1 of 4. No model is trained yet.

## Why symbolic first

The same pitch can be played on several strings, at several 徽 positions, stopped or as a harmonic, so fingering cannot be reliably recovered from audio. An end-to-end audio model (Suno, ACE-Step, YuE) therefore cannot give you trustworthy jianzipu. Instead:

1. A language model writes a `.qin` text score ([format](docs/FORMAT.md)). It carries everything a jianzipu glyph carries, plus rhythm.
2. A parser and a music checker reject unplayable or out-of-mode scores.
3. A physical-model synth (partials, body, sympathetic strings, room) renders audio. Later, an ACE-Step 1.5 LoRA may refine timbre.

## Stages

| Stage | What | State |
|---|---|---|
| 0 | Zero-shot: an LLM writes `.qin` directly | done (`examples/zero-shot`) |
| 1 | Constrained generation: write → parse → check → rewrite | in progress (`examples/stage1`) |
| 2 | LoRA fine-tune a small open LLM (Qwen3 1.7B/4B) on a public-domain `.qin` corpus | needs data |
| 3 | Optional audio LoRA (ACE-Step 1.5) on licensed recordings | later |

## Data plan

- **Fingering**: public-domain historical scores (e.g. 神奇秘譜 1425, 梅庵琴譜 1931) read with [JZ-Glyph](https://aclanthology.org/2026.acl-long.1356.pdf), then checked by hand.
- **Rhythm**: the [CSMT Guqin Dataset](https://github.com/lukewys/Guqin-Dataset) (71 pieces, MusicXML from 簡譜), aligned note by note with the fingering of the same piece.
- No copyrighted recordings are redistributed. Rights of each source are checked before it enters the corpus.

## Use

```bash
pip install numpy scipy
python qin/qinpu.py examples/stage1/zuiyue.qin        # parse; lists every note
python qin/qincheck.py examples/stage1/zuiyue.qin     # music checks (mode, one left hand, ending)
python qin/tojzp.py examples/stage1/zuiyue.qin        # 文字譜 (the words each 減字 glyph abbreviates)
cd qin && QIN=../examples/stage1/zuiyue.qin python sound.py ../zuiyue.wav   # render audio
```

## License

Code: MIT. Example scores in `examples/` are original compositions, CC BY 4.0.
