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
| Right hand | 擘 托 抹 挑 勾 剔 打 摘 (勾 or 挑 if omitted); `+` joins notes into 撮 | stroke |
| Several strokes, one string | 輪 (3) 半輪 (2) 雙彈 (2) 疊涓 (2) 背鎖 (3) 短鎖 (5) 長鎖 (7); `輪@.07` sets the shortest gap in seconds | written after the note: `大9六 輪` |
| Three fingers together | 潑 (inward), 剌 (outward), on each note of a pair: `大9三 剌 + 散四 剌` | |
| Across open strings | 滾七二, 拂一七, 歷七六; `@.07` = seconds between strings | 滾 and 歷 go from 7 towards 1, 拂 from 1 towards 7 |
| Stop the sound | 伏 | the palm falls on the strings |
| Dynamics | 極輕 最輕 輕 平 重 最重, or 力72 | loudness |
| Harmonic | 泛7六 | harmonic at 7徽 on string 6 |
| Left hand alone | 爪起 帶起 推出, 掐起10, 走7.6七, 罨大9三 | sounds made by the left hand: pluck the string open with thumb, ring or middle finger; pluck with the ring finger holding; slide; strike the string (罨) |
| Shaking | 吟 細吟 猱 撞 雙撞 反撞 逗 喚 | ±18, ±10 and ±45 cents; the others are short moves away from the stop and back |
| Slides | 綽 大綽 注; 上7 / 下6.2; `上9@.1~.5` | slide in from below/above; slide after the attack to a 徽, starting at a fraction of the note, lasting seconds |
| Header comments read by the checker | `# 主音 F`, `# 變音 E Bb` | tonic; extra allowed notes |

`python qin/tojzp.py piece.qin` prints the 文字譜 words each 減字 glyph abbreviates.

**Long bars.** A bar with one length over 2 s is a free-meter closing bar: its cells are spaced 1/n s apart and the last note rings for the rest of the bar. For even spacing over a long bar, give one length per beat (`1.5+1.5 | …`).

**Technique samples.** `examples/all-techniques/zhijian.qin` (指間, written by Claude, not by the model) uses every technique in one two-minute piece. `examples/techniques/` has one small score per technique, and `index.json` says what to listen for. Render with `FRICTION=1` to hear the finger rubbing along the wound string (noise bands that rise with the speed of the slide, after Penttinen et al., [Model-based sound synthesis of the guqin](https://research.aalto.fi/en/publications/model-based-sound-synthesis-of-the-guqin/), 2006). Stroke orders follow J. Binkley's [guqin manual](https://web.cecs.pdx.edu/~jrb/chin/v44/v44.htm). Vibrato widths, stroke gaps and loudness are our guesses until a player corrects them. The composing model does not use the new techniques yet.

**Techniques by rule.** `python tools/ornament.py in.qin out.qin` gives strokes and vibrato to a score that only knows pitch, time and loudness (for example one measured from a recording). It adds no melody notes and moves nothing. The result is a playable guess, not what a tablature says.
