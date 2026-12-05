import os
import json
import pygame
from abc import ABC, abstractmethod
from constants import GameState, PATH_TRACKS, CHARACTER_NAMES, SELECTABLE_CARS, CAR_SPRITE, CAR_ICONS_DIRECTORY, CAR_STATS
from tools.best_times import load_best_times



def texture_path(track_path: str):
    """Image affichée d'un circuit : sa texture si elle existe, sinon la carte elle-même"""
    texture = os.path.splitext(track_path)[0] + "_texture.png"  #"xx_nom.png" devient "xx_nom_texture.png"
    if os.path.exists(texture):
        return texture
    return track_path

class Menu(ABC):
    """Classe pour un menu générique"""

    title: str = ""
    waiting_key: bool = False  #Vrai si le menu attend une touche à enregistrer (menu des commandes)
    message: str = ""  #Message affiché sous les options

    def __init__(self, game_model, options: list[str]):
        """Crée le menu à partir du modèle et de ses options"""
        self.game_model = game_model  #Modèle sur lequel agit le menu (pour changer d'état, lancer la course...)
        self.options = options  #Textes affichés sur les boutons
        self.selected = 0  #On commence dans la liste de choix au premier, donc 0 de la liste
        self.audio_controller = game_model.audio_controller

    def move(self, delta: int):
        """Déplacement du curseur dans la liste d'options du menu"""
        self.selected = (self.selected + delta) % len(self.options)  #On fait ça pour gérer le bouclage : quand on arrive à la dernière option, continuer refait passer sur la première

    def move_side(self, delta: int):
        """Déplacement du curseur vers la gauche ou la droite, aucun par défaut"""

    @abstractmethod
    def select(self):
        """ Action de la touche Entrée """

    @abstractmethod
    def back(self):
        """Action de la touche Echap """

    def preview_path(self):
        """Image d'aperçu de l'option sélectionnée, aucune par défaut"""
        return None  #Seul TrackMenu la redéfinit

    def stats(self):
        """Statistiques de l'option sélectionnée, aucune par défaut"""
        return None  #Seul CarMenu la redéfinit

    def records(self):
        """Records de l'option sélectionnée, aucun par défaut"""
        return None  #Seul TrackMenu la redéfinit


class MainMenu(Menu):
    """Menu principal : jouer, contre-la-montre, changer les commandes ou quitter"""

    title = "Mafia Kart VI"

    def __init__(self, game_model):
        """Crée le menu avec ses quatre options"""
        super().__init__(game_model, ["Jouer", "Contre la montre", "Commandes", "Quitter"])  #Appelle le constructeur de Menu avec les options de ce menu

    def select(self):
        """Lance l'action de l'option choisie : jouer, contre-la-montre, commandes ou quitter"""
        if self.selected in (0, 1):  #Options "Jouer" (0) et "Contre la montre" (1) : même choix de circuit
            self.game_model.time_trial_mode = self.selected == 1
            self.game_model.change_state(GameState.TRACK_SELECT)
            self.audio_controller.play_sound("select_map")
        elif self.selected == 2:  #Option "Commandes"
            self.game_model.change_state(GameState.KEYBINDS)
        else:  #Option "Quitter" : le modèle ne ferme pas le jeu lui-même, il passe en QUIT et le contrôleur s'en charge
            self.game_model.change_state(GameState.QUIT)

    def back(self):
        """Quitte le jeu"""
        self.game_model.change_state(GameState.QUIT)  #Echap dans le menu principal quitte le jeu


ACTION_LABELS = {"accelerate": "Accélérer", "decelerate": "Freiner", "turn_left": "Gauche",
                 "turn_right": "Droite", "use_item": "Objet", "klaxon": "Klaxon", "respawn": "Respawn"}


