#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2", "pyarrow"]
# ///
"""Writes the French sentences that the generated voices will read (docs/plan/step3.md, section 3):
    uv run --script training/sentences/make_sentences.py [--count 18000]
Commands of docs/design/actions.md, said as people talk, requests that name no app (D127), and about 25% of sentences that must open nothing.
Everything goes in ~/cadence-models/training/sentences: sentences.jsonl, and heldout.txt, the 20 app names kept out of training.
Same seed, same sentences. Digits before a unit ("12 minutes"), capitals and full stops: as TinyASR writes."""
import argparse, collections, hashlib, json, random, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[2]))
from cad import store
from cad.lab import words

HERE = Path(__file__).parent
OUT = store.HOME / "training/sentences"
MASSIVE = store.HOME / "downloads-test/massive-text/train.parquet"
HELD_OUT = 20
SAME = 6            # times the same sentence can come back, for other voices
NOTHING = 0.25      # share of the sentences that must open nothing
MASSIVE_PART = 0.5  # of those, how many come from MASSIVE

lines = lambda text: [l.strip() for l in text.strip().splitlines()]

# ---------------------------------------------------------------- what can be said. [a|b|] is a choice, {x} a list below

COMMANDS = {   # action: (weight, sentences)
    "open_app": (34, lines("""
        [Ouvre|Ouvre|Ouvre|Lance|Démarre|Ouvre-moi|Lance-moi] {app}
        [Ouvre|Lance] l'application {app}
        [Ouvre|Lance] l'appli {app}
        [Tu peux|Est-ce que tu peux|Tu pourrais|Peux-tu] [ouvrir|lancer|m'ouvrir|me lancer] {app} ?
        Va [sur|dans] {app}
        Retourne sur {app}
        Affiche {app}
        [Je veux|Je voudrais|J'aimerais] [ouvrir|aller sur] {app}""")),
    "go_back": (5, lines("""
        Retour
        [Reviens|Retourne|Va] en arrière
        [Reviens|Retourne] en arrière [une fois|encore une fois]
        Reviens à la page d'avant
        [Fais|Fais un] retour""")),
    "go_home": (5, lines("""
        Accueil
        [Va|Retourne|Reviens] à l'accueil
        [Va|Retourne|Reviens] à l'écran d'accueil
        Retour à l'accueil
        [Affiche|Montre] l'écran d'accueil""")),
    "scroll_down": (4, lines("""
        Descends[| un peu| encore| encore un peu| plus bas| tout en bas]
        [Fais défiler|Défile] vers le bas
        Fais défiler [la page|l'écran] vers le bas
        Va [tout en bas|en bas de la page]""")),
    "scroll_up": (4, lines("""
        Remonte[| un peu| encore| encore un peu| plus haut| tout en haut]
        [Fais défiler|Défile] vers le haut
        Fais défiler [la page|l'écran] vers le haut
        Va [tout en haut|en haut de la page]""")),
    "close": (3, lines("""
        Ferme {app}
        Ferme l'application[| {app}]
        Ferme [ça|cette appli]""")),
    "tap": (4, lines("""
        [Appuie|Clique|Tape] sur {element}
        Appuie sur le bouton {element}
        [Clique|Appuie] sur l'icône {element}
        Sélectionne {element}""")),
    "type_text": (4, lines("""
        [Écris|Tape] {message}
        Écris-lui {message}""")),
    "search": (5, lines("""
        [Cherche|Recherche] {search}
        [Cherche-moi|Trouve-moi] {search}
        [Tu peux|Est-ce que tu peux] [chercher|me chercher] {search} ?
        Fais une recherche sur {search}""")),
    "volume_up": (3, lines("""
        [Monte|Augmente] le [son|volume][| un peu| encore un peu| à fond]
        [Monte|Augmente] un peu le [son|volume]
        [Tu peux|Est-ce que tu peux] [monter|augmenter] le [son|volume] ?
        Mets le son plus fort""")),
    "volume_down": (3, lines("""
        [Baisse|Diminue] le [son|volume][| un peu| encore un peu]
        [Baisse|Diminue] un peu le [son|volume]
        [Tu peux|Est-ce que tu peux] [baisser|diminuer] le [son|volume] ?
        Mets le son moins fort""")),
    "flashlight_on": (2.5, lines("""
        Allume la [lampe|lampe torche|torche|lampe de poche]
        [Active|Mets] la lampe torche
        Tu peux allumer la [lampe|lampe torche] ?""")),
    "flashlight_off": (2.5, lines("""
        Éteins la [lampe|lampe torche|torche|lampe de poche]
        [Désactive|Coupe] la lampe torche
        Tu peux éteindre la [lampe|lampe torche] ?""")),
    "set_timer": (8, lines("""
        [Mets|Mets|Lance|Mets-moi|Règle|Programme] un minuteur de {time}
        [Mets|Lance] un [timer|minuteur] de {time}
        Mets un minuteur [pour|sur] {time}
        Minuteur {time}
        [Tu peux|Est-ce que tu peux] [mettre|lancer|me mettre] un minuteur de {time} ?
        Mets un minuteur""")),
    "send_message": (9, lines("""
        Envoie un [message|message|SMS|texto] à {contact}
        Envoie un message à {contact} pour dire {message}
        Envoie un message à {contact} pour lui dire que {that}
        [Envoie|Écris] un message à {contact} en disant que {that}
        [Tu peux|Est-ce que tu peux] envoyer un message à {contact} ?
        Envoie un message""")),
    "call": (6, lines("""
        [Appelle|Appelle|Appelle-moi|Téléphone à] {contact}
        [Tu peux|Est-ce que tu peux] appeler {contact} ?
        Passe un appel à {contact}""")),
    "request": (10, None),   # see REQUESTS
    "undo": (2, lines("""
        Annule[| ça| tout| la dernière action]
        Non, annule[| ça]""")),
    "stop": (2, lines("""
        Stop
        [Stop, stop|Stop, arrête|Non, stop]""")),
    "answer": (2, lines("""
        [Oui|Oui, vas-y|Vas-y|Oui, envoie|Oui, appelle|Envoie|Ouais, vas-y|Ouais]
        [Non|Non, merci|Non, pas maintenant|Non, laisse tomber]""")),
}

