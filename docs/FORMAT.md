# `.qin` text score format (文字琴譜)

One file = one piece. A `.qin` file holds everything a 減字譜 (jianzipu) glyph holds — left-hand finger, 徽 position, string, right-hand stroke, ornaments — plus what jianzipu leaves out: rhythm and dynamics. That makes it the model's output language: sound, hand animation and a printed 減字譜 all come from it.

```
曲名 冬夜
定弦 C2 D2 F2 G2 A2 C3 D3          # open strings 1–7 (正調 here)

段 一                               # section
1.2 | 散三 輕 | 大9三 重 綽 | -       # one line = one bar: seconds, then one cell per beat
0.67+0.66+1.48 | 散七 | 散五 | 散七   # or one length per beat, as measured from a recording
```

| Part | Written | Meaning |
|---|---|---|
| Left hand | 散 大 食 中 名 跪 + 徽 | open string, or thumb/index/middle/ring/kneeling finger stopping at a 徽 (大7.9 = 七徽九分) |
| String | 一 … 七 | string 1–7 |
| Right hand | 勾 挑 (auto if omitted); `+` joins notes into 撮 | stroke |
| Dynamics | 極輕 最輕 輕 平 重 最重, or 力72 | loudness |
| Harmonic | 泛7六 | harmonic at 7徽 on string 6 |
| Left hand alone | 爪起, 掐起10, 走7.6七 | sounds made by the left hand |
| Slides | 綽 大綽 注; 上7 / 下6.2; `上9@.1~.5` | slide in from below/above; slide after the attack to a 徽, starting at a fraction of the note, lasting seconds |
| Header comments read by the checker | `# 主音 F`, `# 變音 E Bb` | tonic; extra allowed notes |

`python qin/tojzp.py piece.qin` prints the 文字譜 words each 減字 glyph abbreviates.

**Long bars.** A bar with one length over 2 s is a free-meter closing bar: its cells are spaced 1/n s apart and the last note rings for the rest of the bar. For even spacing over a long bar, give one length per beat (`1.5+1.5 | …`).
