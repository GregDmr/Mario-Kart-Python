import random
import pygame
from controller.audio_controller import AudioController
import constants as c
from model.player import Player
import math
from abc import ABC, abstractmethod

class Item(ABC):
    """
    Classe de base abstraite pour tous les objets interactifs sur la piste.
    """

    def __init__(self, x: float, y: float, track_size: int = 32, item_size = 16, image_path=None):
        """Charge l'image de l'objet et le place en (x, y) sur la piste"""
        # Booléens pour gérer l'état de l'item
        self.is_active = True  # Visibilité ou interaction sur la piste
        self.to_remove = False  # Indique si l'objet doit être détruit ou non
        self.icon = None # Icone pour l'affichage HUD

        # Chargement et redimensionnement du sprite
        raw_img = pygame.image.load(str(image_path)).convert_alpha()
        self.image = pygame.transform.scale(raw_img, (track_size, track_size))
        self.track_size = track_size
        self.item_size = item_size
        
        # Création et centrage du rectangle en une seule ligne
        self.rect = self.image.get_rect(center=(int(x), int(y)))

        # Timer item qui sera décrémenté jusqu'à 0
        self.timer = 0
        # Durée initiale de rechargement (A changer dans chaque item)
        self.cooldown_delay = 0

    @abstractmethod
    def collision(self, player=None, audio_controller=None) -> None:
        """ Méthode abstraite : collision à définir pour chaque item."""
        pass

    def update(self, audio_controller= None, circuit=None) -> None:
        """
        Décrémentation du timer
        """
        if self.timer > 0:
            dt = 1.0 / c.FPS  # Temps écoulé par frame 
            self.timer -= dt
            if self.timer < 0:
                self.timer = 0.0

    def draw(self, surface: pygame.Surface) -> None:
        """Dessine l'objet sur la piste s'il est actif"""
        # On dessine uniquement les items actifs
        if self.is_active:
            surface.blit(self.image, self.rect.topleft)
            if c.DEBUG:
                # Affichage hitbox pour debug
                pygame.draw.rect(surface, (255, 0, 0), self.rect, 1)

    def use(self, player, audio_controller=None, game_model=None):
        """
        Méthode déclenchée lors de l'utilisation de l'item depuis l'inventaire.
        À surcharger dans les sous-classes d'items consommables (carapaces, bananes, champignons, etc.).
        La formule de calcul dépendra de la longueur du kart et de la taille de l'item, en considérant que l'item est carré
        distance = (longueur_kart / 2) + (taille_item / 2) + marge
        """
        return None

class ItemBox(Item):
    """
    Gestion des ItemBox avec distribution d'un item au joueur
    """

    def __init__(self, x: float, y: float, track_size: int = 32):
        """Crée un cube d'objets en (x, y)"""
        # Initialisation et positionnement via la classe mère Item
        super().__init__(x, y, track_size, image_path=c.SPRITE_ITEMBOX)

        # Durée avant réapparition du cube
        self.respawn_delay = 3.0

    def update(self,circuit=None, audio_controller=None):
        """ Décrémentation du timer et réactivation du is_Active du cube"""
        # Utilisation de la fonction update de la classe mère pour la mise à jour du timer
        super().update()
        # Réactivation du cube si le timer est écoulé et cube inactif
        if not self.is_active and self.timer == 0.0:
            self.is_active = True

        
    def collision(self, player=None, audio_controller=None) -> None:
        """
        Gestion collision entre itembox et kart uniquement
        """
        # On ignore la collision si cube inactif
        if not self.is_active:
            return

        # Si le joueur n'a pas d'item
        if player.item is None:
            # On lui donne un item aléatoirement
            self.give_random_item(player)
            if audio_controller:
                    # On joue le son qui casse le cube et donne un item
                    audio_controller.play_sound("get_item")
        # Si le joueur a déjà un item
        else:
            if audio_controller:
                # On joue le son du cube qui se casse uniquement
                audio_controller.play_sound("break_itembox")
                
        # On passe le cube en inactif
        self.is_active = False
        
        # Démarrage chrono pour la réapparition
        self.timer = self.respawn_delay

    def give_random_item(self, player):
        """ Gestion du don d'objet au joueur"""
        if player.item is None:
            available_items = [Banana, Fake_ItemBox, GreenShell, Bobomb, Mushroom, BlueShell, Star] # Classé du plus probable au moins probable
            probas_items =    [20,     10,           18,         20,      15,      11,        6]    # Probabilité associée à chaque item 
            # Tirage d'un seul item (k=1) avec proba associée ([0] car on récupère le premier élément de la liste (qui est de longueur k))
            item_class = random.choices(available_items, weights=probas_items, k=1)[0]
            # Attribution de l'item au joueur
            player.item = item_class()