# The user says what they want, not which app or which steps (D127). Not possible in today's app, for a later version.
# goal: (kind of app, sentences, what is looked for). The goal, the kind of app and {q} are saved with the sentence
REQUESTS = {
    "nearest_place": ("maps", lines("""
        [Trouve-moi|Montre-moi|Regarde|Cherche] {q} [la plus proche|la plus proche d'ici]
        [C'est où|Où est|Elle est où], {q} [la plus proche|la plus proche d'ici] ?
        [Emmène-moi|Guide-moi] à {q} la plus proche"""),
        "la pizzeria|la pharmacie|la boulangerie|la station-service|la station de métro|la banque|la poste|la gare|la supérette|la piscine|la borne de recharge".split("|")),
    "place_nearby": ("maps", lines("""
        [Trouve-moi|Regarde s'il y a|Dis-moi s'il y a] {q} [pas loin|près d'ici|dans le coin|à côté]
        [Il y a|Y a|Est-ce qu'il y a] {q} [près d'ici|dans le coin] ?
        [J'ai besoin de trouver|Je cherche|On cherche] {q} [dans le quartier|pas trop loin|près de la gare]
        J'ai envie [d'une pizza|d'un burger|de sushis|d'un café|d'une glace], [tu trouves quoi dans le coin|qu'est-ce qu'il y a à côté] ?"""),
        "un resto japonais|un bon resto|une pizzeria|un café|un distributeur|un parking|un coiffeur|un supermarché|un garage|un hôtel pas cher|un médecin|un fleuriste".split("|")),
    "go_somewhere": ("maps", lines("""
        [Emmène-moi|Guide-moi|Ramène-moi] {q}
        [Comment on va|Comment je vais|On met combien de temps pour aller] {q} ?
        [Il y a|Y a] des bouchons pour aller {q} ?
        [C'est quoi|Quel est] le chemin le plus rapide pour aller {q} ?"""),
        "à la maison|au travail|à la gare de Lyon|à l'aéroport|chez mes parents|à Bordeaux|au centre-ville|à l'hôpital|à la plage|au stade".split("|")),
    "ride": ("taxi", lines("""
        [Trouve-moi|Appelle-moi|Il me faut] {q} [pour aller à la gare|pour rentrer|pour l'aéroport|tout de suite]
        [Combien ça coûte|C'est combien], {q} [jusqu'à la gare|pour rentrer chez moi] ?"""), ["un taxi", "un VTC", "une voiture"]),
    "food_delivery": ("food delivery", lines("""
        [Commande-moi|Fais-moi livrer|Je voudrais me faire livrer] {q}[| pour ce soir| à la maison]
        On se fait livrer {q} ce soir ?"""), ["une pizza", "des sushis", "un burger", "un couscous", "à manger", "deux pizzas", "un bo bun"]),
    "music": ("music", lines("""
        [Mets|Mets-moi|Fais-moi écouter|Lance] {q}[| pour travailler| pour la soirée| dans la voiture]
        [J'ai envie d'écouter|Je veux écouter] {q}"""),
        ["de la musique calme", "du jazz", "du rap français", "ma playlist", "le dernier album de Stromae", "quelque chose de joyeux", "un podcast sur l'histoire",
         "la radio", "du Aya Nakamura", "une chanson de Céline Dion"]),
    "video": ("video", lines("""
        [Mets-moi|Trouve-moi|Montre-moi] une vidéo sur {q}
        [Montre-moi|Je veux voir] comment [on fait|faire] {q}"""), ["la mayonnaise", "un nœud de cravate", "la pâte à crêpes", "le créneau", "le grand écart"]),
    "buy": ("shopping", lines("""
        [Trouve-moi|Cherche-moi|Il me faut] {q} [pas cher|à moins de {small} euros|d'occasion]
        [Regarde|Dis-moi] combien ça coûte, {q}"""), ["un casque", "un vélo", "une cafetière", "un canapé", "un chargeur", "un sac à dos", "un manteau"]),
    "travel": ("travel", lines("""
        [Trouve-moi|Regarde] {q} pour [Lyon|Marseille|Lille|Rome|Barcelone] [demain matin|ce week-end|vendredi soir|la semaine prochaine]
        [Y a|Il y a] {q} pour [Nantes|Nice|Londres] [ce soir|demain] ?
        C'est combien, {q} pour [Paris|Toulouse|Lisbonne] ?"""), ["un train", "un vol", "un bus"]),
    "weather": ("weather", lines("""
        [Il va pleuvoir|Il fait quel temps|Il va faire chaud] {q} ?
        [Regarde|Dis-moi] [s'il pleut|le temps qu'il fait] {q}
        Je prends un parapluie {q} ?"""), ["demain", "ce soir", "ce week-end", "à Marseille", "cet après-midi", "lundi"]),
    "calendar": ("calendar", lines("""
        [J'ai quoi de prévu|Qu'est-ce que j'ai|Je suis libre] {q} ?
        [Note|Rajoute] un rendez-vous chez le dentiste {q}
        Rappelle-moi {q} [d'appeler le garage|de payer le loyer|de sortir les poubelles]"""), ["demain", "lundi matin", "ce soir", "jeudi", "vendredi à {hour}"]),
    "tell_someone": ("messages", lines("""
        [Préviens|Dis à] {q} que {that}
        [Demande à] {q} [s'il vient ce soir|si c'est bon pour demain|à quelle heure on se voit]"""), ["Marie", "Karim", "ma mère", "Julien", "mon frère", "Fatima"]),
    "phone_setting": ("settings", lines("""
        [On voit rien, |]{q}
        [Tu peux faire quelque chose|Fais quelque chose], {q}"""),
        ["l'écran est trop sombre", "j'ai presque plus de batterie", "j'ai plus de réseau", "je veux plus être dérangé", "c'est écrit trop petit", "ça capte pas"]),
}

