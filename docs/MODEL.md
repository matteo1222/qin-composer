# The composing model

## Data

`tools/csmt2qin.py` turns the CSMT Guqin-Dataset (pitch, rhythm, harmonics) into `.qin` scores. Six recent works by named composers are left out, which leaves 65 pieces and 37,806 notes. All 65 pass the checker and 99.5% of the pitches survive; the rest are chord notes no single hand can hold.

The dataset has no fingering. `qin/fingering.py` finds one with a beam search over strings, 徽 positions, left-hand slides and harmonics. On 893 notes with fingering from real tablature, with weights fitted on the other pieces each time, it picks the same string 70% of the time (an "open string first" rule: 55%). Slides are its weak spot (F1 0.42). So the fingering in the corpus is playable and plausible, not the historical one.

`tools/retune.py` moves each piece to the other tunings and works the fingering out again: 65 pieces become 415. Without this the model learned the strings of the common tuning and got rare tunings confidently wrong.

## Model

A 0.8M-parameter transformer (`qin/model.py`). A note is two tokens: the pitch counted from *do*, then how and on which string. While sampling, `Rules` only allows moves that strings and one left hand can make, so every draft is playable by construction. Loudness, rubato and tempo are rules (`qin/score.py`), because the dataset has none of them.

Small models forget their themes. In a plan, `last_n@1` opens the last section with the first bars of section 1.

## Results

Nats per token on 8 held-out pieces (lower is better):

| | |
|---|---|
| 4-gram | 1.788 |
| transformer, 1,400 steps | 1.092 |
| same, pieces weighted by popularity × liking | 1.099 (no real difference) |

One seed each. The longest run a draft shares with a training piece is 6 notes in 64 drafts; held-out real pieces share up to 10.

## Critic

`tools/fit_critic.py` trains a small classifier to tell real excerpts from 4-gram drafts and shuffled pieces. On held-out pieces it ranks the real one above a shuffled one 90% of the time, above a 4-gram draft 68%, above a raw model draft 66%. Its first version gave its best score to one note repeated for ever, so the score is now capped at that of a typical real piece, and leaving the range of real pieces costs.

It measures whether a piece holds together. It does not know what is beautiful: unselected drafts still repeat themes less than real pieces (0.01 against 0.16), and only picking the best of 100 and bringing themes back closes that gap. Beauty has to come from A/B picks, which `tools/learn_taste.py` turns into weights. With an invented listener and 60 picks it guessed 80% of unseen picks.