class KeybindsMenu(Menu):
    """Affichage et modification des touches des deux joueurs"""

    title = "Commandes"

    def __init__(self, game_model):
        """Crée une ligne par action de chaque joueur, puis Réinitialiser et Retour"""
        self.entries = [(player, action) for player, player_keys in enumerate(game_model.keybinds) for action in player_keys]  #(joueur, action) de chaque ligne
        self.rows = len(game_model.keybinds[0])  #lignes d'actions par colonne, une colonne par joueur
        self.row = 0  #ligne du curseur : une action, ou self.rows pour la ligne Réinitialiser / Retour
        self.column = 0  #colonne du curseur : joueur 1 (0) ou joueur 2 (1)
        super().__init__(game_model, [])
        self.refresh_options()

    def refresh_options(self):
        """Recalcule le texte des options à partir des touches actuelles"""
        self.options = []
        for player, action in self.entries:
            keys = " / ".join(pygame.key.name(key) for key in self.game_model.keybinds[player][action])
            self.options.append(f"{ACTION_LABELS[action]} : {keys}")
        self.options += ["Réinitialiser", "Retour"]

    def move(self, delta: int):
        """Monte ou descend dans la colonne, la dernière ligne étant Réinitialiser / Retour"""
        self.row = (self.row + delta) % (self.rows + 1)
        self.update_selected()

    def move_side(self, delta: int):
        """Passe d'une colonne à l'autre (joueur 1, joueur 2 ; Réinitialiser, Retour)"""
        self.column = (self.column + delta) % 2
        self.update_selected()

    def update_selected(self):
        """Calcule l'option sélectionnée à partir de la ligne et de la colonne du curseur"""
        if self.row < self.rows:
            self.selected = self.column * self.rows + self.row
        else:
            self.selected = len(self.entries) + self.column

    def select(self):
        """Attend la nouvelle touche de la ligne choisie, ou réinitialise, ou revient au menu principal"""
        if self.selected < len(self.entries):
            self.waiting_key = True
            self.message = "Appuyez sur la nouvelle touche (Echap : annuler)"
        elif self.selected == len(self.entries):  #Option "Réinitialiser"
            self.game_model.reset_keybinds()
            self.refresh_options()
        else:  #Option "Retour"
            self.back()

    def capture_key(self, key: int):
        """Enregistre la touche appuyée pendant l'attente, sauf Echap (annule) ou touche prise par une autre action"""
        player, action = self.entries[self.selected]
        if key == pygame.K_ESCAPE:
            self.waiting_key = False
            self.message = ""
        elif self.game_model.is_key_used(key) and key not in self.game_model.keybinds[player][action]:
            self.message = "Touche déjà utilisée, choisissez-en une autre"
        else:
            self.game_model.set_key(player, action, key)
            self.waiting_key = False
            self.message = ""
            self.refresh_options()

    def back(self):
        """Revient au menu principal"""
        self.game_model.change_state(GameState.MENU)


class TrackMenu(Menu):
    """Choix du circuit parmi les cartes disponibles"""

    title = "Choix du circuit"

    def __init__(self, game_model):
        """Liste les circuits du dossier des circuits et affiche leurs noms"""
        # On liste uniquement les fichiers JSON 
        json_names = sorted(n for n in os.listdir(PATH_TRACKS) if n.lower().endswith(".json"))
        self.tracks = [os.path.join(PATH_TRACKS, n) for n in json_names]

        # On extrait le track_name de chaque JSON pour l'affichage dans le menu
        display_names = []
        self.track_ids = []  #Identifiant de chaque circuit, clé de ses records
        for path in self.tracks:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                name = data.get("track_name", "Circuit").replace("_", " ")
                display_names.append(name)
                self.track_ids.append(data.get("track_id"))

        super().__init__(game_model, display_names)
        self.saved_records = {}  #Records lus dans le fichier, mis à jour à chaque ouverture du menu

    def refresh_records(self):
        """Relit le fichier des records (appelé à l'ouverture du menu)"""
        self.saved_records = load_best_times()

    def records(self):
        """Records du circuit sélectionné en contre-la-montre, None sinon"""
        if not self.game_model.time_trial_mode:
            return None
        return self.saved_records.get(self.track_ids[self.selected], {})

    def select(self):
        """Prépare la course sur le circuit choisi"""
        # Transmet le chemin du JSON sélectionné au GameModel
        self.game_model.prepare_race(self.tracks[self.selected])

    def back(self):
        """Revient au menu principal"""
        self.game_model.change_state(GameState.MENU)

    def preview_path(self):
        """Retrouve l'image PNG de texture associée au JSON sélectionné"""

        json_path = self.tracks[self.selected]
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        # On reconstruit le chemin de l'image à partir du track_name du JSON
        track_name = data.get("track_name")
        png_path = os.path.join(PATH_TRACKS, f"{track_name}.png")

        return png_path