CORRECTED = lines("""
    Ouvre {app}. Non, {app2}
    Ouvre {app}, non, ouvre {app2}
    Ouvre {app}, euh non, pardon, {app2}
    Lance {app}. Enfin non, {app2}""")

NOTHING_APPS = lines("""
    Il m'a écrit sur {app} [hier soir|ce matin|tout à l'heure|la semaine dernière]
    J'ai vu ça sur {app} [hier|ce matin|l'autre jour]
    [Moi, |Franchement, |]{app}, [j'utilise plus trop|j'aime pas trop|je trouve ça bien|je connais pas]
    Elle est toujours sur {app}[|, c'est fou|, du coup elle dort pas]
    [Du coup|Et du coup], t'as encore {app} sur ton téléphone ?
    [Bah|Ben], j'ai supprimé {app} [parce que ça prenait trop de place|il y a longtemps|, ça me prenait trop de temps]
    [Ma sœur|Mon frère|Mon père|Ma mère|Un collègue] [m'a parlé de|utilise tout le temps|comprend rien à] {app}
    {app} [marche pas bien|a encore changé|est en panne|est trop lent] [en ce moment|depuis hier|, je crois]
    Je l'ai trouvé sur {app}, [c'était pas cher|c'était en promo|enfin je crois]
    Tu connais {app} ? [C'est pas mal|C'est super pratique|Tout le monde en parle]
    On s'est parlé sur {app} [pendant une heure|toute la soirée], quoi
    Entre {app} et {app2}, je préfère {app}
    Ils ont dit que {app} allait devenir payant
    J'ai reçu une notification de {app}, mais j'ai pas regardé""")

