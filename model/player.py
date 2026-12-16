from __future__ import annotations
from typing import TYPE_CHECKING
from constants import RESPAWN_DURATION, RESPAWN_FADE

if TYPE_CHECKING:
    from model.car import Car
    from model.circuit import Circuit


class Player:
    """Joueur : son numéro, son nom, sa voiture et son objet."""

    def __init__(self, index: int, car: Car, character_name: str = ""):
        """Crée le joueur numéro index (0 à 3) avec sa voiture"""
        self.index = index
        self.name = f"Joueur {index + 1}"
        self.character_name = character_name
        self.car = car
        self.item = None  # objet possédé
        self.next_checkpoint = 0  # indice du prochain point de passage à franchir
        self.laps = 0  # tours terminés
        self.respawn_point = (
            car.x,
            car.y,
            car.angle,
        )  # dernier point franchi (x, y, angle), le départ au début
        self.respawn_level = car.level  # niveau du circuit où la voiture réapparaît
        self.respawn_timer = 0  # images restantes avant de reprendre la main après un retour au point de passage

    def use_item(self, game_model, audio_controller):
        """Utilisation de l'objet du joueur"""
        # Vérification si le joueur a un objet
        if self.item is not None:
            # Utilisation de la méthode use de l'item du joueur
            drop_item = self.item.use(self, audio_controller, game_model)
            # On vide l'inventaire du joueur
            self.item = None
            # On retourne l'objet drop pour le game_model
            return drop_item

    def respawn(self) -> None:
        """Ramène la voiture au dernier point de passage franchi, à l'arrêt"""
        x, y, angle = self.respawn_point
        self.car.reset(x, y, angle)
        self.car.level = self.respawn_level

    def start_respawn(self, audio_controller) -> None:
        """Arrête la voiture sur place et lance sa disparition avant le retour au dernier point de passage"""
        if self.respawn_timer == 0:  # un retour déjà en cours n'est pas relancé
            self.car.reset(self.car.x, self.car.y, self.car.angle)
            self.respawn_timer = RESPAWN_DURATION
            audio_controller.play_sound(f"{self.character_name}_damage")

    def is_respawning(self) -> bool:
        """Indique si la voiture est en train de disparaître ou de réapparaître"""
        return self.respawn_timer > 0

    def update_respawn(self, audio_controller) -> None:
        """Avance le retour d'une image : la voiture est replacée quand commence le fondu de réapparition"""
        self.respawn_timer -= 1
        if self.respawn_timer == RESPAWN_FADE:
            self.respawn()
            audio_controller.play_sound("juge_rescue")

    def update_progress(self, circuit: Circuit, audio_controller) -> None:
        """Valide le prochain point de passage, ou la ligne d'arrivée une fois tous les points franchis"""
        level = None if self.car.airborne else self.car.level  # en l'air, les zones de tous les niveaux comptent
        if self.next_checkpoint < len(circuit.checkpoints):
            checkpoint = circuit.checkpoints[self.next_checkpoint]
            if checkpoint.contains(self.car.x, self.car.y, level):
                self.next_checkpoint += 1
                self.respawn_point = checkpoint.respawn_position()
                self.respawn_level = checkpoint.level or 0
        elif circuit.finish_line.contains(self.car.x, self.car.y, level):
            self.laps += 1
            self.next_checkpoint = 0
            self.respawn_point = circuit.finish_line.respawn_position()
            self.respawn_level = circuit.finish_line.level or 0
            if self.laps < circuit.laps:  # à l'arrivée, le modèle joue le son de fin de course
                if self.laps == circuit.laps - 1:  # le joueur entame son dernier tour
                    audio_controller.play_sound("last_lap")
                # SFX personnalisé au 2e passage de la ligne
                elif self.laps == 2:
                    audio_controller.play_sound("lap+very_good")
                else:
                    audio_controller.play_sound("lap")
