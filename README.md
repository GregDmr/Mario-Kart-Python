# Mafia Kart VI : jeu de course 2D (Python / pygame)

![Mafia Kart VI](assets/ui/logo.png)

Jeu de course de karts en 2D vu de dessus, pour **deux joueurs sur le même clavier**, développé avec [pygame](https://www.pygame.org/) dans le cadre du projet de l'UE de programmation orientée objet. Les deux joueurs choisissent un circuit et un personnage, puis s'affrontent sur quatre tours : le premier qui franchit la ligne d'arrivée gagne.

Le code suit l'architecture **MVC** (modèle, vue, contrôleur) : la logique du jeu, l'affichage et la gestion du clavier et du son sont séparés dans trois dossiers.

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Prérequis](#prérequis)
- [Installation](#installation)
- [Lancement](#lancement)
- [Commandes du jeu](#commandes-du-jeu)
- [Déroulement d'une partie](#déroulement-dune-partie)
- [Contenu du jeu](#contenu-du-jeu)
- [Architecture du code](#architecture-du-code)
- [Structure du projet](#structure-du-projet)
- [Déclaration d'utilisation des outils d'IA](#déclaration-dutilisation-des-outils-dia)
- [Membres du groupe](#membres-du-groupe)

## Fonctionnalités

Fonctionnalités de base demandées par l'énoncé :

- deux joueurs sur un clavier, chacun avec ses touches ;
- voitures qui accélèrent, freinent, reculent, tournent et dérapent, avec des frottements qui dépendent du terrain ;
- circuits découpés en cases, chaque case ayant un terrain (route, herbe, mur, vide...) ;
- points de passage à franchir dans l'ordre, ligne d'arrivée, compte des tours et vainqueur ;
- chute dans le vide ou sortie de la carte : retour au dernier point de passage franchi ;
- blocs à effet spécial : cubes d'objets et accélérateurs ;
- menus, dont le choix du circuit.

Ce que nous avons ajouté :

- une physique calculée pneu par pneu (formule de Pacejka, transfert de charge au freinage et en virage), avec des traces de pneus quand la voiture glisse ;
- des collisions avec les murs et entre les deux voitures ;
- sept objets à ramasser, des flaques d'huile, et sept terrains (glace, sable et vibreurs en plus de ceux demandés) ;
- huit circuits et six personnages aux caractéristiques différentes ;
- un menu pour changer les touches de chaque joueur ;
- une pause, un bouton pour recommencer la course, un décompte au départ et un écran de fin ;
- une interface en pixel art, des musiques, des bruitages et une vidéo d'introduction.

## Prérequis

- Python 3.10 ou plus récent (développé et testé avec Python 3.13)
- git

## Installation

1. Cloner le dépôt :

   ```bash
   git clone https://github.com/GregDmr/Mario-Kart-Python.git
   cd Mario-Kart-Python
   ```

2. Créer l'environnement virtuel :

   ```bash
   # Windows
   python -m venv .venv

   # macOS / Linux
   python3 -m venv .venv
   ```

3. Activer l'environnement virtuel :

   ```bash
   # Windows (PowerShell)
   .venv\Scripts\Activate.ps1

   # Windows (cmd)
   .venv\Scripts\activate.bat

   # macOS / Linux
   source .venv/bin/activate
   ```

4. Installer les dépendances :

   ```bash
   pip install -r requirements.txt
   ```

Le fichier `requirements.txt` contient deux bibliothèques : `pygame` (fenêtre, clavier, dessin, son) et `opencv-python-headless` (lecture de la vidéo d'introduction).

## Lancement

Depuis la racine du dépôt, avec l'environnement virtuel activé :

```bash
python main.py
```

Le jeu s'ouvre dans une fenêtre de 1440 x 816 pixels, redimensionnable. Une courte vidéo d'introduction se lance : n'importe quelle touche la passe.

## Commandes du jeu

### En course

| Action | Joueur 1 | Joueur 2 |
|---|---|---|
| Accélérer | `Z` (ou `W` en QWERTY) | `↑` |
| Freiner, puis reculer | `S` | `↓` |
| Tourner à gauche | `Q` (ou `A` en QWERTY) | `←` |
| Tourner à droite | `D` | `→` |
| Utiliser son objet | `Espace` | `Entrée` |
| Klaxon | `Maj gauche` | `Maj droite` |
| Revenir au dernier point de passage | `R` | `M` |

`Échap` met la course en pause.

Toutes ces touches peuvent être changées dans le menu **Commandes**. Une touche déjà prise par une autre action est refusée, et le bouton « Réinitialiser » remet les touches par défaut.

### Dans les menus

| Touche | Action |
|---|---|
| `↑` `↓` (ou `Z` `S`) | choisir une option |
| `←` `→` (ou `Q` `D`) | changer de colonne dans le menu des commandes |
| `Entrée` | valider |
| `Échap` | revenir en arrière (quitter, depuis le menu principal) |
| `T` | revoir l'introduction en entier, depuis le menu principal |
| `F11` | plein écran |

## Déroulement d'une partie

1. **Menu principal** : Jouer, Commandes ou Quitter.
2. **Choix du circuit**, avec un aperçu de la piste.
3. **Choix du personnage**, le joueur 1 puis le joueur 2, avec ses caractéristiques.
4. **Chargement** du circuit (quelques secondes), puis décompte 3, 2, 1, GO.
5. **Course** : chaque joueur doit franchir tous les points de passage dans l'ordre, puis la ligne d'arrivée, pour valider un tour. Un tour pris à l'envers ou en coupant la piste ne compte pas.
6. **Écran de fin** dès qu'un joueur a bouclé ses quatre tours, puis retour au menu principal.

Un joueur qui tombe dans le vide, ou qui appuie sur sa touche de retour, disparaît puis réapparaît à l'arrêt au dernier point de passage qu'il a franchi.

## Contenu du jeu

### Terrains

| Terrain | Effet |
|---|---|
| Route | adhérence maximale |
| Herbe | un peu moins d'adhérence, la voiture est freinée |
| Sable | la voiture est très fortement freinée |
| Glace | très peu d'adhérence, le dérapage est presque inévitable |
| Vibreur | adhérence réduite et petites secousses |
| Mur | la voiture rebondit |
| Vide | la voiture tombe et revient au dernier point de passage |

Il n'y a pas de touche de dérapage : la voiture dérape d'elle-même quand ses pneus ne peuvent plus transmettre la force demandée, par exemple en tournant trop vite ou en accélérant fort sur la glace.

### Blocs posés sur la piste

| Bloc | Effet |
|---|---|
| Cube d'objets | donne un objet tiré au sort au joueur qui n'en a pas, puis réapparaît au bout de 3 secondes |
| Accélérateur | donne un coup d'accélérateur à la voiture qui roule dessus |
| Flaque d'huile | fait partir la voiture en glissade |

### Objets

Un joueur ne porte qu'un objet à la fois. Il est affiché dans le cadre en haut de l'écran, de son côté.

| Objet | Chances | Effet |
|---|---|---|
| Banane | 20 % | posée derrière le kart, fait glisser celui qui roule dessus |
| Bob-omb | 20 % | posée derrière le kart, elle dérive puis explose au contact d'un kart, d'un mur, ou au bout de 7 secondes |
| Carapace verte | 18 % | part en ligne droite et rebondit jusqu'à 5 fois sur les murs |
| Champignon | 15 % | coup d'accélérateur |
| Carapace bleue | 11 % | poursuit l'autre joueur |
| Faux cube | 10 % | ressemble à un cube d'objets, mais arrête net celui qui le touche |
| Étoile | 6 % | rend invincible et plus rapide pendant 3 secondes |

### Personnages

Six personnages sont proposés : DK, Waluigi, Yoshi, RK, Peach et Bowser. Chacun a sa masse, son couple moteur, sa puissance de freinage, sa vitesse de braquage et ses dimensions, réglés dans `constants.py`. Les plus lourds sont plus puissants mais moins vifs. Peach est la seule traction, les autres sont des propulsions. Les jauges affichées dans le menu donnent une indication de ces différences.

### Circuits

| Circuit | Fichier | Particularité |
|---|---|---|
| Peanut Raceway | `ID_001.json` | circuit de campagne, simple, pour prendre le jeu en main |
| Col des Lacets | `ID_003.json` | enchaînement de virages serrés dans la prairie |
| Forge Infernale | `ID_004.json` | tracé en huit au-dessus de la lave |
| Royal Flush | `ID_005.json` | tapis rouge d'un casino |
| Neon Boulevard | `ID_007.json` | rues d'une ville, la nuit |
| Ruban Cosmique | `ID_008.json` | route arc-en-ciel dans l'espace, entourée de vide |
| Jungle Perdue | `ID_009.json` | piste de terre dans la jungle, qui se croise |
| Ponton Fantôme | `ID_010.json` | pontons de bois à angles droits, au-dessus du vide |

Toutes les courses se jouent en quatre tours.

## Architecture du code

| Partie | Dossier | Rôle |
|---|---|---|
| Modèle | `model/` | l'état du jeu et ses règles : voitures, circuit, joueurs, objets, menus. Il ne dessine rien et ne lit pas le clavier. |
| Vue | `view/` | dessine le modèle à l'écran, sans le modifier. |
| Contrôleur | `controller/` | la boucle du jeu, le clavier, la musique et les bruitages. |

À chaque image (60 par seconde), le contrôleur lit le clavier, met le modèle à jour, demande à la vue de le dessiner, puis ajuste la musique.

Le jeu est un automate à états (`GameState` dans `constants.py`) : introduction, menu principal, commandes, choix du circuit, choix du personnage, chargement, course, pause, résultats. L'état courant décide de ce que font les touches, de ce qui est dessiné et de la musique jouée.

Classes principales :

| Classe | Fichier | Rôle |
|---|---|---|
| `GameController` | `controller/game_controller.py` | boucle principale et tri des touches selon l'état |
| `InputHandler` | `controller/input_handler.py` | traduit les touches d'un joueur en actions (accélérer, tourner...) |
| `AudioController` | `controller/audio_controller.py` | bruitages, et musique selon l'état du jeu |
| `GameModel` | `model/game_model.py` | état global : écran courant, circuit, joueurs, objets, touches |
| `Player` | `model/player.py` | un joueur : sa voiture, son objet, ses tours et son dernier point de passage |
| `Car`, `Tire`, `TireMark` | `model/car.py`, `model/tire.py`, `model/tire_mark.py` | physique de la voiture, de ses quatre pneus, et traces au sol |
| `Circuit`, `RoadTile`, `Checkpoint` | `model/circuit.py`, `model/road_tile.py`, `model/checkpoint.py` | grille des terrains, points de passage et ligne d'arrivée |
| `Item` et ses dix sous-classes | `model/item.py` | classe abstraite des objets et des blocs : cube, objets à utiliser, accélérateur, huile |
| `Menu` et ses six sous-classes | `model/menu.py` | classe abstraite des menus : principal, commandes, circuit, personnage, pause, résultats |
| `GameView` | `view/game_view.py` | dessin des menus, de la course, du HUD et de la vidéo |

## Structure du projet

```
.
├── main.py                     # Point d'entrée : initialise pygame et lance le contrôleur
├── constants.py                # Fenêtre, états du jeu, terrains, pneus, voitures, touches par défaut
├── requirements.txt            # Dépendances Python (pygame, opencv)
├── model/                      # MODÈLE : état et règles du jeu
│   ├── game_model.py           #   État global, déroulement de la course
│   ├── player.py               #   Joueur : voiture, objet, tours, retour au point de passage
│   ├── car.py                  #   Voiture : moteur, direction, collisions, effets des objets
│   ├── tire.py                 #   Pneu : glissement, forces, charge verticale
│   ├── tire_mark.py            #   Trace de pneu
│   ├── circuit.py              #   Circuit : lecture du JSON, grille des terrains
│   ├── road_tile.py            #   Case du circuit
│   ├── checkpoint.py           #   Point de passage et ligne d'arrivée
│   ├── item.py                 #   Objets et blocs (classe abstraite Item et sous-classes)
│   └── menu.py                 #   Menus (classe abstraite Menu et sous-classes)
├── view/                       # VUE : affichage
│   └── game_view.py            #   Menus, course, HUD, vidéo d'introduction
├── controller/                 # CONTRÔLEUR : boucle, clavier, son
│   ├── game_controller.py      #   Boucle principale et gestion des événements
│   ├── input_handler.py        #   Touches du clavier vers actions
│   └── audio_controller.py     #   Musiques et bruitages
├── tools/                      # Fonctions utilitaires
│   ├── track_converter.py      #   Image de circuit vers grille de terrains
│   └── degree_trig.py          #   Sinus et cosinus en degrés
└── assets/                     # Ressources
    ├── tracks/                 #   Circuits : ID_xxx.json, Nom.png, Nom_layout.png
    ├── sprites/                #   Karts (cars/) et icônes des personnages (icons/)
    ├── items/                  #   Images des objets
    ├── ui/                     #   Interface : boutons, titres, HUD, écran de fin, police
    ├── music/                  #   Musiques des menus, des circuits et de l'introduction
    ├── sounds/                 #   Bruitages
    └── video/                  #   Vidéo d'introduction
```

## Déclaration d'utilisation des outils d'IA


- [ ] Traduction / explication du sujet :
- [ ] Conception :
- [X] Code :
- [ ] Débogage :
- [X] Commentaires et docstrings :
- [X] Diagramme UML :
- [X] Génération d'assets

## Membres du groupe

- Louis PLOTTIER : 21202191
- Aurèle CAUCHETEUX : 21623770
- Grégoire DUMUR : 21224117
