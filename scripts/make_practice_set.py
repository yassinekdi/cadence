#!/usr/bin/env python3
"""Writes the French practice set (D55): data/practice.json and docs/design/practice-set.md.
Each sentence is a list of (words, expected answer after each of these words). A number instead of words is a pause.
Refuses to write if a sentence is also in the test set, and prints only those sentences."""
import json, re, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).parent.parent
W = {"out": "WAIT"}

def act(action, **k): return {"out": "ACT", "action": action, **k}
def prep(action, needs, **k): return {"out": "PREPARE", "action": action, **k, "needs": needs}
def cannot(reason, **k): return {"out": "CANNOT", "reason": reason, **k}
def app(name, **k): return act("open_app", app=name, **k)
def tap(n): return act("tap", element=n)
def call(name, **k): return prep("call", "confirmation", contact=name, **k)
def timer(needs="duration", **k): return prep("set_timer", needs, **k)
def message(needs, name, text=""): return prep("send_message", needs, contact=name, text=text)

def text(words, make):
    """Words that are text: the answer grows with each one."""
    w = words.split()
    return [(x, make(" ".join(w[:i + 1]))) for i, x in enumerate(w)]

def search(words):
    return [*text(words, lambda t: prep("search", "end", text=t)), (0.5, act("search", text=words))]

def write(words):
    return [*text(words, lambda t: prep("type_text", "end", text=t)), (0.5, act("type_text", text=words))]

def duration(before, unit, seconds):
    return [(before, timer()), (unit, timer("end", seconds=seconds)), (0.5, act("set_timer", seconds=seconds))]

TO = prep("send_message", "contact")
CALLING = [{"action": "call", "contact": "Marie Dupont", "status": "waiting"}]
SENDING = [{"action": "send_message", "contact": "Marie Dupont", "text": "je suis en retard", "status": "waiting"}]