class Mushroom(Item):
    """Champignon : donne un boost au kart qui l'utilise"""
    def __init__(self, x: float = 0, y: float = 0, track_size: int = 32, icon_size: int = 64):
        """Crée le champignon et son icône pour le HUD"""
        # Initialisation avec la classe mère Item
        super().__init__(x, y, track_size, image_path=c.SPRITE_MUSHROOM)
        self.name = "Mushroom"
        
        # Redimensionnement de l'icone pour le HUD
        self.icon = pygame.transform.scale(self.image, (icon_size, icon_size))

    def collision(self, player, audio_controller=None) -> None:
        """Aucun effet : le champignon n'est pas posé sur la piste"""
        # Pas de collision prévue pour l'instant pour cette item 
        pass

    def use(self, player, audio_controller=None, game_model=None) -> None:
        """ Applique le boost du champignon avec un son """
        # Son
        if audio_controller:
            audio_controller.play_sound("kart_boost")
            audio_controller.play_sound(f"{player.character_name}_boost")

        player.car.boost()

class Fake_ItemBox(Item):
    """Faux cube d'objets : posé derrière le kart, il percute celui qui le touche"""
    def __init__(self, x: float = 0, y: float = 0, track_size: int = 32, icon_size: int = 64):
        """Crée le faux cube et son icône pour le HUD"""
        super().__init__(x, y, track_size, image_path=c.SPRITE_FAKE_ITEMBOX)
        self.name = "Fake_ItemBox"
        # Redimensionnement de l'icone pour le HUD
        self.icon = pygame.transform.scale(self.image, (icon_size, icon_size))

    def collision(self, player, audio_controller=None):
        """Percute le joueur qui touche le faux cube, sauf s'il est invincible, puis retire le cube"""
        
        # Si le joueur est sous étoile
        if player.car.is_invincible:
            self.to_remove=True
            if audio_controller:
                audio_controller.play_sound("collision_item_while_star")
            return 

        # Activation de l'effet sur la voiture du joueur
        player.car.big_hit()

        # Bruitage du choc
        if audio_controller:
            audio_controller.play_sound("break_fake_itembox") 
            audio_controller.play_sound(f"{player.character_name}_damage")

        # Désactivation de l'item
        self.to_remove = True

    def use(self, player, audio_controller=None, game_model=None): 
        """Pose un faux cube derrière le kart du joueur"""
        if audio_controller:
            audio_controller.play_sound("drop_fake_itembox")
            audio_controller.play_sound(f"{player.character_name}_use_item")

        # Calcul des coordonnées ou on va drop le fake itembox
        car_length = player.car.car_height 
        marge = 50
        dist = (car_length / 2) + (self.track_size / 2) + marge
        angle_rad = math.radians(player.car.angle)
        self.dir_x = math.sin(angle_rad)
        self.dir_y = math.cos(angle_rad)
        drop_x = player.car.x - dist * self.dir_x
        drop_y = player.car.y - dist * self.dir_y
        
        # On renvoie l'instance au GameModel
        return Fake_ItemBox(x=drop_x, y=drop_y)

