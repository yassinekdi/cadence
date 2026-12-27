# Step 3 plan: v1, speech part

Status: written on 2026-12-27 (D99), waiting for the user's approval. Nothing is approved yet, the free check (stage 1) included: no download, training or paid run starts before the user says yes to it.

**Goal:** a French TinyASR that hears commands and app names better, without getting worse on ordinary French or slower on the Pixel 6a.

## 1. Free check on this computer, before any rental

- Export the published French checkpoint back to INT4 without training it, and compare it with the current model with `cad run`. The scores must be the same. If not, we fix the export before paying for anything
- Known risk: the French file is in format TZF5, while the published exporter writes TZF3 for this type of model. The app reads both, and the difference should only affect German. To be checked

## 2. Recordings: what does what

| Recordings | Use |
|---|---|
| The user's 17 sessions, 20 French sentences noisy and quiet | Measure only: compare versions and choose between them |
| About 30 new sentences from the user, before the full run | Measure only |
| Sessions set aside (4 now) | One final check, scores only. The user labels them with `cad label` (D93) |
| **Speech-MASSIVE** French, validation part: real people giving commands, 2,033 clips, 2.2 h | Measure only. Its licence is non-commercial (CC BY-NC-SA): never in training, never in git |
| **FLEURS** French (CC BY 4.0) | Checks that ordinary French does not get worse |
| About 100 clips of real voices saying app names, from YODAS videos kept out of training | Measure only. The user decides on the doubtful ones |
| The 120 generated recordings | Not used to judge: training has the same kind of voices |

Once these sets are ready, measure today's model on them: these are the scores to beat.

Expected actions for open recordings: what the Kotlin rules do on the true text (`eval/rules.py`). This measures speech alone.

## 3. Training data

