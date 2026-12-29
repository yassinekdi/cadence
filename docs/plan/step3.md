# Step 3 plan: v1, speech part

Status: written on 2026-12-27 (D99), reviewed with the user the same day (D104 to D107). The free check (stage 1) is done and passed. Nothing else is started: no download, training or paid run starts before the user says yes to it.

**Goal:** a French TinyASR that hears commands and app names better, without getting worse on ordinary French or slower on the Pixel 6a.

## Where things are (D104)

| Where | What |
|---|---|
| The user's computer | The user's recordings (never copied elsewhere), the small test sets, `cad`, the models for the phone, the list of clips used, the best checkpoints |
| Data server | Data only: downloads, sorting, prepared data, statistics. No training, no checkpoints |
| Rented GPU | Qwen voices, training, checkpoints, and a temporary copy of the prepared data. Deleted after each run |

- **Data server:** `maystro`, the user's own (D108): 4 cores, 89 GB free, 3.6 GB of memory available, no swap. No paid storage volume
- Everything we add stays in one new folder, `/root/cadence`, so that it can be removed in one go. Nothing outside it is deleted or changed, and no general Docker cleanup is run. Only files we downloaded there ourselves are deleted
- The processing runs in a container with the 4 cores and 3 GB of memory, and stops if less than 20 GB of disk are free. The user allows up to 7 GB, but Maystro uses 4 of the 7.6 GB: more would mean pausing it, which is not needed so far
- **It runs without us (D115):** `docker run -d --restart unless-stopped`, low priority, log and progress written in `/root/cadence`. It restarts alone after an error or a reboot of the server, where it stopped. Once finished, the container only sleeps. Tested during the first hour of data by closing the SSH connection, then by stopping our container
- **Second server:** `nutristory` prepares the ordinary English, in parallel (D121), with the same rules and limits as `maystro` (D122). `maystro` does the French alone (D120). Two servers can also share the same work (D116): `--part 1/2` and `--part 2/2`, then `cad data` merges both lists
- The data is processed in small parts (files of YODAS v3 are about 8.5 GB): keep the good clips in FLAC, delete the original, go on. About 10 GB for the trial and 40 GB for the full run (estimate)
- The data server sends the data to the GPU, which never gets a key to the server. The best checkpoints are copied to the user's computer and checked before the GPU machine is deleted

## 1. Free check, before any rental

**Done on 2026-12-27, passed.** In a temporary folder of the user's computer (`/tmp/cadence-export`, 1.5 GB, deleted after), with PyTorch without GPU. This did not choose between two formats: training is always in FP32, with a short training in INT4 at the end.

- **Content:** the published French checkpoint, exported to INT4 without training, gives the same settings, tokens and 794 tensors as the app's file. One tensor differs by 0.00003%
- **Listening:** the 80 plays of the noisy and quiet French recordings are identical, word by word. On the 17 training sessions, some texts differ, but the app's file differs from itself as much: 9 or 10 sessions of 17 are fully identical between two plays, against 11 for the export. Commands right in two plays: 79% and 81%, for both
- **TinyASR reads the real clock** (`session.rs`), so long sessions vary with the load of the computer. `cad` keeps what was heard as if it were always the same (`cache()` in `cad/lab.py`): differences of 1 or 2 commands on sessions prove nothing
- **To fix in the published scripts, before training:**
  - `export_tzf.py` uses `os` without importing it: the exporter does not start
  - `export_tzf2.py` wants the model settings inside the checkpoint: take them from `config.json`
  - The tokenizer folder `tok_fr_from_frde` must be called `fr`
  - `V5_LANGS=fr,de`, and `V5_OWN_PIECES=fr,de` as `run.py` does. French sentences are then split into French pieces only. Without it, the splitting crashes
  - The exporter writes TZF3 instead of TZF5 (`first_block_all` = 0). French is the same; two lines are enough to write TZF5
- **Not checked:** the training itself, and the INT4 training (`run.py --qat`, then `support/export_tzf2.py`; `qat_and_export.sh` is for Zapformer)
- The corrected scripts are in `~/cadence-models/training/export-check/`

## 2. Recordings: what does what