class Banana(Item):
    """Banane : posée derrière le kart, elle fait glisser celui qui roule dessus"""
    def __init__(self, x: float = 0, y: float = 0, track_size: int = 32, icon_size: int = 64):
        """Crée la banane et son icône pour le HUD"""
        super().__init__(x, y, track_size, image_path=c.SPRITE_BANANA)
        self.name = "Banana"
        # Redimensionnement de l'icone pour le HUD
        self.icon = pygame.transform.scale(self.image, (icon_size, icon_size))

    def collision(self, player, audio_controller=None):
        """Fait glisser le joueur qui roule sur la banane, sauf s'il est invincible, puis retire la banane"""

        # Si le joueur est sous étoile
        if player.car.is_invincible:
            self.to_remove=True
            if audio_controller:
                audio_controller.play_sound("collision_item_while_star")
            return 

        # Activation de l'effet sur la voiture du joueur
        player.car.slide()
        
        # Bruitage du choc
        if audio_controller:
            audio_controller.play_sound("collision_rock")
            audio_controller.play_sound(f"{player.character_name}_damage")
        
        # Désactivation de l'item
        self.to_remove = True

    def use(self, player, audio_controller=None, game_model=None):
        """Pose une banane derrière le kart du joueur"""
        if audio_controller:
            audio_controller.play_sound("drop_banana")
            audio_controller.play_sound(f"{player.character_name}_use_item")

        # Calcul des coordonnées ou on va drop la banane
        car_length = player.car.car_height 
        marge = 50
        dist = (car_length / 2) + (self.track_size / 2) + marge
        angle_rad = math.radians(player.car.angle)
        self.dir_x = math.sin(angle_rad)
        self.dir_y = math.cos(angle_rad)
        drop_x = player.car.x - dist * self.dir_x
        drop_y = player.car.y - dist * self.dir_y

        # On renvoie l'instance au GameModel
        return Banana(x=drop_x, y=drop_y)

