import pygame


class Checkpoint:
    """Zone rectangulaire à franchir (point de passage ou ligne d'arrivée) et position de réapparition associée"""

    def __init__(self, x: int, y: int, width: int, height: int, angle: float, respawn_x: int, respawn_y: int, level: int | None = None):
        """Crée la zone à partir de son coin haut gauche et de sa taille en pixels, avec le point (respawn_x, respawn_y) et l'angle (degrés) de réapparition"""
        self.rect = pygame.Rect(x, y, width, height)
        self.angle = angle
        self.respawn_point = (respawn_x, respawn_y)  #milieu de la route : la zone, elle, va d'un mur à l'autre
        self.level = level  #niveau où la zone compte (1 : sur un pont), None : tous les niveaux

    def contains(self, x: float, y: float, level: int | None = None) -> bool:
        """Indique si le point (x, y) est dans la zone ; avec un niveau, la zone ne compte que si c'est le sien"""
        if level is not None and self.level is not None and level != self.level:
            return False
        return self.rect.collidepoint(x, y)

    def respawn_position(self) -> tuple[int, int, float]:
        """Position (x, y) et angle de réapparition"""
        return self.respawn_point[0], self.respawn_point[1], self.angle
