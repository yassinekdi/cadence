# Decisions

One entry per decision, newest at the bottom. If a decision changes, add a new entry and mark the old one "Replaced by Dn" instead of deleting it.

| ID | Date | Decision | Why | Status |
|---|---|---|---|---|
| D1 | 2026-12-25 | Android first | Starting platform for the project | Active |
| D2 | 2026-12-25 | Distribute by direct download, not the Play Store | Play policy forbids autonomous actions through the accessibility API | Active |
| D3 | 2026-12-25 | 100% local processing | Privacy and speed | Active |
| D4 | 2026-12-25 | Voice to action, no spoken replies | Speed; also mostly avoids the phone hearing itself | Active |
| D5 | 2026-12-25 | Actions run while the user is still talking | Core idea of the product: quick and natural | Active |
| D6 | 2026-12-25 | English and French from the start | Both languages are needed | Replaced by D9 |
| D7 | 2026-12-25 | Pixel 6a as the test phone | Available device | Active |
| D8 | 2026-12-25 | Order: environment/data/metrics, then v0 rules, v1 supervised, v2 RL | Each version is measured against the previous one | Active |
| D9 | 2026-12-25 | Speech recognition in English and French from v0; rules and data in English first, plus about 20 French sentences | Avoids doing the work twice before the format is stable, without freezing a format that breaks in French | Replaced by D46 |
| D10 | 2026-12-25 | UI tree by default, with a light pixel fallback (OCR, small icon detector) only if we find gaps; no local vision model | A vision model plus streaming speech recognition is not realistic on the Pixel 6a (6 GB of RAM) | Replaced by D44 |
| D11 | 2026-12-25 | Target action model size: 270M to 0.6B parameters | Must fit in memory next to speech recognition on the Pixel 6a | Active |
| D12 | 2026-12-25 | v1 must beat both v0 and the untrained base model with its best prompt | Shows what fine-tuning really adds | Active |
| D13 | 2026-12-25 | Replay script in step 1; RL simulator only in step 4 | Early actions must be measurable from the start, but RL may not be needed | Active |
| D14 | 2026-12-25 | French rules, data and test set are added at the end of step 2, once the format is frozen | v1 must be trained and tested on both languages | Replaced by D46 and D47 |
| D15 | 2026-12-25 | First set of actions: the list in [actions.md](design/actions.md) | Mixes instant, screen-dependent and confirmation-required commands, so it tests acting while the user talks | Active |
| D16 | 2026-12-26 | Wait/act rules are defined in English and French from step 1, and cover requests that are not possible (app not installed, contact not found...) | French must be considered from the design, and the system must not act on something that doesn't exist. French code and data still follow D14 | Active |
| D17 | 2026-12-26 | Android emulator first; the Pixel 6a (D7) comes in once v0 works | Enough for the UI tree and development, with fake data instead of private content | Replaced by D35 |
| D18 | 2026-12-26 | The model outputs actions, never free-text replies | It is a voice-to-action model, not a chatbot; also faster | Active |
| D19 | 2026-12-26 | No live transcription: the user talks and sees the actions happen. A short, clear text appears only when needed (not possible, confirmation...) | The experience must feel very fast, with the actions as the main feedback | Active |
| D20 | 2026-12-26 | Undo is an action, with a history of the chain; corrections while talking replace the last action. The model sees the last few actions. Details in [experience.md](design/experience.md) | Acting early means being wrong sometimes, so fixing it must feel natural | Active |
| D21 | 2026-12-26 | Display for each situation as described in [experience.md](design/experience.md) | Clear and consistent without slowing the user down | Replaced by D69 |
| D22 | 2026-12-26 | One sentence can trigger two actions from the start; longer chains come later | Shows the value of acting while talking, while keeping data and test set manageable | Active |
| D23 | 2026-12-26 | Messages: SMS only at first. The text can be in the same sentence, or asked for afterwards | Works the same on every phone, without driving another app | Active |
| D24 | 2026-12-26 | The experience must be natural and easy even for elderly people | No hidden gesture, nothing to hold or remember | Active |
| D25 | 2026-12-26 | Listening starts with one tap on a single floating bubble, visible above every app and the home screen. The power button can be an optional shortcut | Always visible, works phone-wide, leaves Gemini in place | Active |
| D26 | 2026-12-26 | Listening stays on across commands, until the user says "stop", taps the bubble again, or gives no command for about 15 seconds (exact time to be tuned) | Commands can be chained freely, and the mic never stays on by accident | Active |
| D27 | 2026-12-26 | Speech that is not clearly a command is silently ignored, and does not extend the 15 seconds. "Can't do that yet" appears only for a clear request to the phone | The user can talk to someone else without the phone interrupting or acting by mistake | Active |
| D28 | 2026-12-26 | The pause before acting depends on the sentence: about 0.5 s if it sounds complete, about 2 s if something is missing, then the phone asks for it (exact times to be tuned) | Fast for quick speakers, patient with people who hesitate | Active |
| D29 | 2026-12-26 | Actions that need confirmation are prepared for real in the app (dialer open on Marie, SMS written), stopping just before the last step, then a short question in the same style as other messages | The most natural: the user sees exactly what will happen, and the screen can open early | Active |
| D30 | 2026-12-26 | The question names the action: "Call?" / "Send?" ("Appeler ?" / "Envoyer ?"). The user answers by voice or touch; without an answer, nothing happens | Clear for everyone, and stays hands-free | Active |
| D31 | 2026-12-26 | If the user touches the screen while listening, the finger wins: what the phone was about to do on screen is dropped, and listening stays on | Voice and touch mix naturally, without fighting each other | Active |
| D32 | 2026-12-26 | Listening is off when the phone is locked or during a phone call. On password, banking and payment screens, only go back, go home, scroll and open app work | Avoids mistakes and leaks where they would hurt most | Active |
| D33 | 2026-12-26 | English or French is recognized automatically for each sentence, handled by the models themselves, without a setting | The most natural for people who speak both | Active |
| D34 | 2026-12-26 | v0 has one plain screen: missing permissions, each with a button to the right setting, and the list of commands. The guided setup is postponed | v0 has a single user; speed and feel matter first | Active |
| D35 | 2026-12-26 | Emulator for step 1 and daily development. The Pixel 6a is used once at the start of step 2 to check speech recognition speed, then again when v0 works | Nothing to plug in and easy to reset, without finding out too late that the speech model is too slow | Replaced by D57 |
| D36 | 2026-12-26 | One git repo for code, docs, frozen test set and benchmark scores. Model files, large datasets and voice recordings stay out of git. Folders are created only when needed: `data/`, `eval/`, `results/`, `app/`, `training/`, `models/` | App, data format and evaluation change together; heavy and private files don't belong in git | Active |
| D37 | 2026-12-26 | No emulator server for now; the emulator is set up with a script so it can be recreated elsewhere | Training v1 needs a GPU, not an emulator | Active |
| D38 | 2026-12-26 | The wait/act rules in [actions.md](design/actions.md) are the starting point, to be improved with testing | Good enough to start; real use will show what to change | Active |
| D39 | 2026-12-26 | Answering a question uses two actions: `confirm` ("yes") and `cancel` ("no") | "Call?" and "Send?" need an answer the model can output | Active |
| D40 | 2026-12-26 | The right screen opens as soon as the words name it: the timer screen at "timer", the messages app at "message", the conversation at "Marie" | The user sees the phone act while talking, and opening a screen is easy to undo | Active |
| D41 | 2026-12-26 | Two different emulators: the Pixel 6a one, and a small screen with Android 14 and large text. Some screens of the second are kept only for testing, never for training | Avoids fitting everything to the Pixel 6a; large text also suits elderly users | Active |
| D42 | 2026-12-26 | The product is called "Cadence" | Chosen by the user | Active |
| D43 | 2026-12-26 | The git repo is hosted at https://github.com/yassinekdi/cadence | Chosen by the user; it is the one repo of D36 | Active |
| D44 | 2026-12-26 | UI tree by default. A small text reader (OCR) is used only when the words match nothing in the tree, and is built after the basic v0 works. No icon detector, no local vision model | The [inspection](design/screen-inspection.md) showed that icon buttons have names, but some visible text is missing (Maps, YouTube). Normal commands stay fast | Active |
| D45 | 2026-12-26 | Provisional v0 targets: action within 300 ms of the earliest safe moment for 9 commands out of 10, precision at least 95%, recall at least 85%, nothing sent or called without a yes, at most 1.5 GB of memory for the whole app. Details in [step1.md](plan/step1.md) | A wrong action is worse than a missed one. Speed and memory are estimates, to be confirmed on the Pixel 6a in step 2 | Active |
| D46 | 2026-12-26 | The test set is half French, half English, from step 1. Speech recognition stays in both languages from v0 | The user will test in French first | Active |
| D47 | 2026-12-26 | v0 rules are written in French first, then English. The data format is frozen only after both | The user will test in French first, and the format is still checked in both languages | Active |
| D48 | 2026-12-26 | Test set of about 120 sentences, 60 per language, with the mix in [step1.md](plan/step1.md). French sentences use screens captured in French. The fake phone gets two contacts with the same first name, one without a number, a way to refuse a permission, and real captured screens | Large enough for the D45 targets, small enough for the user to review; every rule can be tested | Active |
| D49 | 2026-12-26 | Two stages for v0 and v1: speech to text, then text to action. Going directly from speech to action is benchmarked later (Q5) | Existing speech models already work, and text data is easy to write | Active |
| D50 | 2026-12-26 | "remonte" waits for the pause like "monte": scroll up, unless "le son" follows (volume up) | "remonte le son" is common | Active |
| D51 | 2026-12-26 | Users say what they want done ("envoie"), not which button to press. "appuie sur envoyer" still works | The user talks to an agent that acts on the phone, not to an interface between them and the phone | Active |
| D52 | 2026-12-26 | The test set is approved and frozen | Reviewed by the user | Active |
| D53 | 2026-12-26 | Python environment and libraries are managed with uv, set up when the first library is needed. Until then, scripts use only standard Python | One tool for every Python part, without an empty environment now | Active |
| D54 | 2026-12-26 | The emulator keeps the current test Google account. Its contacts must never be deleted | Accepted by the user; no new account to set up | Active |
| D55 | 2026-12-26 | The rules are written using a separate practice set, starting with about 60 French sentences. The frozen test set is used only for scores at the end of each stage, without looking at its mistakes | Otherwise v0 learns the test answers, and its score says nothing about new sentences | Active |
| D56 | 2026-12-26 | The v0 rules are written once, in Kotlin, with nothing Android-specific in them. The replay script calls that same code | The code we score is the code in the app, and it could be reused on iOS (Q11) | Active |
| D57 | 2026-12-26 | Emulator for daily development. The Pixel 6a is used three times in step 2: the speech speed test, a small app with three commands ("ouvre [app]", "retour", "accueil") built before all the rules, and the full test of v0 | The replay cannot show how the rules cope with real speech, nor how fast it feels; better to know before writing them all | Active |
| D58 | 2026-12-26 | Speech models are first compared on generated voices, made on our computer. The user's own recordings come afterwards, for the best one or two models | Nothing to record for models we reject, and the exact time of each word is known. Real recordings are still needed to judge accuracy | Active |
| D59 | 2026-12-26 | Three speech models to test: Nemotron 3.5 streaming, GigaAM Multilingual v2 and TinyASR. They run on our computer first, and only the good ones go on the Pixel 6a | No model meets every need on paper. The first two are fast but heavy, the third is light but maybe too slow. Testing on the computer first avoids Android work for a rejected model | Active |
| D60 | 2026-12-26 | Nemotron is dropped. TinyASR and GigaAM go on to the Pixel 6a, in a bare test app checked on the emulator first | On the computer, Nemotron was the weakest in French and the heaviest. Results in [step2.md](plan/step2.md) | Active |
| D61 | 2026-12-26 | Cadence will be an open source project | Chosen by the user. TinyASR's GPL-3.0 license, which requires publishing the app's source, is then not a problem | Active |
| D62 | 2026-12-26 | The practice set (D55) is `data/practice.json`, with a readable list in [practice-set.md](design/practice-set.md), run with `eval/replay.py --practice`. The Kotlin rules (D56) are a module in `app/rules/`. `eval/rules.py` starts them once and exchanges one line of JSON per word | Same format and scoring as the test set, and the module can be reused as is by the Android app | Active |
| D63 | 2026-12-26 | The French practice set is approved, including "commande une pizza" answered with "Can't do that yet" | Reviewed by the user | Active |
| D64 | 2026-12-26 | A second test set, "natural speech", is built from real sentences once v0 is used on the phone. v1 is decided from v0's score on it. The current test set stays frozen, to check the designed commands | v0's 98% in French says the rules follow our design, not that they understand real speech, and leaves v1 almost no room to do better | Active |
| D65 | 2026-12-26 | TinyASR is the speech model for v0, with its two small models, French and English. GigaAM is dropped | On the Pixel 6a, half of the words appear within about 250 ms, against 830 ms for GigaAM, with 183 MB of memory against 638 MB. The user's own recordings still have to confirm how well it understands them. Results in [step2.md](plan/step2.md) | Active |
| D66 | 2026-12-26 | The English practice set is approved. It is in the same files as the French one (D62) | Reviewed by the user | Active |
| D67 | 2026-12-26 | Cadence stays as hidden as possible: voice in, actions on the phone. When several contacts match, the phone's own list is used (its contact search opens on the name). Cadence shows no list of its own | Cadence is not another app with its own interface | Active |
| D68 | 2026-12-26 | When a question is on screen, only "yes", "oui" and "vas-y" confirm immediately. Words that can start another command ("call", "send", "go", "appelle", "envoie") confirm at the pause, if nothing follows. Refines D39 | With "Call Paul?" on screen, "call Marie" called Paul | Active |
| D69 | 2026-12-26 | Cadence shows only the bubble, the glow and, when needed, one short line of text: a question ("Call?", "For how long?") or why nothing happened ("Can't do that yet"). No undo button, no suggested names, no label after an action. Details in [experience.md](design/experience.md) | Follows D67. The line stays for safety, and so the user knows why nothing happened | Active |

## Open

| ID | Question | Settled in |
|---|---|---|
| Q4 | Which base model to fine-tune, between 270M and 0.6B | Step 3 |
| Q5 | Going from audio directly to action, without a text stage | After step 3 |
| Q8 | Guided setup and practice for new users | Before sharing the app with anyone else |
| Q9 | How each result records what produced it (code, test set, model, device), and how heavy files are listed in git | First benchmark, first model file |
| Q10 | One download with the models included, or a small app that fetches them at first launch | Before sharing the app with anyone else |
| Q11 | iOS: what Cadence could do there, since iOS does not let an app control other apps | After v0 |
| Q12 | How the sentences v0 misses are detected and collected for the natural speech test set (D64), without private content leaving the phone (D3) or entering git (D36) | Before the full test of v0 |
