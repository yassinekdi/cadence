"""The cad command: what is shown in the terminal."""
import json, multiprocessing, os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from statistics import median
from typing import Annotated
import typer
from rich import box
from rich.columns import Columns
from rich.console import Console, Group
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.text import Text
from . import categories, data as training, hear as ears, label as labels, lab, phone as pixel, store, train as follow

LANGUAGES = {"fr": "French", "en": "English"}
MAIN, GOOD, BAD, SOFT = "bold cyan", "green", "red", "bright_black"
screen = Console(highlight=False)
app = typer.Typer(add_completion=False, rich_markup_mode="rich", context_settings={"help_option_names": ["-h", "--help"]},
                  help="[bold cyan]cad[/] · the Cadence Lab: measures each version the same way")


def fail(problem):
    screen.print(Panel(Text(str(problem)), title="Not possible", border_style=BAD, box=box.ROUNDED, expand=False))
    raise typer.Exit(1)


def table(*columns, title=None):
    t = Table(title=title, title_style="bold", title_justify="left", box=box.SIMPLE_HEAD, header_style=MAIN, pad_edge=False)
    for name, justify in columns:
        t.add_column(name, justify=justify)
    return t


def average(values):
    return sum(values) / len(values)


def spread(parts, totals):
    """The average in %, and the lowest and highest run when they differ."""
    shares = [100 * p / t for p, t in zip(parts, totals) if t]
    if not shares:
        return "-"
    low, high = round(min(shares)), round(max(shares))
    return f"{average(shares):.0f}%" + (f" [{SOFT}]({low}-{high})[/]" if low != high else "")


def every(total, runs):
    return [total] * len(runs)


def ran(s):
    """How many actions ran in each run, right or wrong."""
    return [a + b for a, b in zip(s["commands_right"], s["wrong_actions"])]


def compared(line):
    """The gap with the first version of the same run."""
    c = line.get("compared")
    if not c or c["action_ms"] is None:
        return f"[{SOFT}]-[/]"
    ms = c["action_ms"]
    return f"{abs(ms)} ms\n{'later' if ms > 0 else 'earlier'}"


def share(part, total):
    return f"{part / total:.0%}" if total else "-"


def said(value):
    return {True: "on", False: "off", None: "-"}[value] if value is None or isinstance(value, bool) else ", ".join(value) if isinstance(value, list) else str(value)


def difference(runs):
    """How much later on average, not the median: many words come at the same time, a few much later. Coloured only if every run agrees."""
    runs = [r for r in runs if r]
    if not runs:
        return f"[{SOFT}]nothing to compare[/]"
    ms = round(average([v for r in runs for v in r]) * 1000)
    each = [average(r) for r in runs]
    text = f"{abs(ms)} ms {'later' if ms > 0 else 'earlier'}"
    if len(runs) > 1 and (all(e > 0 for e in each) or all(e < 0 for e in each)):
        return f"[{BAD if ms > 0 else GOOD}]{text}[/]"
    return f"{text} [{SOFT}](not in every run)[/]" if len(runs) > 1 else text


ENOUGH = 300        # words: under that, a group can be 3 points off by chance alone


def summary(heard, lines):
    names = [l["version"] for l in lines]
    speeches = [l["settings"]["speech"] for l in lines]
    first = lines[0]["scores"]
    t = table(("", "left"), *((n, "right") for n in names))
    def row(label, show, better=None):
        """better: +1 if more is better, -1 if less is. Colours only a difference seen in every run."""
        cells = []
        for l in lines:
            s, cell = l["scores"], show(l["scores"])
            if better and s is not first:
                key, sign = better
                a, b = ([sign * v for v in (key(x) if callable(key) else x[key])] for x in (first, s))
                cell = f"[{GOOD}]{cell}[/]" if min(b) > max(a) else f"[{BAD}]{cell}[/]" if max(b) < min(a) else cell
            cells.append(cell)
        t.add_row(label, *cells)
    def part(label, total, right):
        """The right words in a part of the recordings: in grey when there are too few to conclude."""
        result = lambda s: spread(right(s), every(total, right(s)))
        if total >= ENOUGH:
            row(f"{label} [{SOFT}](of {total})[/]", result, (right, 1))
        else:
            row(f"[{SOFT}]{label} (of {total}), too few[/]", lambda s: f"[{SOFT}]{result(s)}[/]")
    for key in dict.fromkeys(k for x in speeches for k in x):   # what makes the versions different
        if len({str(x.get(key)) for x in speeches}) > 1:
            t.add_row("Low CPU mode" if key == "low_cpu" else key.replace("_", " ").capitalize(), *(said(x.get(key)) for x in speeches))
    row(f"Right words [{SOFT}](of {first['words']})[/]", lambda s: spread(s["words_right"], every(s["words"], s["words_right"])), ("words_right", 1))
    for label, key in (("seen in training", "words_seen"), ("never seen", "words_new")):
        if first.get(key):
            part(f"  {label}", first[key], lambda s: s[f"{key}_right"])
    row(f"Right commands [{SOFT}](of {first['commands']})[/]", lambda s: spread(s["commands_right"], every(s["commands"], s["commands_right"])), ("commands_right", 1))
    row("Wrong actions, of those that ran", lambda s: spread(s["wrong_actions"], ran(s)), ("wrong_actions", -1))
    if len(names) > 1:
        t.add_section()
        for label, key in (("Right word written", "words"), ("Right action", "right")):
            t.add_row(label, f"[{SOFT}]reference[/]", *(difference(lab.gaps(heard[names[0]], heard[n], key)) for n in names[1:]))
    for name, groups in first.get("groups", {}).items():
        t.add_section()
        for g in (g for g, _ in training.GROUPS[name][1] if g in groups):
            part(f"{name}: {g}", groups[g]["words"], lambda s: s["groups"][name][g]["right"])
    t.add_section()
    row("Computing, share of the time", lambda s: f"{s['computing']:.0%}")
    return t