NOTHING_VERBS = lines("""
    Ouvre[|-moi] [la porte|la fenêtre|le frigo|la bouteille|les volets|le portail|ton cadeau|le courrier|le robinet|le garage|la boîte|le coffre|ton livre|la lettre][|, s'il te plaît|, il fait chaud|, on t'attend]
    [Tu peux|Est-ce que tu peux] [ouvrir|fermer] [la porte|la fenêtre|les volets|le portail|le garage] ?
    Ferme [la porte|la fenêtre|les volets|le frigo|la bouche|les yeux][|, s'il te plaît|, il y a du courant d'air]
    Lance [la balle|le ballon|la machine à laver|les pâtes|le débat]
    Monte [dans la voiture|me voir|les courses|l'escalier|les valises]
    Tu peux [descendre les poubelles|monter les courses|baisser le chauffage|allumer le four|éteindre la télé|mettre la table|lancer une machine] ?
    Descends [les poubelles|du train|à la cave|me chercher en bas|les bouteilles]
    Baisse [la tête|les stores|un peu le chauffage]
    [Allume|Éteins] [le four|la télé|le feu|le chauffage|les bougies]
    Mets [la table|ton manteau|du sel|tes chaussures|le plat au four]
    Appuie [plus fort|sur la plaie|ton vélo contre le mur]
    Cherche [pas|bien dans ton sac|tes clés|pas à comprendre]
    Appelle [quand tu arrives|-moi plus tard|quand t'es prêt]
    Le magasin ouvre à {hour}
    [La porte s'ouvre pas|La boutique ferme à {hour}|Ils ont lancé les travaux|Ils ouvrent que le matin]
    [Il est de retour|Le retour était long|On rentre dimanche|Je suis de retour lundi]
    [L'accueil était super|Demande à l'accueil|L'accueil est au premier étage]
    [Il arrête pas de m'appeler|Je t'appelle ce soir|J'ai appelé le médecin ce matin]
    [Il faut annuler le rendez-vous|Ils ont annulé le train|Le concert est annulé]""")

NOTHING_TALK = lines("""
    [Euh, |Bah, |Ben, |Bon, |]{talk}
    [Du coup|Enfin|Alors|Eh bien], {talk}
    {talk}, quoi
    {talk}, enfin {talk2}""")

LISTS = {
    "element": lines("""Bluetooth
        Wi-Fi
        Suivant
        Valider
        OK
        Paramètres
        Partager
        Enregistrer
        Répondre
        Connexion
        Luminosité
        Batterie
        Notifications
        Mon compte
        Télécharger
        Continuer
        Accepter
        Modifier
        Plus tard
        Photos
        Itinéraire
        Lecture
        Pause
        Ajouter
        Historique
        Favoris
        Confidentialité
        Rechercher
        Terminer
        Mode avion"""),
    "first": "Marie Paul Sophie Julien Camille Thomas Léa Nicolas Karim Fatima Yasmine Hugo Emma Louis Chloé Antoine Inès Mehdi Sarah Lucas Manon Alexandre Amina "
             "Pierre Claire Mathieu Élodie Maxime Pauline Romain Nadia Vincent Laura Samir Céline Guillaume Aurélie Bruno Leïla Sébastien Lucie Olivier Mélanie Youssef "
             "Charlotte Benoît Anaïs Jérôme Justine Rachid Caroline Arthur Awa Moussa Clément Virginie Mamadou Agathe Noé Jeanne".split(),
    "last": "Martin Bernard Dubois Moreau Laurent Lefebvre Garcia Roux Fournier Girard Mercier Dupuis Lambert Bonnet Benali Diallo Nguyen Traoré Haddad Lopez Fontaine "
            "Chevalier Robin Masson Gauthier Perrin Morel Leroy Blanchard Cohen".split(),
    "family": "maman papa mamie papi [mon|ton]_frère ma_sœur mon_père ma_mère mon_oncle ma_tante mon_patron le_médecin le_dentiste l'école le_garage".split(),
    "message": lines("""J'arrive dans {small} minutes
        Je suis en retard
        Je suis en route
        On se voit demain
        Je te rappelle ce soir
        Merci beaucoup
        Joyeux anniversaire
        Bon courage
        Je suis devant chez toi
        Tu es où ?
        Tu veux manger quoi ce soir ?
        N'oublie pas le pain
        C'est bon pour moi
        Ça marche, à demain
        Je suis bien arrivé
        On mange à {hour}
        Tu peux m'appeler ?
        Je serai là vers {hour}
        Bonne nuit
        J'ai oublié mes clés
        Le train a du retard
        Je passe te prendre à {hour}"""),
    "that": lines("""je suis en retard
        j'arrive dans {small} minutes
        je serai là à {hour}
        la réunion est annulée
        le train est en retard
        je rentre plus tard
        c'est bon pour demain
        on se retrouve devant la gare
        j'ai bien reçu le colis
        je peux pas venir ce soir
        le dîner est prêt
        je pense à toi"""),
    "search": lines("""une pharmacie ouverte
        un restaurant italien
        la météo de demain
        les horaires du train
        une recette de crêpes
        un hôtel à [Lyon|Nice|Bordeaux|Lille]
        le résultat du match
        une boulangerie
        des chaussures de course
        un plombier
        la définition de [résilience|procrastiner|paradoxe]
        comment enlever une tache de vin
        un cadeau pour ma mère
        des billets pour Marseille
        le prix de l'essence
        une station-service
        un film pour ce soir
        les travaux sur la ligne {small}
        un vélo d'occasion
        le numéro de la mairie
        des idées de repas
        un parking à côté de la gare
        la chanson qui passe à la radio
        une location de voiture
        les actualités
        un médecin de garde"""),
    "talk": lines("""il pleut encore
        je suis crevé aujourd'hui
        on verra ça demain
        j'ai rien compris à la réunion
        faut que je fasse les courses
        t'as vu l'heure ?
        il fait froid ce matin
        j'ai mal dormi
        c'est pas grave
        on mange quoi ce soir ?
        je sais pas trop
        le bus est encore en retard
        j'ai plus de café
        ça fait longtemps qu'on s'est pas vus
        il est parti ce matin
        c'était vraiment bien hier
        je cherche mes clés depuis dix minutes
        elle m'a dit la même chose
        faudrait qu'on parte bientôt
        on a encore le temps
        j'ai oublié mon parapluie
        c'est toi qui vois
        les enfants dorment déjà
        je dois finir ça avant ce soir
        y a personne dans la rue"""),
}

