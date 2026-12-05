import pygame
import os
from constants import GameState, DEBUG


class AudioController:
    """Gère la musique et les bruitages du jeu"""

    def __init__(
        self, gameModel
    ):  # On passe le gameModel pour avoir acces au status actuel du jeu
        """Charge les bruitages et garde le modèle pour connaître l'état du jeu"""
        self.current_track = None
        self.acces_status = gameModel

        # Flags pour gérer la musique et les bruitages
        self.music_enabled = True
        self.sfx_enabled = True
        self.sound_log: list[str] | None = None  # En réseau local, l'hôte y note les bruitages joués pour les envoyer au client

        # Gestion des bruitages
        self.sounds = {}
        self.load_all_sounds("assets/sounds")

    def load_all_sounds(self, folder_path: str) -> None:
        """Fonction pour parcourir tout le dossier des sons et les charger dans le dictionnaire."""
        for filename in os.listdir(folder_path):
            # On filtre uniquement les mp3
            if not filename.lower().endswith(".mp3"):
                continue
            sound_name = os.path.splitext(filename)[0]
            file_path = os.path.join(folder_path, filename)
            sound = pygame.mixer.Sound(file_path)
            sound.set_volume(1)  # Réglage du volume
            self.sounds[sound_name] = sound

    def play_sound(self, sound_name: str) -> None:
        "Joue le nom du son passé en paramètres."
        if self.sound_log is not None:
            self.sound_log.append(sound_name)

        # Si le son n'est pas activé
        if not self.sfx_enabled:
            return

        if sound_name in self.sounds:
            self.sounds[sound_name].play()

        # Pour le débug
        else:
            if DEBUG:
                print("Son non trouvé")

    def update_music(self):
        """Lance la musique qui correspond à l'état du jeu, si elle n'est pas déjà jouée"""

        # Musique désactivé
        if not self.music_enabled:
            return

        # Statut actuel du jeu
        current_status = self.acces_status.state

        # Musique du menu
        if current_status in (
            GameState.MENU,
            GameState.TRACK_SELECT,
            GameState.CAR_SELECT,
            GameState.KEYBINDS,
        ):
            if self.current_track != "menu":
                self.load_music("menu_music.mp3")
                self.current_track = "menu"

        # Musique en course
        elif current_status in (GameState.RACING, GameState.PAUSE):
            # Récupération du nom du circuit depuis model
            circuit_name = getattr(self.acces_status.circuit, "name", "racing_music")
            if self.current_track != circuit_name:
                music_file = f"{circuit_name}.mp3"
                path = os.path.join("assets/music", music_file)

                # Si la musique spécifique du circuit existe, on la charge, sinon on joue la musique par défaut
                if os.path.exists(path):
                    self.load_music(music_file)
                else:
                    self.load_music("default_track_music.mp3")
                self.current_track = circuit_name

        # Musique de la vidéo d'introduction
        elif current_status == GameState.INTRO:
            if self.current_track != "intro":
                self.load_music("intro.ogg")
                self.current_track = "intro"

        # Musique résultat
        elif current_status == GameState.RESULTS:
            if self.current_track != "results":
                self.load_music("results_music.mp3")
                self.current_track = "results"

    def load_music(self, music_to_load: str):
        """Charge une musique du dossier assets/music et la joue en boucle"""
        path = os.path.join("assets/music", music_to_load)
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.play(-1)
        except pygame.error as error:
            print(f"Error loading music file {path}: {error}")
            self.enabled = (
                False  # On désactive la musique si erreur (ça évite le plantage)
            )