class GreenShell(Item):
    """Carapace verte : part en ligne droite, rebondit sur les murs et percute le kart touché"""
    def __init__(self, x: float = 0, y: float = 0, track_size: int = 32, icon_size: int = 64):
        """Crée la carapace, immobile tant qu'elle n'est pas lancée"""
        super().__init__(x, y, track_size, image_path=c.SPRITE_GREEN_SHELL)
        self.name = "GreenShell"
        # Redimensionnement de l'icone pour le HUD
        self.icon = pygame.transform.scale(self.image, (icon_size, icon_size))

        # Position et physique de base
        self.x = float(x)
        self.y = float(y)
        self.angle = 0.0
        # Vitesse de la carapace (sera adapté après dans lancer())
        self.speed = 0 
        # Directions de la carapace qui vont être utilisées dans lancer() pour s'aligner avec la direction du kart
        self.dir_x = 0.0
        self.dir_y = 0.0
        # Composante vecteur vitesse en px/frame
        self.vx = 0.0
        self.vy = 0.0

        # Taille carapace sur circuit
        self.size = track_size

        # Synchronisation du rectangle Pygame avec les coordonnées initiales
        self.rect = self.image.get_rect(center=(int(self.x), int(self.y)))

        # Nombre de rebonds contre le mur autorisé
        self.bounces_left = 5
        self.to_remove = False

    def update(self, circuit = None, audio_controller = None):
        """ Déplacement en ligne droite + rebond sur les murs + chute dans le vide """
        if not self.is_active:
            return

        # demi largeur du sprite pour trouver pixe au bord
        radius = self.size // 2
        # Sert à savoir si la carapace à ricoché à cette frame
        bounce = False

        # Vérification si la shell tombe dans le vide
        if circuit.is_void(self.x, self.y):
            self.to_remove = True
            if audio_controller:
                audio_controller.play_sound("greenshell_break") # SFX peut être amélioré
            return

        # Axe x
        # On teste le bord suivant x dans la direction ou la caparace avance
        decalage_x = radius if self.vx > 0 else -radius
        # Calcul des prochaines coordonnées de x
        next_x = self.x + self.vx

        # On teste si à la prochaine frame le pixel que l'on teste, qui est le pixel central du bord gauche ou droit sera dans un mur
        if circuit.is_wall(next_x + decalage_x, self.y):
            # Si c'est un mur, on anticipe le rebond et on inverse la vitesse selon x
            self.vx = -self.vx  # Rebond horizontal
            # On retire un rebond au nombre de rebond global
            self.bounces_left -= 1
            # On indique qu'il y a eu un rebond à cette frame
            bounce = True
        else:
            # Si pas de rebond prévu prochaine frame, on mets à jour la psition suivant x de la carapace
            self.x = next_x

        # Axe Y (On fait exactement la meme chose que précédemment mais pour l'axe y)
        decalage_y = radius if self.vy > 0 else -radius
        next_y = self.y + self.vy

        if circuit.is_wall(self.x, next_y + decalage_y):
            self.vy = -self.vy  # Rebond vertical
            self.bounces_left -= 1
            bounce = True
        else:
            self.y = next_y

        # Synchronisation de la hitbox Pygame
        self.rect.center = (int(self.x), int(self.y))

        # Gestion sfx et désintégration
        if bounce:
            # On retire la carapace si plus de rebonds restants
            if self.bounces_left <= 0:
                self.to_remove = True
                if audio_controller:
                    audio_controller.play_sound("greenshell_break")
            else:
                if audio_controller:
                    audio_controller.play_sound("greenshell_bounce")


    def collision(self, player, audio_controller=None):
        """Percute le joueur touché, sauf s'il est invincible, puis retire la carapace"""
        # Est toujours censé être active (a retirer ou laisser pour la sécurité ?)
        if not self.is_active:
            return

        # Si le joueur est sous étoile
        if player.car.is_invincible:
            self.to_remove=True
            if audio_controller:
                audio_controller.play_sound("collision_item_while_star")
            return 

        # Effet sur le joueur touché
        player.car.big_hit()
                
        if audio_controller:
            audio_controller.play_sound("collision_greenshell") 
            audio_controller.play_sound(f"{player.character_name}_damage")

                
        self.is_active = False
        self.to_remove = True

    def lancer(self, player):
        """ Initialise la trajectoire, la vitesse et la position devant le joueur """
        self.angle = player.car.angle
        
        # Vitesse de la carapace (vitesse du kart + bonus)
        car_speed = player.car.calcul_vitesse_abs()
        self.speed = max(6.0, car_speed + 2.0)

        # Calcul du vecteur direction selon l'angle du kart
        angle_rad = math.radians(self.angle)
        self.dir_x = math.sin(angle_rad)
        self.dir_y = math.cos(angle_rad)

        self.vx = self.dir_x * self.speed
        self.vy = self.dir_y * self.speed

        # Calcul des coordonnées ou on va faire apparaitre la shell
        car_length = player.car.car_height 
        marge = 50
        dist = (car_length / 2) + (self.track_size / 2) + marge
        self.x = player.car.x + dist * self.dir_x
        self.y = player.car.y + dist * self.dir_y

        # Placement immédiat du rect au point de spawn
        self.rect.center = (int(self.x), int(self.y))

    def use(self, player, audio_controller=None, game_model=None):
        """Lance une carapace verte devant le kart du joueur"""
        if audio_controller:
            audio_controller.play_sound("drop_greenshell")
            audio_controller.play_sound(f"{player.character_name}_use_item")

        shell = GreenShell()
        # Configuration tir
        shell.lancer(player)
        return shell 

