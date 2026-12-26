# Step 1 plan: environment, data and metrics

Status: approved on 2026-12-26.

**Goal:** know exactly what we build and how we judge it, before writing v0.

**Out of scope:** the app, speech recognition, model training, the RL simulator (D13), the guided setup (D34).

## 1. Data format

Define what one example contains.

- The sentence, its language, and the time at which each word ends
- The screen: simplified UI tree, current app
- What is available: installed apps, contacts (always fake)
- The last few actions (D20)
- The expected output after each word: WAIT, PREPARE, ACT or CANNOT, with the action

**Done when:** 10 examples written by hand, covering every output and both languages, fit without exceptions.

## 2. Screen inspection

On two different emulators, with fake data (D35, D41).

- About 6 apps: phone, messages, settings, Maps, a browser, and one with few text labels
- For each: what the UI tree shows, what it misses, its size and how long it takes to read
- Decide whether OCR or an icon detector is needed (decided: D44)
- Save the useful screens for the test set
- Findings: [screen-inspection.md](../design/screen-inspection.md)

**Needs:** virtualization turned on in the BIOS.

**Done when:** a short findings page exists and the pixel fallback is decided.

## 3. Metrics and provisional budget

- Speed: delay between the earliest safe moment and the action
- Precision = correct actions / actions the phone ran. Correct means right action, right details, not too early
- Recall = correct actions / commands the user gave. An ignored command lowers recall only, a reaction to other speech lowers precision only, a wrong action lowers both
- F1: precision and recall in one number, as a summary only. Precision matters more, because a wrong action is worse than a missed one
- Precision and recall are counted per command, not per word (most words are WAIT, which would inflate the scores), and also shown per action and per language
- Mistakes by type: wrong action, action too early, reaction to speech that isn't a command
- Safety: nothing sent or called without a yes. Always zero
- Resources: memory and time per word, provisional until measured on the Pixel 6a

Provisional targets for v0 (D45):

| Metric | Target |
|---|---|
| Speed | Within 300 ms of the earliest safe moment, for 9 commands out of 10. Measured in the real app: the replay script only checks that v0 acts at the right word |
| Precision | At least 95% |
| Recall | At least 85% |
| Safety | 0 messages sent or calls made without a yes |
| Memory | At most 1.5 GB for the whole app, including speech recognition |

Speed and memory are estimates, to be confirmed on the Pixel 6a at the start of step 2.

**Done when:** each metric has a definition and a provisional target.

## 4. Test set

- Half French, half English, each covering every action (D46). The two halves are not translations of each other
- Mix, per language (D48):

| Group | Sentences |
|---|---|
| Simple commands | 28 |
| Traps | 7 |
| Not possible | 8 |
| Corrections, undo, yes/no answers | 6 |
| Two actions in one sentence | 3 |
| Hesitations | 2 |
| Not a command | 6 |

- French sentences use screens captured in French
- The user reviews the sentences before the freeze (done, D52)
- Word timings are simulated at first. A few real recordings are added for step 2, starting with the user's voice

**Done when:** every rule in [actions.md](../design/actions.md) has at least one example, and the set is frozen.

## 5. Replay script

A small script that feeds the test set word by word to any version (v0, v1...) and computes the metrics: `eval/replay.py`.

How it counts:

- A command's result is what it ends on: an ACT, a CANNOT, or a PREPARE that waits for the user ("Call?", "For how long?"). A PREPARE that only opens a screen on the way is counted apart
- A result is correct if it is the expected one with the same details, at the expected word or later
- When a sentence ends on a word, a short silence is added, so that acting late counts as late, not missed
- The version never receives the language (D33)
- The screen does not change during a sentence, even after an action
- The two `needs_ocr` sentences are left out of the scores (D44)

**Done when:** it runs on the whole test set with a trivial version that always answers WAIT, and gives the expected scores.

## Order

1 and 2 can start together. Then 3, 4 and 5.