BEFORE = lines("""Il pleut
    Attends, je regarde
    Bon, on y va
    C'est quoi déjà, le nom
    Je sais plus où c'est
    Oui, oui, j'arrive
    T'as raison
    On verra ça plus tard
    Deux secondes
    Je te montre
    Ah oui, c'est vrai
    Je suis dans le métro
    J'ai pas le temps, là
    Bah, écoute, je sais pas
    OK, ça marche
    Non mais c'est bon
    Il fait super beau
    Faut que je lui réponde""")
OPENERS = ["Euh, ", "Bon, ", "Bah, ", "Ben, ", "Alors, ", "OK, ", "Du coup, ", "Eh bien, ", "Bon bah, ", "Maintenant, ", "Vas-y, "]
AFTER = [", s'il te plaît", ", s'il te plaît", " s'il te plaît", ", merci", ", s'il vous plaît", ", quoi", ", du coup"]
SECOND = ["open_app", "search", "set_timer", "volume_up", "volume_down", "go_home", "scroll_down", "call", "type_text", "flashlight_on"]
NAMES = {"open_app", "close", "call", "send_message", "set_timer", "tap", "search"}   # where people hesitate, before the name

# ---------------------------------------------------------------- the writing


def app_names():
    """(all, kept out of training). The choice is by fingerprint, among names that share no word with another app."""
    listed = [l for l in (HERE / "apps.txt").read_text().splitlines() if l and not l.startswith("#")]
    names = [l.removeprefix("* ") for l in listed]
    count = collections.Counter(w for n in names for w in set(words(n, "fr")))
    alone = [n for l, n in zip(listed, names) if not l.startswith("* ") and all(count[w] == 1 for w in words(n, "fr"))]
    return names, sorted(sorted(alone, key=lambda n: hashlib.sha256(n.encode()).hexdigest())[:HELD_OUT])