class CarMenu(Menu):
    """Choix du personnage de chaque joueur, l'un après l'autre"""

    def __init__(self, game_model):
        """Crée la liste des personnages et commence par le joueur 1"""
        super().__init__(game_model, [CHARACTER_NAMES[car] for car in SELECTABLE_CARS])
        self.set_player(0)

    def set_player(self, player: int):
        """Passe au joueur donné et place le curseur sur son personnage actuel"""
        self.player = player  #Joueur (0 ou 1) qui choisit en ce moment
        self.title = f"Joueur {player + 1} : choix du personnage"
        self.selected = SELECTABLE_CARS.index(self.game_model.chosen_cars[player])

    def select(self):
        """Retient le personnage du joueur, puis passe au joueur suivant ou au chargement"""
        self.game_model.chosen_cars[self.player] = SELECTABLE_CARS[self.selected]
        if self.player == 0 and not self.game_model.time_trial_mode:  #en contre-la-montre, seul le joueur 1 choisit
            self.set_player(1)
        else:
            self.game_model.change_state(GameState.LOADING)

    def back(self):
        """Revient au choix du joueur 1, ou au choix du circuit"""
        if self.player == 1:
            self.set_player(0)
        else:
            self.game_model.change_state(GameState.TRACK_SELECT)

    def preview_path(self):
        """Icône du personnage sélectionné"""
        return os.path.join(CAR_ICONS_DIRECTORY, CAR_SPRITE[SELECTABLE_CARS[self.selected]])

    def stats(self):
        """Statistiques du personnage sélectionné"""
        return CAR_STATS[SELECTABLE_CARS[self.selected]]


class PauseMenu(Menu):
    """Pause : reprendre la course, la recommencer ou revenir au menu principal"""

    title = "Pause"

    def __init__(self, game_model):
        """Crée le menu avec ses trois options"""
        super().__init__(game_model, ["Reprendre", "Recommencer", "Menu principal"])

    def select(self):
        """Reprend la course, la recommence ou revient au menu principal"""
        if self.selected == 0:  #Option "Reprendre" : la course repart là où elle était
            self.game_model.change_state(GameState.RACING)
        elif self.selected == 1:  #Option "Recommencer" : mêmes voitures, même circuit
            self.game_model.restart_race()
        else:  #Option "Menu principal" : la course est abandonnée
            self.game_model.change_state(GameState.MENU)

    def back(self):
        """Reprend la course"""
        self.game_model.change_state(GameState.RACING)  #Echap en pause reprend la course


class ResultsMenu(Menu):
    """Fin de course : nom du vainqueur et retour au menu principal"""

    title = "Course terminée"  #remplacé par le nom du vainqueur à la fin de la course

    def __init__(self, game_model):
        """Crée le menu avec sa seule option"""
        super().__init__(game_model, ["Menu principal"])

    def select(self):
        """Revient au menu principal"""
        self.game_model.change_state(GameState.MENU)

    def back(self):
        """Revient au menu principal"""
        self.game_model.change_state(GameState.MENU)
