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

A complete working app, without a trained action model:

`microphone -> streaming speech recognition -> rules -> Android action`

Speech recognition handles English and French. The work goes in this order (D47):

1. French rules, measured on the French half of the test set
2. English rules, measured on the English half
3. Fix the data format if v0 shows problems, then freeze it
4. OCR, used only when the words match nothing in the UI tree (D44)

Before choosing the speech model, we run a short speed test on the Pixel 6a (D35). Development then uses the emulator. Once v0 works there, it moves to the Pixel 6a, where we measure real speed, memory and microphone quality.

**Done when:** it runs on the Pixel 6a, the RAM and latency budget is confirmed there, the format is frozen, and we have baseline numbers in English and French.

### 3. v1: supervised fine-tuning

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

Step 1, following [step1.md](step1.md): data format and screen inspection first.