class Writer:
    def __init__(self, seed, apps):
        self.r, self.apps, self.used = random.Random(seed), apps, collections.Counter()

    def app(self):
        """The least used names first, so that every app is said about as often."""
        low = min(self.used[a] for a in self.apps)
        name = self.r.choice([a for a in self.apps if self.used[a] <= low + 2])
        self.used[name] += 1
        return name

    def time(self):
        n = self.r.choice([1, 2, 3, 4, 5, 5, 6, 7, 8, 9, 10, 10, 11, 12, 13, 15, 15, 18, 20, 20, 25, 30, 30, 35, 40, 45, 50, 55, 90])
        h, m = self.r.choice([1, 1, 2, 3, 4, 5]), self.r.choice([10, 15, 20, 30, 40, 45])
        hours = f"{'une' if h == 1 else h} heure{'s' if h > 1 else ''}"
        return self.r.choices([f"{'une' if n == 1 else n} minute{'s' if n > 1 else ''}", hours, f"{hours} {m}", f"{hours} et demie", "une demi-heure",
                               "un quart d'heure", "trois quarts d'heure", f"{self.r.choice([10, 20, 30, 40, 45])} secondes",
                               f"{'une' if n == 1 else n} minute{'s' if n > 1 else ''} 30"], [60, 8, 10, 3, 5, 5, 2, 6, 4])[0]

    def contact(self):
        kind = self.r.random()
        if kind < 0.2:
            return self.fill(self.r.choice(LISTS["family"]).replace("_", " "))
        return self.r.choice(LISTS["first"]) + (f" {self.r.choice(LISTS['last'])}" if kind > 0.65 else "")

    def value(self, name, found):
        if name in ("app", "app2"):
            if name not in found:
                found[name] = self.app()
            return found[name]
        if name == "q":
            return found["q"]
        if name == "talk2":
            return self.fill(self.r.choice([x for x in LISTS["talk"] if x != found["talk"]]))
        if name == "talk":
            found["talk"] = self.r.choice(LISTS["talk"])
            return found["talk"]
        if name == "time":
            return self.time()
        if name == "small":
            return str(self.r.choice([5, 10, 15, 20, 30]))
        if name == "hour":
            return f"{self.r.randint(7, 22)} heures" + self.r.choice(["", "", " 30", " 15"])
        if name == "contact":
            return self.contact()
        return self.fill(self.r.choice(LISTS[name]), found)

    def fill(self, text, found=None):
        found = {} if found is None else found
        while m := re.search(r"\[([^\[\]]*)\]", text):
            text = text[:m.start()] + self.r.choice(m[1].split("|")) + text[m.end():]
        while m := re.search(r"\{(\w+)\}", text):
            text = text[:m.start()] + self.value(m[1], found) + text[m.end():]
        return text

    def hesitate(self, text, names):
        """"Ouvre euh Telegram", "Mets un, un minuteur"."""
        kind, all_words = self.r.random(), text.split(" ")
        if kind < 0.6 and names:
            place = next((text.find(n) for n in names if text.find(n) > 0), -1)
            if place > 0:
                return text[:place].rstrip() + self.r.choice([" euh ", ", euh, ", " euh, "]) + text[place:]
        if len(all_words) > 2:
            i = self.r.randrange(1, len(all_words) - 1)
            if kind < 0.8 and all_words[i].isalpha():
                return " ".join(all_words[:i] + [all_words[i] + ","] + all_words[i:])
            return " ".join(all_words[:i]) + ", euh, " + " ".join(all_words[i:])
        return "Euh, " + small(text)

    def command(self, action):
        found = {}
        if action == "request":
            goal = self.r.choice(list(REQUESTS))
            app, texts, things = REQUESTS[goal]
            text = self.r.choice(texts)
            found["q"] = self.fill(self.r.choice(things)) if "{q}" in text else None
            return self.fill(text, found), [{"action": action, "goal": goal, "app_kind": app, **({"query": found["q"]} if found["q"] else {})}]
        text = self.fill(self.r.choice(COMMANDS[action][1]), found)
        return text.replace(" :", " :"), [{"action": action, **({"name": found["app"]} if action in ("open_app", "close") and "app" in found else {})}]


def small(text):
    """No capital at the start, unless it is a name."""
    first = re.match(r"\w+", text)
    return text if first and first[0] in NAME_WORDS else text[:1].lower() + text[1:]


def sentence(text):
    """Capital, and one sign at the end. No space before "?", as TinyASR writes."""
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([?,.])", r"\1", text).replace(",,", ",").replace("?,", ",").replace("?.", "?")
    text = re.sub(r"(^|[.?!] )(\w)", lambda m: m[1] + m[2].upper(), text)
    return text if text[-1] in ".?!" else text + "."


