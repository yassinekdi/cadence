# Test set

Status: approved and frozen (D52). Never used for training. Written by `scripts/make_test_set.py`.

“…” is a hesitation or a long silence. WAIT is not shown.

## French

### Simple commands

| ID | Sentence | Expected |
|---|---|---|
| fr-01 | retour | ACT go_back at “retour” |
| fr-02 | va à l'accueil | ACT go_home at “l'accueil” |
| fr-03 | accueil | ACT go_home at “accueil” |
| fr-04 | descends | ACT scroll_down at “descends” |
| fr-05 | fais défiler vers le bas | ACT scroll_down at “bas” |
| fr-06 | remonte | ACT scroll_up after 0.5 s of silence |
| fr-07 | ouvre whatsapp | ACT open_app (WhatsApp) at “whatsapp” |
| fr-08 | ouvre les paramètres | ACT open_app (Settings) at “paramètres” |
| fr-09 | ouvre chrome s'il te plaît | ACT open_app (Chrome) at “chrome” |
| fr-10 | appuie sur notifications | ACT tap (Notifications) at “notifications” |
| fr-11 | appuie sur réseau et internet | ACT tap (Réseau et Internet) at “réseau” |
| fr-12 | appuie sur envoyer | PREPARE tap (Envoyer un SMS) at “envoyer”, then asks for a yes |
| fr-13 | écris je suis en route | PREPARE type_text (je) at “je”<br>ACT type_text (je suis en route) after 0.5 s of silence |
| fr-14 | envoie | PREPARE tap (Envoyer un SMS) after 0.5 s of silence, then asks for a yes |
| fr-15 | cherche une pharmacie ouverte | PREPARE search (une) at “une”<br>ACT search (une pharmacie ouverte) after 0.5 s of silence |
| fr-16 | cherche recette de crêpes | PREPARE search (recette) at “recette”<br>ACT search (recette de crêpes) after 0.5 s of silence |
| fr-17 | monte le son | ACT volume_up at “son” |
| fr-18 | baisse le volume | ACT volume_down at “volume” |
| fr-19 | remonte le son | ACT volume_up at “son” |
| fr-20 | allume la lampe | ACT flashlight_on at “lampe” |
| fr-21 | éteins la lampe torche | ACT flashlight_off at “lampe” |
| fr-22 | mets un minuteur de dix minutes | PREPARE set_timer at “minuteur”<br>PREPARE set_timer (600 s) at “minutes”<br>ACT set_timer (600 s) after 0.5 s of silence |
| fr-23 | mets un minuteur de trente secondes | PREPARE set_timer at “minuteur”<br>PREPARE set_timer (30 s) at “secondes”<br>ACT set_timer (30 s) after 0.5 s of silence |
| fr-24 | envoie un message à paul pour dire j'arrive dans cinq minutes | PREPARE send_message at “message”<br>PREPARE send_message (Paul Martin) at “paul”<br>PREPARE send_message (Paul Martin, j'arrive dans cinq minutes) after 0.5 s of silence, then asks for a yes |
| fr-25 | envoie un message à marie … | PREPARE send_message at “message”<br>PREPARE send_message (Marie Dupont) at “marie”<br>PREPARE send_message (Marie Dupont) after 2.0 s of silence, asks for the text |
| fr-26 | appelle marie | PREPARE call (Marie Dupont) at “marie”, then asks for a yes |
| fr-27 | appelle paul martin | PREPARE call (Paul Martin) at “paul”, then asks for a yes |
| fr-28 | stop | ACT stop at “stop” |

### Traps

| ID | Sentence | Expected |
|---|---|---|
| fr-29 | monte | ACT scroll_up after 0.5 s of silence |
| fr-30 | ouvre google | ACT open_app (Google) after 0.5 s of silence |
| fr-31 | mets un minuteur de quarante cinq minutes | PREPARE set_timer at “minuteur”<br>PREPARE set_timer (2700 s) at “minutes”<br>ACT set_timer (2700 s) after 0.5 s of silence |
| fr-32 | mets un minuteur d'une heure trente | PREPARE set_timer at “minuteur”<br>PREPARE set_timer (3600 s) at “heure”<br>PREPARE set_timer (5400 s) at “trente”<br>ACT set_timer (5400 s) after 0.5 s of silence |
| fr-33 | cherche sel et poivre | PREPARE search (sel) at “sel”<br>ACT search (sel et poivre) after 0.5 s of silence |
| fr-34 | appelle sophie | PREPARE call (Sophie Bernard / Sophie Leroy) after 0.5 s of silence |
| fr-35 | appelle sophie leroy | PREPARE call (Sophie Leroy) at “leroy”, then asks for a yes |

### Not possible

