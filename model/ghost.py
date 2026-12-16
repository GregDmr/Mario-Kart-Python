from model.car import Car
from model.circuit import Circuit


class Ghost:
    """Fantôme du contre-la-montre : rejoue la meilleure course enregistrée sur le circuit.
    Il n'est ni dans model.players ni dans model.cars : aucune collision (voitures, murs, objets, points de passage)"""

    def __init__(self, circuit: Circuit, data: dict):
        """Crée le fantôme à partir des données enregistrées ({"car", "total", "frames"})"""
        self.frames: list[list[float]] = data["frames"]  # pose du kart à la fin de chaque image : [x, y, angle, braquage, niveau, hauteur en l'air ou None]
        self.total: float = data["total"]  # temps de la course enregistrée (s)
        x, y, angle = self.frames[0][:3]
        # La voiture sert seulement au dessin (sprite du personnage, roues avant) : sa physique n'est jamais calculée
        self.car = Car(circuit, x, y, data["car"], angle)
        self.visible = True
        self.update(0)

    def update(self, frame: int) -> None:
        """Place le fantôme à l'image donnée ; il disparaît une fois la ligne d'arrivée franchie (fin de l'enregistrement)"""
        if frame >= len(self.frames):
            self.visible = False
            return
        pose = self.frames[frame]
        self.car.x, self.car.y, self.car.angle, self.car.steering_angle = pose[:4]
        self.car.level = pose[4] if len(pose) > 4 else 0  # les anciens enregistrements n'ont pas de niveau
        self.car.airborne = len(pose) > 5 and pose[5] is not None
        self.car.z = pose[5] if self.car.airborne else 0.0
