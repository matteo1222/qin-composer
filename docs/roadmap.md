# Roadmap: an AI that composes for the qin

The instrument and the notation are here. What is missing is a composer.

1. **Write, check, listen, rewrite.** A language model writes `.qin` text. `qin check` and `qin verify` answer in a form it can act on. This works today with any good model, and it makes the first corpus of original pieces.
2. **Taste.** Render pairs of drafts and let a listener choose. A small model learns to predict the choice from the timeline: phrasing, breath, where the loud notes fall, how long a sound is left to die.
3. **Training.** Fine-tune an open model on public-domain 減字譜 and on the drafts that listeners chose. Then reinforce it with the checks as hard limits and the taste model as the reward.
4. **Speed.** Training wants thousands of pieces an hour. One core now renders 5 to 10 seconds of music a second, about 40 times as much as the first version. The next step is to compute freely ringing strings directly and to simulate only the 30 ms in which a nail touches one.

What not to do: train on recordings or modern realisations whose rights are not ours, or trust a score that no listener has confirmed.