def details(heard, clips):
    """What each version did, for each recording where a command is expected or something wrong ran."""
    t = table(("Said", "left"), *((n, "left") for n in heard))
    for clip in clips:
        rows = {n: [h for h in all_ if h["id"] == clip["id"]] for n, all_ in heard.items()}
        if not any(h["expected"] or h["wrong"] for hs in rows.values() for h in hs):
            continue
        cells = []
        for hs in rows.values():
            ok = sum(len(h["right"]) == h["expected"] and not h["wrong"] for h in hs)
            ats = [at for h in hs for at in h["right"].values()]
            text = Text(f"{'✓' if ok == len(hs) else '✗' if not ok else '~'} {ok / len(hs):.0%}", style=GOOD if ok == len(hs) else BAD if not ok else "yellow")
            if ats:
                text.append(f"  {median(ats):.2f} s", style=SOFT)
            wrong = sorted({f"{s['action']} {s.get('name') or ''}".strip() for h in hs for s in h["wrong"]})
            if wrong:
                text.append(f"  wrong: {', '.join(wrong)}", style=BAD)
            cells.append(text)
        t.add_row(clip["text"] if len(clip["text"]) < 60 else clip["text"][:57] + "...", *cells)
    return t


@app.callback(invoke_without_command=True)
def home(context: typer.Context):
    if context.invoked_subcommand:
        return
    screen.print(Panel(Text.assemble(("cad", MAIN), "  the Cadence Lab\n", ("Measures each version the same way", SOFT)), box=box.ROUNDED, border_style="cyan", expand=False))
    t = table(("Command", "left"), ("What it does", "left"))
    for command, what in (("cad run v0 v0-low-cpu", "Same recordings through several versions, side by side"),
                          ("cad history", "Results over time"),
                          ("cad phone", "Real sessions: delays, missed commands, samples"), ("cad label", "Write down what was really said in the sessions"),
                          ("cad hear", "Listen to the doubtful clips, and answer yes or no"), ("cad data", "Training data: is it varied enough"),
                          ("cad train", "Follow a training: progress, scores, money, timeline"),
                          ("cad show v0", "Diagram of a version"), ("cad <command> --help", "The options")):
        t.add_row(command, what)
    screen.print(t)
    past = store.history()
    v = table(("Version", "left"), ("About", "left"), ("Last measured", "left"))
    for name in store.names():
        last = next((l["date"][:10] for l in reversed(past) if l["version"] == name), "never")
        v.add_row(name, store.version(name).get("about", ""), Text(last, style=SOFT))
    screen.print(v)


@app.command()
def run(versions: Annotated[list[str], typer.Argument(help="Files of versions/, without .toml. The others are compared with the first")],
        recordings: Annotated[str, typer.Option("--on", help="Recordings: noisy, quiet, sessions (what the phone saved, training only), massive-dev, fleurs-dev, or names (real voices saying app names: the words are the names). massive-final and fleurs-final: last score only")] = "noisy",
        runs: Annotated[int, typer.Option("--runs", "-n", min=1, max=9, help="How many times each recording is played: one run proves little")] = 4,
        detail: Annotated[bool, typer.Option("--details", "-d", help="Also shows each command")] = False):
    """Play the same recordings to several versions, side by side, and save the scores."""
    try:
        chosen = [store.version(n) for n in dict.fromkeys(versions)]
        with Progress(SpinnerColumn(style="cyan"), TextColumn("{task.description}"), BarColumn(complete_style="cyan"), TextColumn("{task.percentage:.0f}%"),
                      TimeElapsedColumn(), console=screen, transient=True) as bar:
            task = bar.add_task("Listening", total=None)
            heard, lines = lab.run(chosen, recordings, runs, lambda done, total: bar.update(task, completed=done, total=total), categories.vocabulary(recordings),
                                  lambda clips: categories.groups(recordings, clips))
        clips = store.recordings(recordings)
    except store.Problem as problem:
        fail(problem)
    screen.print(Text.assemble((" · ".join(l["version"] for l in lines), MAIN), (f"   {lines[0]['recordings']['count']} {recordings} recordings, {runs} runs, on this computer", SOFT)))
    screen.print(summary(heard, lines))
    if detail:
        screen.print(details(heard, clips))
    if runs > 1:
        screen.print(f"[{SOFT}](a-b): lowest and highest run. Colour: better or worse than {lines[0]['version']} in every run[/]")
    screen.print(f"[{SOFT}]Scores saved in results/lab.jsonl, texts in {store.LAB / (lines[0]['run'] + '.json')}[/]")


