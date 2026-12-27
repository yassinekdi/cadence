# Instructions for agents

Cadence (D42), Voice-to-Action (VTA) on Android: control the phone by voice, on-device, while the user is still talking.

## Read first

- `docs/decision.md`: decisions made and open questions
- `docs/plan/`: main plan (`plan.md`) and the detailed plan of each step
- `docs/design/`: how the product works (`experience.md`, `actions.md`, `data-format.md`)

## Decisions

- When the user makes or confirms a project decision, add it to `docs/decision.md` in the same turn: next ID, date, decision, why.
- Only record what the user decided. A suggestion they have not accepted is an open question, not a decision.
- When a decision settles an open question, remove that question from the "Open" table.
- When a decision changes, add a new entry and mark the old one "Replaced by Dn". Never delete or rewrite old entries.
- If a request conflicts with an active decision, say so before going ahead.

## Docs

- All project documentation goes in `docs/`, in `plan/` (what we do, when) or `design/` (how it works). Extend an existing file before creating a new one.
- If a decision changes the plan, update `docs/plan/plan.md` too.

## The Lab (`cad`)

`cad` measures every version of Cadence the same way (D84 to D87). Keep it in step with the project, in the same change:

- New speech model: add it to `MODELS` in `cad/speech.py`, with a file in `versions/`
- New setting, rule set or trained checkpoint: a new file in `versions/`. When the app itself changes, update `versions/v0.toml`
- New action in the app: add it to `actions` in the version files
- New recordings: add them to `SETS` in `cad/store.py`, with their expected actions
- A stage added to or removed from the chain: update the diagram of `cad show`
- Before saying that a change is better, compare it with `cad run`, and commit the new lines of `results/lab.jsonl` with it
