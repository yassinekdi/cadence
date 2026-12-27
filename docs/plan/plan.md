# Cadence, voice-to-action (VTA) on Android: main plan

**Goal:** control an Android phone by voice, with actions running *while the user is still talking*, as fast as possible and fully on-device.

**Vision:** the user downloads the app directly from a website and installs it on their phone. Once it is started, they can direct the whole phone by voice alone, with actions streaming as they speak. Everything runs locally. Touch keeps working and always wins (D31).

This file is the high-level plan. Each step gets its own detailed plan when we reach it.

Decisions and open questions are tracked in [decision.md](../decision.md).

## Steps

### 1. Environment, data and metrics

Detailed plan: [step1.md](step1.md).

Define what we are building and how we will judge it.

- For each action in [actions.md](../design/actions.md), define in English and French when to wait, when to act, and what to do when the request is not possible
- Inspect the UI tree of real apps on the Android emulator, with fake data, to find what it misses, and decide whether a light pixel fallback is needed (decided: OCR only, D44). No local vision-model benchmarks
- Set a provisional RAM and latency budget; it is confirmed on the Pixel 6a in step 2
- Define the data format, and how we collect or generate data, in French and English
- Define the metrics and a fixed test set, half French, half English (D46)
- Write a small replay script that feeds test sentences word by word with the saved screen state and the last few actions, so early actions can be measured repeatably

**Done when:** the spec is written, the French and English test set exists, and the replay script runs on it.

### 2. v0: rule-based baseline

Detailed plan: [step2.md](step2.md).

A complete working app, without a trained action model:

`microphone -> streaming speech recognition -> rules -> Android action`

Speech recognition handles English and French. The work goes in this order (D47, D57):

1. Speech speed test on the Pixel 6a, to choose the speech model
2. Small app with three commands, tried on the Pixel 6a
3. French rules, then English rules, written with a practice set and scored on the test set (D55). Then freeze the data format
4. The other actions in the app
5. OCR, used only when the words match nothing in the UI tree (D44)
6. Full test on the Pixel 6a: real speed, memory and microphone quality

The rules are written once, in Kotlin, and the replay script calls them (D56). Daily development uses the emulator.

**Done when:** it runs on the Pixel 6a, the RAM and latency budget is confirmed there, the format is frozen, and we have baseline numbers in English and French.

### 3. v1: supervised fine-tuning

Whether we do this step is decided from v0's score on a second test set, "natural speech", built from real sentences once v0 is used on the phone (D64).

Replace the rules with a small fine-tuned model that decides, as words arrive, whether to wait or act. The rest of the app stays the same.

Before any training, measure the base model with its best prompt on the same test set. This shows what fine-tuning really adds.

**Done when:** it beats both v0 and the untrained base model on the fixed test sets, in both languages, on the phone.

### 4. v2: reinforcement learning

Improve timing (act earlier) and robustness (noise, hesitations, corrections). Choosing and building the training simulator is part of this step.

**Done when:** it beats v1. We only start this step if v1 shows that timing or robustness is still the bottleneck.

## Rules for every step

- From v0 on, measure on the real phone, not only on a computer
- Always compare with the previous version on the same test set
- Python libraries are installed with uv, never with pip directly. Set it up with the first library we need (D53)
- Never run an irreversible action (send, call, pay, delete) without confirmation

## Next

Step 1 is finished. Step 2, following [step2.md](step2.md): the small app is used on the Pixel 6a, French and English rules written. Next: the Lab, a command called `cad` (D84, D85), to measure each change before making it. The quiet recordings of stage 1 are still to do.
