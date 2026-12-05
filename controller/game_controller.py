import sys

import pygame

import constants as c
from controller.audio_controller import AudioController
from controller.input_handler import InputHandler
from controller.lan import LanHost, LanClient, local_ip, RACE_ACTIONS
from model.game_model import GameModel
from model.snapshot import RACE_STATES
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
        self.lan: LanHost | LanClient | None = None  # Partie en réseau local en cours, None sinon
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
            # Caractères tapés (avec Maj, accents...), pour la saisie de l'adresse IP
            elif event.type == pygame.TEXTINPUT:
                menu = self.model.current_menu()
                if menu is not None:
                    menu.capture_text(event.text)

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

        # Joueur 2 en réseau : la course tourne chez l'hôte, même la pause et l'écran de fin
        if self.lan is not None and self.lan.role == "client" and self.model.state in RACE_STATES:
            self.handle_client_race_key(key)
            return

        menu = self.model.current_menu()
        if menu is not None:  # Si on est dans un menu
            self.handle_menu_key(menu, key)

        elif key == pygame.K_ESCAPE:  # Pas de menu en course : Echap ouvre la pause
            self.model.change_state(c.GameState.PAUSE)

        else:
            found = self.race_action(key)
            if found is not None:
                index, action = found
                if self.lan is not None:  # hôte en réseau : les touches J1 et J2 pilotent le kart de cette machine
                    self.do_action(0, action)
                elif index < len(self.model.players):  # un seul joueur en contre-la-montre : touches du joueur 2 ignorées
                    self.do_action(index, action)

        if self.model.state == c.GameState.LOADING:  # Un circuit vient d'être choisi
            self.render()  # On affiche l'écran de chargement avant de charger, sinon il n'apparaîtrait jamais
            if self.lan is not None:
                self.lan.start_race()  # le joueur 2 charge le même circuit en même temps
            else:
                self.model.start_race()

        if self.model.state == c.GameState.LAN_WAIT and self.lan is None:  # Adresse de l'hôte validée
            self.render()  # On affiche « Connexion à ... » pendant la tentative
            self.join_host()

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

        if self.lan is None and self.model.state == c.GameState.LAN_HOST:  # « Héberger » vient d'être choisi
            self.open_host()
        if self.lan is not None:
            self.update_lan()
        # Le joueur 2 en réseau ne calcule rien : il dessine l'état envoyé par l'hôte
        if self.lan is not None and self.lan.role == "client":
            return

        # Hors course rien ne bouge ; en réseau, la course attend que le joueur 2 ait chargé le circuit
        if self.model.state == c.GameState.RACING and (self.lan is None or self.lan.client_ready):
            for player, player_input in zip(self.model.players, self.race_inputs()):
                if (
                    player.is_respawning()
                ):  # pas de commande pendant le retour au point de passage
                    continue
                self.apply_input(
                    player.car, player_input
                )  # Application du dictionnaire des inputs sur l'instance de la voiture
            self.model.update(self.audio_handler)  # Mise à jour du modèle

        if self.lan is not None:
            self.lan.send_state()  # Etat de la course pour le joueur 2

    def race_inputs(self) -> list[dict]:
        """Touches maintenues de chaque joueur ; en réseau, le joueur 2 joue sur l'autre machine"""
        if self.lan is not None:
            return [self.local_inputs(), self.lan.remote_inputs]
        return [handler.get_inputs() for handler in self.input_handlers]

    def local_inputs(self) -> dict:
        """Touches maintenues du joueur de cette machine en réseau : touches du joueur 1 ou du joueur 2, au choix"""
        inputs = [handler.get_inputs() for handler in self.input_handlers]
        return {action: any(player_input[action] for player_input in inputs) for action in inputs[0]}

    def race_action(self, key: int) -> tuple[int, str] | None:
        """Action ponctuelle de la touche (objet, klaxon ou respawn) et numéro du joueur à qui appartient la touche"""
        for index, handler in enumerate(self.input_handlers):
            for action in RACE_ACTIONS:
                if key in handler.keybinds[action]:
                    return index, action
        return None

    def do_action(self, index: int, action: str) -> None:
        """Le joueur index utilise son objet, klaxonne ou retourne au dernier point de passage"""
        if action == "use_item":
            self.model.use_item(index, self.audio_handler)
        elif action == "klaxon":
            self.audio_handler.play_sound(f"horn{index + 1}")
        else:
            self.model.respawn(index, self.audio_handler)

    def handle_client_race_key(self, key: int) -> None:
        """Touches du joueur 2 en réseau pendant la course : envoyées à l'hôte, sauf pour quitter l'écran de fin"""
        if self.model.state == c.GameState.RESULTS:
            if key in (pygame.K_RETURN, pygame.K_ESCAPE):
                self.model.change_state(c.GameState.MENU)  # la connexion est fermée à l'image suivante
        elif key == pygame.K_ESCAPE:  # met en pause ou reprend, pour les deux joueurs
            self.lan.send({"type": "pause"})
        elif self.model.state == c.GameState.RACING:
            found = self.race_action(key)
            if found is not None:
                self.lan.send({"type": "action", "action": found[1]})

    def open_host(self) -> None:
        """Ouvre la partie et affiche l'adresse que le joueur 2 doit taper"""
        try:
            self.lan = LanHost(self)
        except OSError:
            self.model.change_state(c.GameState.LAN)
            self.model.menus[c.GameState.LAN].message = f"Le port {c.LAN_PORT} est déjà utilisé"
            return
        self.model.menus[c.GameState.LAN_HOST].message = (
            f"Adresse de cet ordinateur : {local_ip()}\nEn attente du joueur 2..."
        )

    def join_host(self) -> None:
        """Se connecte à l'adresse tapée ; en cas d'échec, revient à la saisie avec un message"""
        address = self.model.menus[c.GameState.LAN_JOIN].address
        try:
            self.lan = LanClient(self, address)
        except OSError:
            self.model.change_state(c.GameState.LAN_JOIN)
            self.model.menus[c.GameState.LAN_JOIN].message = f"Aucune partie trouvée sur {address}"
            return
        self.model.menus[c.GameState.LAN_WAIT].message = "Connecté ! En attente du départ donné par l'hôte..."

    def update_lan(self) -> None:
        """Lit la connexion ; la ferme si on est revenu aux menus ou si l'autre machine est partie"""
        if self.model.state in (c.GameState.MENU, c.GameState.LAN):
            self.close_lan()
            return
        self.lan.update()
        if self.lan.closed:
            message = self.lan.disconnect_message
            self.close_lan()
            if self.model.state != c.GameState.RESULTS:  # sur l'écran de fin, on laisse lire les résultats
                self.model.change_state(c.GameState.LAN)
                self.model.menus[c.GameState.LAN].message = message

    def close_lan(self) -> None:
        """Ferme la partie en réseau"""
        self.lan.close()
        self.lan = None
        self.model.lan_role = None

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
