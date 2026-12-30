# Writing a score

A `.qin` file is plain text. A note is written in the order a 減字 is read: left hand, 徽, right hand, string.

```
大9勾三        thumb on 九徽, 勾 the third string
```

If you leave out the right hand, it is 勾 for strings 一 to 五 and 挑 for 六 and 七. `大9三` is the same note.

## The notes

| Write | Means |
|---|---|
| `散三` | open string 三 |
| `大9三` `食` `中` `名` `跪` | stopped at 九徽 by the thumb, index, middle, ring finger, bent ring finger |
| `大7.9六` | 七徽九分 |
| `泛7三` | harmonic at 七徽 |
| `-` | hold for one more beat |
| `散一+大9四` | together (撮) |

Places are in 徽 and 分, `1` to `13.9`. A place that is almost in tune is taken as in tune, as a player's ear would do. With 厘, a second decimal, a place is exact: `大7.94三` is where somebody's finger really was.

## Rhythm

Things are separated by spaces, and each takes one beat.

```
散一 散三 - 散五        four beats; 散三 lasts two
散一*2 散三*1/2         two beats, half a beat
[散一 散三]             two notes in one beat
[散一 散三 散五]*2      three notes in two beats
散一 散三 | 散五 -      | separates bars
|: 散一 散三 :|         twice; :|3 is three times
```

`拍 4` at the top makes `qin check` count four beats in every bar. Leave it out for free rhythm (散板).

## Right hand

`擘 托 抹 挑 勾 剔 打 摘` are single strokes. These are several at once:

| Write | Means |
|---|---|
| `大9輪六` `大9半輪六` | 摘剔挑, 摘剔 |
| `散雙彈五` `散疊涓五` `散背鎖五` `大9短鎖六` `大9長鎖六` | as named |
| `大9潑三+散潑四` `大9剌三+散剌四` | 潑剌 over two strings |
| `滾七二` `歷七五` `拂一七` | across the strings |
| `伏` | the palm stops all strings |

`@` sets the seconds between strokes: `大9輪@0.06六`.

## Left hand

Before the finger's name:

| Write | Means |
|---|---|
| `綽大9三` `注大9三` `大綽大9三` | slide in from below, from above, from far below |
| `綽2~0.4大9三` | from two semitones below, in 0.4 seconds |
| `罨大9三` | the finger strikes the string, no pluck |

After the string:

| Write | Means |
|---|---|
| `大9三吟` `細吟` `猱` | narrow, very narrow, wide swing |
| `大9三吟0.25~3.1` | a swing of 0.25 semitones to each side, 3.1 times a second |
| `撞` `雙撞` `反撞` `逗` `喚` | small quick moves and back |
| `大9六上7.9` | slide up to 七徽九分 |
| `大9六上7.9@0.5~0.3` | after half of the note, in 0.3 seconds |

Without a pluck, on their own beat:

| Write | Means |
|---|---|
| `走7.9` | slide on to 七徽九分 (走手音) |
| `掐起10` | the ring finger holds 十徽 while the thumb plucks |
| `爪起` `帶起` `推出` | thumb, ring, middle finger pluck the string as they leave |

## Loudness and tempo

A word after a note changes that note: `大9三吟重`. A word on its own changes everything after it.

```
極輕 最輕 輕 平 重 最重        or 力0 to 力100
漸強 漸弱                      until the next loudness word
速72 漸慢 漸快 原速            漸慢40 names the tempo to reach
```

A new section starts again at the tempo of the piece. `漸慢` runs to the end of its section.

## Free rhythm

With `速 60` a beat is a second, so lengths are exact times: `-*0.35 散三*1.42 大9勾三*0.6`. `qin reverse` writes scores this way.

## The top of the file

| Header | Example |
|---|---|
| `曲名` `作者` | `曲名 秋江` |
| `定弦` | `定弦 蕤賓`, or seven notes: `定弦 C2 D2 F2 G2 A2 C3 D3`. `G2-8` is a string 8 cents low. Default 正調. Also 慢角 慢宮 淒涼 |
| `主音` | `主音 F`: check that the piece ends on it |
| `變音` | `變音 E Bb`: notes outside the open strings that you mean |
| `拍` `速` | `拍 4`, `速 60` |

## Sections

```
段 起
散一 散三 大9三 -

段 再起 = 起
```

`段 再起 = 起` plays 起 again. `qin play song.qin -s 起` plays one section. `#` starts a comment.

## When something is wrong

```
$ qin check song.qin
song.qin:5:4: error: cannot read 「大九勾三」
  散一 大九勾三
       ^^^^^^^^
  hint: write the 徽 in digits: 大9勾三
```

Every mistake in the file is listed at once. Warnings are about playing and music: a bar with too many beats, a note outside the mode, a left hand that would have to fly.
