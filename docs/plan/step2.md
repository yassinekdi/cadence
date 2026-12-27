# Step 2 plan: v0, rule-based

Status: approved on 2026-12-26.

**Goal:** a complete app on the Pixel 6a that acts while the user talks, with hand-written rules, and baseline numbers that v1 will have to beat.

`microphone -> speech detection -> streaming speech recognition -> rules -> Android action`

**Out of scope:** model training, the guided setup (D34), distribution outside our own phone.

The emulator is used for daily development. The Pixel 6a is used in stages 1, 2, 4 and 7 (D57).

## 1. Speech speed test (Pixel 6a)

Choose the speech recognition, before building on it.

- Generate voices on the computer with a free text-to-speech tool: French and English commands, several voices (D58)
- Run the three models below on the computer, playing the generated voices at normal speed (D59). Reject those with poor French or words that come out too late
- Run TinyASR and GigaAM on the phone in a bare test app, checked on the emulator first, for real speed and memory (D60). Nemotron is dropped
- Measure for each: delay between the end of a word and its text, how often a word changes afterwards, command words and names understood correctly, language recognized correctly, memory
- Then record the user's voice, for the best one or two models only: about 20 French and 10 English commands, including hesitations and one or two sentences that are not commands. All audio stays out of git (D36)
- Compare the pause detection of the speech tool with Silero, a tiny model that only detects speech or silence. Add Silero only if it does better

