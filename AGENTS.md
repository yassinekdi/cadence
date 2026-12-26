# Instructions for agents

Voice-to-Action (VTA) on Android: control the phone by voice, on-device, while the user is still talking.

## Read first

- `docs/plan.md`: main plan and steps
- `docs/decision.md`: decisions made and open questions

## Decisions

- When the user makes or confirms a project decision, add it to `docs/decision.md` in the same turn: next ID, date, decision, why.
- Only record what the user decided. A suggestion they have not accepted is an open question, not a decision.
- When a decision settles an open question, remove that question from the "Open" table.
- When a decision changes, add a new entry and mark the old one "Replaced by Dn". Never delete or rewrite old entries.
- If a request conflicts with an active decision, say so before going ahead.

## Docs

- All project documentation goes in `docs/`.
- If a decision changes the plan, update `docs/plan.md` too.