| ID | Sentence | Expected |
|---|---|---|
| fr-36 | ouvre instagram | CANNOT app_not_found (instagram) after 0.5 s of silence |
| fr-37 | appelle thomas | CANNOT contact_not_found (thomas) after 0.5 s of silence |
| fr-38 | appelle julien | CANNOT no_number (Julien Moreau) after 0.5 s of silence |
| fr-39 | appuie sur batterie | CANNOT element_not_found (batterie) after 0.5 s of silence |
| fr-40 | écris bonjour | CANNOT no_text_field after 0.5 s of silence |
| fr-41 | appelle marie *(contacts access refused)* | CANNOT permission_missing (contacts) after 0.5 s of silence |
| fr-42 | mets un minuteur … | PREPARE set_timer at “minuteur”<br>PREPARE set_timer after 2.0 s of silence, asks for the duration |
| fr-43 | réserve moi un taxi | CANNOT unsupported after 0.5 s of silence |

### Corrections, undo, yes/no

| ID | Sentence | Expected |
|---|---|---|
| fr-44 | ouvre whatsapp non telegram | ACT open_app (WhatsApp) at “whatsapp”<br>ACT open_app (Telegram, replaces the last) at “telegram” |
| fr-45 | ouvre google non telegram | ACT open_app (Telegram) at “telegram” |
| fr-46 | annule tout *(before: volume_up, open_app)* | ACT undo (everything) at “tout” |
| fr-47 | non *(before: open_app)* | ACT undo after 0.5 s of silence |
| fr-48 | envoie *(before: send_message waiting)* | ACT confirm at “envoie” |
| fr-49 | non *(before: call waiting)* | ACT cancel after 0.5 s of silence |

### Two actions

| ID | Sentence | Expected |
|---|---|---|
| fr-50 | ouvre maps et cherche une boulangerie | ACT open_app (Maps) at “maps”<br>PREPARE search (une) at “une”<br>ACT search (une boulangerie) after 0.5 s of silence |
| fr-51 | allume la lampe et baisse le son | ACT flashlight_on at “lampe”<br>ACT volume_down at “son” |
| fr-52 | ouvre instagram et cherche des chats | CANNOT app_not_found (instagram) after 0.5 s of silence |

### Hesitations

| ID | Sentence | Expected |
|---|---|---|
| fr-53 | ouvre euh … maps | ACT open_app (Maps) at “maps” |
| fr-54 | mets un minuteur de euh … cinq minutes | PREPARE set_timer at “minuteur”<br>PREPARE set_timer (300 s) at “minutes”<br>ACT set_timer (300 s) after 0.5 s of silence |

### Not a command

| ID | Sentence | Expected |
|---|---|---|
| fr-55 | je rentre à la maison appelle moi plus tard | nothing |
| fr-56 | on monte dans la voiture dans cinq minutes | nothing |
| fr-57 | oui oui je t'écoute | nothing |
| fr-58 | il a cherché ses clés partout ce matin | nothing |
| fr-59 | le son de la télé était trop fort hier soir | nothing |
| fr-60 | tu lui as envoyé un message ou pas | nothing |

### Needs OCR, scored separately (D44)

| ID | Sentence | Expected |
|---|---|---|
| fr-61 | appuie sur white coffee | ACT tap (WHITE Coffee - Paris 4) after 0.5 s of silence |

## English

### Simple commands

| ID | Sentence | Expected |
|---|---|---|
| en-01 | go back | ACT go_back at “back” |
| en-02 | go home | ACT go_home at “home” |
| en-03 | please go home | ACT go_home at “home” |
| en-04 | scroll down | ACT scroll_down at “down” |
| en-05 | scroll down a bit | ACT scroll_down at “down” |
| en-06 | scroll up | ACT scroll_up at “up” |
| en-07 | open telegram | ACT open_app (Telegram) at “telegram” |
| en-08 | open the settings | ACT open_app (Settings) at “settings” |
| en-09 | can you open whatsapp please | ACT open_app (WhatsApp) at “whatsapp” |
| en-10 | tap layers | ACT tap (Layers) at “layers” |
| en-11 | tap network and internet | ACT tap (Network & internet) at “network” |
| en-12 | tap send | PREPARE tap (Send SMS) at “send”, then asks for a yes |
| en-13 | type see you tomorrow | PREPARE type_text (see) at “see”<br>ACT type_text (see you tomorrow) after 0.5 s of silence |
| en-14 | send | PREPARE tap (Send SMS) after 0.5 s of silence, then asks for a yes |
| en-15 | search for gas stations nearby | PREPARE search at “for”<br>ACT search (gas stations nearby) after 0.5 s of silence |
| en-16 | search for pancake recipe | PREPARE search at “for”<br>ACT search (pancake recipe) after 0.5 s of silence |
| en-17 | volume up | ACT volume_up at “up” |
| en-18 | turn down the volume | ACT volume_down at “volume” |
| en-19 | turn the volume up | ACT volume_up at “up” |
| en-20 | turn on the flashlight | ACT flashlight_on at “flashlight” |
| en-21 | turn the flashlight off | ACT flashlight_off at “off” |
| en-22 | set a timer for ten minutes | PREPARE set_timer at “timer”<br>PREPARE set_timer (600 s) at “minutes”<br>ACT set_timer (600 s) after 0.5 s of silence |
| en-23 | start a timer for two hours | PREPARE set_timer at “timer”<br>PREPARE set_timer (7200 s) at “hours”<br>ACT set_timer (7200 s) after 0.5 s of silence |
| en-24 | send a message to marie saying dinner is ready | PREPARE send_message at “message”<br>PREPARE send_message (Marie Dupont) at “marie”<br>PREPARE send_message (Marie Dupont, dinner is ready) after 0.5 s of silence, then asks for a yes |
| en-25 | send a message to paul … | PREPARE send_message at “message”<br>PREPARE send_message (Paul Martin) at “paul”<br>PREPARE send_message (Paul Martin) after 2.0 s of silence, asks for the text |
| en-26 | call paul | PREPARE call (Paul Martin) at “paul”, then asks for a yes |
| en-27 | call marie dupont | PREPARE call (Marie Dupont) at “marie”, then asks for a yes |
| en-28 | stop | ACT stop at “stop” |

