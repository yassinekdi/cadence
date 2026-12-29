# Instructions for agents

Cadence (D42), Voice-to-Action (VTA) on Android: control the phone by voice, on-device, while the user is still talking.

## Read first

- `docs/decision.md`: decisions made and open questions
- `docs/plan/`: main plan (`plan.md`) and the detailed plan of each step
- `docs/design/`: how the product works (`experience.md`, `actions.md`, `data-format.md`), every `cad` command (`cad.md`), and how a training runs (`training.md`)

## Decisions

- When the user makes or confirms a project decision, add it to `docs/decision.md` in the same turn: next ID, date, decision, why.
- Only record what the user decided. A suggestion they have not accepted is an open question, not a decision.
- When a decision settles an open question, remove that question from the "Open" table.
- When a decision changes, add a new entry and mark the old one "Replaced by Dn". Never delete or rewrite old entries.
- If a request conflicts with an active decision, say so before going ahead.

## Docs

- All project documentation goes in `docs/`, in `plan/` (what we do, when) or `design/` (how it works). Extend an existing file before creating a new one.
- If a decision changes the plan, update `docs/plan/plan.md` too.

## Commits

- After each finished update (code, docs or decisions), commit it directly with the `checkpoint` skill, without asking. Run the tests that cover the change first
- One commit per update, with only the files of that update. If other changes are already there, leave them out and tell the user
- This is a local commit. Push only when the user asks: the repository is public

## The Lab (`cad`)

`cad` measures every version of Cadence the same way (D84 to D87). Keep it in step with the project, in the same change:

- New speech model: add it to `MODELS` in `cad/speech.py`, with a file in `versions/`
- New setting, rule set or trained checkpoint: a new file in `versions/`. When the app itself changes, update `versions/v0.toml`
- New action in the app: add it to `actions` in the version files
- New recordings: add them to `SETS` in `cad/store.py`, with their expected actions
- A stage added to or removed from the chain: update the diagram of `cad show`
- New training: a file in `training/runs/`, and the steps of the `training` skill (`.claude/skills/training/SKILL.md`). Note every event and change in its timeline, so that `cad train` shows it
- A command or option of `cad` added, changed or removed: update `docs/design/cad.md`, and the list that `cad` alone shows (`home` in `cad/cli.py`)
- Before saying that a change is better, compare it with `cad run`, and commit the new lines of `results/lab.jsonl` with it

## When only the user's ear can decide

For any doubt about a sound, whatever the subject (training data, generated voices, test clips), use `cad hear` (D130):

1. Write `~/cadence-models/to-hear/<subject>.json`: a list of `{"id", "sound", "question"}`, with the full path of a WAV and a question answered by yes or no. Only the doubtful clips, plus a few where the models agree. **Always under 30 clips in all** (D133): automate the rest
2. Ask the user to run `cad hear`. It asks everything that waits, one clip at a time
3. Read `~/cadence-models/to-hear/<subject>.answers.json`: true, false, or a remark that they typed

Never for the sessions set aside or the `final` sets.

## After each `scripts/app.sh <device> collect`

Do this in the same turn, for every new session (D91):

1. `cad phone` shows which set it was drawn for (D92): "set aside" is the test set, "usable" is training
2. **Test set:** ask the user to run `cad label` (D93). Never read these sessions, `labels-test.json`, or what the models wrote for them in `~/cadence-models/lab/sessions/`. Only look at the scores of `cad phone`
3. **Training:** compare what the models write (`cad/listen.py`), and add what was really said and the expected actions to `~/cadence-models/collected/labels.json`, in the format already there. The user can also do it with `cad label <session>`
4. **Training:** show the user every doubtful sentence and let them decide. Never guess. Also let them check a few where the models agree: they can all be wrong. Under 30 in all (D133): the most doubtful first
5. Texts and sound stay in `~/cadence-models/`, never in git, until Q12 is settled
