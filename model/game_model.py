from constants import GameState, DEFAULT_KEYBINDS, CHARACTER_NAMES, COUNTDOWN_DURATION, GO_DURATION, TIME_TRIAL_LAPS, TIME_TRIAL_COUNTDOWN
from model.car import Car
from model.player import Player
from model.circuit import Circuit
from model.road_tile import RoadTile
from model.time_trial import TimeTrial
from model.ghost import Ghost
from tools.best_times import load_ghost
from model.menu import Menu, MainMenu, TrackMenu, CarMenu, PauseMenu, ResultsMenu, KeybindsMenu, LanMenu, LanHostMenu, LanWaitMenu, JoinMenu, texture_path
from pygame.image import load
from pygame.transform import scale
from model.item import Bobomb, ItemBox, Mushroom
import math
from itertools import combinations
from controller.audio_controller import AudioController
from typing import Optional

class GameModel:
    """ Représentation du modèle global du jeu """
    def __init__(self):
        """ Initialisation du modèle """
        self.state: str = GameState.MENU # Etat du jeu, menu par défaut
        self.circuit: Circuit | None = None # Référence vers le circuit actif
        self.players: list[Player] = [] # Joueurs de la course en cours
        self.cars: list[Car] = [] # Voitures de la course en cours
        #copie : modifier une touche ne doit pas modifier DEFAULT_KEYBINDS
        self.keybinds = [{action: list(keys) for action, keys in player_keys.items()} for player_keys in DEFAULT_KEYBINDS]
        self.items = [] # Liste des items présents sur la piste
        self.pending_track: str | None = None  #Circuit choisi, chargé pendant l'écran de chargement
        self.chosen_cars: list[int] = [1, 3, 2, 4]  #Indice de la voiture de chaque joueur (listes de constants.py)
        self.player_count: int = 2  #Joueurs d'une course : 2 sur un clavier, 2 à 4 en réseau local
        self.countdown: int = 0  #images restantes avant le départ ; négatif tant que le « GO » reste affiché
        self.time_trial_mode: bool = False  #Vrai si le prochain circuit se court en contre-la-montre (1 joueur)
        self.time_trial: TimeTrial | None = None  #Chronomètre de l'essai en cours, None hors contre-la-montre
        self.ghost: Ghost | None = None  #Fantôme de la meilleure course du circuit, None s'il n'y en a pas ou hors contre-la-montre
        self.lan_role: str | None = None  #"host" ou "client" en réseau local, None sinon
        self.local_player: int | None = None  #Joueur de cette machine en réseau local (suivi par la caméra), None en jeu local
        self.audio_controller = AudioController(self)

        # Un menu par état qui en a un
        self.menus: dict[str, Menu] = {
            GameState.MENU: MainMenu(self),
            GameState.KEYBINDS: KeybindsMenu(self),
            GameState.TRACK_SELECT: TrackMenu(self),
            GameState.CAR_SELECT: CarMenu(self),
            GameState.PAUSE: PauseMenu(self),
            GameState.RESULTS: ResultsMenu(self),
            GameState.LAN: LanMenu(self),
            GameState.LAN_HOST: LanHostMenu(self),
            GameState.LAN_JOIN: JoinMenu(self),
            GameState.LAN_WAIT: LanWaitMenu(self, "Rejoindre une partie"),
        }

    def is_key_used(self, key: int) -> bool:
        """ Indique si la touche sert déjà à une action de l'un des joueurs"""
        for player_keys in self.keybinds:
            for keys in player_keys.values():
                if key in keys:
                    return True
        return False

    def set_key(self, player: int, action: str, key: int) -> None:
        """Associe une seule touche à l'action du joueur"""
        self.keybinds[player][action] = [key]

    def reset_keybinds(self) -> None:
        """ Remet les touches par défaut, dans les mêmes dictionnaires (lus par les InputHandler)"""
        for player_keys, default_keys in zip(self.keybinds, DEFAULT_KEYBINDS):
            player_keys.clear()
            player_keys.update({action: list(keys) for action, keys in default_keys.items()})

    def current_menu(self):
        """Menu de l'état courant, ou None """
        return self.menus.get(self.state)  #get renvoie None si l'état n'a pas de menu (ex : RACING)

    def change_state(self, new_state: str):
        """ Change d'écran """
        self.state = new_state
        # La pause s'ouvre toujours sur "Reprendre"
        if new_state == GameState.PAUSE: 
            self.menus[GameState.PAUSE].selected = 0

        # Les records affichés dans le choix du circuit sont relus à chaque ouverture
        if new_state == GameState.TRACK_SELECT:
            self.menus[GameState.TRACK_SELECT].refresh_records()

        # Retour au menu principal ou au menu réseau : on n'est plus ni hôte ni client
        if new_state in (GameState.MENU, GameState.LAN):
            self.lan_role = None
            self.player_count = 2
            self.local_player = None

        #Le choix commence par le joueur 1, sauf pour un joueur qui rejoint une partie en réseau et choisit sur sa machine
        if new_state == GameState.CAR_SELECT:
            self.menus[GameState.CAR_SELECT].set_player(1 if self.lan_role == "client" else 0)
            self.audio_controller.play_sound("select_player")

    def prepare_race(self, track_path: str) -> None:
        """ Retient le circuit choisi et passe au choix des personnages """
        self.pending_track = track_path
        self.change_state(GameState.CAR_SELECT)

    def start_race(self) -> None:
        """ Charge le circuit retenu et lance la course """
        self.load_circuit(self.pending_track)
        self.change_state(GameState.RACING)
        self.start_countdown()

    def restart_race(self) -> None:
        """ Relance la course sur le circuit déjà chargé, sans le reconvertir """
        # Réinitialisation des joueurs + items
        self.spawn_players()
        self.items = self.track_items()
        for item in self.items:
            item.is_active = True
        self.reset_time_trial()

        self.change_state(GameState.RACING)
        self.start_countdown()

    def start_countdown(self) -> None:
        """ Lance le décompte du départ : 3 s avec son, ou 1 s sans le jingle 3-2-1 en contre-la-montre """
        if self.time_trial_mode:
            self.countdown = TIME_TRIAL_COUNTDOWN
        else:
            self.countdown = COUNTDOWN_DURATION
            self.audio_controller.play_sound("depart1")

    def load_circuit(self, json_track_path: str) -> None:
        """ Charge le circuit depuis son fichier JSON, prépare le rendu et fait spawner les entités. """

        # Instanciation du Circuit 
        self.circuit = Circuit(json_track_path)
        if self.time_trial_mode:
            self.circuit.laps = TIME_TRIAL_LAPS

        # Rendu de la texture visuelle pour l'affichage Pygame
        self.circuit_texture_render = load(self.circuit.texture_path).convert_alpha()
        self.circuit_texture_render = scale(self.circuit_texture_render, (self.circuit.width, self.circuit.height))  # à la taille du monde
        # Texture du niveau supérieur (ponts), dessinée par-dessus les karts du niveau 0 ; None si le circuit n'en a pas
        self.circuit_upper_render = None
        if self.circuit.upper_texture_path is not None:
            self.circuit_upper_render = load(self.circuit.upper_texture_path).convert_alpha()
            self.circuit_upper_render = scale(self.circuit_upper_render, (self.circuit.width, self.circuit.height))

        # Récupération des cubes d'items chargés par le circuit
        self.items = self.track_items()

        # Instanciation karts et joueurs
        self.spawn_players()
        self.reset_time_trial()

    def track_items(self) -> list:
        """Objets de départ de la piste ; en contre-la-montre, pas de cubes d'objets (il reste les boosts et l'huile)"""
        if self.time_trial_mode:
            return [item for item in self.circuit.items if not isinstance(item, ItemBox)]
        return list(self.circuit.items)

    def reset_time_trial(self) -> None:
        """Remet le chronomètre à zéro en contre-la-montre (relit les records et le fantôme), sinon les supprime"""
        if self.time_trial_mode:
            self.time_trial = TimeTrial(self.circuit.track_id, self.chosen_cars[0])
            ghost_data = load_ghost(self.circuit.track_id)
            self.ghost = Ghost(self.circuit, ghost_data) if ghost_data else None
        else:
            self.time_trial = None
            self.ghost = None

    def spawn_players(self) -> None:
        """Fait apparaître les karts des joueurs à partir des positions fournies"""

        # Nettoyage des listes joueur et voiture au début de la partie
        self.players.clear()
        self.cars.clear()

        # On parcourt les positions définies dans la configuration du circuit (une seule en contre-la-montre)
        positions = self.circuit.starting_positions[:self.player_count]
        if self.time_trial_mode:
            positions = positions[:1]
        for index, spawn in enumerate(positions):
            x = spawn["x"]
            y = spawn["y"]
            angle = spawn.get("angle", 90)
            selected_car_index = self.chosen_cars[index]

            # Instanciation de la voiture et du joueur associés
            car = Car(self.circuit, x, y, selected_car_index, angle)
            car.level = spawn.get("level", 0)

            # Récupération du nom du perso du joueur
            char_name = CHARACTER_NAMES[selected_car_index]
            player = Player(index, car, char_name)
            # En contre-la-montre, pas de cubes d'objets : le joueur part avec un seul champignon
            if self.time_trial_mode:
                player.item = Mushroom()

            self.cars.append(car)
            self.players.append(player)

    def compute_distance(self, list_carpos: list) -> float | None:
        """Distance entre les deux voitures, None s'il n'y a pas exactement deux positions"""
        if len(list_carpos) != 2:  #ex : une voiture en respawn
            return None
        (x1, y1), (x2, y2) = list_carpos
        return math.hypot(x1 - x2, y1 - y2)

    def normal_vect(self, list_carpos: list,distance) -> float | None:
        """vecteur normal entre deux voitures. Ajout sécurité division par zéro """
        (x1, y1), (x2, y2) = list_carpos
        eps = 1e-6
        safe_dist = distance if distance > eps else eps
        return ((x1 - x2)/safe_dist, (y1 - y2)/safe_dist)

    def update(self, audio_controller) -> None:
        """ Fonction de mise à jour du jeu pendant la course """

        # Sécurité si le jeu n'est pas en cours de course ou si aucun circuit n'est chargé
        if self.state != GameState.RACING or self.circuit is None:
            return

        # Gestion départ
        if self.countdown > -GO_DURATION:
            self.countdown -= 1
        if self.countdown > 0:  #départ pas encore donné : les voitures restent sur la grille
            return
        if self.time_trial is not None:
            self.time_trial.tick()
            # Enregistré avant la boucle des joueurs (même pendant un respawn) : une pose par image, synchro avec le chrono
            self.time_trial.record(self.players[0].car)
            # Le fantôme n'est pas un joueur : pas de collision avec la voiture, les objets ou les points de passage
            if self.ghost is not None:
                self.ghost.update(self.time_trial.frames)

        # Mise à jour de la position de la voiture et de ses propriétés internes
        on_track = []  #joueurs présents sur la piste, pour les collisions entre voitures

        for player in self.players:
            # Player en train de respawn
            if player.is_respawning():
                player.update_respawn(audio_controller)
                continue

            # Mise à jour position
            was_airborne = player.car.airborne
            player.car.update_position()
            on_track.append(player)
            landed = was_airborne and not player.car.airborne

            # Chute dans le vide ou sortie de la map
            if not player.car.airborne and self.circuit.is_void(player.car.x, player.car.y, player.car.level):  
                player.start_respawn(audio_controller)
            # Atterrissage dans un mur
            elif landed and self.circuit.is_wall(player.car.x, player.car.y, player.car.level):
                player.start_respawn(audio_controller)

            # Mise à jour des points de passages franchis par le joueur
            player.update_progress(self.circuit, audio_controller)

            # Un tour vient d'être terminé : on relève son temps
            if self.time_trial is not None and player.laps > len(self.time_trial.lap_times):
                self.time_trial.finish_lap()

            # Le joueur franchit la ligne d'arrivée
            if player.laps >= self.circuit.laps:
                self.finish_race(player, audio_controller)
                return

        # Gestion de la collision des voitures  
        for player_a, player_b in combinations(on_track, 2):  #chaque paire de voitures, de 2 à 4 joueurs
            self.collide_cars(player_a, player_b, audio_controller)

        # Gestion des objets (réapparition + collisions + objets drop au sol)
        for item in self.items:
            # Mise à jour des items (décrémentations des cooldowns + gestion spécifique suivant l'item)
            item.update(self.circuit, audio_controller)

            # Collision uniquement si l'objet est actif et qu'il touche la voiture
            for player in self.players:
                if item.is_active and not player.is_respawning() and not player.car.airborne and item.level == player.car.level and player.car.get_rect().colliderect(item.rect):
                    item.collision(player, audio_controller)

        # Nettoyage de la liste d'items suivant le booléen to_remove
        self.items = [item for item in self.items if not item.to_remove]

    def collide_cars(self, player_a: Player, player_b: Player, audio_controller) -> None:
        """Collision entre les voitures de deux joueurs, si elles se touchent"""
        car_a = player_a.car
        car_b = player_b.car
        if car_a.level != car_b.level:  # l'une est sur un pont, l'autre dessous
            return
        if car_a.airborne or car_b.airborne:  # une voiture en l'air ne touche personne
            return
        list_carpos = [(car_a.x, car_a.y), (car_b.x, car_b.y)]
        car_dist = self.compute_distance(list_carpos)
        if car_dist is None or car_dist >= car_a.colision_radius + car_b.colision_radius:
            return
        normal_vect = self.normal_vect(list_carpos, car_dist)
        
        # Si un des deux joueur est sous étoile
        if car_a.is_invincible and not car_b.is_invincible:
            car_b.big_hit()
            if car_a.timer_collision_sound == 0 and car_b.timer_collision_sound == 0:
                audio_controller.play_sound("star_hit")
                audio_controller.play_sound(f"{player_b.character_name}_damage")
                car_a.timer_collision_sound = 0.3  # Durée d'attente avant de rejouer le son
                car_b.timer_collision_sound = 0.3

        elif car_b.is_invincible and not car_a.is_invincible:
            car_a.big_hit()
            if car_a.timer_collision_sound == 0 and car_b.timer_collision_sound == 0:
                audio_controller.play_sound("star_hit")
                audio_controller.play_sound(f"{player_a.character_name}_damage")
                car_a.timer_collision_sound = 0.3  # Durée d'attente avant de rejouer le son
                car_b.timer_collision_sound = 0.3

        # Deux voitures sous étoiles ou sans effet 
        else:
            car_a.car_colision(normal_vect, car_b.mass)
            car_b.car_colision((-normal_vect[0], -normal_vect[1]), car_a.mass)
            if car_a.timer_collision_sound == 0 and car_b.timer_collision_sound == 0:
                # Si les deux voitures sont sous étoiles on mets
                if car_a.is_invincible and car_b.is_invincible:
                    audio_controller.play_sound("star_hit")
                else:
                    audio_controller.play_sound("car_collision")
                car_a.timer_collision_sound = 0.3  # Durée d'attente avant de rejouer le son
                car_b.timer_collision_sound = 0.3

    def finish_race(self, winner: Player, audio_controller) -> None:
        """ Termine la course et affiche l'écran de fin avec le nom du vainqueur"""
        if self.time_trial is not None:
            self.time_trial.save_records()
            self.menus[GameState.RESULTS].title = "Course terminée"
        else:
            self.menus[GameState.RESULTS].title = f"{winner.name} gagne !"
        self.change_state(GameState.RESULTS)

        audio_controller.play_sound("finish_race")

    def respawn(self, player_index: int, audio_controller) -> None:
        """ Lance le retour de la voiture du joueur au dernier point de passage qu'il a franchi"""
        # Pas de retour avant le départ
        if self.countdown > 0:  
            return
        
        self.players[player_index].start_respawn(audio_controller)

    def use_item(self, player_index: int, audio_controller) -> None:
        """ Le joueur utilise son objet """
        # Pas d'objet avant le départ (le champignon du contre-la-montre est en main dès la grille)
        if self.countdown > 0:
            return

        player = self.players[player_index]
        # Si le joueur n'a pas d'item
        if player.item is None:
            return

        # On récupère l'item utilisé par le joueur pour savoir si on doit le déposer sur la piste
        drop_item = player.use_item(game_model=self, audio_controller=audio_controller)
        if drop_item:
            # Niveau du kart, sauf si l'objet apparaît hors du tablier ou sur une zone d'accès
            drop_item.level = self.circuit.level_after(*drop_item.rect.center, player.car.level)
            self.items.append(drop_item)

    def get_target_for_blueshell(self, launcher_player) -> Optional["Player"]:
        """ Retourne le joueur qui doit être ciblé par la carapace bleue : l'adversaire le plus avancé dans la course """
        target = None
        for player in self.players:
            if player == launcher_player:
                continue
            # Le plus avancé a le plus de tours, puis le plus de points de passage franchis
            if target is None or (player.laps, player.next_checkpoint) > (target.laps, target.next_checkpoint):
                target = player
        return target