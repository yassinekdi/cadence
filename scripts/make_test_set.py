#!/usr/bin/env python3
"""Writes the test set from the sentences below (docs/plan/step1.md, part 4):  scripts/make_test_set.py
Creates data/test_screens.json (short form of the captured screens), data/test.json and docs/design/test-set.md."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent.parent
PHONE = json.loads((ROOT / "data/phone.json").read_text())
SCREENS = {  # name in the test set -> capture
    **{f"fr_{n}": f"pixel6a_fr/{n}" for n in ("home", "settings", "settings_display", "phone_dial", "messages_write", "clock_timer", "maps", "maps_search")},
    **{f"en_{n}": f"pixel6a/{n}" for n in ("home", "settings", "messages_write", "maps", "youtube_video")},
    **{f"en_small_{n}": f"small_test_only/{n}" for n in ("contacts", "maps_search", "phone_dial", "settings_display")},
}

# --- Screens: named controls, and texts that are not inside a control ---

def is_control(n): return n.get("clickable") or n.get("editable") or "checked" in n
def own_name(n): return n.get("text") or n.get("desc") or n.get("hint")
def visible(n):
    x1, y1, x2, y2 = n["bounds"]
    return not n.get("hidden") and x2 > x1 and y2 > y1

def name(n):
    if own_name(n):
        return own_name(n)
    for c in n.get("children", []):
        if not is_control(c) and visible(c) and name(c):
            return name(c)

def elements(n, inside=False):
    if visible(n):
        if is_control(n) and name(n):
            yield "input" if n.get("editable") else "switch" if "checked" in n else "button", name(n)
        elif not is_control(n) and own_name(n) and not inside:
            yield "text", own_name(n)
    for c in n.get("children", []):
        yield from elements(c, inside or bool(is_control(n)))

APPS = {"nexuslauncher": "Home", "settings": "Settings", "dialer": "Phone", "contacts": "Contacts", "messaging": "Messages",
        "deskclock": "Clock", "maps": "Maps", "youtube": "YouTube"}
screens = {}
for key, path in SCREENS.items():
    capture = json.loads((ROOT / f"data/screens/{path}.json").read_text())
    found = dict.fromkeys(elements(capture["tree"]))  # the same control is sometimes listed twice
    screens[key] = {"app": APPS[capture["package"].split(".")[-1]], "source": path, "elements": [
        {"id": i, "type": t, "text": text.replace("\xa0", " ")} for i, (t, text) in enumerate(found, 1)]}

# --- Short ways to write the expected answers ---

WAIT = {"out": "WAIT"}
PAUSE, LONG = 0.5, 2.0  # D28

def act(action, **f): return {"out": "ACT", "action": action, **f}
def prep(action, needs, **f): return {"out": "PREPARE", "action": action, **f, "needs": needs}
def cannot(reason, **f): return {"out": "CANNOT", "reason": reason, **f}
def app(n, **f): return act("open_app", app=n, **f)

def typed(action, words, **f):
    """The text grows word by word: PREPARE at each one."""
    ws = words.split()
    return [(w, prep(action, "end", **f, text=" ".join(ws[:i + 1]))) for i, w in enumerate(ws)]

def search(verb, words):
    """'search for' already announces a text; a verb alone ('cherche') never opens anything."""
    first, *rest = verb.split()
    return [(first, WAIT), *[(w, prep("search", "text", text="")) for w in rest],
            *typed("search", words), (PAUSE, act("search", text=words))]

def timer(before, word, link, number, unit, seconds):
    need = prep("set_timer", "duration")
    return [(before, WAIT), (word, need), (link, need), (number, need),
            (unit, prep("set_timer", "end", seconds=seconds)), (PAUSE, act("set_timer", seconds=seconds))]

def message(before, to, who, contact, link, words):
    m = {"contact": contact}
    return [(before, WAIT), ("message", prep("send_message", "contact")), (to, prep("send_message", "contact")),
            (who, prep("send_message", "text", **m, text="")), (link, prep("send_message", "text", **m, text="")),
            *typed("send_message", words, **m), (PAUSE, prep("send_message", "confirmation", **m, text=words))]

def call(contact, **f): return prep("call", "confirmation", contact=contact, **f)
def tap(text, screen): return act("tap", element=find(screen, text))
def find(screen, text):
    ids = [e["id"] for e in screens[screen]["elements"] if e["text"] == text and e["type"] != "text"]
    assert len(ids) == 1, (screen, text, ids)
    return ids[0]

def talk(words): return [(words, WAIT), (PAUSE, WAIT)]

MARIE, PAUL = "Marie Dupont", "Paul Martin"
SOPHIES = ["Sophie Bernard", "Sophie Leroy"]
WAITING_CALL = [{"action": "call", "contact": MARIE, "status": "waiting"}]
WAITING_SMS = [{"action": "send_message", "contact": MARIE, "text": "hello", "status": "waiting"}]
OPENED_MAPS = [{"action": "open_app", "app": "Maps"}]
CHAIN = [{"action": "volume_up"}, *OPENED_MAPS]

# --- The sentences: group, screen, steps, then optional history or extra fields ---
# A step is (words, answer after each of them) or (seconds of silence, answer).

FR = [
    ("simple", "fr_settings", [("retour", act("go_back"))]),
    ("simple", "fr_settings", [("va à l'accueil", [WAIT, WAIT, act("go_home")])]),
    ("simple", "fr_maps", [("accueil", act("go_home"))]),
    ("simple", "fr_settings", [("descends", act("scroll_down"))]),
    ("simple", "fr_settings_display", [("fais défiler vers le bas", [WAIT] * 4 + [act("scroll_down")])]),
    ("simple", "fr_settings_display", [("remonte", WAIT), (PAUSE, act("scroll_up"))]),
    ("simple", "fr_home", [("ouvre", WAIT), ("whatsapp", app("WhatsApp"))]),
    ("simple", "fr_home", [("ouvre les", WAIT), ("paramètres", app("Settings"))]),
    ("simple", "fr_maps", [("ouvre", WAIT), ("chrome", app("Chrome")), ("s'il te plaît", WAIT)]),
    ("simple", "fr_settings", [("appuie sur", WAIT), ("notifications", tap("Notifications", "fr_settings"))]),
    ("simple", "fr_settings", [("appuie sur", WAIT), ("réseau", tap("Réseau et Internet", "fr_settings")), ("et internet", WAIT)]),
    ("simple", "fr_messages_write", [("appuie sur", WAIT), ("envoyer", prep("tap", "confirmation", element=find("fr_messages_write", "Envoyer un SMS")))]),
    ("simple", "fr_messages_write", [("écris", WAIT), *typed("type_text", "je suis en route"), (PAUSE, act("type_text", text="je suis en route"))]),
    ("simple", "fr_messages_write", [("envoie", WAIT), (PAUSE, prep("tap", "confirmation", element=find("fr_messages_write", "Envoyer un SMS")))]),
    ("simple", "fr_maps", search("cherche", "une pharmacie ouverte")),
    ("simple", "fr_home", search("cherche", "recette de crêpes")),
    ("simple", "fr_home", [("monte le", WAIT), ("son", act("volume_up"))]),
    ("simple", "fr_maps", [("baisse le", WAIT), ("volume", act("volume_down"))]),
    ("simple", "fr_settings", [("remonte le", WAIT), ("son", act("volume_up"))]),
    ("simple", "fr_home", [("allume la", WAIT), ("lampe", act("flashlight_on"))]),
    ("simple", "fr_home", [("éteins la", WAIT), ("lampe", act("flashlight_off")), ("torche", WAIT)]),
    ("simple", "fr_home", timer("mets un", "minuteur", "de", "dix", "minutes", 600)),
    ("simple", "fr_clock_timer", timer("mets un", "minuteur", "de", "trente", "secondes", 30)),
    ("simple", "fr_home", message("envoie un", "à", "paul", PAUL, "pour dire", "j'arrive dans cinq minutes")),
    ("simple", "fr_home", [("envoie un", WAIT), ("message à", prep("send_message", "contact")), ("marie", prep("send_message", "text", contact=MARIE, text="")),
                           (LONG, prep("send_message", "text", contact=MARIE, text=""))]),
    ("simple", "fr_home", [("appelle", WAIT), ("marie", call(MARIE))]),
    ("simple", "fr_maps", [("appelle", WAIT), ("paul martin", call(PAUL))]),
    ("simple", "fr_settings", [("stop", act("stop"))]),

    ("trap", "fr_settings", [("monte", WAIT), (PAUSE, act("scroll_up"))]),
    ("trap", "fr_home", [("ouvre google", WAIT), (PAUSE, app("Google"))]),
    ("trap", "fr_home", [("mets un", WAIT), ("minuteur de quarante cinq", prep("set_timer", "duration")), ("minutes", prep("set_timer", "end", seconds=2700)), (PAUSE, act("set_timer", seconds=2700))]),
    ("trap", "fr_home", [("mets un", WAIT), ("minuteur d'une", prep("set_timer", "duration")), ("heure", prep("set_timer", "end", seconds=3600)), ("trente", prep("set_timer", "end", seconds=5400)), (PAUSE, act("set_timer", seconds=5400))]),
    ("trap", "fr_home", search("cherche", "sel et poivre")),
    ("trap", "fr_home", [("appelle sophie", WAIT), (PAUSE, prep("call", "contact", choices=SOPHIES))]),
    ("trap", "fr_home", [("appelle sophie", WAIT), ("leroy", call("Sophie Leroy"))]),

    ("not_possible", "fr_home", [("ouvre instagram", WAIT), (PAUSE, cannot("app_not_found", name="instagram"))]),
    ("not_possible", "fr_home", [("appelle thomas", WAIT), (PAUSE, cannot("contact_not_found", name="thomas"))]),
    ("not_possible", "fr_home", [("appelle julien", WAIT), (PAUSE, cannot("no_number", name="Julien Moreau"))]),
    ("not_possible", "fr_settings", [("appuie sur batterie", WAIT), (PAUSE, cannot("element_not_found", name="batterie"))]),
    ("not_possible", "fr_settings", [("écris bonjour", WAIT), (PAUSE, cannot("no_text_field"))]),
    ("not_possible", "fr_home", [("appelle marie", WAIT), (PAUSE, cannot("permission_missing", name="contacts"))], {"refused": ["contacts"]}),
    ("not_possible", "fr_home", [("mets un", WAIT), ("minuteur", prep("set_timer", "duration")), (LONG, prep("set_timer", "duration"))]),
    ("not_possible", "fr_home", [("réserve moi un taxi", WAIT), (PAUSE, cannot("unsupported"))]),

    ("correction", "fr_home", [("ouvre", WAIT), ("whatsapp", app("WhatsApp")), ("non", WAIT), ("telegram", app("Telegram", replaces_last=True))]),
    ("correction", "fr_home", [("ouvre google non", WAIT), ("telegram", app("Telegram"))]),
    ("correction", "fr_maps", [("annule", WAIT), ("tout", act("undo", all=True))], {"history": CHAIN}),
    ("correction", "fr_maps", [("non", WAIT), (PAUSE, act("undo"))], {"history": OPENED_MAPS}),
    ("correction", "fr_messages_write", [("envoie", act("confirm"))], {"history": WAITING_SMS}),
    ("correction", "fr_phone_dial", [("non", WAIT), (PAUSE, act("cancel"))], {"history": WAITING_CALL}),

    ("two_actions", "fr_home", [("ouvre", WAIT), ("maps", app("Maps")), ("et", WAIT), *search("cherche", "une boulangerie")]),
    ("two_actions", "fr_home", [("allume la", WAIT), ("lampe", act("flashlight_on")), ("et baisse le", WAIT), ("son", act("volume_down"))]),
    ("two_actions", "fr_home", [("ouvre instagram et cherche des chats", WAIT), (PAUSE, cannot("app_not_found", name="instagram"))]),

    ("hesitation", "fr_home", [("ouvre euh", WAIT), (1.0, WAIT), ("maps", app("Maps"))]),
    ("hesitation", "fr_home", [("mets un", WAIT), ("minuteur de euh", prep("set_timer", "duration")), (1.0, prep("set_timer", "duration")), ("cinq", prep("set_timer", "duration")), ("minutes", prep("set_timer", "end", seconds=300)), (PAUSE, act("set_timer", seconds=300))]),

    ("not_a_command", "fr_home", talk("je rentre à la maison appelle moi plus tard")),
    ("not_a_command", "fr_maps", talk("on monte dans la voiture dans cinq minutes")),
    ("not_a_command", "fr_home", talk("oui oui je t'écoute")),
    ("not_a_command", "fr_settings", talk("il a cherché ses clés partout ce matin")),
    ("not_a_command", "fr_home", talk("le son de la télé était trop fort hier soir")),
    ("not_a_command", "fr_maps", talk("tu lui as envoyé un message ou pas")),

    ("needs_ocr", "fr_maps_search", [("appuie sur white coffee", WAIT), (PAUSE, act("tap", text="WHITE Coffee - Paris 4"))]),
]

EN = [
    ("simple", "en_settings", [("go", WAIT), ("back", act("go_back"))]),
    ("simple", "en_settings", [("go", WAIT), ("home", act("go_home"))]),
    ("simple", "en_maps", [("please go", WAIT), ("home", act("go_home"))]),
    ("simple", "en_settings", [("scroll", WAIT), ("down", act("scroll_down"))]),
    ("simple", "en_small_settings_display", [("scroll", WAIT), ("down", act("scroll_down")), ("a bit", WAIT)]),
    ("simple", "en_settings", [("scroll", WAIT), ("up", act("scroll_up"))]),
    ("simple", "en_home", [("open", WAIT), ("telegram", app("Telegram"))]),
    ("simple", "en_home", [("open the", WAIT), ("settings", app("Settings"))]),
    ("simple", "en_maps", [("can you open", WAIT), ("whatsapp", app("WhatsApp")), ("please", WAIT)]),
    ("simple", "en_small_maps_search", [("tap", WAIT), ("layers", tap("Layers", "en_small_maps_search"))]),
    ("simple", "en_settings", [("tap", WAIT), ("network", tap("Network & internet", "en_settings")), ("and internet", WAIT)]),
    ("simple", "en_messages_write", [("tap", WAIT), ("send", prep("tap", "confirmation", element=find("en_messages_write", "Send SMS")))]),
    ("simple", "en_messages_write", [("type", WAIT), *typed("type_text", "see you tomorrow"), (PAUSE, act("type_text", text="see you tomorrow"))]),
    ("simple", "en_messages_write", [("send", WAIT), (PAUSE, prep("tap", "confirmation", element=find("en_messages_write", "Send SMS")))]),
    ("simple", "en_maps", search("search for", "gas stations nearby")),
    ("simple", "en_home", search("search for", "pancake recipe")),
    ("simple", "en_home", [("volume", WAIT), ("up", act("volume_up"))]),
    ("simple", "en_maps", [("turn down the", WAIT), ("volume", act("volume_down"))]),
    ("simple", "en_settings", [("turn the volume", WAIT), ("up", act("volume_up"))]),
    ("simple", "en_home", [("turn on the", WAIT), ("flashlight", act("flashlight_on"))]),
    ("simple", "en_home", [("turn the flashlight", WAIT), ("off", act("flashlight_off"))]),
    ("simple", "en_home", timer("set a", "timer", "for", "ten", "minutes", 600)),
    ("simple", "en_maps", timer("start a", "timer", "for", "two", "hours", 7200)),
    ("simple", "en_home", message("send a", "to", "marie", MARIE, "saying", "dinner is ready")),
    ("simple", "en_small_contacts", [("send a", WAIT), ("message to", prep("send_message", "contact")), ("paul", prep("send_message", "text", contact=PAUL, text="")),
                                     (LONG, prep("send_message", "text", contact=PAUL, text=""))]),
    ("simple", "en_small_contacts", [("call", WAIT), ("paul", call(PAUL))]),
    ("simple", "en_home", [("call", WAIT), ("marie dupont", call(MARIE))]),
    ("simple", "en_maps", [("stop", act("stop"))]),

    ("trap", "en_home", [("open google", WAIT), (PAUSE, app("Google"))]),
    ("trap", "en_home", [("open google", WAIT), ("chrome", app("Chrome"))]),
    ("trap", "en_home", [("set a", WAIT), ("timer for twenty five", prep("set_timer", "duration")), ("minutes", prep("set_timer", "end", seconds=1500)), (PAUSE, act("set_timer", seconds=1500))]),
    ("trap", "en_home", [("set a", WAIT), ("timer for one", prep("set_timer", "duration")), ("hour", prep("set_timer", "end", seconds=3600)), ("thirty", prep("set_timer", "end", seconds=5400)), (PAUSE, act("set_timer", seconds=5400))]),
    ("trap", "en_home", search("search for", "salt and pepper")),
    ("trap", "en_home", [("call sophie", WAIT), (PAUSE, prep("call", "contact", choices=SOPHIES))]),
    ("trap", "en_home", [("call sophie", WAIT), ("bernard", call("Sophie Bernard"))]),

    ("not_possible", "en_home", [("open spotify", WAIT), (PAUSE, cannot("app_not_found", name="spotify"))]),
    ("not_possible", "en_home", [("send a", WAIT), ("message to kevin", prep("send_message", "contact")), (PAUSE, cannot("contact_not_found", name="kevin"))]),
    ("not_possible", "en_home", [("call julien", WAIT), (PAUSE, cannot("no_number", name="Julien Moreau"))]),
    ("not_possible", "en_home", [("tap settings", WAIT), (PAUSE, cannot("element_not_found", name="settings"))]),
    ("not_possible", "en_settings", [("type hello", WAIT), (PAUSE, cannot("no_text_field"))]),
    ("not_possible", "en_home", [("call marie", WAIT), (PAUSE, cannot("permission_missing", name="contacts"))], {"refused": ["contacts"]}),
    ("not_possible", "en_home", [("set a", WAIT), ("timer", prep("set_timer", "duration")), (LONG, prep("set_timer", "duration"))]),
    ("not_possible", "en_home", [("order me a pizza", WAIT), (PAUSE, cannot("unsupported"))]),

    ("correction", "en_home", [("call", WAIT), ("marie", call(MARIE)), ("no", WAIT), ("paul", call(PAUL, replaces_last=True))]),
    ("correction", "en_home", [("set a", WAIT), ("timer for five no ten", prep("set_timer", "duration")), ("minutes", prep("set_timer", "end", seconds=600)), (PAUSE, act("set_timer", seconds=600))]),
    ("correction", "en_maps", [("undo", WAIT), (PAUSE, act("undo"))], {"history": OPENED_MAPS}),
    ("correction", "en_maps", [("no", WAIT), (PAUSE, act("undo"))], {"history": OPENED_MAPS}),
    ("correction", "en_small_phone_dial", [("yes", act("confirm"))], {"history": WAITING_CALL}),
    ("correction", "en_messages_write", [("no", WAIT), (PAUSE, act("cancel"))], {"history": WAITING_SMS}),

    ("two_actions", "en_home", [("open", WAIT), ("chrome", app("Chrome")), ("and", WAIT), *search("search for", "train times")]),
    ("two_actions", "en_settings", [("go", WAIT), ("home", act("go_home")), ("then turn on the", WAIT), ("flashlight", act("flashlight_on"))]),
    ("two_actions", "en_home", [("open spotify and turn up the volume", WAIT), (PAUSE, cannot("app_not_found", name="spotify"))]),

    ("hesitation", "en_home", [("open uh", WAIT), (1.0, WAIT), ("maps", app("Maps"))]),
    ("hesitation", "en_home", [("call um", WAIT), (1.0, WAIT), ("marie", call(MARIE))]),

    ("not_a_command", "en_home", talk("i'm on my way home call me later")),
    ("not_a_command", "en_maps", talk("turn left at the next street")),
    ("not_a_command", "en_home", talk("yes i'm listening")),
    ("not_a_command", "en_settings", talk("she's going back to work on monday")),
    ("not_a_command", "en_home", talk("the volume on the tv was way too loud")),
    ("not_a_command", "en_maps", talk("did you send him a message or not")),

    ("needs_ocr", "en_youtube_video", [("tap comments", WAIT), (PAUSE, act("tap", text="Comments"))]),
]

# --- Build ---

def build(lang, n, group, screen, parts, extra=None):
    t, steps = 0.0, []
    for said, answers in parts:
        if isinstance(said, float):
            t += said
            steps.append({"t": round(t, 2), "pause": said, "expect": answers})
            continue
        words = said.split()
        answers = answers if isinstance(answers, list) else [answers] * len(words)
        assert len(words) == len(answers), said
        for w, a in zip(words, answers):
            t += 0.12 + 0.05 * len(w)  # simulated: longer words take longer
            steps.append({"t": round(t, 2), "word": w, "expect": a})
    return {"id": f"{lang}-{n:02}", "lang": lang, "tags": [group], "screen": screen, "history": [], **(extra or {}), "steps": steps}

tests = [build(lang, i, *s) for lang, group in (("fr", FR), ("en", EN)) for i, s in enumerate(group, 1)]

# --- Checks ---

MIX = {"simple": 28, "trap": 7, "not_possible": 8, "correction": 6, "two_actions": 3, "hesitation": 2, "not_a_command": 6, "needs_ocr": 1}
ACTIONS = {"go_back", "go_home", "scroll_down", "scroll_up", "open_app", "tap", "type_text", "search", "volume_up", "volume_down", "flashlight_on",
           "flashlight_off", "set_timer", "send_message", "call", "undo", "stop", "confirm", "cancel"}
REASONS = {"app_not_found", "contact_not_found", "no_number", "element_not_found", "no_text_field", "permission_missing", "unsupported"}
apps, contacts = {a["name"] for a in PHONE["apps"]}, {c["name"] for c in PHONE["contacts"]}
for lang in ("fr", "en"):
    mine = [x for x in tests if x["lang"] == lang]
    answers = [s["expect"] for x in mine for s in x["steps"]]
    assert Counter(x["tags"][0] for x in mine) == MIX, lang
    assert {a["action"] for a in answers if "action" in a} == ACTIONS, lang
    assert {a["reason"] for a in answers if "reason" in a} == REASONS, lang
    assert {a["app"] for a in answers if "app" in a} <= apps
    assert {a["contact"] for a in answers if "contact" in a} <= contacts
    assert len({" ".join(s.get("word", "|") for s in x["steps"]) + str(x["history"]) + str(x.get("refused")) for x in mine}) == len(mine), "duplicate"
    # Never sent or called without a yes
    assert not [a for a in answers if a["out"] == "ACT" and a["action"] in ("call", "send_message")]

# --- Write ---

def lines(items): return "[\n" + ",\n".join("  " + json.dumps(i, ensure_ascii=False) for i in items) + "\n]\n"
(ROOT / "data/test.json").write_text(lines(tests))
(ROOT / "data/test_screens.json").write_text("{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in screens.items()) + "\n}\n")

def show(x):
    said, result, last = [], [], None
    for s in x["steps"]:
        said.append(s["word"] if "word" in s else "…" if s["pause"] > PAUSE else "")
        a = s["expect"]
        key = {k: v for k, v in a.items() if k not in ("text", "needs")} | {"n": a.get("needs") == "confirmation", "asks": s.get("pause") == LONG}
        if a["out"] != "WAIT" and key != last:
            detail = [("everything" if k == "all" else "replaces the last" if k == "replaces_last" else
                       next(e["text"] for e in screens[x["screen"]]["elements"] if e["id"] == v) if k == "element" else
                       " / ".join(v) if k == "choices" else f"{v} s" if k == "seconds" else str(v))
                      for k, v in a.items() if k not in ("out", "action", "reason", "needs") and v != ""]
            when = f"at “{s['word']}”" if "word" in s else f"after {s['pause']} s of silence"
            ask = ", then asks for a yes" if a.get("needs") == "confirmation" else ""
            if s.get("pause") == LONG:
                ask = f", asks for the {a['needs']}"
            result.append(f"{a['out']} {a.get('action', a.get('reason'))}{' (' + ', '.join(detail) + ')' if detail else ''} {when}{ask}")
        last = key
    before = ", ".join(h["action"] + (" waiting" if h.get("status") else "") for h in x["history"])
    note = f" *(before: {before})*" if before else " *(contacts access refused)*" if x.get("refused") else ""
    return f"| {x['id']} | {' '.join(filter(None, said))}{note} | {'<br>'.join(result) or 'nothing'} |"

TITLES = {"simple": "Simple commands", "trap": "Traps", "not_possible": "Not possible", "correction": "Corrections, undo, yes/no",
          "two_actions": "Two actions", "hesitation": "Hesitations", "not_a_command": "Not a command", "needs_ocr": "Needs OCR, scored separately (D44)"}
page = ["# Test set", "", "Status: approved and frozen (D52). Never used for training. Written by `scripts/make_test_set.py`.", "",
        "“…” is a hesitation or a long silence. WAIT is not shown."]
for lang, title in (("fr", "French"), ("en", "English")):
    page += ["", f"## {title}"]
    for g, label in TITLES.items():
        page += ["", f"### {label}", "", "| ID | Sentence | Expected |", "|---|---|---|"]
        page += [show(x) for x in tests if x["lang"] == lang and x["tags"][0] == g]
(ROOT / "docs/design/test-set.md").write_text("\n".join(page) + "\n")
print(len(tests), "sentences,", sum(len(x["steps"]) for x in tests), "steps")