# (group, screen, steps, options). "misheard": a word is spelled as speech recognition may write it
S = [
    ("simple", "settings_display", [("revient en", W), ("arrière", act("go_back"))], {"misheard": "reviens"}),
    ("simple", "maps_search", [("retourne à", W), ("l'accueil", act("go_home"))], {}),
    ("simple", "clock_timer", [("va sur l'écran", W), ("d'accueil", act("go_home"))], {}),
    ("simple", "settings", [("descends", act("scroll_down")), ("un peu", W)], {}),
    ("simple", "settings_display", [("fait défiler vers le", W), ("haut", act("scroll_up"))], {"misheard": "fais"}),
    ("simple", "home", [("ouvre", W), ("whatsapp", app("WhatsApp")), ("s'il te plaît", W)], {}),
    ("simple", "maps", [("va dans les", W), ("paramètres", app("Settings"))], {}),
    ("simple", "home", [("ouvre", W), ("télégramme", app("Telegram"))], {"misheard": "Telegram"}),
    ("simple", "home", [("ouvre", W), ("message", app("Messages"))], {"misheard": "Messages"}),
    ("simple", "settings", [("appuie sur", W), ("applications", tap(5))], {}),
    ("simple", "maps", [("appui sur", W), ("calques", tap(14))], {"misheard": "appuie"}),
    ("simple", "phone_dial", [("appuie sur", W), ("appeler", prep("tap", "confirmation", element=16))], {}),
    ("simple", "messages_write", [("écrit", W), *write("on arrive bientôt")], {"misheard": "écris"}),
    ("simple", "maps", [("cherche", W), *search("une boulangerie ouverte")], {}),
    ("simple", "home", [("cherche", W), *search("horaires de la piscine")], {}),
    ("simple", "home", [("augmente le", W), ("volume", act("volume_up"))], {}),
    ("simple", "maps", [("baisse un peu le", W), ("son", act("volume_down"))], {}),
    ("simple", "home", [("allume la", W), ("lampe", act("flashlight_on")), ("de poche", W)], {}),
    ("simple", "home", [("coupe la", W), ("lampe", act("flashlight_off"))], {}),
    ("simple", "home", [("mets un", W), *duration("minuteur de 15", "minutes", 900)], {}),
    ("simple", "clock_timer", [("mais un", W), *duration("minuteur de vingt deux", "minutes", 1320)], {"misheard": "mets"}),
    ("simple", "home", [("mets un", W), ("minuteur s'il te plaît", timer()), (2.0, timer())], {}),
    ("simple", "home", [("envoie un", W), ("message à", TO), ("paul pour dire", message("text", "Paul Martin")),
                        *text("je pars maintenant", lambda t: message("end", "Paul Martin", t)),
                        (0.5, message("confirmation", "Paul Martin", "je pars maintenant"))], {}),
    ("simple", "home", [("envoie un", W), ("message à sophie", TO), ("leroy", message("text", "Sophie Leroy")),
                        (2.0, message("text", "Sophie Leroy"))], {}),
    ("simple", "home", [("appelle sophie", W), ("bernard", call("Sophie Bernard"))], {}),
    ("simple", "home", [("appelle sophie s'il te plaît", W),
                        (0.5, prep("call", "contact", choices=["Sophie Bernard", "Sophie Leroy"]))], {}),
    ("simple", "settings", [("appel", W), ("marie", call("Marie Dupont"))], {"misheard": "appelle"}),
    ("simple", "maps", [("stop", act("stop")), ("merci", W)], {}),

    ("trap", "home", [("monte un peu le", W), ("son", act("volume_up"))], {}),
    ("trap", "settings", [("remonte tout en", W), ("haut", act("scroll_up"))], {}),
    ("trap", "home", [("lance google", W), (0.5, app("Google"))], {}),
    ("trap", "home", [("ouvre google", W), ("map", app("Maps"))], {"misheard": "Maps"}),
    ("trap", "home", [("mets un", W), ("minuteur de deux", timer()), ("heures", timer("end", seconds=7200)),
                      ("quinze", timer("end", seconds=8100)), (0.5, act("set_timer", seconds=8100))], {}),
    ("trap", "messages_write", [("envoie le message", W), (0.5, prep("tap", "confirmation", element=7))], {}),
    ("trap", "maps", [("cherche", W), *search("hôtel et restaurant à lyon")], {}),

    ("not_possible", "home", [("ouvre deezer", W), (0.5, cannot("app_not_found", name="deezer"))], {}),
    ("not_possible", "settings", [("lance google agenda", W), (0.5, cannot("app_not_found", name="google agenda"))], {}),
    ("not_possible", "home", [("envoie un", W), ("message à nicolas", TO),
                              (0.5, cannot("contact_not_found", name="nicolas"))], {}),
    ("not_possible", "maps", [("appel julien", W), (0.5, cannot("no_number", name="Julien Moreau"))], {"misheard": "appelle"}),
    ("not_possible", "settings", [("appuie sur bluetooth", W), (0.5, cannot("element_not_found", name="bluetooth"))], {}),
    ("not_possible", "settings", [("écris bonjour tout le monde", W), (0.5, cannot("no_text_field"))], {}),
    ("not_possible", "home", [("appelle marie dupont", W), (0.5, cannot("permission_missing", name="contacts"))],
     {"refused": ["contacts"]}),
    ("not_possible", "home", [("commande une pizza", W), (0.5, cannot("unsupported"))], {}),

    ("correction", "home", [("ouvre", W), ("chrome", app("Chrome")), ("non", W), ("maps", app("Maps", replaces_last=True))], {}),
    ("correction", "home", [("appelle", W), ("paul", call("Paul Martin")), ("non", W),
                            ("marie", call("Marie Dupont", replaces_last=True))], {}),
    ("correction", "home", [("annule ça", W), (0.5, act("undo"))], {"history": [{"action": "volume_down"}]}),
    ("correction", "maps", [("annule", W), ("tout", act("undo", all=True)), ("ce que tu as fait", W)],
     {"history": [{"action": "volume_up"}, {"action": "open_app", "app": "Maps"}]}),
    ("correction", "messages_write", [("oui", act("confirm")), ("vas-y", W)], {"history": SENDING}),
    ("correction", "phone_dial", [("non laisse tomber", W), (0.5, act("cancel"))], {"history": CALLING}),

    ("two_actions", "home", [("ouvre", W), ("telegram", app("Telegram")), ("et monte le", W), ("son", act("volume_up"))], {}),
    ("two_actions", "home", [("ouvre", W), ("maps", app("Maps")), ("et cherche", W), *search("une pharmacie")], {}),
    ("two_actions", "maps", [("éteins la", W), ("lampe", act("flashlight_off")), ("puis va à", W),
                             ("l'accueil", act("go_home"))], {}),

    ("hesitation", "home", [("ouvre euh", W), (1.0, W), ("les", W), ("réglages", app("Settings"))], {}),
    ("hesitation", "home", [("mets un", W), ("minuteur de euh", timer()), (1.0, timer()), *duration("quarante", "secondes", 40)], {}),

    ("not_a_command", "home", [("j'ai appelé marie hier soir", W), (0.5, W)], {}),
    ("not_a_command", "maps", [("on ouvre le magasin à neuf heures", W), (0.5, W)], {}),
    ("not_a_command", "home", [("il faut que je retourne au bureau", W), (0.5, W)], {}),
    ("not_a_command", "messages_write", [("le message de paul était drôle", W), (0.5, W)], {}),
    ("not_a_command", "home", [("non je ne pense pas venir demain", W), (0.5, W)], {}),
    ("not_a_command", "home", [("la lampe du salon est cassée", W), (0.5, W)], {}),
]

