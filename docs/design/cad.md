# The `cad` command

`cad` is the Lab: it measures every version of Cadence the same way (D84 to D87), and shows the real sessions and the training data. This page lists every command. `cad <command> --help` gives the same options in the terminal.

Install it once, from the repository: `uv tool install --editable .` Changes to the code then apply at once.

## Which command for what

| I want to | Command |
|---|---|
| See the commands and the versions that exist | `cad` |
| Know if a version is better than another | `cad run v0 <version>` |
| See the past results | `cad history` |
| See what a version is made of | `cad show v0` |
| Know how the app does on the real phone | `cad phone` |
| Write down what I really said in the sessions | `cad label` |
| Answer the doubts about a sound | `cad hear` |
| Know if the training data is good | `cad data` |
| Follow a training | `cad train` |

## Measure

### `cad run <versions>`

Plays the same recordings to one or several versions, side by side. The others are compared with the first. A version is a file of `versions/`, without `.toml`.

| Option | What it does | Without it |
|---|---|---|
| `--on <recordings>` | Which recordings, see below | `noisy` |
| `--runs <n>`, `-n` | How many times each recording is played, 1 to 9. One run proves little | 4 |
| `--details`, `-d` | Also shows each command | |

| Recordings | What they are |
|---|---|
| `noisy`, `quiet` | The user's 30 sentences, in noise and in a quiet room |
| `sessions` | What the phone saved, training sessions only |
| `names` | Real voices saying app names |
| `names-voices` | Generated voices saying the 20 app names kept out of training, by voices kept out too |
| `massive-dev`, `fleurs-dev` | Open French sets, to choose between versions |
| `youtube-dev` | Fast or noisy French from YouTube, with normal clips of the same videos to compare (D134) |
| `massive-final`, `fleurs-final` | For the last score only (D125) |

- **Saves:** the scores in `results/lab.jsonl` (in git), the texts in `~/cadence-models/lab/` (never in git)
- **Colours:** green or red only when every run agrees
- **Seen in training, never seen:** the right words, split by whether the word is in the training texts copied to the computer (D132). Never seen shows if a version can write new words. The list grows with the data, so compare versions inside the same run. Not shown for the sets of names, `sessions` and the `final` sets
- **Background, length, speed:** the right words in each group, with the same groups and the same measures as `cad data` (D132). A line in grey, here or for the words never seen, has under 300 words: too few to conclude. The first run on a set measures its clips, about a minute, then keeps the result in `~/cadence-models/lab/measures/`. Not shown for `names`, `sessions` and the `final` sets

### `cad history [version]`

The results over time, with the code behind each one. `--last <n>` (`-l`) sets how many, 20 without it. A wide terminal also shows the recordings and the code.

### `cad show <version>`

Draws a version, from the microphone to the actions, with its last scores.

## Real sessions of the phone

### `cad phone`

Shows the sessions already copied to the computer: the delays, the results against the targets, the missed commands, and which sessions are for training or set aside for the test set (D90, D92). It also works when the phone is not plugged in. `--device <name>` looks at another device, for example `emulator-5580`.

New sessions are copied by `scripts/app.sh <device> collect`, not by `cad`.

### `cad label [session]`

Plays the sessions that are not written down yet, part by part. You type the commands you said, separated by `;`, and confirm the expected action (D93).

- **Keys:** Enter for no command, `r` to play again, `q` to stop. The next `cad label` continues from there
- **With a session number:** only that one, even if it is already written down
- **Test set:** the texts stay between you and this command. Agents never read them

## Sounds and training data

### `cad hear [subject]`

Plays the clips where only your ear can decide, one at a time, each with a question (D130). Without a subject, it asks everything that waits.

- **Keys:** `y` or `n`, Enter to play again, `q` to stop. Anything else is kept as a remark
- **Files:** questions and answers are in `~/cadence-models/to-hear/`

### `cad data [folders]`

Draws the training data copied from the servers: whether it is varied enough, what is in it, what was lost, and alerts when a limit of [step3.md](../plan/step3.md) is not met (D107, D112). French and English are always apart. With folder names, only those works. In a wide terminal, both languages are side by side.

Every share comes with its total: `11%  4.1 h  7.9k` is 11% of the hours, 4.1 hours, 7,900 clips. For the words covered, it is the validation words seen, of all of them. The shares are of the hours, except hesitations: of the clips.

`--details` adds why clips were kept or not, the sources, the app names, and what the app would do with the texts.

- **Fast when nothing is new:** the result is kept, and calculated again only when the data, the validation words, the app names, the rules or the calculation changed. The last line says which
- **Files:** the data is in `~/cadence-models/training/data/`, with the results in `dataset_stats.json` (French) and `dataset_stats-en.json` (English)

### `cad train [training]`

Follows a training, from the files that it leaves in `~/cadence-models/training/runs/` (D138). Without a name, it shows the training with the latest news. It also works after the training, and only reads: it never changes a run.

1. **How far is it?** Steps done, time left, and money spent. The line on the money bar is where everything stops
2. **Does it learn?** The error at each check, on clips used in training and on clips never used. Overfitting is when the first falls and the second rises. Ordinary and generated clips are apart, to see where it happens
3. **Right words:** each measured checkpoint against today's model, with the last 4 checks. Yellow is a loss that the settings allow, red is more
4. **Timeline:** what happened, what was changed, and why. The last 12 events, or all of them with `--all`

Then the problems found. The limits are in `training/runs/<training>.toml`, and [training.md](training.md) says what is done about each one.
