# The timeline

`qin show song.qin --json` prints what the hands do, for games, animation and training. Times are seconds in the recording that `qin render` writes, so note and sound line up.

```json
{
  "title": "秋江",
  "seconds": 32.5,
  "open_strings": [36, 38, 41, 43, 45, 48, 50],
  "hushes": [],
  "notes": [ ... ]
}
```

`open_strings` and every `pitch` are MIDI numbers. `hushes` are the moments the palm falls on all strings (伏). A note:

| Field | Means |
|---|---|
| `time`, `seconds` | when it starts, and its written length; the string may ring longer |
| `string` | 1 to 7 |
| `kind` | `open`, `stopped`, `harmonic`, or `carried` (走手音: the finger slides on without a pluck) |
| `stroke` | 擘 托 抹 挑 勾 剔 打 摘, or 爪起 帶起 推出 掐起; `null` when no hand plucks |
| `finger` | 大 食 中 名 跪, or `null` |
| `pitch`, `loudness` | the pitch it settles on; 0 to 1 |
| `place` | where the finger is: 0 at the 岳山, 1 at the 龍齦 |
| `slide_in` | 綽 and 注: the place it comes from and how long it takes |
| `moves` | later slides: when, to which `place` and `pitch`, how long |
| `shake` | 吟 and 猱: half width in semitones, swings per second |
| `section`, `line` | where it stands in the score |
