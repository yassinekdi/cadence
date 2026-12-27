# User experience

Status: approved (D19 to D34, D67 to D69, D95, D96).

**Principle:** the user talks and sees the phone act. The action itself is the feedback. Cadence stays as hidden as possible: only the bubble, the glow and, when needed, one short line of text (D67, D69).

It must be easy even for elderly people (D24).

## v0 setup screen

One plain screen: the missing permissions, each with a button to the right setting, the language, and the list of commands (D34). The guided setup comes later (Q8).

Below, a switch, off by default: "Help improve Cadence". When it is on, what Cadence hears is saved on the phone (D74), except while a password field is on screen (D32).

## Starting

One floating microphone bubble stays above everything, on the home screen and in every app. The user taps it once, lets go and talks. It can be dragged elsewhere, and stays there (D80). The same listening session continues from one app to the next (D25).

## Stopping

Listening stays on across commands. It ends when the user says "stop", taps the bubble again, or gives no command for about 15 seconds (D26). A missed command also restarts the 15 seconds, and listening never ends in the middle of a sentence, for 10 s more at most (D79). The glow disappears when it is off.

## Talking to someone else

The phone acts only on sentences that are clearly commands and silently ignores the rest (D27).

## Languages

The user chooses French or English on the setup screen. By default, it is the phone's language. Cadence then understands that language only, and its messages use it too (D95). App names work in both: "ouvre Camera".

## Pauses

Commands that are already clear run without waiting. The others wait about 0.5 s if the sentence sounds complete, or about 2 s if something is missing. If it is still missing, the phone asks with a short text: "For how long?" (D28).

## What the user sees

| Situation | Display |
|---|---|
| Listening | A soft glow on the edge of the screen. No live transcription (D19) |
| Action done | Nothing. To undo it, say "undo" |
| App name corrected | The app opens at once, with one line for 3 seconds: "J-mail → Gmail" (D96) |
| Several contacts match | The phone's own contact search, opened on the name (D67) |
| Confirmation needed | The real screen, ready for the last step (dialer open on Marie, SMS written), with a short question that names the action: "Call?" / "Send?", "Appeler ?" / "Envoyer ?" (D29) |
| Not possible (CANNOT) | One line with what was understood: "No contact: Marie" |
| Unsupported request | "Can't do that yet" |

- Texts are fixed in the app, in English and French. The model only outputs a code (D18).

## Answering a confirmation

The user says "yes", "go" or the action's name ("oui", "vas-y", "envoie"), or taps the question. "Go" and the action's name count only if nothing follows (D68). A spoken answer counts only once the question is on screen. "No" cancels. Without an answer, nothing is sent or called (D30).

## Touching while talking

The finger always wins. What the phone was about to do on screen is dropped, the touch goes through, and listening stays on for the next command (D31). Tapping the question itself is an answer, not an interruption.

## Sensitive moments

| Moment | What works |
|---|---|
| Phone locked, phone call | Listening is off |
| Password, banking or payment screen | Only go back, go home, scroll and open app. Nothing is typed, tapped or saved |

The bubble shows a small lock, so the user knows why (D32). Banking apps come from a list we maintain, which won't be complete.

## Corrections while talking

Example: "open WhatsApp... no, Telegram". WhatsApp is already open when "no" arrives.

1. The model receives the last few actions along with the words, so it knows what "no" refers to.
2. It outputs `ACT(open Telegram, replaces last action)`.
3. The app decides how to replace it:

| Last action | What the app does |
|---|---|
| Open app | Opens the new app directly, without going back first |
| Volume, flashlight, typed text, timer | Restores the previous state, then runs the new action |
| Tap | Goes back if the previous screen can be reached, then runs the new action |
| Call or message waiting for confirmation | Prepares the new one instead; clears the text already written. Nothing was sent |

"No" with nothing after it, just after an action, means undo.

**Consequence:** an action may run early only if replacing it is cheap. Otherwise it waits for the pause or a confirmation.

## Undo

- The app keeps a history of the actions run since it started listening.
- "undo" / "annule" reverses the last action. Repeating it goes further back.
- "undo everything" / "annule tout" reverses the whole chain, newest first. It stops at the first action that can't be undone, and says so.
- The history is cleared when the user touches the screen to do something else, because reversing could then do the wrong thing.
- "stop" cancels what is being prepared and stops listening. It undoes nothing.