TITLES = {"simple": "Simple commands", "trap": "Traps", "not_possible": "Not possible",
          "correction": "Corrections, undo, yes/no answers", "two_actions": "Two actions in one sentence",
          "hesitation": "Hesitations", "not_a_command": "Not a command"}

def build(i, group, screen, parts, options):
    steps, t = [], 0
    for heard, expect in parts:
        for h in [heard] if isinstance(heard, float) else heard.split():
            t = round(t + (h if isinstance(h, float) else 0.3), 2)
            steps.append({"t": t, "pause" if isinstance(h, float) else "word": h, "expect": expect})
    return {"id": f"p-fr-{i:02}", "lang": "fr", "tags": [group] + ["misheard"] * ("misheard" in options), "screen": f"fr_{screen}",
            "history": options.get("history", []), **({"refused": options["refused"]} if "refused" in options else {}), "steps": steps}

def sentence(x): return " ".join(s["word"] for s in x["steps"] if "word" in s)

def plain(s):
    s = unicodedata.normalize("NFD", s.lower())
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).split())

def describe(e, screen):
    k = {a: b for a, b in e.items() if a not in ("out", "action", "reason", "needs")}
    if "element" in k:
        k["element"] = next(n["text"] for n in screen["elements"] if n["id"] == k["element"])
    detail = ", ".join("replaces the last action" if a == "replaces_last" else "everything" if a == "all" else
                       " or ".join(b) if a == "choices" else f"{b} s" if a == "seconds" else str(b) for a, b in k.items() if b != "")
    needs = {"confirmation": "asks for a yes", "text": "asks for the text", "duration": "asks how long",
             "contact": "asks which one"}.get(e.get("needs"), "")
    name = f"CANNOT {e['reason']}" if e["out"] == "CANNOT" else e["action"]
    return f"{name}{f' ({detail})' if detail else ''}{f', {needs}' if needs else ''}"

def main():
    sys.path.insert(0, str(ROOT / "eval"))
    from replay import results
    screens = json.loads((ROOT / "data/test_screens.json").read_text())
    tests = {plain(sentence(x)) for x in json.loads((ROOT / "data/test.json").read_text())}
    data = [build(i + 1, *s) for i, s in enumerate(S)]
    both = [sentence(x) for x in data if plain(sentence(x)) in tests]
    if both:
        sys.exit("Also in the test set, change them:\n" + "\n".join(both))
    rows = []
    for x in data:
        rows.append(f'  {{{", ".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in x.items() if k != "steps")}, "steps": [\n'
                    + ",\n".join(f"    {json.dumps(s, ensure_ascii=False)}" for s in x["steps"]) + "\n  ]}")
    (ROOT / "data/practice.json").write_text("[\n" + ",\n\n".join(rows) + "\n]\n")
    md = ["# French practice set", "", "Status: approved on 2026-12-26 (D63).", "",
          f"{len(data)} sentences used to write and fix the French rules (D55, D62). None is in the test set. "
          "Generated by `scripts/make_practice_set.py`: change the sentences there, not here.", "",
          "\"When\" is the word or silence after which the phone should answer. "
          "\"Misheard\" sentences have a word spelled as speech recognition may write it, with the real word in brackets."]
    for group, title in TITLES.items():
        md += ["", f"## {title}", "", "| ID | Heard | Screen | When | Expected |", "|---|---|---|---|---|"]
        for x, (g, _, _, options) in zip(data, S):
            if g != group:
                continue
            found = results([s["expect"] for s in x["steps"]])
            when = "<br>".join(f'"{s["word"]}"' if "word" in s else f"{s['pause']} s silence" for s in (x["steps"][i] for i, _ in found))
            heard = sentence(x) + (f" [{options['misheard']}]" if "misheard" in options else "")
            before = "; ".join(h["action"] + (" waiting for a yes" if "status" in h else "") for h in x["history"])
            extra = (f" (before: {before})" if before else "") + (" (contacts refused)" if "refused" in x else "")
            md.append(f"| {x['id']} | {heard}{extra} | {x['screen'][3:]} | {when or '-'} | "
                      + ("<br>".join(describe(a, screens[x["screen"]]) for _, a in found) or "nothing") + " |")
    (ROOT / "docs/design/practice-set.md").write_text("\n".join(md) + "\n")
    print(f"{len(data)} sentences written, none in the test set")

if __name__ == "__main__":
    main()
