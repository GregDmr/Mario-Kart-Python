import sys

import pygame

import constants as c
from controller.audio_controller import AudioController
from controller.input_handler import InputHandler
from model.game_model import GameModel
from view.game_view import GameView

# On laisse les deux joueurs naviguer dans les menus
UP_KEYS = (pygame.K_UP, pygame.K_z)
DOWN_KEYS = (pygame.K_DOWN, pygame.K_s)
LEFT_KEYS = (pygame.K_LEFT, pygame.K_q)
RIGHT_KEYS = (pygame.K_RIGHT, pygame.K_d)


class GameController:
    """Contrôleur principal : boucle du jeu, événements clavier, lien entre le modèle, la vue et le son"""

    def __init__(self):
        """Constructeur de la classe GameController"""

        self.screen = pygame.display.set_mode(
            (c.WINDOW_WIDTH, c.WINDOW_HEIGHT), pygame.SCALED | pygame.RESIZABLE
        )  # Création de la fenêtre graphique (SCALED : l'image s'adapte à la taille de la fenêtre)
        self.clock = pygame.time.Clock()  # Initialisation de l'horloge interne du jeu
        self.model = GameModel()  # Instanciation de notre classe GameModel
        self.view = GameView(
            self.screen
        )  # Connexion entre la partie graphique et la fenêtre de l'écran
        self.input_handlers = [
            InputHandler(keybinds) for keybinds in self.model.keybinds
        ]  # Initialisation du module pour gérer les entrées de  l'utilisateur
        self.audio_handler = AudioController(
            self.model
        )  # Il faut passer le modele pour que le controle de la musique sache l'etat du jeu.
        self.running = True  # Booléen qui maintient la boucle du jeu active
        self.view.start_intro(
            c.INTRO_VIDEOS[:1]  # On lit la 1e partie de l'intro
        )  # Au lancement, seule l'ouverture de l'introduction est jouée
        self.model.change_state(c.GameState.INTRO)

    def run(self) -> None:
        """Boucle principale du jeu (tourne en continu à chaque frame)"""

        while self.running:
            self.handle_events()  # Récupération des actions
            self.update()  # Mise à jour de la logique ainsi que la position des éléments
            self.render()  # Redessine tout à l'écran
            self.music()  # Joue la musique
            self.clock.tick(c.FPS)  # Régulation de la vitesse d'affichage du jeu

    def handle_events(self) -> None:
        """Analyse de tous les évènements depuis la frame précédente"""

        # Itération sur les événements enregistrés depuis la frame précédente (clics, touches, fermeture de fenêtre...)
        for event in pygame.event.get():
            # Si l'utilisateur quitte la fenêtre par la croix rouge
            if event.type == pygame.QUIT:
                self.quit()  # Execution de la méthode de sortie de jeu
            # Gestion des autres évènements si on appuie sur une touche
            elif event.type == pygame.KEYDOWN:
                self.handle_keydown(
                    event.key
                )  # Execution de la méthode qui gère les touches enfoncées

    def handle_keydown(self, key: int) -> None:
        """Aiguille l'action d'une touche selon l'état actuel du jeu"""

        if key == pygame.K_F11:
            # Passage en plein écran (si on fait F11)
            pygame.display.toggle_fullscreen()
            return

        if (
            self.model.state == c.GameState.INTRO
        ):  # N'importe quelle touche coupe la vidéo d'introduction
            self.model.change_state(c.GameState.MENU)
            return

        if (
            self.model.state == c.GameState.MENU and key == pygame.K_t
        ):  # T rejoue toute l'introduction, depuis le menu principal seulement
            self.view.start_intro(c.INTRO_VIDEOS)
            self.model.change_state(c.GameState.INTRO)
            return

        menu = self.model.current_menu()
        if menu is not None:  # Si on est dans un menu
            self.handle_menu_key(menu, key)

        elif key == pygame.K_ESCAPE:  # Pas de menu en course : Echap ouvre la pause
            self.model.change_state(c.GameState.PAUSE)

        else:
            # Un seul joueur en contre-la-montre : on ignore les touches du joueur 2
            for index, handler in enumerate(self.input_handlers[: len(self.model.players)]):
                # Gestion touche pour utilisation item
                if key in handler.keybinds["use_item"]:
                    self.model.use_item(index, self.audio_handler)

                # Gestion touche pour klaxon
                elif key in handler.keybinds["klaxon"]:
                    self.audio_handler.play_sound(f"horn{index + 1}")

                # Gestion touche pour revenir au dernier point de passage
                elif key in handler.keybinds["respawn"]:
                    self.model.respawn(index, self.audio_handler)

        if self.model.state == c.GameState.LOADING:  # Un circuit vient d'être choisi
            self.render()  # On affiche l'écran de chargement avant de charger, sinon il n'apparaîtrait jamais
            self.model.start_race()

        # Si on choisit de quitter via le bouton ou échap, on applique la méthode quit
        if self.model.state == c.GameState.QUIT:
            self.quit()

    def handle_menu_key(self, menu, key: int):
        """Mêmes touches pour tous les menus"""
        # Uniquement pour le menu de keybinds, sert à attendre l'input pour changer la touche sans appliquer au menu
        if menu.waiting_key:
            menu.capture_key(key)

        # Mouvements
        elif key in UP_KEYS:
            self.move_menu(menu, -1)
        elif key in DOWN_KEYS:
            self.move_menu(menu, 1)
        elif key in LEFT_KEYS:
            menu.move_side(-1)
        elif key in RIGHT_KEYS:
            menu.move_side(1)

        elif key == pygame.K_RETURN:
            menu.select()  # Chaque menu fait sa propre action

            # Application du son next uniquement dans le menu et dans les commandes
            if self.model.state in (c.GameState.MENU, c.GameState.KEYBINDS):
                self.audio_handler.play_sound("next")

        elif key == pygame.K_ESCAPE:
            menu.back()  # Pareil que pour select,on revient au menu précédent (dépend du menu actuel)
            if self.model.state in (c.GameState.MENU, c.GameState.KEYBINDS):
                self.audio_handler.play_sound("back")

    def move_menu(self, menu, delta: int) -> None:
        """Déplace le curseur du menu vers le haut ou le bas, avec un bruitage si la sélection a changé"""
        menu.move(delta)

    def update(self) -> None:
        """Mise à jour de la logique du jeu et de la physique de la voiture"""

        if (
            self.model.state == c.GameState.INTRO and self.view.intro_finished
        ):  # Fin de la vidéo d'introduction, on retourne au menu principal
            self.model.change_state(c.GameState.MENU)

        # Si on est hors course, rien ne bouge
        if self.model.state != c.GameState.RACING:
            return

        for player, handler in zip(self.model.players, self.input_handlers):
            if (
                player.is_respawning()
            ):  # pas de commande pendant le retour au point de passage
                continue

            # On récupère le dict avec tout les inputs du joueur
            player_input = handler.get_inputs()
            self.apply_input(
                player.car, player_input
            )  # Application du dictionnaire des inputs sur l'instance de la voiture
        self.model.update(self.audio_handler)  # Mise à jour du modèle

    def apply_input(self, car, player_input) -> None:
        """Modification des paramètres internes de l'instance car avec les paramètres du dictionnaire player_input"""

        # on passe les inputs à la classe voiture qui gère ensuite la physique selon les inputs
        car.compute_new_metrics(player_input)

    def render(self) -> None:
        """Affichage de l'état du modèle dans la fenêtre de jeu"""

        self.view.draw(self.model)

    def quit(self) -> None:
        """Méthode de sortie du jeu"""

        self.running = False  # Permet de cesser la boucle de la méthode run
        pygame.quit()  # Libération de l'espace mémoire alloué à pygame
        sys.exit()  # Arrêt de l'interpréteur Python

    def music(self):
        """Met à jour la musique selon l'état du jeu"""
        self.audio_handler.update_music()