| | [Nemotron 3.5 streaming 0.6B](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b) | [GigaAM Multilingual v2](https://huggingface.co/ai-sage/GigaAM-Multilingual-v2) | [TinyASR](https://huggingface.co/TelegramMessenger/TinyASR) |
|---|---|---|---|
| Languages | One model, detects the language | One model, detects the language | Two models (`fr-de`, `en-ru-uk`) |
| Delay setting to test | 80 and 160 ms | 160 and 320 ms | 320 ms or more |
| Memory (estimates, not on a Pixel 6a) | 750 MB to 1 GB | About 650 MB | About 95 MB for both |
| French words wrong (published) | 10.6% at 160 ms | 7.1% at 640 ms, unknown at 160 ms | 8.8% after a second pass, live unknown |
| License | OpenMDW-1.1 | MIT | GPL-3.0: the app's source must be published if we distribute it. Fine, Cadence will be open source (D61) |
| Android | sherpa-onnx | ONNX Runtime, connection to write | C library, connection to write |

**Results on the computer (2026-12-26),** 45 sentences in 2 or 3 generated voices, 120 recordings (scripts in `eval/speech/`):

| | Nemotron, 160 ms | GigaAM, 320 ms | TinyASR |
|---|---|---|---|
| French sentences understood, of 90 (same sound counts, "mets" = "mais") | 58 | 76 | 74 |
| English sentences understood, of 30 | 28 | 29 | 28 |
| French delay after the word, 9 words in 10, without computing time | 585 ms | 778 ms | 294 ms, but wrong guesses in 69 sentences of 90. About 605 ms if we wait for a word to be confirmed, with wrong guesses in 31 |
| Memory of the test program | 976 MB | 609 MB | 146 MB |
| Computing, share of the time with 2 threads of a laptop | 48% | 35% | 16% |

- TinyASR shows words early, but guesses their end: "Appelle Jésus", then "Appelle Julien". GigaAM and Nemotron never took a word back
- Telling Nemotron and GigaAM the language did not help. TinyASR's language detector was right for 119 recordings of 120 after 1 s
- The voices say "WhatsApp" and "vas-y" badly in French, so those sentences say little about the models

**Results on the Pixel 6a (2026-12-26),** 15 of the recordings played at normal speed, 2 threads on the 2 big cores:

| | TinyASR | GigaAM, 320 ms | GigaAM, 160 ms |
|---|---|---|---|
| Delay after the word, computing included: half of the words / 9 in 10 | 248 / 994 ms | 826 / 989 ms | 1928 / 2238 ms |
| Computing, share of the time | 46% | 76% | 166%: falls behind |
| Memory of the test app | 183 MB | 638 MB | 643 MB |

- The delay counts from when the text is right for good. The phone writes the same text as the computer, except one "douze" written "12"
- TinyASR's slowest words are those it corrects later: in one sentence, the first word was right only 1.9 s after it was said

Backup: the French Zipformer (text every 640 ms) with a small English model, both in sherpa-onnx.

Rejected: Kyutai 1B (500 ms delay built in), Whistle (20 to 24% of French words wrong), Kroko (text every 1.28 s), Vosk small (24% of French words wrong), Picovoice Cheetah (paid, needs internet), Moonshine (no French), Voxtral 4B (too big).

**Needs:** the user, to plug the phone in, then for the recordings.

**Done when:** the speech model is chosen (TinyASR, D65) and confirmed with the user's voice, and the speed and memory targets (D45) are confirmed or changed with the user.

## 2. Small app with three commands (Pixel 6a)

The whole chain, as thin as possible: "ouvre [app]", "retour", "accueil", plus "stop".

- Kotlin app: accessibility service, bubble (D25), glow while listening, the plain permissions screen (D34)
- The rules in their own Kotlin module, with nothing Android-specific in it (D56)
- They receive all the words heard so far each time, so a word corrected by speech recognition is simply read again. If the action already ran, it is replaced (D20, D70)
- The words are cleared after the silence (D73), and the first language that triggers an action keeps the sentence (D72, until D95)
- Each action logs its times (word spoken, word recognized, decision, action), to measure the 300 ms target

Built on the emulator, then tried by the user on the phone.

**Built (2026-12-26),** in `app/phone/`, checked on the emulator with generated voices (`scripts/app.sh`):

- The bubble, the glow and the microphone work above other apps with two permissions only: microphone and accessibility
- Both languages at once (D72): on the 120 generated recordings and the 30 noisy ones of the user, the wrong language never triggered a command that was not said
- Deciding and acting take a few ms. Nearly all the delay is speech recognition, to be measured on the Pixel 6a
- TinyASR sometimes keeps words open for over 2 s after a silence. If they were misheard, the next command is added to them and lost ("Bill back. Go home."). They are now cleared after 2 s of silence in any case (D73)
- The switch "Help improve Cadence" (D74): one sound file and one text file per listening session, copied with `scripts/app.sh <device> collect`. Nothing is saved while a password field is on screen. Banking apps are not recognized yet: their list comes with stage 5 (D32)

**First test by the user on the Pixel 6a (2026-12-27),** 13 sessions with people talking around:

- Commands said after other talk were ignored, close names were not found, and listening stopped during repeated tries. Fixed in D77 to D79. On the saved texts, every command that ran before still runs, and 9 more do
- The phone fell up to 7.5 s behind during long talk, because the rules read everything again for each app at each word. On the same recording, it is now about 0.4 s late. TinyASR alone still takes 86% of the time during continuous talk, so there is little margin
- From the end of the word to the action, before these fixes: 502 ms for half of the 13 commands with a usable time. The 300 ms target (D45) is not reached

**Second test on the Pixel 6a (2026-12-27):**

- During 32 s of non-stop talk, TinyASR used all the computing time and fell 3.6 s behind. In low CPU mode (D81): 0.3 to 1 s behind, about 65% of the time
- The user's session on that version (44 s): 0.65 s behind at most, but about 2 s from the end of the word to the action for half of the commands, and 1 of 9 under 300 ms. The time of a word is an estimate. Most of the wait seems to be TinyASR writing the right word late. Whether low CPU mode makes it worse is not known
- In talk, TinyASR can stick a command to other people's words ("Non, tu peux ouvre Telegram"): nothing runs

**The three models on the user's 30 noisy recordings, on the computer:** TinyASR and GigaAM both find 113 words of 145, Nemotron 79. Whole sentences right: 13, 17 and 4. GigaAM mostly ignores the people talking behind, TinyASR writes them down. Giving TinyASR the app names did not help.

**The Lab (2026-12-27),** the `cad` command (D85 to D87), in `cad/`. Install it with `uv tool install --editable .`:

- `cad run v0 v0-low-cpu` plays the same recordings to several versions, `cad history` shows the results over time, `cad show v0` draws a version. `cad phone` shows the real sessions (D90), also when the phone is not plugged in. `--on sessions` plays the training sessions of the phone instead of the 30 recordings
- The pause detection moved from the app to `app/rules/`, so that the Lab and the app use the same code
- Each recording is played 4 times, starting a little later each time. Times are those of the recording, without computing time
- The user checked the expected actions of the 30 recordings (D88)
- First `cad phone`, 17 training sessions, with what was really said written down (55 commands, 53 that the app knows). When it happened, 36% of the commands ran. With today's rules on the same texts, 66%, for a target of 85%, and 97% of the actions were right. Even that is too good: the rules were fixed on some of these sessions. An estimate without knowing what was said gave 86%: do not trust it
- On all 20 sessions, 19% of the actions came within 300 ms of the word, for a target of 90%
- GigaAM against TinyASR in French, on the computer. On the 17 training sessions (53 commands, 2 runs), with the app as it is now (D95, D98): 79% of the commands right for TinyASR, 69% for GigaAM, 60% for GigaAM with punctuation. Wrong actions: 5% of those that ran, against 0%. The right action comes 0.15 to 0.2 s later with GigaAM. Computing: 17% of the time against 70%. The rules were fixed on what TinyASR writes in some of these sessions, which favours it. On the 20 noisy French recordings (7 commands, 4 runs), TinyASR in low CPU mode had 100%, GigaAM 75% and 71%
- The 3 test sessions are still to be written down by the user, with `cad label` (D93)
- The app now also saves how long it waited for a silence (`waited_ms`), to separate it from speech. Not on the Pixel yet
- First result, low CPU mode (D81), 30 noisy recordings on the computer: without it, the right action comes about 200 ms earlier, with as many right commands (10 of 11), but computing goes from 13% to 21% of the time. To be confirmed on the Pixel, where the normal mode fell behind during long talk

**One language and noise cleaning (2026-12-27),** on the computer, 29 noisy recordings played 3 times, throwaway scripts using the scoring of the Lab. To be added to `cad` if we keep one:

| | Words right, of 134 | Extra words written | Commands right, of 11 | Action, compared with today | Added computing |
|---|---|---|---|---|---|
| Today: both languages, low CPU mode | 106 to 110 | 66 | 10 | | |
| One language, normal mode | 104 to 108 | 64 | 10 | 183 ms earlier | none: 10% of the time instead of 12% |
| + GTCRN (noise) | 88 to 101 | 62 | 9 | 185 ms earlier | 5% |
| + DPDFNet2 (noise) | 94 to 101 | 44 | 8 | 70 ms earlier | 15% |
| + VoxLock (keeps one voice, needs 3 s of it) | 110 to 112 | 25 | 9 or 10 | 157 ms earlier | 62% with pieces of 160 ms, 249% with 20 ms |

- Extra words: other people's words and misheard ones. Each version was given only the recordings of its language
- Removing noise makes TinyASR worse. Keeping only the user's voice helps, but VoxLock is far too heavy for the Pixel

- Left: the delays and the targets (D45), with stage 4
- Then: sort the saved sentences (Q12) and split them between test and training (D75)

**Done when:** the user has tried it, the delay is measured, and we know how to handle words that change.

## 3. French rules, then English

- Practice set of about 60 French sentences, in the same format as the test set, with different sentences and never the `small_test_only` screens (D41, D55). The user reviews it: [practice-set.md](../design/practice-set.md)
- Connect the replay script to the Kotlin rules in `app/rules/` with a small Python file, `eval/rules.py` (D56), and let it run on the practice set with `--practice` (D62)
- Write the French rules, for every action in [actions.md](../design/actions.md). Fix mistakes on the practice set only
- Run the French half of the test set, scores only (no `-v`, no sentence IDs)
- Same for English, with its own practice sentences. Check that French did not get worse
- Fix the data format if needed, then freeze it (D47)

**Results (2026-12-26),** `eval/replay.py eval/rules.py`, on the test set (designed commands, written text):

| | Precision | Recall | Sent or called without a yes |
|---|---|---|---|
| French | 100% | 100% | 0 |
| English | 100% | 98% | 0 |

- Before the last fix: French 98% and 98%, English 98% and 96%. The score showed that "app not found" was weak, so we added two practice sentences for it
- This shows that the rules follow our design, not real-life quality, which the natural speech test set will measure (D64)
- Left before the end of this stage: freeze the data format (D47)

**Done when:** precision is at least 95%, recall at least 85%, and nothing is sent or called without a yes, in both languages on the test set. The format is frozen.

If a test score is too low, we add new practice sentences for the weak actions (the score shows which) instead of reading the test mistakes.

## 4. Better speech, without training

In this order, each change measured with `cad`, on the computer then on the Pixel (D94):

1. **One language** (D95): the setting, and only that model loaded. Low CPU mode (D81) is removed, because the Pixel keeps up during long talk without it (D98)
2. **Corrections that the user can see** (D96): "J-mail → Gmail". The similarity of D78 also knows that "ai" sounds like "e" in French, so "Jmel" and "jumelle" open Gmail, without a list of special cases. No guessing when "ouvre" itself is misheard: "ou en France ?" would open France identité
3. **Fewer misheard words,** each kept only if it helps: whole phrases given to TinyASR as hints ("ouvre Reddit"), a smaller window listened to again, Android's noise filter, a light check of the owner's voice (Q14)

**Points 1 and 2 are built (2026-12-27),** checked on the emulator, then on the Pixel:

| 30 noisy recordings, 4 runs, on the computer | Both languages, low CPU (before) | One, low CPU | One, normal mode (the app now) |
|---|---|---|---|
| French: commands right, of 7 | 7 | 7 | 7 |
| French: right action, compared with before | | same | 208 ms earlier |
| English: commands right, of 4 | 3 | 2 or 3 | 3 |
| English: right action, compared with before | | same | 150 ms earlier, not in every run |
| Computing, share of the time | 12% | 6% | 10% |

- One language alone only halves the computing. The action comes earlier only without low CPU mode
- The computing figures were measured on a quiet computer. Those of `results/lab.jsonl` are too high for these runs: another test was running. To repeat
- Sessions of the training set, today's rules on the texts of the phone: 37 of 53 commands run instead of 35, and 37 of 39 actions are right. One wrong action opens Gmail twice, the other is "ferme" heard just after a command
- "Ouvre la porte", "ouvre le frigo" and 11 other phrases that are not about an app open nothing
- The practice and test sets did not change: no wrong action

**On the Pixel 6a,** one training session with 32 s of non-stop talk, played from a file:

| | Both languages, low CPU (before) | French, low CPU | French, normal mode, 2 runs (the app now) |
|---|---|---|---|
| At worst, behind the sound | 1.2 s | 0.4 s | 0.3 s |
| More than 300 ms behind | 35% | 13% | 5 to 6% |
| Speech, share of the time | 69% | 33% | 50% |
| Commands right, of 7 | 86% | 86% | 71%: "descends" is missed |

The 17 training sessions on the computer, 3 runs: 80% of the commands in normal mode, 77% in low CPU mode, and the action 148 ms earlier. The target is 85%. "Ouvre Reddit" becomes "ouvre beat" or "ouvre vite" on the Pixel: the verb is now heard, not the name.

**Point 3, tried and not kept (2026-12-27),** on the computer, French, 3 runs. The 17 training sessions (53 commands) and the 20 noisy recordings:

| | Sessions: commands right | Sessions: wrong actions per run | Noisy: wrong actions per run | Action |
|---|---|---|---|---|
| No hint (the app now) | 81% | 1 to 3 | 0 | |
| "ouvre" + each of the 62 apps, strength 0.5 | 82% | 1 to 4 | 0 | 87 ms earlier |
| Strength 1 | 80% | 2 to 4 | 0 | 153 ms earlier |
| Strength 1.5 | 82% | 2 to 4 | 0 to 2 | 181 ms earlier |
| Strength 2.5 | 82% | 6 to 9 | 3 or 4 | 221 ms earlier |
| Names of the apps alone, strength 1.5 | 79% | 6 or 7 | 0 | 83 ms earlier |
| Window of 10 s instead of 20 s, 4 s or 2 s before it | 80% | 1 to 3 | not tried: too short | same |

- **Hints:** "Ouvre Reddit" is heard only at strength 2.5, which also opens Claude, Bouygues or Shazam during ordinary talk. From strength 1.5, BoursoBank is always opened, instead of never. The gains at 0.5 are within the difference between two runs
- **Smaller window:** computing goes from 27% to 25 or 26%, for no gain. One language already solved the delay in long talk
- Left to try: Android's noise filter and the check of the owner's voice

**The same 30 sentences in a quiet room (2026-12-27),** `cad run --on quiet`, the app now, 3 runs. Noisy: 4 runs. Few commands (7 and 4), so the right words say more:

| | French, noisy | French, quiet | English, noisy | English, quiet |
|---|---|---|---|---|
| Right words | 80% | 89% | 79% | 81% |
| Right commands (of 7 and 4) | 100% | 86% | 75% | 100% |
| Wrong actions, of those that ran | 0% | 0% | 0% | 0% |

- Noise costs about 9 points of right words in French. The rest is not noise: in a quiet room, the same phrases are misheard in every run. "Ouvre WhatsApp" becomes "ouvre à ta", "mets un minuteur" becomes "mes amis uniteurs", "envoie un message" becomes "on voit un message". The last two are for actions that the app does not have yet
- Low CPU mode: as many right words and commands, right words 165 ms later in French. D98 holds
- Hints on these recordings: "ouvre WhatsApp" works only at strength 2.5, in 2 runs of 3, with 5 to 8 wrong actions per run. Same conclusion as above

**Done when:** each change is measured and kept or removed, and we know whether v1 has to start with fine-tuning (D97).

## 5. The other actions in the app

In this order, each tried on the emulator before the next:

1. Scroll, tap, volume, flashlight
2. Type, search, timer
3. Undo and corrections (D20)
4. Call and SMS, with confirmation (D29, D30)
5. Messages when something is not possible, two actions in one sentence (D22), touch wins (D31), limits on sensitive screens (D32)

The replay cannot test sensitive screens, so they are checked by hand.

**Done when:** every action in [actions.md](../design/actions.md) works on both emulators, in both languages.

## 6. OCR

Read the text in the screen image, only when the words match nothing in the UI tree (D44).

**Done when:** the two `needs_ocr` test sentences work, and normal commands are not slower.

## 7. Full test (Pixel 6a)

- The user talks to the app in real use, in French then English
- Measure delay, memory, and mistakes with a real microphone
- Save the baseline numbers in `results/`, after settling how a result records what produced it (Q9)

**Done when:** the targets are checked on the phone, and the baseline numbers for v1 are saved.

## Order

1 to 7, one after the other. Only the practice set and the French rules (stage 3) can start earlier, while waiting for the phone.
