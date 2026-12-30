# Which tool for what

Measured against known answers: six example scores of this repository (rendered, 1030 plucks) and the first 59 seconds of a real 〈梅花三弄〉 (freesound 176265 by RafaelCaro, CC BY 4.0, 31 plucks). Notes are scored with `mir_eval`: start within 50 ms, pitch within 50 cents, F1 from 0 to 1.

| Job | Tool | Result here | Use it |
|---|---|---|---|
| Find plucks and pitches | `qin reverse` | 0.94 on the real recording, 0.85 to 1.00 on the examples | first draft |
| | Basic Pitch (Spotify) | 0.52 and 0.32 to 0.59. It takes strong partials for notes, and a slide for several notes | second opinion only |
| Follow a slide | `qin reverse --json`, `qin compare` | within half a semitone 100% of the time on 46 slides, median 1 cent. It knows which note to follow, the others do not | yes |
| | pYIN (`librosa.pyin`) | 84%, 3 cents | second opinion, single notes |
| | PESTO | 77%, 5 cents | no |
| | Praat (`parselmouth`, autocorrelation) | 56%, 2 cents when it follows. Other strings ringing on throw it off | no |
| Tell strings apart | `qin reverse` | right string and kind for 95% of 505 plucks heard in 13 pieces: 92% from the first look, which counts how sharp the high partials are (before that, 79% on examples), the rest from playing every note on every possible string and keeping what sounds most like the recording | yes. Counting how sharp the partials are is how strings are told apart on the guitar ([Barbancho 2012](https://riuma.uma.es/entities/publication/a6596b84-8c45-4440-827c-d79247375685)): a thick or a short string is stiffer. Measured on our own recordings only, no real one with known strings. Strings very unlike 鋼絲尼龍弦 will be judged worse |
| See everything at once | `scripts/look.py` (constant-Q, `librosa`) | | every passage you are unsure of |
| Mark by hand, for people | Sonic Visualiser, Tony | not for agents, they need a mouse | when a person wants to check |
| Score one transcription against another | `mir_eval` | the standard of the field | when a trusted score exists |

`qin reverse` learned from this very instrument, so the examples flatter it. The real recording does not. One recording is a small test.

```
pip install librosa matplotlib soundfile mir_eval onnxruntime pretty_midi resampy
pip install --no-deps basic-pitch
```

Read on: Digital Audio Processing Tools for Music Corpus Studies (arXiv 2111.03895), Basic Pitch (arXiv 2203.09893), pYIN (Mauch and Dixon, ICASSP 2014), VioPTT (technique-aware transcription taught by synthetic sound, arXiv 2509.23759).