def write_command(w, action):
    r, way = w.r, w.r.random()
    if action == "open_app" and way < 0.05:
        found = {}
        text = w.fill(r.choice(CORRECTED), found)
        return "corrected", sentence(text), [{"action": "open_app", "name": found["app2"]}]
    text, expect = w.command(action)
    asks = text.endswith("?")
    if way < 0.15 and action not in ("answer", "stop", "undo", "type_text", "send_message") and not asks:
        second, more = w.command(r.choice([a for a in SECOND if a != action]))
        return "two", sentence(f"{text} {r.choice(['et', 'et', 'puis', 'et ensuite', 'et puis'])} {small(second)}"), expect + more
    kind = "plain"
    if r.random() < 0.13:
        names = [e["name"] for e in expect if "name" in e] + (re.findall(r"(?<= )(?:[A-ZÉ]\w+|\d+)", text) if action in NAMES else [])
        text, kind = w.hesitate(text, names), "hesitation"
    if r.random() < 0.14:
        text = r.choice(OPENERS) + small(text)
    if r.random() < 0.18 and action not in ("answer", "stop", "type_text", "send_message", "undo"):
        text = re.sub(r"\s*\?$", "", text) + r.choice(AFTER[:5] if asks else AFTER) + (" ?" if asks else "")
    if r.random() < 0.15 and action not in ("answer", "stop"):
        talk = r.choice(BEFORE)
        text, kind = f"{talk}{r.choice(['. ', '. ', ', '])}" + text, "after talk"
        if f"{talk}, " in text:
            text = text.replace(f"{talk}, ", f"{talk}, ", 1)
            text = f"{talk}, {small(text[len(talk) + 2:])}"
    return kind, sentence(text), expect


def write_nothing(w):
    lists = w.r.choices([NOTHING_APPS, NOTHING_VERBS, NOTHING_TALK], [40, 45, 15])[0]
    kind = {id(NOTHING_APPS): "app in talk", id(NOTHING_VERBS): "command verb", id(NOTHING_TALK): "talk"}[id(lists)]
    text = w.fill(w.r.choice(lists), {})
    return kind, sentence(text.replace("elle -moi", "elle-moi").replace(" ,", ",")), []


NAME_SLOTS = {"person", "place_name", "business_name", "artist_name", "song_name", "app_name", "media_type", "radio_name", "podcast_name", "audiobook_name",
              "book_name", "movie_name", "playlist_name", "transport_name", "event_name", "email_address", "game_name", "player_setting", "transport_agency",
              "currency_name", "time_zone", "music_album", "drink_type", "ingredient", "sport_type", "audiobook_author"}
ASSISTANTS = {"olly", "alexa", "google", "siri", "ollie", "olli"}
QUESTION = re.compile(r"^(est-ce|à quoi|à quelle?|de quoi|qu|quel|comment|combien|pourquoi|quand|où|y a-t-il|a-t|ai-je|puis-je|peux-tu|peux tu|pouvez-vous|pourrais-tu|pourriez-vous|as-tu|avez-vous|dois-je"
                      r"|suis-je|\w+-(t-il|t-elle|il|elle|tu|vous|je)\b)", re.I)
COUNTED = re.compile(r"\b(quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt|trente|quarante|cinquante|soixante|cent|cents|mille|h|euros?|heures?)\b|\d")


def massive(heldout):
    """Requests of MASSIVE, train part. Its texts have no capitals, punctuation or digits: those with a name or a number are left out, the others get them."""
    import pyarrow.parquet as parquet
    known, out = {w for n in heldout for w in words(n, "fr")}, []
    table = parquet.read_table(MASSIVE)
    intents = json.loads(table.schema.metadata[b"huggingface"])["info"]["features"]["intent"]["names"]
    for row in table.to_pylist():
        assert row["partition"] == "train" and row["locale"] == "fr-FR"
        text, judged = row["utt"].strip(), row["judgments"]
        slots = {s.strip() for s in re.findall(r"\[\s*([\w ]+?)\s*:", row["annot_utt"])}
        good = judged and min(judged["grammar_score"]) >= 4 and min(judged["spelling_score"]) >= 2 and min(judged["intent_score"]) >= 1 \
            and set(judged["language_identification"]) == {"target"}
        said = set(" ".join(words(text, "fr")).replace("'", " ").split())     # "d'amazon"
        if good and not slots & NAME_SLOTS and not COUNTED.search(text) and not said & (known | ASSISTANTS | NAME_LOWER) and 3 <= len(text.split()) <= 14 \
                and not re.search(r"\b\w\b\.|[^\w\s'’-]|(^|\s)-|-(\s|$)|' ", text):
            out.append((sentence(re.sub(r" (s'il (te|vous) plaît)$", r", \1", text) + ("?" if QUESTION.match(text) else "")), intents[row["intent"]]))
    return sorted(dict(out).items())