| Recordings | Use |
|---|---|
| The user's 17 sessions, 20 French sentences noisy and quiet | Measure only: compare versions and choose between them |
| About 30 new sentences from the user, before the full run | Measure only |
| Sessions set aside (4 now) | One final check, scores only. The user labels them with `cad label` (D93) |
| **Speech-MASSIVE** French, validation part: real people giving commands, 2,033 clips, 2.2 h | Measure only. Its licence is non-commercial (CC BY-NC-SA): never in training, never in git. Split in two (D125): `massive-dev` to choose checkpoints, `massive-final` for the final score |
| **FLEURS** French (CC BY 4.0) | Checks that ordinary French does not get worse: `fleurs-dev` to choose versions, `fleurs-final` for the final score (D125) |
| **`youtube-dev`**: 349 fast, noisy or normal clips from 60 YouTube videos (D134) | Measure only, to score speed and noise. The videos are in `~/cadence-models/training/heldout-videos.txt` and must never enter training |
| About 100 clips of real voices saying app names, from YODAS videos kept out of training | Measure only. The user decides on the doubtful ones |
| The 120 generated recordings | Not used to judge: training has the same kind of voices |

**Scores to beat (2026-12-28, today's model, numbers compared in letters, D126):**

| Set | Clips | Right words |
|---|---|---|
| `massive-dev` | 1,021 | 90.0% |
| `massive-final` | 1,010 | 89.8% |
| `fleurs-dev` | 289 | 92.8% |
| `fleurs-final` | 676 | 92.1% |

- **Words seen or never seen in training (D132),** today's model, against the French data of 2026-12-29 (36.9 h). `fleurs-dev`: 95% of the words seen, 71% of the 585 never seen. `massive-dev`: 93%, and 48% of the 474 never seen. That 48% is too low to be true: about a third of the misses are the word "olly" and ways of writing ("l' alarme" with a space, "plait"). Compare versions with each other, not seen with never seen: the new words are often names, harder for any model
- **Right words by category (D132),** today's model, `massive-dev`: noisy, medium and quiet 90% each, under 3 s 87%, 3 to 10 s 91%, slow 88%, normal 90%. `fleurs-dev`: 3 to 10 s 94%, over 10 s 92%, normal 93%
- **What these two sets cannot tell:** fast speech (33 words in `fleurs-dev`, 50 in `massive-dev`), and noise in `fleurs-dev` (71 words). `youtube-dev` is for this (D134)
- **`youtube-dev`,** made by `eval/speech/fast_noisy.py`: today's model has 95%. Fast 94%, normal 95%; noisy 94%, quiet 95%; under 3 s 94%. Speed and this kind of noise cost it little. The set is easier than real life: clips where all the models differ are left out. The user's own noise costs much more (80% against 89% in a quiet room, on 97 words)
  - Checked by the user on 2026-12-29: of 25 clips, 24 texts are right (14 of the 15 most doubtful, all 10 taken at random), without counting hesitations and repeated words. The wrong one is removed: 349 clips, and today's model keeps the same scores
  - Its videos were 0.95 h of the 36.9 h kept. `cad data` leaves them out; **the script that prepares the training mix must do it too**
- The words come from the YODAS lists only. When Common Voice and the generated sentences are ready, add them to `vocabulary` in `cad/data.py`, then measure today's model again
- Two plays of each clip differ by at most 0.25 point, so 2 plays are enough here
- Speech-MASSIVE has only 1 command per half that today's app knows: it measures right words, not commands
- The sets are made by `eval/speech/open_sets.py` in `~/cadence-models/audio-<set>`
- **Real voices saying app names (2026-12-28, D129):** made by `eval/speech/real_names.py` in `~/cadence-models/audio-names`. 41 of the 233 text files of YODAS v3 have 180 of the 249 names. 200 sentences were fetched, one per video. Cohere and GigaAM listened to them, not TinyASR, which is the one measured: both hear the name in 74%
  - 166 are kept: 96 apps, 22 clips with 6 of the 20 names kept out of training. The user decided on the 12 doubtful ones with `cad hear`, 6 are kept
  - **Score to beat:** `cad run v0 --on names --runs 2`: today's model hears 86% of the names (86 and 87%), 77% for the 6 names kept out of training (22 clips only). Only the name counts, in any spelling. Nearly all misses sound close: "des quatre longs" for Decathlon, "Hubert" for Uber, "SounCloud"
  - Nothing to remove from the French training data: its authors say that YODAS v3 has no video of the older versions, where YODAS-Granary comes from. Its video names are coded, so we cannot check it ourselves
  - Mostly people talking about apps, and 22% said like a command. Subtitles by a machine found the names, so names that machines hear badly are missing: the set is probably a bit easy

Expected actions for open recordings: what the Kotlin rules do on the true text (`eval/rules.py`). This measures speech alone.

## 3. Training data

| Source | What it brings | Trial | Full run |
|---|---|---|---|
| [YODAS-Granary](https://huggingface.co/datasets/espnet/yodas-granary) French (CC BY 3.0, D110): YouTube audio, already cleaned, texts by Whisper. About 4,300 h and 490 GB in the 815 files we use (`ast`), so 0.11 GB per hour (measured on 2 files, the total is an estimate) | Ordinary French, real voices, real noise | 100 h | 500 h |
| [YODAS v3](https://huggingface.co/datasets/espnet/yodas3.1): 233 French files of about 8.5 GB, texts about 95% automatic | Real voices saying app names | A few files | To decide after the trial |
| [Common Voice 28.0 French](https://mozilladatacollective.com/datasets/cmxnx2e4900g107o0qec27lcb) (CC0, 28.6 GB, 1,113 h validated) | Short sentences, many speakers | None (D142) | 100 h |
| Generated voices | Commands and app names | 19.6 h, made on 2026-12-29: 2 voices per sentence (D141) | 60 h |

- **Real voices with app names:** done for the test set, see section 2. For training, the same script can find more, in other videos
- **Correct texts (D109):** the texts of both sources were written by machines, and TinyASR would learn their mistakes. Cohere Transcribe 2.0 listens to each clip: same words as the transcript, we keep it. If not, GigaAM listens too and decides, word by word if needed (D118). Otherwise we drop the clip. When Whisper and GigaAM agree against Cohere, its small spoken words are kept, and the clip is dropped if only "ne" differs (D119). The kept text needs punctuation for the rules (D77, D82). Neither model is trained or goes in the app
- **Common Voice (D144):** `training/data/common_voice.py` keeps 100 h on `nutristory`: 77,233 clips, about 9,400 voices, 40 clips per voice at most, each sentence once, confirmed by at least 2 people and rejected by nobody. 14.3 h are under 3 s: there are no more with these rules. **Texts checked on 1,000 random clips (`check_common_voice.py`, 2026-12-29):** Cohere or GigaAM confirms 83%. The agent read the 173 others, without the sound: about 15 (1.5%, so 1 to 2.5%) really have another word, nearly always one small word, and 4 are doubtful. The others are rare names, or words that sound the same ("leur genou", "leurs genoux"). So the texts stay as they are: under the limit of about 2% agreed with the user, but close to it. About 1% also have a spelling mistake ("trés"). `list.jsonl` now writes each accent and apostrophe in one way (8,915 texts changed, 848 of them for accents), and `list.original.jsonl` keeps the first version. Before the full run, take out the names kept for tests, as `mix.py` does for the other clips
- **Command sentences:** every action of [actions.md](../design/actions.md), including those not in the app yet (timer, messages), plus the *train* texts of MASSIVE (CC BY 4.0), never those of the test part
- **The sentences are written (2026-12-28), not read by the user yet:** `training/sentences/make_sentences.py`, about 18,000 for the trial, in `~/cadence-models/training/sentences/`. 23 to 26 sentences for each of the 229 apps in training, 25% that open nothing, half of those from MASSIVE. Only the MASSIVE texts that its judges found right, without names or numbers, because they have no capitals and no digits
- **Requests that name no app (D127):** about 6% of the sentences, in 13 goals (closest place, route, taxi, food, music, travel, weather...). Each is saved with its goal, the kind of app and what is looked for. The MASSIVE sentences keep their original label too. For speech, they teach the words. They do not yet show the screens and steps that a model needs to act
- **Copies of the test sets are removed** by the script, without showing them, except commands of 3 words or less: "reviens en arrière" cannot be said otherwise. `labels-test.json` is never opened, so it is not compared
- **App names:** a public list of about 200 popular apps. Not the list from the user's phone, which is private
- **How the voices must say them:** `training/sentences/spoken.txt` gives a French spelling for 145 of the 249 names ("WhatsApp" is read "ouatsappe"). TinyASR still learns the real name. Without it, Piper says "Bluesky" as "blueski", and "Plus" without its "s". The user approved the 59 clips made by `listen_names.py` (2026-12-28, two of the four French voices). The other 86 are checked on Piper's phonemes only
- **With Qwen3-TTS (2026-12-29), most names are read as they are written.** The user found 11 of 12 names right both ways (92%), but not the same ones. So all 145 names were said both ways by 4 voices, and Cohere or GigaAM hear the name in 84% as written, 77% as spelled. Only 12 names are spelled: `training/sentences/spelled.txt`. Neither way is understood for 10 names (Kahoot, Heetch, Tricount...): said in a way that is not sure, or unknown to these models
- **About 20 app names are kept out of the generated voices**, and training clips that contain them are removed. They show whether the model learned to hear names, or only memorized the list. "Carrefour", also an ordinary word, is not one of them (D128)
- **Ways of speaking:** hesitations ("euh, ouvre euh Telegram"), commands after other talk ("Il pleut. Ouvre Drive."), two actions in one sentence
- **Must open nothing,** about 25% of the generated sentences: "ouvre la porte", and app names inside ordinary talk ("il m'a écrit sur WhatsApp"). No trap that sounds like a command ("on voit un message"): it would teach the mistake we want to fix
- **Closer to a real phone:** echo of a room, and small changes of speed, on part of the generated voices. No phone-call filter: the app records the full microphone sound
- **Voices:** Piper on the data server, then Qwen3-TTS (Apache 2.0) on the GPU, with invented voices. No real person is cloned. Piper says "WhatsApp" badly, so the user listens to 24 clips before we generate the rest (D133)
- No copying of sentences from the test sets. A script removes them without showing the frozen set
- No other YouTube or MP3 audio: rights unclear
- **Statistics (D107):** the preparation script writes `dataset_stats.json`, and `cad data` shows it: per source, the hours, length of clips, number of voices, noise level, share of commands, count per action and per app name, and share of clips rejected. The result is kept with a fingerprint of what it comes from (lists, voices, validation words, app names, rules, calculation): `cad data` shows it at once when nothing changed, and calculates again only the language that has something new. The screen shows bars: the limits of D112, what is in the data, and what was lost. `--details` adds the rest
- **Is the data varied? (D112)** Starting limits, adjusted after the first hour. The same numbers are computed on the user's training sessions, on their computer, to compare. Validation scores are split by the same groups. Accents and age are not measured

| Measure | Alert |
|---|---|
| Voices: number of videos, estimated number of voices | The 10 biggest videos are over 5% of the hours |
| Noise (DNSMOS background): noisy under 3, medium, quiet from 3.5 | Under 20% noisy |
| Length: under 3 s, 3 to 10 s, over 10 s | Under 20% under 3 s |
| Speaking speed: slow, normal, fast | One group over 80% |
| Words: different words, share of validation words seen in training | Under 95% seen |
| Clips with hesitations or repeated words | Under 5% |
| Commands: different sentences and voices, per action and per app | Action under 200 sentences, app under 20 |
| Rejected clips, by noise and length | Noisy clips rejected twice as often as quiet ones |

- **The script** is `training/data/prepare.py`, installed on a server by `training/data/server.sh`. `cad data` shows the statistics
- **Tested on the user's computer on 2026-12-27,** on public clips (6 to 8 minutes): at most 1.9 GB of memory, 4 cores. Killed three times, it gives exactly the same list. It stops by itself when the disk is nearly full.
- **GigaAM** runs with `transcribe.cpp` too, in its normal version (`Q8_0`, 0.8 GB) instead of the live one: 0.09 s per second of sound instead of about 0.6. On the user's 40 clips, 80% are kept and 78% of those are fully right, against 70% and 82% with the live version: 1 or 2 sentences of difference in quality, more clips kept
- **Noise** is measured by DNSMOS (background score, 1 to 5). It ranks a quiet clip of the user above a noisy one 96% of the time. Comparing the loudness of speech and silence does not work: other people talking counts as speech
- **1 h sample on `maystro`, 2026-12-27:** 55% of the hours kept (49% of the first file, 61% of the second, so still uncertain by several points). It goes on after SSH closes, and after a stop and restart no clip was lost, changed or repeated (D115). At least 2.2 GB of memory stayed free for the other programs.
- **What the sample contains:** 48% noisy, 34% quiet, about 66 voices in 64 videos, hesitations in 14% of the clips. 59% of the hours in clips over 10 s are dropped, 8% under 3 s. Alerts: 10 biggest videos 38% and validation words 62% (expected on 1 h), clips under 3 s 10% (20% wanted), normal speed 83% (80% at most)
- **Time on `maystro`:** 19 minutes per hour checked, measured on the sample. So about 2.4 days for the 100 h kept of the trial (D120, estimate)
- **Limit of 2 minutes per video:** about 970 h can be checked in all (estimate from 2 files), so about 530 h kept at 55%, just over the 500 h of the full run, and under it at 50%. 3 minutes per video would give a margin: to decide before the full run. 2 is enough for the trial
- **GigaAM decides word by word (D118):** on the same 8 minutes, 50% of the hours are kept instead of 37%, and 65% of the hours in clips over 10 s are still dropped instead of 81%. On the user's 40 clips: 88% kept instead of 80%, 80% of them fully right instead of 78%. The texts are compared without punctuation, apostrophes, "euh" and groups of 1 to 3 words said twice. The clips to listen to after the sample include some of these
- **English (D121):** `prepare.py run <name> --lang en`, from `en000` and `en100` (999 files, 588 GB, only `asr_only`). French stays the default. A work keeps its language, and `cad data` shows each language apart. Texts are compared with short forms in full ("don't"), numbers in letters and one spelling ("organise"). No list of small spoken words: in English, Whisper and GigaAM are right more often than Cohere when they agree against it (D123)
- **English tested on the user's computer on 2026-12-28:** on the user's 20 clips (10 sentences, noisy and quiet), 90% are kept and 94% of those are fully right; Cohere alone has 75% fully right. On 30 minutes of public sound, 66% of the hours are kept (52% in clips over 10 s). Small samples: a first idea only
- **1 h English sample on `nutristory`, 2026-12-28:** 68% of the hours kept (57% in clips over 10 s), 15 minutes per hour checked, at least 5.4 GB of memory left free. 30% noisy, 8% under 3 s (20% wanted). The processor is the limit, not the memory
- **100 h of English kept (D124):** done on 2026-12-29, in 33 hours on `nutristory` without an error or a restart (name of the work: `english`, 6.4 GB). 73% of the 137 h checked are kept (64% in clips over 10 s): 54,571 clips, about 5,250 voices, 38% noisy, hesitations in 13%. Alerts: clips under 3 s 9% (20% wanted), normal speed 84% (80% at most), validation words just under 95%. The sound stays on `nutristory`, the lists and voices are also in `~/cadence-models/training/data/english/`
- **English waits (D131):** the data stays as it is until the French steps are finished. If English is trained then, the suggestion is the same mix as in French: Common Voice in English, and generated commands
- **Short clips:** by number, they are 37% of the English clips and 35% of the French sample, but about 10% of the hours. Common Voice and the generated commands should bring more: check with `cad data` that the full French mix reaches 20% of the hours before renting a GPU
- **Actions and app names** are counted on the user's computer by `cad data`, not on the server: no Java needed there

## 4. Trial (at most $15, D139)

How a run works, what is watched and what is done about each problem: [training.md](../design/training.md). Settings: `training/runs/fr-trial.toml`. Follow it with `cad train`.

Start from the French checkpoint (`fr-de`, Zipformer recipe `zipformer_tdt.json`, `--partial-init`, same vocabulary, languages in the order `fr,de`). Its weights come from the INT4 file, so some training-only parts start from zero.

- **`fr-trial-plain`** (D136): 70% ordinary French, 30% generated sentences (D105), in hours, 3,000 steps. The trainer draws clips and not hours, so `mix.py` corrects the share
- **`fr-trial-noise`** (D136): the same clips, with other voices and noise behind the speaker, writing only the main speaker (noise from MUSAN, CC BY 4.0)
- Then, inside each run, compare its last checkpoint, the average of the last 3 and of the last 5, and keep the best (the two runs are never mixed), do a short training in INT4, export, and `cad run`
- First 100 steps: check speed, memory and the list of loaded weights. Stop if the forecast is over the budget
- **Every 500 steps:** error on training data and on data never trained on, right words on FLEURS and on the first half of Speech-MASSIVE, app names kept out of training. Stop if the training error falls while the other rises (overfitting), or if FLEURS drops
- **Scores by category (D132):** right words by speaking speed, noise and length, with the groups of D112, and by words seen or never seen in training. The mix of the full run is adjusted from them, on the `dev` sets only. `cad run` shows them all, except on the `final` sets
- After export, `cad` also shows recall (commands right), precision (100% minus wrong actions) and F1, for all commands and for app names alone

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

The better of `fr-trial-plain` and `fr-trial-noise`, with the full data and 10,000 to 15,000 steps.

| | Now | Target |
|---|---|---|
| Phone sessions, commands right | 81% | Minimum 85%, goal 95% (D106) |
| Sessions set aside, commands right (scores only) | once labelled | Minimum 85% and better than today, goal 95% (D106) |
| Wrong actions, of those that ran | about 5% | 5% at most |
| French right words, quiet / noisy | 89% / 80% | 93% / 85% |
| FLEURS, right words | 92.8% (`dev`), 92.1% (`final`) | At most 0.5 point lost |
| Time of the right action | | At most 50 ms later |

The minimum decides if we keep the model. Missing the goal is not a failure, and we do not spend more just to reach it. With perfect text, today's rules get 98% of the commands of the training sessions (each command alone, 2026-12-27): nearly all that is missing comes from speech, including the people talking nearby, which training may not solve.

The sessions have only 53 commands: 4 points is 2 commands, about the gap between two runs. A gain must therefore also show on Speech-MASSIVE. The right-word targets are proposals, to adjust after the trial. FLEURS is compared with our own measurement, not with the published 8.8% of errors, which is for a second pass and not live.

## 6. Cost

[RunPod](https://www.runpod.io/pricing), page dated 15 December 2026: RTX 4090 at $0.89/h, disk at about $0.10 per GB per month. Check again on the day.

| | GPU time (estimate) | Price |
|---|---|---|
| Trial: setup, voices, both runs, INT4 | 6 to 10 h | $5 to $9, $15 at most |
| Full run: voices, training, INT4 | 15 to 25 h | $13 to $22 |
| Disk | | $5 to $10 |
| One retry, if needed | | What is left of the $50 |

Basis: a [published run](https://arxiv.org/pdf/2310.11230) of a similar size processes about 600 h of sound per hour on an older V100 GPU. The trial replaces this estimate with a measured speed. Data is prepared before the GPU is rented, so it never waits. With the user's server, the disk line falls to the temporary disk of the GPU machine. The machine is deleted after each run, once the checkpoints are copied and checked.

## 7. Back to the phone

- `cad/speech.py`: a version file can name its model file. Today the name is fixed in `TinyASR.FILES`
- New `versions/fr-trial-plain.toml`, `fr-trial-noise.toml`, then `fr-tuned.toml`, and the new test sets in `SETS` (`cad/store.py`)
- `app/phone/build.gradle.kts` takes the new file. Same size and structure, so the speed should not change
- On the Pixel 6a: at most 0.3 s behind during long talk, as today, and memory unchanged
- The current model is kept, to go back at any time
- Licences: TinyASR weights are GPL-3.0, fine for an open source app (D61). Credit YODAS, MASSIVE and MUSAN

## 8. Reinforcement learning and one model for both languages

- **RL:** first for deciding when to act (v2). On speech, looked at only after the full run, if commands are still misheard
- **French and English in one model:** possible in principle (`en-es-it-pt` does it), but with another vocabulary. Looked at after the French result

## 9. What the user does

1. Before the trial: read a short list of sentence models, listen to under 30 generated clips with `cad hear` (D133)
2. Create the RunPod account and add the money: done, $20 loaded on 2026-12-29. The trial stops at $5 left, unless the money is enough to finish what runs (D146). The agent never handles payment
3. Say yes to the trial, then separately to the full run
4. Before the full run: record about 30 sentences, and label the 4 sessions set aside
5. Plug in the Pixel after the trial, and try the new model after the full run

## Order

**user's yes** → 1 → **user's yes** → 2 → 3 (trial part) → **user's yes** → 4 → **user's yes** → 3 (full part) → 5 → 7

**Done when:** the new model reaches the targets in `cad` and on the Pixel 6a, or we know why it cannot.

## Not verified yet

- Hours of French in YODAS (estimated from file sizes), and how many clips pass the GigaAM check
- Quality and speed of Qwen3-TTS in French on short commands
- Training speed on an RTX 4090
- Source and licence of the room echoes
