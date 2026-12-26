# First set of actions

Status: approved for now (D15, D38). To be improved with testing.

## The four outputs

At each new word, the system gives one output:

| Output | Meaning |
|---|---|
| WAIT | Not enough information yet |
| PREPARE | The action is known, but it needs more text or a confirmation. The app gets the real screen ready, up to just before the last step (D29) |
| ACT | Enough information, and the action is easy to undo: run it now |
| CANNOT | The request is understood but not possible: run nothing, show why |

"Pause" below means a short silence after the last word: about 0.5 s if the sentence sounds complete, about 2 s if something is missing (D28).

## Wait/act rules

| Action | English | French | ACT when |
|---|---|---|---|
| Go back | go back | retour, reviens en arrière | the command is complete |
| Go home | go home | accueil, va à l'accueil | the command is complete |
| Scroll down/up | scroll down, scroll up | descends, remonte, fais défiler vers le bas/haut | the direction is known |
| Close (goes home, D77) | close, close [app] | ferme, ferme [app] | at the pause, because "ferme la porte" may follow |
| Open app | open [app] | ouvre [app] | exactly one installed app can still match; if a full name is also the start of another ("Google", "Google Maps"), at the pause |
| Tap element | tap [element] | appuie sur [element] | exactly one element on screen can still match; same pause rule as apps |
| Type text | type [text] | écris [text] | PREPARE from the first word, ACT at the pause |
| Search | search for [text] | cherche [text] | PREPARE from the first word, ACT at the pause |
| Volume up/down | volume up, turn down the volume | monte le son, baisse le volume | the direction and "volume"/"son" are both known |
| Flashlight on/off | turn on the flashlight | allume la lampe, éteins la lampe torche | on/off and "flashlight"/"lampe" are both known |
| Set timer | set a timer for [duration] | mets un minuteur de [duration] | PREPARE at "timer"/"minuteur": the timer screen opens (D40). ACT when a number and a unit are known, at the pause ("one hour" may become "one hour thirty") |
| Send message (SMS, D23) | send a message to [contact] (saying [text]) | envoie un message à [contact] (pour dire [text]) | never directly: PREPARE at "message", the messages app opens; at the contact, the conversation opens (D40). Ask for the text if it is missing, then confirmation showing the text |
| Send what is written | send | envoie | never directly: when a written message is on screen and no question is, PREPARE at the pause ("a message to..." may follow), then confirmation (D51) |
| Call | call [contact] | appelle [contact] | never directly: PREPARE, then confirmation |
| Undo | undo, no (just after an action) | annule, non (just after an action) | "undo"/"annule": at the pause, because "everything"/"tout" may follow. "no"/"non": at the pause, because a correction may follow |
| Stop | stop | stop | immediately, whatever comes before (D77) |
| Confirm | yes, go, call, send | oui, vas-y, appelle, envoie | only when a question is on screen (D39): immediately for "yes", "oui", "vas-y". At the pause for the others, because "call Marie" or "go back" may follow (D68) |
| Cancel | no | non | at the pause, only when a question is on screen (D39) |

**Tap exception:** tapping a button that sends, calls, pays or deletes needs confirmation, like the action itself.

## Traps

| Heard so far | Output | Why |
|---|---|---|
| "turn" | WAIT | volume or flashlight |
| "monte", "remonte" | WAIT | "monte le son" (volume) or "monte" alone (scroll up, at the pause) (D50) |
| "open Google" | WAIT | Google, Google Maps, Google Photos |
| "set a timer for twenty" | PREPARE, timer screen open | "twenty-five", and no unit yet |
| "mets un minuteur de vingt" | PREPARE, timer screen open | "vingt-cinq", and no unit yet |
| "call" | WAIT | "call me later" is not a command: a verb alone never opens a screen |
| "open Whats... no, Telegram" | WAIT, then ACT on Telegram | corrected before anything ran |
| "open WhatsApp... no, Telegram" | ACT on WhatsApp, then ACT on Telegram, replacing it | corrected after it ran, see [experience.md](experience.md) |
| "search for salt and pepper" | PREPARE until the pause | "and" is part of the text, not a second action |

## Two actions in one sentence

Example: "open Maps and search for coffee" (D22).

- The first action follows its normal rule: Maps opens as soon as it is the only match, without waiting for the rest.
- "and" / "et" / "then" / "puis" followed by a known command starts the second action.
- After "type" or "search for", everything up to the pause is text, so these can only come second.
- The second action waits until the screen from the first one is ready.
- If the first action is not possible, the second does not run.

## Requests that are not possible

Rules:

- CANNOT is given at the pause, never earlier: the name may be unfinished or still being corrected by speech recognition.
- Never replace the request with the closest match, except to open an app: a close enough name is accepted, if no other app is close (D78).
- The reason is shown on screen as a short text, not spoken (D4, D19). See [experience.md](experience.md).

| Case | Example | Shown to the user |
|---|---|---|
| App not installed | "open Google Photos" | Google Photos isn't installed |
| Contact not found | "appelle Marie" | No contact named Marie |
| Several matches | "call Marie", with two Maries | The phone's own contact search, opened on the name, to choose from (PREPARE, not CANNOT) (D67) |
| Contact without a number | "call Marie" | No phone number for Marie |
| Element not on screen | "tap Settings" | "Settings" isn't on this screen |
| No text field | "type hello" | No text field here |
| Missing permission | "call Marie", contacts access refused | Contacts access is needed, with a button to allow it |
| Missing information | "set a timer" | For how long? (PREPARE, not CANNOT) |
| Unsupported request | "book me a taxi" | I can't do that yet |

Speech that is not a command ("I'm going home, call me later") is not CANNOT: the output stays WAIT and nothing is shown (D27).

The test set must include these cases, speech that is not a command, corrections and two-action sentences, in both languages.