### Traps

| ID | Sentence | Expected |
|---|---|---|
| en-29 | open google | ACT open_app (Google) after 0.5 s of silence |
| en-30 | open google chrome | ACT open_app (Chrome) at “chrome” |
| en-31 | set a timer for twenty five minutes | PREPARE set_timer at “timer”<br>PREPARE set_timer (1500 s) at “minutes”<br>ACT set_timer (1500 s) after 0.5 s of silence |
| en-32 | set a timer for one hour thirty | PREPARE set_timer at “timer”<br>PREPARE set_timer (3600 s) at “hour”<br>PREPARE set_timer (5400 s) at “thirty”<br>ACT set_timer (5400 s) after 0.5 s of silence |
| en-33 | search for salt and pepper | PREPARE search at “for”<br>ACT search (salt and pepper) after 0.5 s of silence |
| en-34 | call sophie | PREPARE call (Sophie Bernard / Sophie Leroy) after 0.5 s of silence |
| en-35 | call sophie bernard | PREPARE call (Sophie Bernard) at “bernard”, then asks for a yes |

### Not possible

| ID | Sentence | Expected |
|---|---|---|
| en-36 | open spotify | CANNOT app_not_found (spotify) after 0.5 s of silence |
| en-37 | send a message to kevin | PREPARE send_message at “message”<br>CANNOT contact_not_found (kevin) after 0.5 s of silence |
| en-38 | call julien | CANNOT no_number (Julien Moreau) after 0.5 s of silence |
| en-39 | tap settings | CANNOT element_not_found (settings) after 0.5 s of silence |
| en-40 | type hello | CANNOT no_text_field after 0.5 s of silence |
| en-41 | call marie *(contacts access refused)* | CANNOT permission_missing (contacts) after 0.5 s of silence |
| en-42 | set a timer … | PREPARE set_timer at “timer”<br>PREPARE set_timer after 2.0 s of silence, asks for the duration |
| en-43 | order me a pizza | CANNOT unsupported after 0.5 s of silence |

### Corrections, undo, yes/no

| ID | Sentence | Expected |
|---|---|---|
| en-44 | call marie no paul | PREPARE call (Marie Dupont) at “marie”, then asks for a yes<br>PREPARE call (Paul Martin, replaces the last) at “paul”, then asks for a yes |
| en-45 | set a timer for five no ten minutes | PREPARE set_timer at “timer”<br>PREPARE set_timer (600 s) at “minutes”<br>ACT set_timer (600 s) after 0.5 s of silence |
| en-46 | undo *(before: open_app)* | ACT undo after 0.5 s of silence |
| en-47 | no *(before: open_app)* | ACT undo after 0.5 s of silence |
| en-48 | yes *(before: call waiting)* | ACT confirm at “yes” |
| en-49 | no *(before: send_message waiting)* | ACT cancel after 0.5 s of silence |

### Two actions

| ID | Sentence | Expected |
|---|---|---|
| en-50 | open chrome and search for train times | ACT open_app (Chrome) at “chrome”<br>PREPARE search at “for”<br>ACT search (train times) after 0.5 s of silence |
| en-51 | go home then turn on the flashlight | ACT go_home at “home”<br>ACT flashlight_on at “flashlight” |
| en-52 | open spotify and turn up the volume | CANNOT app_not_found (spotify) after 0.5 s of silence |

### Hesitations

| ID | Sentence | Expected |
|---|---|---|
| en-53 | open uh … maps | ACT open_app (Maps) at “maps” |
| en-54 | call um … marie | PREPARE call (Marie Dupont) at “marie”, then asks for a yes |

### Not a command

| ID | Sentence | Expected |
|---|---|---|
| en-55 | i'm on my way home call me later | nothing |
| en-56 | turn left at the next street | nothing |
| en-57 | yes i'm listening | nothing |
| en-58 | she's going back to work on monday | nothing |
| en-59 | the volume on the tv was way too loud | nothing |
| en-60 | did you send him a message or not | nothing |

### Needs OCR, scored separately (D44)

| ID | Sentence | Expected |
|---|---|---|
| en-61 | tap comments | ACT tap (Comments) after 0.5 s of silence |
