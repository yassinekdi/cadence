# How a training runs

For every fine-tuning of the speech model: the French trial first, then the full run and English. What was decided and why is in [decision.md](../decision.md) (D135 to D143). The commands are in the `training` skill (`.claude/skills/training/SKILL.md`), the numbers in `training/runs/<training>.toml`.

**State on 2026-12-29:** the scripts are written and their logic is tested on the user's computer. Nothing has run on a GPU yet: the trial will show what must be corrected here.

## Words

| Word | Meaning |
|---|---|
| Step | The model writes the text of about 100 clips (10 minutes of sound), its mistakes are measured, and its weights are adjusted once |
| Epoch | One pass over all the data. 3,000 steps are 500 h of sound: with 100 h of ordinary French and 30 h of voices, each is heard about 3.5 and 5 times |
| Checkpoint | The model as it is at one step |
| Cooldown | The last 1,000 steps, where the changes get smaller |
| INT4 | The small format of the phone. A short training at the end lets the model get used to it |

## The chain

| Step | Where | Script |
|---|---|---|
| Take out the names and videos kept for tests | Data server | `mix.py clean` |
| Make the voices | GPU | `voices.py` |
| Write the mix, the noise and four small sets to check | GPU | `mix.py write` |
| Correct the published scripts of TinyASR | GPU | `trainer.py` |
| Train | GPU | `start.py` |
| Watch, copy the news, follow the money | User's computer | `watch.py` |
| Average checkpoints and export them | GPU | `pick.py` |
| Measure | User's computer | `measure.py`, then `cad train` |

- **Nothing depends on the user's computer:** a run goes on if it sleeps. Each machine stops by itself after the hours of the settings. The checkpoints are on a network disk, that survives the machine
- **The keys** stay on the user's computer, in `~/.config/cadence/`. The machines never get them, nor a way into the data server. The user's recordings never go there (D101)
- **The two runs** of the trial have the same clips and settings, except noise. In `fr-trial-noise`, half of the clips get something behind the speaker, 5 to 20 dB lower: other French clips or MUSAN's music and sounds, half each

## What is checked

- **Every 250 steps, on the GPU:** the error on four small sets of clips: ordinary and generated, each used in training or never. "Never" means other videos, and for the voices other sentences and other voices
- **Every 500 steps, on the user's computer:** right words with `cad`, against today's model, on one play of `fleurs-dev` and `massive-dev`
- **At the end:** the last checkpoint alone, the average of the last 3 and of the last 5, on the `dev` sets. The best of the two runs gets the INT4 training, then everything in the table of [step3.md](../plan/step3.md), section 4
- The `final` sets are for the last score only (D125)

## What is done about each problem

`cad train` finds these problems, and `watch.py` wakes the agent. One retry per run, always within the budget. Every action goes in the timeline, with its reason.

| Problem | What the agent does |
|---|---|
| Crash, out of memory | Reads the log. Smaller steps (`--seconds 400`), from the last checkpoint. 2 tries at most |
| Error not lower than at the start, at step 500 | Stops. Checks the list of loaded weights, the texts and the mix, corrects, one new start |
| Overfitting on generated clips | Stops, keeps the best checkpoint. Retry with 20% generated instead of 30%, and more voices if there is time |
| Overfitting on ordinary clips | Stops, keeps the best checkpoint. Retry with fewer steps and half the learning speed. More data waits for the full run |
| Ordinary French loses over 1 point, at two checks in a row | Stops. Retry with half the learning speed and 20% generated |
| `plain` fails for a reason that would also touch `noise` | Finds the cause and corrects it before starting `noise` |
| Forecast over the budget | Gives up the retry first, then the INT4 training of the second run, then `noise` |
| The account is down to `stop_at` of the settings file ($5 for the French trial) | Starts nothing new. If the money is enough to finish what runs, with `floor` left at the end ($1), lets it finish. If not, or once it ends: copies the checkpoints, deletes the machines, waits for the user |
| Anything else, or a doubt | A second opinion from Grok if useful, checked before it is used. If the doubt stays: stops what costs money, and waits for the user |

**Never without the user:** more money, other pass marks, the `final` sets, anything on a server outside `/root/cadence`, a push.

## What we learned

Filled after each training: what worked, what did not, the measured speed and cost.