| Source | What it brings | Trial | Full run |
|---|---|---|---|
| [YODAS v3](https://huggingface.co/datasets/espnet/yodas3.1): YouTube audio under Creative Commons, with transcripts. French: 233 files, 1,984 GB, roughly 36,000 h (estimate) | Ordinary French, real voices, real noise | 100 h | 500 h |
| Common Voice French (CC0) | Short sentences, many speakers | 30 h | 100 h |
| Generated voices | Commands and app names | 15 h | 60 h |

- **Real voices with app names:** search the YODAS transcripts for "WhatsApp", "Reddit", "ouvre", "envoie un message", and download the files with the most hits
- **Correct texts:** about 95% of YODAS transcripts are automatic. Keep a clip only when GigaAM (MIT, already here, free) hears the same words. Use GigaAM's text, which has the punctuation that the rules need (D77, D82)
- **Command sentences:** every action of [actions.md](../design/actions.md), including those not in the app yet (timer, messages), plus the *train* texts of MASSIVE (CC BY 4.0), never those of the test part
- **App names:** a public list of about 200 popular apps. Not the list from the user's phone, which is private
- **About 20 app names are kept out of the generated voices**, and training clips that contain them are removed. They show whether the model learned to hear names, or only memorized the list
- **Ways of speaking:** hesitations ("euh, ouvre euh Telegram"), commands after other talk ("Il pleut. Ouvre Drive."), two actions in one sentence
- **Must open nothing,** about 25% of the generated sentences: "ouvre la porte", and app names inside ordinary talk ("il m'a écrit sur WhatsApp"). No trap that sounds like a command ("on voit un message"): it would teach the mistake we want to fix
- **Closer to a real phone:** echo of a room, and small changes of speed, on part of the generated voices. No phone-call filter: the app records the full microphone sound
- **Voices:** Piper here, then Qwen3-TTS (Apache 2.0) on the GPU, with invented voices. No real person is cloned. Piper says "WhatsApp" badly, so the user listens to about 60 names before we generate the rest
- No copying of sentences from the test sets. A script removes them without showing the frozen set
- No other YouTube or MP3 audio: rights unclear

## 4. Trial (at most $10)

Start from the French checkpoint (`fr-de`, Zipformer recipe `zipformer_tdt.json`, `--partial-init`, same vocabulary, languages in the order `fr,de`). Its weights come from the INT4 file, so some training-only parts start from zero.

- **Run A:** 70% ordinary French, 30% commands, about 3,000 steps
- **Run B:** the same, with other voices and noise behind the speaker, writing only the main speaker (noise from MUSAN, CC BY 4.0)
- Then average the last checkpoints, do a short training in INT4, export, and `cad run`
- First 100 steps: check speed, memory and the list of loaded weights. Stop if the forecast is over $10

If ordinary French gets worse, the trainer can keep the model close to the original (distillation). The published launcher turns this off, so we would call the trainer directly.

**The trial passes if, against today's model:**

| | Must show |
|---|---|
| Speech-MASSIVE, right words | At least 3 points better |
| "ouvre WhatsApp", "mets un minuteur", "envoie un message", quiet room | At least 2 of 3 right, in most runs |
| FLEURS, right words | At most 1 point lost |
| Phone sessions: commands right, wrong actions | Not worse |
| App names kept out of training | Better than today, on generated voices not used in training |
| Time of the right action, in `cad` | At most 50 ms later |
| On the Pixel 6a | Loads, same memory, at most 0.3 s behind during long talk |

If it fails, we stop, look at why, and the user decides. If the generated voices help but the user's recordings do not improve, the choice is between more real voices from YODAS and a new batch recorded for training, which would need a new decision (D101).

Fallback if the French checkpoint cannot be trained or exported: the icefall French Zipformer. It is slower to write (every 640 ms), so ask before spending anything on it.

## 5. Full run

The better of A and B, with the full data and 10,000 to 15,000 steps.

| | Now | Target |
|---|---|---|
| Phone sessions, commands right | 81% | 85%, aim 88% |
| Sessions set aside, commands right (scores only) | once labelled | 85%, and better than today |
| Wrong actions, of those that ran | about 5% | 5% at most |
| French right words, quiet / noisy | 89% / 80% | 93% / 85% |
| FLEURS, right words | measured in stage 2 | At most 0.5 point lost |
| Time of the right action | | At most 50 ms later |

The sessions have only 53 commands: 4 points is 2 commands, about the gap between two runs. A gain must therefore also show on Speech-MASSIVE. The right-word targets are proposals, to adjust after the trial. FLEURS is compared with our own measurement, not with the published 8.8% of errors, which is for a second pass and not live.

## 6. Cost

[RunPod](https://www.runpod.io/pricing), page dated 15 December 2026: RTX 4090 at $0.89/h, disk at about $0.10 per GB per month. Check again on the day.

| | GPU time (estimate) | Price |
|---|---|---|
| Trial: setup, voices, runs A and B, INT4 | 6 to 10 h | $5 to $9 |
| Full run: voices, training, INT4 | 15 to 25 h | $13 to $22 |
| Disk | | $5 to $10 |
| One retry, if needed | | What is left of the $50 |

Basis: a [published run](https://arxiv.org/pdf/2310.11230) of a similar size processes about 600 h of sound per hour on an older V100 GPU. The trial replaces this estimate with a measured speed. Data is prepared on this computer, for free (228 GB of disk left), so the GPU never waits. The machine is deleted after each run, once the checkpoints are copied and checked.

## 7. Back to the phone

- `cad/speech.py`: a version file can name its model file. Today the name is fixed in `TinyASR.FILES`
- New `versions/fr-trial-a.toml`, `fr-trial-b.toml`, then `fr-tuned.toml`, and the new test sets in `SETS` (`cad/store.py`)
- `app/phone/build.gradle.kts` takes the new file. Same size and structure, so the speed should not change
- On the Pixel 6a: at most 0.3 s behind during long talk, as today, and memory unchanged
- The current model is kept, to go back at any time
- Licences: TinyASR weights are GPL-3.0, fine for an open source app (D61). Credit YODAS, MASSIVE and MUSAN

## 8. Reinforcement learning and one model for both languages

- **RL:** first for deciding when to act (v2). On speech, looked at only after the full run, if commands are still misheard
- **French and English in one model:** possible in principle (`en-es-it-pt` does it), but with another vocabulary. Looked at after the French result

## 9. What the user does

1. Before the trial: read a short list of sentence models, listen to about 60 generated app names, and decide on doubtful test clips
2. Create the RunPod account and add $10. The agent never handles payment
3. Say yes to the trial, then separately to the full run
4. Before the full run: record about 30 sentences, and label the 4 sessions set aside
5. Plug in the Pixel after the trial, and try the new model after the full run

## Order

**user's yes** → 1 → **user's yes** → 2 → 3 (trial part) → **user's yes** → 4 → **user's yes** → 3 (full part) → 5 → 7

**Done when:** the new model reaches the targets in `cad` and on the Pixel 6a, or we know why it cannot.

## Not verified yet

- Hours of French in YODAS (estimated from file sizes), and how many clips pass the GigaAM check
- How to download Common Voice today (possibly a free Mozilla account)
- Quality and speed of Qwen3-TTS in French on short commands
- Training speed on an RTX 4090
- Source and licence of the room echoes