class BlueShell(Item):
    """
    Blue shell qui cible le joueur adverse comme une tête chercheuse
    """

    def __init__(self, x: float = 0, y: float = 0, track_size: int = 32, icon_size: int = 64):
        """Crée la carapace bleue et règle sa vitesse et son braquage maximal"""
        super().__init__(x, y, track_size, image_path=c.SPRITE_BLUE_SHELL)
        self.name = "BlueShell"
        self.icon = pygame.transform.scale(self.image, (icon_size, icon_size))

        # Initialisation position direction à l'aide d'un vecteur 2D et orientation
        self.pos = pygame.math.Vector2(x, y)
        self.dir = pygame.math.Vector2(0, -1)
        self.orientation = 0.0  # en radians

        # Paramètres de déplacement et de suivi
        self.speed = 12.0
        self.speed_min = 5.0
        self.speed_max = 28.0

        # Braquage max en rad/frame (par exemple 0.1 rad ≈ 5.72° par frame). Plus cette valeur est faible, plus le rayon de virage est grand et rend la carapace esquivable
        self.max_steer_rate = 0.05
        self.Kp_rot = 0.6  # Gain du correcteur proportionnel

        self.target_player = None

        self.rect = self.image.get_rect(center=self.pos)

    def lancer(self, player, target_player):
        """Initialise le tir vers la cible désignée."""
        self.target_player = target_player

        # Calcul direction et angle de lancement
        angle_rad = math.radians(player.car.angle)
        self.dir = pygame.math.Vector2(math.sin(angle_rad), math.cos(angle_rad))
        self.orientation = math.atan2(self.dir.y, self.dir.x)

        # Lancement de la shell devant le kart du lanceur
        marge = 50
        dist = (player.car.car_height / 2.0) + (self.track_size / 2.0) + 50
        player_pos = pygame.math.Vector2(player.car.x, player.car.y)
        self.pos = player_pos + self.dir * dist
        self.rect.center = (int(self.pos.x), int(self.pos.y))

        # Vitesse initiale prise entre la vitesse
        car_speed = player.car.calcul_vitesse_abs()
        self.speed = max(self.speed_min, min(car_speed + 2.0, self.speed_max))

    def update(self,circuit=None, audio_controller=None):
        """Mise à jour de la trajectoire à chaque frame."""

        # Guidage vers la cible
        target_pos = pygame.math.Vector2(self.target_player.car.x, self.target_player.car.y) # Récupération de la position de la target en vecteur 2D
        to_target = target_pos - self.pos # Création vecteur entre entre shell et target
        distance = to_target.length() # Distance shell target

        # Angle vers la cible
        target_angle = math.atan2(to_target.y, to_target.x)

        # Écart d'angle ramené dans [-pi, pi]
        error_angle = target_angle - self.orientation
        error_angle = math.atan2(math.sin(error_angle), math.cos(error_angle))

        # Calcul vitesse braquage shell et correction si dépasse la valeur maximum de braquage( on fait un max min car l'angle se situe dans l'intervalle [-pi, pi])
        rot_opti = self.Kp_rot * error_angle
        rot_speed = max(-self.max_steer_rate, min(rot_opti, self.max_steer_rate))

        # Maj angle
        self.orientation += rot_speed
        self.orientation = math.atan2(math.sin(self.orientation), math.cos(self.orientation))

        # Maj vecteur direction
        self.dir = pygame.math.Vector2(math.cos(self.orientation), math.sin(self.orientation))

        # Déplacement 
        self.pos += self.dir * self.speed
        self.rect.center = (int(self.pos.x), int(self.pos.y))

    def collision(self, player, audio_controller=None):
        """ Collision blue shell et joueur. Le lanceur peut etre touché"""
        # Si le joueur est sous étoile
        if player.car.is_invincible:
            self.to_remove=True
            if audio_controller:
                audio_controller.play_sound("collision_item_while_star")
            return 
        
        # Effet sur le joueur touché
        player.car.big_hit()

        if audio_controller:
            audio_controller.play_sound("explosion_nuke")
            audio_controller.play_sound(f"{player.character_name}_damage")  

        self.to_remove = True

    def use(self, player,  audio_controller=None, game_model=None):
        """Déclenche le tir depuis le menu d'items"""
        if audio_controller:
            audio_controller.play_sound("drop_blueshell")
            audio_controller.play_sound(f"{player.character_name}_use_item")

        # Détermination du joueur cible à l'aide d'une méthode implémenté dans game_model qui a accès au joueur
        target_player = game_model.get_target_for_blueshell(player)

        shell = BlueShell()
        shell.lancer(player, target_player)
        return shell

