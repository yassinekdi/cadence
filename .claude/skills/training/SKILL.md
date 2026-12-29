---
name: training
description: Runs a fine-tuning of the speech model on rented GPUs, from the data to the measured model, and reacts to problems while the user is away. Use when the user says to start, continue or check a training, such as the French trial.
---

# Run a training

Read first: `docs/design/training.md` (how it works, and the table of what to do about each problem), `training/runs/<training>.toml`, and `docs/plan/step3.md` section 4.

`T` is the training (`fr-trial`), `R` a run (`fr-trial-plain`). Scripts are in `training/run/`; each has its help at the top.

## Before anything that costs money

1. The user has said yes, in this session, to: the machines, the downloads on them, the connection to the data server. Preparing is not a yes
2. `~/.config/cadence/runpod.key` exists. Never print it. `python training/run/pod.py balance` shows the money loaded
3. Tests: `uv run python -m unittest cad.test_lab training.run.test_run`
4. Today's model is measured: `cad train` shows its scores. If not: `uv run python training/run/measure.py T today`

## Habits

- **Timeline:** note every start, problem, action and decision, with its reason:
  `uv run python -c "from cad import train; train.note('T', 'R', 'action', 'What', 'Why')"` (kinds: start, check, problem, action, decision, done; `None` instead of `'R'` for the whole training)
- **Context:** send long logs and separate questions (why did it crash, is this script right) to a subagent, and keep only its conclusion. You alone decide, spend and delete
- **Never a blind timer.** Every command of more than a minute on a machine is started and watched by `job.py`, in the background: `uv run python training/run/job.py MACHINE NAME 'COMMAND'`. It looks every 20 seconds, and ends at once on an error, at the end, or when nothing moves for 2 minutes (processor, GPU, network, disk, log). Handle what it says, then watch again with `--after`. A job in ERROR or IDLE still runs: stop it yourself if it is lost. On 2026-12-29 a timer missed a failed installation, and the GPU was paid 10 minutes for nothing
- **After 2 minutes, look once yourself:** the log, and `nvidia-smi` if it needs the GPU. A command can be busy without doing its work. A machine with nothing to do for more than 10 minutes is deleted, once its results are saved
- **Waiting for a run:** `start.py` is started by `job.py` too: it sees what stops before the first step. Also run `watch.py` in the background and do nothing until it ends. Its last lines say what to handle. Handle it, then start it again, with `--known` for what is already handled
- **Second opinion:** the `use-grok` skill, if you are not sure. Never send it keys, private data or test sentences. Check its answer
- Never open the `final` sets, `labels-test.json` or the sessions set aside

## Steps

The work can be split in two sessions (D147). **Voices:** steps 1 to 3, then copy `generated/`, `generated.jsonl`, `names/`, `names.jsonl` and `voices/` to `/workspace/voices/`, compare the number of files and the fingerprints of the lists, delete the machine and keep the storage. Note in the timeline the data center, the storage and the hours made. **Training:** a new machine in the same data center with the same storage, `tools` and `noise` again, copy `/workspace/voices/` to `/data`, then steps 4 to 12.

1. **Storage and machine.** `pod.py volume cadence-R DATACENTER --gb 20`, then `pod.py create cadence-R DATACENTER cadence-R --hours 12` (names start with `cadence-`). Note the start
2. **Tools.** Send the code (line at the top of `on_pod.sh`), run `on_pod.sh tools`, `voices` and `noise`. Long commands on the machine go through `job.py`, never tied to SSH
3. **Voices.** `voices.py design`, then `sample`. Copy the 24 clips to `~/cadence-models/listen-voices/`, write `~/cadence-models/to-hear/voices.json` from `questions.json` with full paths to WAV files, and ask the user to run `cad hear`. Their answers decide for these names. For the others: `voices.py both`, `check_common_voice.py` on the data server, then `voices.py choose` gives the names that `--spelled` needs (French: `training/sentences/spelled.txt`). Then `voices.py say`, with 3 programs (`--part 1/3`...): one alone uses 15% of the GPU. `--same` makes what does not depend on the names while the user listens. Copy `names/` and `names.jsonl` back: `measure.py names FOLDER`
4. **Clean.** On the data server: `mix.py clean`, with `heldout.txt` and `heldout-videos.txt` copied there. The server sends `ordinary.jsonl` and the sounds of `files.txt` to `/data/ordinary/` on the GPU: the GPU gets no key. Through the user's computer it is 0.27 MB/s, so many hours. Straight, with `direct.sh` (D149), if the user has said yes for this server
5. **Mix.** On the GPU, `/data` needs `ordinary.jsonl`, `ordinary/`, `generated.jsonl`, `generated/`. Then `mix.py write /data /data/mix --generated 0.30 --noise /data/musan`. Both runs use this same mix. Check that the hours are right
6. **First try.** `start.py T R-try --steps 100`. Check in `log.txt`: the weights that were not loaded (only training parts may be missing), the memory, the time per step. Forecast the price of everything. Over the budget: stop here and tell the user
7. **Export check.** Export the 100-step checkpoint with `pick.py` and measure it on `massive-dev`: it must be close to today's model. This proves the way back before the long run
8. **`plain`.** `start.py T fr-trial-plain`, then `watch.py`. At each score: `pick.py` on one checkpoint of `exp/weights/`, copy it, `measure.py T R STEP FILE --check`
9. **`noise`.** Once `plain` passes step 500: a second machine, with the same `/data`. If its data would cost more time than it saves, run it after `plain` on the same machine, and say so
10. **Choose.** For each run: the last alone, the last 3, the last 5, each measured without `--check`. Then INT4 on the best: `start.py T R-int4 --int4 --from AVERAGE.pt`, export its last checkpoints, measure again
11. **Report.** The pass table of `step3.md` section 4, in %, with what is not verified. A file in `versions/` for each model kept, `results/lab.jsonl` committed with it
12. **Clean up.** Copy the best checkpoints to `~/cadence-models/training/runs/T/`, compare the fingerprints on both sides, then delete the machines and the storage. `pod.py list` must show nothing. Fill "What we learned" in `docs/design/training.md`
