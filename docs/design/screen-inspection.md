# Screen inspection

Status: findings from 2026-12-26. Decision: OCR only as a fallback, after the basic v0, and no icon detector (D44).

What Android's UI tree gives us on real apps, on the two emulators (D41): 28 screens, 9 apps plus the home screen.

## Findings

| Question | Answer |
|---|---|
| Do buttons have names? | Mostly. Of 372 controls, 30 have no name, and most of those are containers. Icon buttons are well named: "Pause video", "Shutter", "Send SMS" |
| How long does a read take? | Under 50 ms on 23 of 28 screens, and at most 112 ms on 27. Wikipedia on the small phone takes 415 ms. A second read without changes usually takes under 10 ms |
| How big is a screen? | 0.2 to 3.4 kB in our short format, against up to 45 kB raw |

Times are medians of 10 reads with an empty cache, on emulators that shared one computer. Single reads were sometimes much slower (up to 931 ms). Only the Pixel 6a can give real speeds.

## What the tree misses

| Screen | Visible, but not in the tree | Consequence |
|---|---|---|
| Maps results, recent version | The place's name, rating and hours | "tap Café Aouba" finds nothing. The card is there, as a control without a name |
| Maps, both versions | The places drawn on the map | They cannot be tapped by name |
| YouTube video, recent version | The video's title, and the comments | "tap comments" finds nothing |
| Wikipedia | The name of a few icon buttons | They cannot be tapped by name |

- **It depends on the app version.** The older Maps on the small phone gives the name, rating and address of each place.
- **Waiting does not help:** the Maps name was still missing after 20 seconds.
- **Asking for every view does not help:** including the views marked "not important" gave 149 nodes instead of 54, still without the name.

## Also useful for v0

- Some listed elements are outside the visible area, so check the position before tapping.
- While a permission dialog was open, the probe sometimes got no active window. v0 must handle an empty screen.
- Spoken and tree names can differ: the like button is "like this video along with 111,106 other people".

## Not covered

The YouTube app on the small phone (too old to run without a Google account), Samsung's own apps, and screens in French.

## Files

- `data/screens/`: the captured trees. Those in `small_test_only/` are never used for training (D41)
- `scripts/probe/`: `install.sh`, `first_run.py`, `capture.sh`, then `report.py` for the numbers