class Star(Item):
    """Étoile : rend le kart invincible pendant un moment"""
    def __init__(self, x: float = 0, y: float = 0, track_size: int = 32, icon_size: int = 64):
        """Crée l'étoile et son icône pour le HUD"""
        super().__init__(x, y, track_size, image_path=c.SPRITE_STAR)
        self.name = "Star"
        # Redimensionnement de l'icone pour le HUD
        self.icon = pygame.transform.scale(self.image, (icon_size, icon_size))

    def collision(self, player, audio_controller=None):
        """Aucun effet : l'étoile n'est jamais posée sur la piste"""
        # Pas de collision prévue pour cette item car jamais sur le circuit directement, active un état spécial pour le joueur
        pass

    def use(self, player, audio_controller=None, game_model=None) -> None:
        """Active l'effet de l'étoile sur le kart du joueur"""
        if audio_controller:
            audio_controller.play_sound("use_star")
            audio_controller.play_sound(f"{player.character_name}_happy")  

        player.car.special_effect()

class Bobomb(Item):
    """Bombe : posée derrière le kart, elle dérive puis explose au contact d'un kart, d'un mur ou à la fin de son compte à rebours"""
    def __init__(self, x: float = 0, y: float = 0, track_size: int = 32, icon_size: int = 64):
        """Crée la bombe, avec une zone de contact plus large que son image"""
        super().__init__(x, y, track_size, image_path=c.SPRITE_BOBOMB)
        self.name = "Bobomb"
        self.icon = pygame.transform.scale(self.image, (icon_size, icon_size))

        # Agrandissement de la hitbox (32x32 -> 62x62)
        self.hitbox_padding = 30
        self.rect = self.rect.inflate(self.hitbox_padding, self.hitbox_padding)
        self.rect.center = (int(x), int(y))

        # Compte à rebours avant explosion et booléen pour armer la bombe
        self.cooldown_delay = 7.0
        self.is_armed = False

        self.x = float(x)
        self.y = float(y)
        
        # Vecteur vitesse qui conserve l'impulsion (va rendre le déplacement plus naturel)
        self.vx = 0.0
        self.vy = 0.0

        # Friction de la bombe pour empecher que sa vitesse explose à cause des accélération succesives
        self.friction = 0.95

    def update(self,circuit=None, audio_controller=None):
        """Fait dériver la bombe au hasard ; elle disparaît dans le vide et explose contre un mur"""
        super().update()

        # Injection d'une petite accélération aléatoire
        ax = random.gauss(0, 0.2)
        ay = random.gauss(0, 0.2)

        # Maj vitesse avec inertie
        self.vx = (self.vx + ax) * self.friction
        self.vy = (self.vy + ay) * self.friction

        # Maj position
        self.x += self.vx
        self.y += self.vy

        # On recalcule la hitbox pygame
        self.rect.center = (int(self.x), int(self.y))

        # Gestion de l'interaction avec le circuit
        # Gestion du vide : on fait disparaitre la bombe
        if circuit.is_void(self.x, self.y):
            self.to_remove = True
            return
        # Gestion collision mur : on fait exploser la bombe
        if circuit.is_wall(self.x, self.y):
            self.explosion(audio_controller)

    def collision(self, player, audio_controller=None):
        """Fait exploser la bombe et percute le joueur, sauf s'il est invincible"""
        # Si le joueur est sous étoile
        if player.car.is_invincible:
            if audio_controller:
                audio_controller.play_sound("collision_item_while_star")
            self.explosion(audio_controller)
            return 

        # Explosion de la bombe
        self.explosion(audio_controller, player)
        # Activation de l'effet sur la voiture du joueur
        player.car.big_hit()

    def explosion(self,audio_controller=None, player=None):
        """Joue le son de l'explosion et retire la bombe"""
        # Bruit explosion
        if audio_controller:
            audio_controller.play_sound("explosion_bomb2")
            # Si player a été passé en paramètre, cela signifie que la bombe a été déclenché à la suite d'une collision
            if player:
                audio_controller.play_sound(f"{player.character_name}_damage")

        # Désactivation de l'item
        self.to_remove = True
        
    
    def use(self, player, audio_controller=None, game_model=None):
        """ Armement bombe """
        if audio_controller:
            audio_controller.play_sound("drop_bomb")
            audio_controller.play_sound(f"{player.character_name}_use_item")
            
        # Calcul des coordonnées ou on va drop la bombe
        angle_rad = math.radians(player.car.angle)
        car_length = player.car.car_height 
        marge = 80
        dist = (car_length / 2) + (self.track_size / 2) + marge
        self.dir_x = math.sin(angle_rad)
        self.dir_y = math.cos(angle_rad)
        drop_x = player.car.x - dist * self.dir_x
        drop_y = player.car.y - dist * self.dir_y
            
        # Instanciation bombe
        bomb = Bobomb(x=drop_x, y=drop_y)
        # Armement bombe + timer
        bomb.is_armed = True
        bomb.timer = bomb.cooldown_delay  

        return bomb

    def draw(self, surface: pygame.Surface) -> None:
        """Surcharge de draw pour centrer le sprite visuel dans la grande hitbox"""
        # On crée un Rect temporaire de la taille exacte du sprite et on le centre sur le centre de la grande hitbox (56x56)
        image_rect = self.image.get_rect(center=self.rect.center)
            
        # On blit le sprite avec ses coordonnées centrées
        surface.blit(self.image, image_rect.topleft)

        if c.DEBUG:
            pygame.draw.rect(surface, (255, 0, 0), self.rect, 1) # Hitbox pour debug