@app.command()
def history(version: Annotated[str | None, typer.Argument(help="Only this version")] = None,
            last: Annotated[int, typer.Option("--last", "-l", min=1, help="How many results")] = 20):
    """Show the results over time, with the code behind each one."""
    lines = [l for l in store.history() if version in (None, l["version"])][-last:]
    if not lines:
        fail("Nothing measured yet. Start with: cad run v0")
    t = table(("Date", "left"), ("Version", "left"), ("Words\nheard", "right"), ("Commands\ndone", "right"), ("Wrong\nactions", "right"),
              ("Right\naction", "right"), ("CPU\nused", "right"), *((("Recordings", "left"), ("Code", "left")) if screen.width >= 105 else ()))
    for column in t.columns:
        column.no_wrap = True
    for i, l in enumerate(lines):
        s = l["scores"]
        if i and l["run"] != lines[i - 1]["run"]:
            t.add_section()
        t.add_row(f"{datetime.fromisoformat(l['date']):%d %b %H:%M}", Text(l["version"], style="bold"), share(average(s["words_right"]), s["words"]),
                  share(average(s["commands_right"]), s["commands"]), share(sum(s["wrong_actions"]), sum(ran(s))), compared(l), f"{s['computing']:.0%}",
                  *[Text(f"{l['recordings']['set']} {l['recordings']['count']} ×{l['runs']}", style=SOFT),
                    Text(l["code"]["commit"] + ("*" if l["code"]["changed"] else ""), style=SOFT)][:len(t.columns) - 7])
    screen.print(t)
    notes = ["Words heard     said words that were written correctly",
             "Commands done   known commands that ran the right action",
             "Wrong actions   actions nobody asked for, of all the actions that ran",
             "Right action    how much earlier or later than the first version of the same run,",
             "                on the same recordings (widen the terminal to see which)",
             "CPU used        computing time, as a share of the length of the sound", ""]
    if len(t.columns) == 7:
        notes.append("Widen the terminal to also see the recordings and the code")
    elif any(l["code"]["changed"] for l in lines):
        notes.append("*: the code had changes that were not committed")
    if len({l["recordings"]["id"] for l in lines}) > len({l["recordings"]["set"] for l in lines}):
        notes.append("The recordings, expected actions or list of apps changed between some results")
    screen.print(Text("\n".join(notes), style=SOFT))


