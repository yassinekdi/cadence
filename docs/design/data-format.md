# Data format

Status: draft to review. The 10 examples are in `data/examples.json`, and the fake phone they use is in `data/phone.json`.

## One example

One example is one sentence, cut into steps. After each step, we write what the system should answer.

| Field | Content |
|---|---|
| `id`, `lang`, `tags` | Name, `en` or `fr`, and what it tests (trap, correction, impossible...) |
| `screen` | What is on screen at the start, from `phone.json` |
| `history` | The last few actions before this sentence. `"status": "waiting"` means it is waiting for "Call?" or "Send?" |
| `steps` | The words, one by one, and the pauses that matter |

Each step has a time in seconds (`t`), a `word` or a `pause`, and the expected answer (`expect`).

## The expected answer

| `out` | Extra fields |
|---|---|
| WAIT | none |
| PREPARE | the action, its details, and `needs`: what is still missing |
| ACT | the action, its details, and `replaces_last` for a correction |
| CANNOT | a `reason` code, and the name that was understood |

Values of `needs`:

| Value | Meaning |
|---|---|
| `end` | Complete so far, but the sentence may continue |
| `confirmation` | Ready: show "Call?" or "Send?" |
| a detail (`contact`, `text`, `duration`) | Something is missing, but the app can already open the right screen (D40). After the long pause, the phone asks for it |

## The fake phone

`phone.json` lists the installed apps, the contacts and the screens. A screen is a short list of numbered elements, so that "tap battery" becomes "tap element 3". App names can have other spoken names: Android shows "Maps", but people also say "Google Maps".

## Scoring rules

- The first step where ACT is expected is the **earliest safe moment**. Acting later is slow, but not wrong. Acting earlier is wrong.
- Actions run during the sentence are added to the history of the following steps.
- Times are simulated for now. Real recordings come later, without changing the format.
