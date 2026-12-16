import pygame

class TireMark :
    """Trace de pneu laissée sur la piste, qui s'efface avec le temps"""

    def __init__(self, posx, posy, lifespan,r,g,b,level=0):
        """Crée la trace en (posx, posy) avec sa durée de vie en images, au niveau du kart qui la laisse"""
        self.level = level
        self.lifespan = lifespan
        self.lifespan_init = lifespan
        self.sprite = pygame.Surface((3, 3), pygame.SRCALPHA) #3 px = 0.3 m, largeur d'une roue
        self.sprite.fill((r,g,b))
        self.rect = self.sprite.get_rect(center=(posx, posy))
        
    def mark_sprite(self):
        """Renvoie l'image de la trace et son rectangle"""
        return self.sprite, self.rect


    def lifespan_decount(self):
        """Retire une image à la durée de vie restante"""
        self.lifespan -= 1