@app.command()
def show(version: Annotated[str, typer.Argument(help="A file of versions/, without .toml")]):
    """Draw what a version is made of."""
    try:
        v = store.version(version)
    except store.Problem as problem:
        fail(problem)
    settings = [f"{k.replace('_', ' ')}: {said(x)}" for k, x in v["speech"].items() if k not in ("model", "languages")]
    def box_(title, *lines, colour="cyan"):
        return Panel(Text("\n".join(lines)), title=title, border_style=colour, box=box.ROUNDED, width=38, padding=(0, 1))
    arrow = Text("│\n▼".replace("\n", "\n" + " " * 18), style=SOFT)
    arrow = Text(" " * 18) + arrow
    speech_boxes = [Panel(Text("\n".join([f"language: {l}", *settings])), title=v["speech"]["model"], border_style="magenta", box=box.ROUNDED,
                          width=max(18, 37 // len(v["speech"]["languages"])), padding=(0, 1)) for l in v["speech"]["languages"]]
    actions = [a.replace("_", " ") for a in v["rules"]["actions"]]
    screen.print(Text.assemble((version, MAIN), "  ", (v.get("about", ""), SOFT)))
    screen.print(Group(
        box_("Microphone", "16 kHz, by pieces of 20 ms"), arrow,
        Columns(speech_boxes, padding=(0, 1)), arrow,
        box_("Pauses", "sentence over after a silence"), arrow,
        box_(f"Rules ({v['rules']['kind']})", *(["first language that acts wins"] if len(v["speech"]["languages"]) > 1 else []), "close app names are corrected", colour="yellow"), arrow,
        box_("Actions", ", ".join(actions), colour="green")))
    last = next((l for l in reversed(store.history()) if l["version"] == version), None)
    if last:
        s = last["scores"]
        screen.print(f"[{SOFT}]Last measured {last['date'][:10]}: {share(average(s['commands_right']), s['commands'])} of the commands right, "
                     f"{share(sum(s['wrong_actions']), sum(ran(s)))} of the actions wrong, computing {s['computing']:.0%}[/]")


@app.command()
def phone(device: Annotated[str | None, typer.Option("--device", help="Another device than the plugged phone, for example emulator-5580")] = None):
    """Show the real sessions saved by the app: delays, missed commands and where the samples are."""
    try:
        with screen.status("Reading the sessions", spinner_style="cyan"):
            found, state = pixel.sessions(), pixel.look(device)
    except store.Problem as problem:
        fail(problem)
    count = pixel.samples(found)
    where = Table.grid(padding=(0, 2))
    where.add_row("On this computer", f"{count['usable']} usable, {count['set aside']} set aside for the test set")
    if state:
        when = "" if state["now"] else f" [{SOFT}](seen {datetime.fromisoformat(state['at']):%d %b %H:%M}, not plugged in now)[/]"
        where.add_row("Still on the phone", f"{state['waiting']}{when}")
        where.add_row("Saving", (f"[{GOOD}]on[/]" if state["saving"] else f"[{BAD}]off[/]: nothing new is saved") + when)
    else:
        where.add_row("On the phone", f"[{SOFT}]not known: it is not plugged in[/]")
    screen.print(Panel(where, title="Samples", border_style="cyan", box=box.ROUNDED, expand=False))
    if not found:
        return

    good, bad = pixel.delays(found)
    t = table(("Delay", "left"), ("Half under", "right"), ("9 in 10 under", "right"), title=f"Delays, {len(good)} actions")
    def row(label, values):
        if values:
            ordered = sorted(values)
            t.add_row(label, f"{median(ordered):.0f} ms", f"{ordered[-(-len(ordered) * 9 // 10) - 1]:.0f} ms" if len(ordered) >= 10 else "-")
    direct, waited = [x for x in good if not x["paused"]], [x for x in good if x["paused"]]
    split = [x for x in waited if x["waited"] is not None]
    row(f"Speech, when no silence is needed ({len(direct)})", [x["speech"] for x in direct])
    if split:
        row(f"Speech, before a silence ({len(split)})", [max(0, x["speech"] - x["waited"]) for x in split])
        row(f"Waiting for the silence ({len(split)})", [x["waited"] for x in split])
    row(f"Speech and silence together ({len(waited) - len(split)})", [x["speech"] for x in waited if x["waited"] is None])
    row("Rules", [x["rules"] for x in good])
    row("Running the action", [x["action"] for x in good])
    t.add_section()
    row("Total, from the end of the word", [x["total"] for x in good])
    screen.print(t)

    t = table(("Target (D45)", "left"), ("Now", "right"), ("", "right"), ("Target", "right"))
    def goal(label, part, total, target, sure=True):
        if total:
            t.add_row(label, f"[{SOFT if not sure else GOOD if part / total >= target else BAD}]{part / total:.0%}[/]", f"[{SOFT}]{part} of {total}[/]", f"{target:.0%}")
    goal(f"Actions within {pixel.TARGET_MS} ms of the word", sum(x["total"] <= pixel.TARGET_MS for x in good), len(good), 0.9)
    for title, state_ in (("Training", "usable"), ("Test set", "set aside")):
        written = [s for s in found if s["state"] == state_ and s["then"]]
        for when, key in (("when it happened", "then"), ("today's rules", "today")):
            add = lambda what: sum(s[key][what] for s in written)
            if written:
                t.add_section()
                sure = key == "then" or state_ == "set aside"
                goal(f"{title}, {when}: commands that ran", add("right"), add("commands"), 0.85, sure)
                goal(f"{title}, {when}: actions that were right", add("right"), add("ran"), 0.95, sure)
    screen.print(t)

    t = table(("Session", "left"), ("Length", "right"), ("Ran", "right"), ("Missed", "right"), ("Behind", "right"), ("At worst", "right"), ("Sample", "left"))
    for s in found:
        if s["then"]:
            lost = share(s["then"]["commands"] - s["then"]["right"], s["then"]["commands"])
        else:
            lost = f"[{SOFT}]about {share(s['missed'], s['tries'])}[/]" if s["state"] == "usable" else f"[{SOFT}]hidden[/]"
        t.add_row(f"{s['date']:%d %b %H:%M:%S}", "-" if s["seconds"] is None else f"{s['seconds']:.0f} s", str(sum(s["ran"])), lost,
                  share(s["late"], s["texts"]), "-" if s["behind"] is None else f"{s['behind'] / 1000:.1f} s",
                  s["state"] if s["state"] == "usable" else f"[{SOFT}]{s['state']}[/]")
    screen.print(t)
    notes = ["Missed   commands said that did not run the right action. Scrolling did not",
             "         exist yet in the first sessions",
             "Today    too good to be true for training: the rules were fixed on some of it",
             f"Behind   how often the phone was more than {pixel.TARGET_MS} ms late on the sound",
             "At worst the most it was late"]
    if any(not s["then"] for s in found):
        notes.append(f"{sum(not s['then'] for s in found)} sessions are not written down yet: cad label")
    if bad:
        notes.append(f"{bad} actions left out of the delays: the time of their word is wrong")
    screen.print(Text("\n".join(notes), style=SOFT))


@app.command()
def data(folders: Annotated[list[str] | None, typer.Argument(help="Works copied from the servers, in ~/cadence-models/training/data. Without it: all of them, French and English apart")] = None,
         details: Annotated[bool, typer.Option("--details", help="Also why clips were kept or not, the app names, the actions")] = False):
    """Describe the training data: whether it is varied enough, what is in it, and what was lost."""
    try:
        with screen.status("Looking for new results", spinner_style="cyan") as status:
            there = [training.FOLDER / f for f in folders] if folders else sorted(p.parent for p in training.FOLDER.glob("*/lists"))
            if not there:
                raise store.Problem(f"Nothing in {training.FOLDER} yet")
            works = training.by_language(there)
            found = {lang: training.saved(lang, w, everything=not folders) for lang, w in works.items()}
            new = [lang for lang, (*_, changed) in found.items() if changed]
            stats = {lang: s for lang, (_, s, _, _) in found.items()}
            if new:
                status.update("Calculating " + ", ".join(f"{LANGUAGES[lang]} ({', '.join(found[lang][3])})" for lang in new))
                store.build_rules()
                os.environ |= {f"{kind}_NUM_THREADS": "1" for kind in ("OPENBLAS", "OMP", "MKL")}     # one each: with more, they slow each other down
                with ProcessPoolExecutor(len(new), mp_context=multiprocessing.get_context("spawn")) as pool:
                    jobs = {lang: pool.submit(training.report, lang, works[lang], found[lang][0], found[lang][2]) for lang in new}
                    stats |= {lang: job.result() for lang, job in jobs.items()}
    except store.Problem as problem:
        fail(problem)
    shown = [described(lang, s, found[lang][3], details) for lang, s in stats.items()]
    if len(shown) > 1 and screen.width >= len(shown) * (DATA_WIDTH + 4):
        side = Table.grid(padding=(0, 4))
        side.add_row(*shown)
        shown = [side]
    for one in shown:
        screen.print(one)


BAR, DATA_WIDTH = 20, 80        # characters: a bar of 20 has one per 5%
PARTS = (("█", "cyan"), ("▒", "yellow"), ("░", "magenta"))      # different shapes too, for those who do not see the colours


def bar(value, style, limit=None):
    """A filled bar, with a line where the limit is."""
    full = min(BAR, round(value * BAR))
    cells = [("█", style)] * full + [("░", SOFT)] * (BAR - full)
    if limit is not None:
        cells[min(BAR - 1, round(limit * BAR))] = ("│", "bold white")
    return Text.assemble(*cells)


def split(shares):
    """One bar for groups that make 100% together. The rounding never makes it longer or shorter."""
    ends, total = [0], 0
    for share in shares:
        total += share
        ends.append(round(total * BAR))
    return Text.assemble(*((mark * (b - a), style) for (mark, style), a, b in zip(PARTS, ends, ends[1:])))


def short(n):
    """12345: 12.3k"""
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def total(size):
    return f"{size['hours']:>5.1f} h {short(size['clips']):>5}"


def grid(names):
    t = Table.grid(padding=(0, 1))
    t.add_column(width=names, no_wrap=True)
    t.add_column(width=BAR, no_wrap=True)
    return t


def described(lang, s, changed, details):
    percent = training.percent
    n = len(s["alerts"])
    title = Text.assemble((f"{LANGUAGES[lang]} training data", MAIN), f"   {s['hours_kept']:.1f} h kept · {short(s['clips'])} clips · about {s['voices']} voices · ",
                          (f"{n} alert{'s' * (n != 1)}", BAD if n else GOOD))
    varied = grid(17)
    for name, value, limit, least in training.checks(s):
        fine = training.right(value, limit, least)
        style = GOOD if fine else BAD
        sizes = s["sizes"]
        size = {"Under 3 s": sizes["Length"].get("under 3 s"), "Noisy": sizes["Background"].get("noisy")}.get(name) or sizes.get(name) \
            or sizes["Speed"].get(name.removesuffix(" speed").lower())
        varied.add_row(name, bar(value, style, limit), Text(f"{percent(value, limit):>6}", style=style),
                       total(size) if size else "{} of {}".format(*map(short, s["validation_words"])),
                       Text(f" {limit:>4.0%} at {'least' if least else 'most'}", style=SOFT), Text(" ✓" if fine else " ✗", style=style))
    inside = grid(10)
    for name, groups in s["groups"].items():
        if groups:
            legend = [Text.assemble((mark, style), f" {g} {percent(v or 0)}\n", (f"  {total(s['sizes'][name][g]).strip()}", SOFT))
                      for (mark, style), (g, v) in zip(PARTS, groups.items())]
            inside.add_row(name, split([v or 0 for v in groups.values()]), *legend)
    lost = grid(17)
    lost.add_row("All clips", bar(s["kept"], "cyan"), f"{percent(s['kept']):>6}", f"{s['hours_kept']:>5.1f} of {s['hours_checked']:.1f} h")
    for g, rejected in s["rejected"]["Length"].items():
        part = s["lost"].get(g)
        lost.add_row(g.capitalize(), bar(1 - rejected, "cyan"), f"{percent(1 - rejected):>6}",
                     f"{s['checked'][g] * (1 - rejected):>5.1f} of {s['checked'][g]:.1f} h", Text(f" {percent(part)} of the loss" if part is not None else "", style=SOFT))
    when = datetime.fromisoformat(s["calculated"]).strftime("%d %b %H:%M")
    head = lambda text, more: Text.assemble("\n", (text, "bold"), (f"  {more}", SOFT))
    return Group(title,
                 head("1. Is it varied enough?", "│ is the target. Then hours and clips"), varied,
                 head("2. What is in it?", "share of the hours. Under it: hours and clips"), inside,
                 head("3. What did we lose?", "bar: share of the hours kept"), lost, "",
                 *([more_details(s)] if details else []),
                 Panel(Text("\n".join(s["alerts"]) or "Nothing"), title="Alerts", border_style=BAD if n else GOOD, box=box.ROUNDED, expand=False),
                 Text(f"Calculated now. New: {', '.join(changed)}" if changed else f"Up to date: nothing new since {when}", style=SOFT), "")


def more_details(s):
    parts = lambda d: "  ".join(f"{k} {'-' if v is None else training.percent(v)}" for k, v in d.items()) or "-"
    t = Table.grid(padding=(0, 2))
    t.add_column(width=21)
    t.add_column(max_width=DATA_WIDTH - 23)
    t.add_row("Hours", f"{s['hours_kept']:.2f} h kept of {s['hours_checked']:.2f} h, {s['clips']} clips, {s['videos']} videos")
    t.add_row("Kept or not, why", parts(s["why"]))
    t.add_row("Source", parts(s["source"]))
    t.add_row("Different words", str(s["different_words"]))
    t.add_row("Kept, by background", parts({g: 1 - v for g, v in s["rejected"]["Background"].items()}))
    t.add_row("The app would act on", "  ".join(f"{a} {n}" for a, n in s["actions"].items()) or "no clip")
    t.add_row("App names", "  ".join(f"{a} {n}" for a, n in list(s["apps"].items())[:12]) or "none")
    if any(s["removed"].values()):
        t.add_row("Left out when merging", "  ".join(f"{k}: {n} clips" for k, n in s["removed"].items() if n))
    return Group(Text("Details", style="bold"), t, "")


HIGH = 6           # lines of a curve


def curve(lines, width=60):
    """Several series on the same scale, one mark each. The lowest and the highest value are written on the left."""
    values = [v for _, points in lines for _, v in points if v == v]
    low, high, last = min(values), max(values), max(at for _, points in lines for at, _ in points) or 1
    cells = [[(" ", "")] * width for _ in range(HIGH)]
    for (mark, style), points in lines:
        for at, v in points:
            if v == v:
                cells[HIGH - 1 - round((v - low) / ((high - low) or 1) * (HIGH - 1))][round(at / last * (width - 1))] = (mark, style)
    rows = [Text.assemble((f"{high if i == 0 else low:>7.3f} " if i in (0, HIGH - 1) else " " * 8, SOFT), ("│", SOFT), *row) for i, row in enumerate(cells)]
    end = f"step {last}"
    return Group(*rows, Text(" " * 8 + "└" + "─" * width, style=SOFT), Text(f"{'0':>10}{end:>{width - 1}}", style=SOFT))


def hours(seconds):
    return "-" if seconds is None else f"{seconds / 60:.0f} min" if seconds < 5400 else f"{seconds / 3600:.1f} h"


@app.command()
def train(training_: Annotated[str | None, typer.Argument(metavar="[TRAINING]", help="A file of training/runs/, without .toml. Without it: the one with the latest news")] = None,
          every_event: Annotated[bool, typer.Option("--all", "-a", help="The whole timeline, not only the last 12 events")] = False):
    """Follow a training: how far it is, whether it learns, what it costs, and everything that was done."""
    try:
        s = follow.settings(training_)
        screen.print(followed(s, follow.read(s), every_event))
    except store.Problem as problem:
        fail(problem)


def followed(s, state, every_event=False):
    found, money = follow.problems(s, state), state["money"]
    head = lambda text, more: Text.assemble("\n", (text, "bold"), (f"  {more}", SOFT))
    title = Text.assemble((f"Training {s['name']}", MAIN), f"   {s['about']}  ", (f"{len(found)} problem{'s' * (len(found) != 1)}", BAD if found else GOOD))
    far = grid(17)
    for name, run in state["runs"].items():
        at, steps = follow.step(run), run["steps"]
        status = "not started" if not run["times"] else "finished" if run["ended"] == 0 else "stopped" if run["ended"] else f"{hours(follow.left(run))} left"
        far.add_row(name, bar(min(1, at / steps), "cyan"), f"{at / steps:>6.0%}", f"step {at} of {steps}", Text(status, style=SOFT))
    if money:
        limit, gone = s["budget"]["dollars"], follow.spent(money)
        far.add_row("Money", bar(min(1, gone / limit), GOOD if gone <= limit - s["budget"]["stop_at"] else BAD, 1 - s["budget"]["stop_at"] / limit), f"{gone / limit:>6.0%}",
                    f"${gone:.2f} of ${limit}", Text(f"${money[-1]['balance']:.2f} left, ${money[-1]['per_hour']:.2f} per hour", style=SOFT))
    parts = [title, head("1. How far is it?", "│ is where everything stops"), far, head("2. Does it learn?", "the error at each check: lower is better")]
    for name, run in state["runs"].items():
        for source in ("ordinary", "generated"):
            shown = [(mark, points) for mark, points in ((("●", "cyan"), follow.series(run, f"{source} seen")), (("○", "yellow"), follow.series(run, f"{source} new"))) if points]
            if shown:
                parts += [Text.assemble(f"\n{name}, {source} clips   ", ("●", "cyan"), " used in training  ", ("○", "yellow"), " never used"), curve(shown)]
    if len(parts) == 4:
        parts.append(Text("No check yet", style=SOFT))
    words = grid(17)
    for name in dict.fromkeys(x["set"] for x in state["today"]):
        before = follow.today(state, name)
        words.add_row(Text(name, style="bold"), bar(before, SOFT), f"{before:>6.1%}", Text("today's model", style=SOFT))
        for run_name, run in state["runs"].items():
            if scores := follow.by_set(run["scores"], name):
                now = scores[max(scores)]
                style = GOOD if now >= before else BAD if now < before - s["watch"]["lost"] else "yellow"     # a small loss is allowed
                words.add_row(f"  {run_name.removeprefix(s['name'] + '-')}", bar(now, style, before), Text(f"{now:>6.1%}", style=style),
                              Text(" → ".join(f"{scores[k]:.1%}" for k in sorted(scores)[-4:]) + f"  step {max(scores)}", style=SOFT))
    parts += [head("3. Right words", "│ is today's model. Then the last checks"), words if state["today"] else Text("Not measured yet", style=SOFT)]
    events = state["events"] if every_event else state["events"][-12:]
    line = Table.grid(padding=(0, 1))
    for width in (12, 1, 6):
        line.add_column(width=width, no_wrap=True)
    line.add_column(max_width=DATA_WIDTH - 22)
    for i, e in enumerate(events):
        who = "" if e["run"] == "all" else e["run"].removeprefix(s["name"] + "-")
        line.add_row(Text(follow.when(e["time"]), style=SOFT), Text("●", style=follow.KINDS[e["kind"]]), who,
                     Text.assemble((e["what"], follow.KINDS[e["kind"]] if e["kind"] in ("problem", "action", "decision", "done") else ""), (f"\n{e['why']}" if e["why"] else "", SOFT)))
    legend = Text.assemble(*(x for k, colour in follow.KINDS.items() for x in (("● ", colour), (f"{k}  ", SOFT))))
    hidden = len(state["events"]) - len(events)
    parts += [head("4. Timeline", f"{hidden} earlier: --all" if hidden else "what happened, and why"), *([line, legend] if events else [Text("Nothing yet", style=SOFT)]), "",
              Panel(Text("\n".join(f"{run or s['name']}: {text}" for run, _, text in found) or "Nothing"), title="Problems", border_style=BAD if found else GOOD, box=box.ROUNDED, expand=False)]
    news = [t for run in state["runs"].values() for _, t in run["times"][-1:]] + [m["time"] for m in money[-1:]]
    parts.append(Text(f"Last news: {follow.when(max(news))}" if news else "Not started", style=SOFT))
    return Group(*parts, "")


KINDS = {"1": ("open an app", "open_app"), "2": ("go back", "go_back"), "3": ("home screen", "go_home"), "4": ("scroll down", "scroll_down"),
         "5": ("scroll up", "scroll_up"), "6": ("stop", "stop"), "7": ("something the app cannot do yet", "other")}


def sentence(expect):
    label = next((l for l, a in KINDS.values() if a == expect["action"]), expect["action"])
    return f"open {expect['name']}" if expect["action"] == "open_app" else label


def expected(session, said):
    """The action for a typed command: the rules propose, the user decides."""
    guess, apps = labels.action(session, said)
    if guess.get("action"):
        screen.print(f"  → [{GOOD}]{sentence(guess)}[/]")
        if typer.confirm("  Right?", default=True):
            return guess
    screen.print("  " + "  ".join(f"[{MAIN}]{k}[/] {l}" for k, (l, _) in KINDS.items()))
    while (kind := typer.prompt("  What should happen")) not in KINDS:
        pass
    if KINDS[kind][1] != "open_app":
        return {"action": KINDS[kind][1]}
    plain = {a.replace("\xa0", " ").lower(): a for a in apps}
    while True:
        name = typer.prompt("  Which app").strip()
        near = [a for p, a in plain.items() if name.lower() in p]
        if name.lower() in plain or len(near) == 1:
            return {"action": "open_app", "name": plain.get(name.lower()) or near[0]}
        screen.print(f"  Not found on the phone. Close: {', '.join(near) or 'none'}. Typed name kept if you confirm")
        if typer.confirm(f"  Keep {name}?", default=False):
            return {"action": "open_app", "name": name}


@app.command()
def hear(subject: Annotated[str | None, typer.Argument(help="Only this subject. Without it: everything that waits")] = None):
    """Listen to the doubtful clips one by one, and answer yes or no."""
    try:
        left = {s: clips for s, clips in ears.waiting().items() if subject in (None, s)}
        if not left:
            screen.print(f"[{GOOD}]Nothing to listen to[/]")
            return
        total, number = sum(map(len, left.values())), 0
        for name, clips in left.items():
            for clip in clips:
                number += 1
                screen.print(Panel(Text(clip["question"], style="bold"), title=f"{name}, {number} of {total}", border_style="cyan", box=box.ROUNDED, expand=False))
                ears.play(clip["sound"])
                while (typed := typer.prompt("y: yes, n: no, Enter: play again, q: stop here. Or type a remark", default="", show_default=False).strip()) == "":
                    ears.play(clip["sound"])
                if typed.lower() == "q":
                    screen.print(f"[{SOFT}]Saved. cad hear continues from here[/]")
                    return
                ears.save(name, clip, typed)
        screen.print(f"[{GOOD}]Done.[/] Tell the agent that you have finished")
    except store.Problem as problem:
        fail(problem)


@app.command()
def label(session: Annotated[str | None, typer.Argument(help="A session, by its number. Without it: every session not written down yet")] = None):
    """Listen to the saved sessions and write down what was really said. Test set: the texts stay between you and this command."""
    try:
        aside = pixel.set_aside()
        written = pixel.labels(aside)
        names = [session] if session else [p.stem for p in sorted(pixel.COLLECTED.glob("*.jsonl")) if p.stem.isdigit() and p.stem not in written]
        if session and not (pixel.COLLECTED / f"{session}.jsonl").exists():
            raise store.Problem(f"No session {session} in {pixel.COLLECTED}")
        if not names:
            screen.print(f"[{GOOD}]Every session is written down[/]")
            return
        store.build_rules()
        for number, name in enumerate(names, 1):
            with screen.status(f"Session {number} of {len(names)}: the speech models listen", spinner_style="cyan"):
                texts = labels.heard(name)
            path = pixel.labels_file(name, aside)
            all_ = json.loads(path.read_text()) if path.exists() else {}
            if session and name in all_ and all_[name].get("done", True) and not typer.confirm("Already written down. Start again?", default=False):
                return
            entry = all_.get(name) if name in all_ and not all_[name].get("done", True) else {"commands": [], "next": 0, "done": False}
            pieces = labels.parts(texts, labels.seconds(name))
            for i, (start, end) in list(enumerate(pieces))[entry["next"]:]:
                show_ = Table.grid(padding=(0, 2))
                for model, text in labels.within(texts, start, end).items():
                    if text:
                        show_.add_row(f"[{SOFT}]{model}[/]", Text(text))
                screen.print(Panel(show_, title=f"Session {number}/{len(names)}, part {i + 1}/{len(pieces)}", border_style="cyan", box=box.ROUNDED, expand=False))
                labels.play(name, start, end)
                while (said_ := typer.prompt("Commands said, separated by ; (Enter: none, r: play again, q: stop here)", default="", show_default=False).strip()) == "r":
                    labels.play(name, start, end)
                if said_ == "q":
                    screen.print(f"[{SOFT}]Saved. cad label continues from here[/]")
                    return
                entry["commands"] += [{"at": round(start, 1), "said": c.strip(), "expect": expected(name, c.strip()), "checked": True} for c in said_.split(";") if c.strip()]
                entry["next"] = i + 1
                all_[name] = entry
                store.save(path, all_)
            entry["done"] = True
            all_[name] = entry
            store.save(path, all_)
        screen.print(f"[{GOOD}]Done.[/] cad phone shows the new scores")
    except store.Problem as problem:
        fail(problem)