def test_texts():
    """What no training sentence may copy. Only compared here, never shown: the frozen set must stay unseen (D55)."""
    texts = []
    frozen = json.loads((store.REPO / "data/test.json").read_text())
    texts += [" ".join(s["word"] for s in t["steps"] if "word" in s) for t in frozen]
    for name in ("my_sentences.txt", "sentences.txt"):
        texts += [l.split("|")[1] for l in (store.REPO / "eval/speech" / name).read_text().splitlines() if "|" in l and not l.startswith("#")]
    for name in ("massive-dev", "massive-final"):
        texts += [c["text"] for c in json.loads((store.HOME / f"audio-{name}/clips.json").read_text())]
    texts += [c["said"] for x in json.loads(store.SESSIONS.read_text()).values() for c in x["commands"]]
    return {" ".join(words(t, "fr")) for t in texts}


def rules(items, apps):
    """What the Kotlin rules of today do with each text: the check of the sentences."""
    done = subprocess.run(["java", "-cp", store.RULES, "cadence.replay.SaidKt"], capture_output=True, text=True, encoding="utf-8", check=True,
                          input="".join(json.dumps({"apps": {a: [] for a in apps}, "said": i["text"]}) + "\n" for i in items))
    return [json.loads(line) for line in done.stdout.splitlines()]


def main():
    global NAME_WORDS, NAME_LOWER
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--count", type=int, default=18000, help="about 15 h of voices, the trial")
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    names, heldout = app_names()
    apps = [n for n in names if n not in heldout]
    NAME_WORDS = {w for n in names for w in re.findall(r"\w+", n)[:1]}
    NAME_LOWER = {w for n in names for w in words(n, "fr") if len(w) > 3}
    w, forbidden = Writer(a.seed, apps), test_texts()
    known_out = {w_ for n in heldout for w_ in words(n, "fr")}
    seen, items, dropped = collections.Counter(), [], collections.Counter()

    def keep(kind, text, expect, action, intent=None):
        plain = " ".join(words(text, "fr"))
        # A command of 3 words or less cannot be said otherwise ("reviens en arrière"): only longer copies are refused
        if plain in forbidden and len(plain.split()) > 3:
            dropped["in a test set"] += 1
        elif known_out & set(plain.split()):
            dropped["name kept out"] += 1
        elif seen[plain] >= (1 if kind == "massive" else SAME):
            dropped["said too often"] += 1
        else:
            seen[plain] += 1
            items.append({"text": text, "action": action, "way": kind, "expect": expect, **({"massive_intent": intent} if intent else {})})
            return True

    build = [(k, v[0]) for k, v in COMMANDS.items()]
    commands, nothing = round(a.count * (1 - NOTHING)), round(a.count * NOTHING)
    for action, weight in build:
        goal, made, tries = round(commands * weight / sum(x for _, x in build)), 0, 0
        while made < goal and tries < goal * 20:
            tries += 1
            made += bool(keep(*write_command(w, action), action))
    texts = massive(heldout)
    w.r.shuffle(texts)
    for text, intent in texts[:round(nothing * MASSIVE_PART)]:
        keep("massive", text, [], "nothing", intent)
    while sum(i["action"] == "nothing" for i in items) < nothing:
        keep(*write_nothing(w), "nothing")

    store.build_rules()
    checked, tried = [], collections.Counter()
    now = {"open_app", "go_back", "go_home", "scroll_down", "scroll_up", "stop"}
    for i, did in zip(items, rules(items, names)):
        want = next((e for e in reversed(i["expect"]) if e["action"] in now), None)
        i["rules"] = {k: did[k] for k in ("action", "name") if did.get(k)} or None
        right = (i["rules"] or {}).get("action") == (want or {}).get("action") and (not want or want["action"] != "open_app" or did.get("name") == want.get("name"))
        tried[i["action"], right] += 1
        checked.append(i | {"right": right})      # kept even so: a speech model writes what is said, and the rules can be wrong
    w.r.shuffle(checked)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sentences.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in checked))
    (OUT / "heldout.txt").write_text("\n".join(heldout) + "\n")
    count = lambda key: collections.Counter(i[key] for i in checked)
    print(f"{len(checked)} sentences, {len({i['text'] for i in checked})} different. Left out: {dict(dropped)}")
    print("Apps:", len(apps), "in training, each said", min(w.used[x] for x in apps), "to", max(w.used[x] for x in apps), "times. Kept out:", ", ".join(heldout))
    for key in ("action", "way"):
        print(" ", "  ".join(f"{k} {v / len(checked):.0%}" for k, v in count(key).most_common()))
    print("Rules agree:", "  ".join(f"{k} {tried[k, True] / (tried[k, True] + tried[k, False]):.0%}" for k in [*COMMANDS, "nothing"]))


if __name__ == "__main__":
    main()