class BoostPad(Item):
    """
    Gestion Boost Pad
    """
    def __init__(self, x: float = 0, y: float = 0, angle: float = 0, track_size: int = 64):
        """Crée le boost pad, tourné selon l'angle donné"""
        super().__init__(x, y, track_size, image_path=c.SPRITE_BOOST_PAD)
        self.name = "Boost_pad"
        # On tourne le sprite si besoin 
        if angle != 0:
            self.image = pygame.transform.rotate(self.image, angle)

        self.cooldown_delay = 1.0  # Durée d'attente entre deux activations de la collision

    def collision(self, player=None, audio_controller = None):
        """
        Gestion collision boost pad et kart uniquement
        """
        # Si l'item en cooldown, on l'ignore
        if self.timer > 0:
            return
        
        if audio_controller:
            audio_controller.play_sound("kart_boost")
            audio_controller.play_sound(f"{player.character_name}_boost")

        # Application du boost sur le kart
        player.car.boost()

        # On démarre le timer
        self.timer = self.cooldown_delay

class OilSpill(Item):
    """
    Gestion flaque d'huile
    """
    def __init__(self, x: float = 0, y: float = 0, track_size: int = 48):
        """Crée la flaque d'huile en (x, y)"""
        super().__init__(x, y, track_size, image_path=c.SPRITE_OIL_SPILL)
        self.name = "Oil_spill"
        self.cooldown_delay = 3.0  # Durée d'attente entre deux activations de la collision
    
    def collision(self, player=None, audio_controller=None):
        """
        Gestion collision flaque avec kart
        """
        # Si l'item en cooldown, on l'ignore
        if self.timer > 0:
            return

        # Si le joueur est sous étoile
        if player.car.is_invincible:
            if audio_controller:
                audio_controller.play_sound("collision_item_while_star")
                audio_controller.play_sound("drive_oil")
            return 
        
        if audio_controller:
            audio_controller.play_sound("drive_oil")
            audio_controller.play_sound(f"{player.character_name}_damage")

        # Application de l'effet sur le kart (optimisation :  vérifier si le joueur à une étoile pour que la flaque n'ait aucun effet)
        player.car.slide()

        # On démarre le timer
        self.timer = self.cooldown_delay