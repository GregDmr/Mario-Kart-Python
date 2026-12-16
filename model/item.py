import random
import pygame
from controller.audio_controller import AudioController
import constants as c
from model.player import Player
import math
from abc import ABC, abstractmethod
from typing import Optional

class Item(ABC):
    """
    Classe de base abstraite pour tous les objets interactifs sur la piste.
    """

    def __init__(self, x: float, y: float, item_size: int=32, icon_size=64, image_path=None):
        """Initialise l'état de l'objet, charge son sprite et configure sa hitbox centrée en (x, y).
        item_size représente la taille de l'objet sur la piste et icon_size la taille de l'objet dans le HUD """
        # Booléens pour gérer l'état de l'item
        self.is_active = True  # Visibilité ou interaction sur la piste
        self.to_remove = False  # Indique si l'objet doit être détruit ou non (Pour les objets à usage unique)
        self.icon = None # Icone pour l'affichage HUD
        self.level = 0  # Niveau du circuit où se trouve l'objet (0 : sol, 1 : tablier d'un pont)

        # Chargement de l'image brute en préservant le canal alpha (transparence)
        raw_img = pygame.image.load(str(image_path)).convert_alpha() 

        # Génération de l'icône pour le HUD 
        self.icon_size = icon_size
        self.icon = pygame.transform.scale(raw_img, (icon_size, icon_size))
                
        # Génération du sprite pour la piste
        self.item_size = item_size
        self.image = pygame.transform.scale(raw_img, (item_size, item_size))
        
        # Création et centrage du rectangle associé à l'item sur la piste
        self.rect = self.image.get_rect(center=(int(x), int(y)))

        # Timer item qui sera décrémenté jusqu'à 0
        self.timer = 0.0

        # Durée initiale de rechargement avant d'effectuer une action (A changer dans chaque item)
        self.cooldown_delay = 0.0

    @abstractmethod
    def collision(self, player, audio_controller) -> None:
        """ Méthode abstraite : collision à définir pour chaque item."""
        pass

    def update(self, circuit, audio_controller) -> None:
        """
        Décrémentation du timer
        """
        if self.timer > 0:
            dt = 1.0 / c.FPS  # Temps écoulé par frame 
            self.timer -= dt
            if self.timer < 0:
                self.timer = 0.0

    def draw(self, surface: pygame.Surface) -> None:
        """Dessine l'objet sur la piste s'il est actif, gestion hitbox si debug"""
        # On dessine uniquement les items actifs
        if self.is_active:
            # On dessine l'item en passant l'image ainsi que le coin supérieur gauche, défini par rect.topleft car le centre a été placé en (x, y)
            surface.blit(self.image, self.rect.topleft)
            if c.DEBUG:
                # Affichage hitbox pour debug (surface, couleur RGB, rectangle, épaisseur du contour)
                pygame.draw.rect(surface, (255, 0, 0), self.rect, 1)

    def use(self, player, audio_controller, game_model) -> Optional["Item"]:
        """
        Méthode déclenchée lors de l'utilisation de l'item depuis l'inventaire.
        À surcharger dans les sous-classes d'items consommables (carapaces, bananes, champignons, etc.).
        La formule de calcul dépendra de la longueur du kart et de la taille de l'item, en considérant que l'item est carré
        distance = (longueur_kart / 2) + (taille_item / 2) + marge
        """
        return None

class ItemBox(Item):
    """
    Gestion des ItemBox avec distribution d'un item au joueur de manière aléatoire à partir d'une liste d'objets et de probabilités associées
    """

    def __init__(self, x: float = 0.0, y: float = 0.0):
        """Crée un cube d'objets en (x, y)"""
        # Initialisation et positionnement via la classe abstraite Item
        super().__init__(x, y, image_path=c.SPRITE_ITEMBOX)

        # Durée avant réapparition du cube
        self.respawn_delay = 3.0

    def update(self, circuit, audio_controller) -> None:
        """ Décrémentation du timer et réactivation de is_active si le timer est écoulé"""
        # Utilisation de la fonction update de la classe abstraite pour la mise à jour du timer
        super().update(circuit=circuit, audio_controller=audio_controller)
        # Réactivation du cube si le timer est écoulé et le cube est toujours inactif
        if not self.is_active and self.timer == 0.0:
            self.is_active = True

        
    def collision(self, player, audio_controller) -> None:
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
            # On joue le son qui casse le cube et donne un item
            audio_controller.play_sound("get_item")
        # Si le joueur a déjà un item
        else:
            # On joue le son du cube qui se casse uniquement
            audio_controller.play_sound("break_itembox")
                
        # On passe le cube en inactif
        self.is_active = False
        
        # Démarrage chrono pour la réapparition
        self.timer = self.respawn_delay

    def give_random_item(self, player) -> None:
        """ Gestion du don d'objet au joueur"""
        if player.item is None:
            available_items = [Banana, FakeItemBox, GreenShell, Bobomb, Mushroom, BlueShell, Star] # Liste d'objets disponible
            probas_items =    [20,     10,          18,        20,    15,     11,       6]    # Probabilité associée à chaque item (La somme doit faire 100)
            # Tirage d'un seul item (k=1) avec proba associée ([0] car on récupère le premier élément de la liste (qui est de longueur k))
            item_class = random.choices(available_items, weights=probas_items, k=1)[0]
            # Attribution de l'item au joueur
            player.item = item_class()

class Mushroom(Item):
    """Champignon : donne un boost au kart qui l'utilise"""
    def __init__(self, x: float = 0.0, y: float = 0.0):
        """ Création champignon """
        # Initialisation avec la classe abstraite Item
        super().__init__(x, y, image_path=c.SPRITE_MUSHROOM)
        self.name = "Mushroom"

    def collision(self, player, audio_controller) -> None:
        """Aucun effet : le champignon n'est pas posé sur la piste"""
        # Pas de collision prévue pour l'instant pour cette item 
        pass

    def use(self, player, audio_controller, game_model) -> None:
        """ Applique le boost du champignon avec un son """
        # Application de l'effet du boost sur le kart du joueur
        player.car.boost()

        # Son du boost
        audio_controller.play_sound("kart_boost")
        audio_controller.play_sound(f"{player.character_name}_boost")

class FakeItemBox(Item):
    """ Faux ItemBox : stop le kart si collision """
    def __init__(self, x: float=0, y: float=0):
        """Crée le faux cube et son icône pour le HUD"""
        super().__init__(x, y, image_path=c.SPRITE_FAKEITEMBOX)
        self.name = "Fake_ItemBox"

    def collision(self, player, audio_controller) -> None:
        """Percute le joueur qui touche le faux cube, sauf s'il est invincible, puis retire le cube"""
        
        # Si le joueur est sous étoile
        if player.car.is_invincible:
            self.to_remove=True
            audio_controller.play_sound("collision_item_while_star")
            return 

        # Activation de l'effet sur la voiture du joueur
        player.car.big_hit()

        # Bruitage du choc
        audio_controller.play_sound("break_fake_itembox") 
        audio_controller.play_sound(f"{player.character_name}_damage")

        # Désactivation de l'item
        self.to_remove = True

    def use(self, player, audio_controller, game_model) -> Optional["Item"]: 
        """Pose un faux cube derrière le kart du joueur"""
        audio_controller.play_sound("drop_fake_itembox")
        audio_controller.play_sound(f"{player.character_name}_use_item")

        # Distance d'apparition derrière le kart
        car_length = player.car.car_height 
        marge = 50.0
        dist = (car_length / 2.0) + (self.item_size / 2.0) + marge
        
        # Direction du tir basée sur l'angle du kart
        angle_rad = math.radians(player.car.angle)
        direction = pygame.math.Vector2(math.sin(angle_rad), math.cos(angle_rad))
        
        # Placement vectoriel derrière le kart 
        car_pos = pygame.math.Vector2(player.car.x, player.car.y)
        drop_pos = car_pos - (direction * dist)
        
        # On renvoie la nouvelle instance au GameModel
        return FakeItemBox(x=drop_pos.x, y=drop_pos.y)

class Banana(Item):
    """Banane : posée derrière le kart, elle fait glisser celui qui roule dessus"""
    def __init__(self, x: float = 0.0, y: float = 0.0):
        """Crée la banane et son icône pour le HUD"""
        super().__init__(x, y, image_path=c.SPRITE_BANANA)
        self.name = "Banana"

    def collision(self, player, audio_controller) -> None:
        """Fait glisser le joueur qui roule sur la banane, sauf s'il est invincible, puis retire la banane"""

        # Si le joueur est sous étoile
        if player.car.is_invincible:
            self.to_remove=True
            audio_controller.play_sound("collision_item_while_star")
            return 

        # Activation de l'effet sur la voiture du joueur
        player.car.slide()
        
        # Bruitage du choc
        audio_controller.play_sound(f"{player.character_name}_damage")
        
        # Désactivation de l'item
        self.to_remove = True

    def use(self, player, audio_controller, game_model) -> Optional["Item"]:
        """ Calcul la position du drop de la banane et renvoie l'instance au game_model """
        audio_controller.play_sound("drop_banana")
        audio_controller.play_sound(f"{player.character_name}_use_item")

        # Distance d'apparition derrière le kart (marge de 50px)
        car_length = player.car.car_height 
        marge = 50.0
        dist = (car_length / 2.0) + (self.item_size / 2.0) + marge

        # Direction du tir basée sur l'angle du kart (0° pointe vers le haut -> sin sur X, cos sur Y)
        angle_rad = math.radians(player.car.angle)
        direction = pygame.math.Vector2(math.sin(angle_rad), math.cos(angle_rad))

        # Placement vectoriel derrière le kart (- direction * dist)
        car_pos = pygame.math.Vector2(player.car.x, player.car.y)
        drop_pos = car_pos - (direction * dist)

        # On renvoie la nouvelle instance au GameModel
        return Banana(x=drop_pos.x, y=drop_pos.y)

class GreenShell(Item):
    """Carapace verte : part en ligne droite, rebondit sur les murs et percute le kart touché"""
    def __init__(self, x: float = 0.0, y: float = 0.0):
        """Crée la carapace, immobile tant qu'elle n'est pas lancée"""
        super().__init__(x, y, image_path=c.SPRITE_GREEN_SHELL)
        self.name = "GreenShell"

        # Position et vitesse sous forme de vecteurs 2D
        self.pos = pygame.math.Vector2(x, y)
        self.velocity = pygame.math.Vector2(0.0, 0.0)
        self.angle = 0.0
        self.speed = 0.0

        # Repositionnement du rectangle Pygame
        self.rect.center = (int(self.pos.x), int(self.pos.y))

        # Gestion des rebonds et du cycle de vie
        self.bounces_left = 5
        self.to_remove = False

    def update(self, circuit, audio_controller) -> None:
        """ Déplacement en ligne droite + rebond sur les murs + chute dans le vide """
        # Carapace inactive 
        if not self.is_active:
            return

        # Demi-largeur du sprite pour tester la collision aux bords
        radius = self.item_size // 2
        # Booléen pour savoir si la carapace a rebondi à cette frame
        bounce = False

        # Vérification si la carapace tombe dans le vide
        if circuit.is_void(self.pos.x, self.pos.y, self.level):
            self.to_remove = True
            audio_controller.play_sound("greenshell_break")
            return

        # --- Axe X ---
        # On va regarder dans quel direction va la carapace pour sonder le pixel au bord
        decalage_x = radius if self.velocity.x > 0 else -radius
        # Calcul de la prochaine coordonnée x
        next_x = self.pos.x + self.velocity.x

        # On vérifie si la prochaine coordonnées suivant x est un mur
        if circuit.is_wall(next_x + decalage_x, self.pos.y, self.level):
            # S'il s'agit d'un mur, on inverse la vitesse suivant x car il s'agit d'un rebond horizontal
            self.velocity.x *= -1
            self.bounces_left -= 1
            bounce = True
        else:
            # S'il ne s'agit pas d'un mur, on avance normalement
            self.pos.x = next_x

        # --- Axe Y --- (Meme logique que pour l'axe x)
        decalage_y = radius if self.velocity.y > 0 else -radius
        next_y = self.pos.y + self.velocity.y

        if circuit.is_wall(self.pos.x, next_y + decalage_y, self.level):
            self.velocity.y *= -1  # Rebond vertical
            self.bounces_left -= 1
            bounce = True
        else:
            self.pos.y = next_y

        # Synchronisation de la hitbox Pygame
        self.rect.center = (int(self.pos.x), int(self.pos.y))
        self.level = circuit.level_after(self.pos.x, self.pos.y, self.level)

        # Gestion des SFX et de la destruction après épuisement des rebonds
        if bounce:
            if self.bounces_left <= 0:
                self.to_remove = True
                audio_controller.play_sound("greenshell_break")
            else:
                audio_controller.play_sound("greenshell_bounce")


    def collision(self, player, audio_controller) -> None:
        """Percute le joueur touché, sauf s'il est invincible, puis retire la carapace"""
        # Est toujours censé être active (a retirer ou laisser pour la sécurité ?)
        if not self.is_active:
            return

        # Si le joueur est sous étoile
        if player.car.is_invincible:
            self.to_remove=True
            audio_controller.play_sound("collision_item_while_star")
            return 

        # Effet sur le joueur touché
        player.car.big_hit()
                
        audio_controller.play_sound("collision_greenshell") 
        audio_controller.play_sound(f"{player.character_name}_damage")
                
        self.is_active = False
        self.to_remove = True

    def lancer(self, player) -> None:
        """ Initialise la trajectoire, la vitesse et la position devant le joueur """
        self.angle = player.car.angle

        # Vitesse de la carapace (vitesse actuelle du kart + bonus de lancer)
        car_speed = player.car.calcul_vitesse_abs()
        self.speed = max(6.0, car_speed + 2.0)

        # Direction du tir basée sur l'angle du kart (angle à 0 point vers le haut c'est pour cela que l'on a (sin, cos) et non (cos, sin))
        angle_rad = math.radians(self.angle)
        direction = pygame.math.Vector2(math.sin(angle_rad), math.cos(angle_rad))

        # Calcul de la vitesse vectorielle
        self.velocity = direction * self.speed

        # Distance d'apparition devant le kart
        car_length = player.car.car_height
        marge = 50.0
        dist = (car_length / 2.0) + (self.item_size / 2.0) + marge

        # Position de spawn = position du kart + (direction * distance)
        car_pos = pygame.math.Vector2(player.car.x, player.car.y)
        self.pos = car_pos + (direction * dist)

        # Synchronisation de la hitbox au point de spawn
        self.rect.center = (int(self.pos.x), int(self.pos.y))

    def use(self, player, audio_controller, game_model) -> Optional["Item"]:
        """Lance une carapace verte devant le kart du joueur"""
        audio_controller.play_sound("drop_greenshell")
        audio_controller.play_sound(f"{player.character_name}_use_item")

        # Instanciation carapace
        shell = GreenShell()
        # Configuration tir
        shell.lancer(player)
        return shell 

class BlueShell(Item):
    """
    Blue shell qui cible le joueur adverse comme une tête chercheuse
    """

    def __init__(self, x: float = 0.0, y: float = 0.0):
        """Crée la carapace bleue et règle sa vitesse et son braquage maximal"""
        super().__init__(x, y, image_path=c.SPRITE_BLUE_SHELL)
        self.name = "BlueShell"

        # Position et direction sous forme de vecteurs 2D (repère Pygame : 0 rad = haut)
        self.pos = pygame.math.Vector2(x, y)
        self.dir = pygame.math.Vector2(0.0, -1.0)
        self.orientation = 0.0  # Angle en radians

        # Paramètres de déplacement et de suivi
        self.speed = 12.0
        self.speed_min = 5.0
        self.speed_max = 28.0

        # Saturation de la vitesse de braquage (rad/frame) et gain du correcteur proportionnel (Kp)
        self.max_steer_rate = 0.05
        self.Kp_rot = 0.6

        self.target_player = None
        self.rect = self.image.get_rect(center=(int(self.pos.x), int(self.pos.y)))

    def lancer(self, player, target_player) -> None:
        """Initialise le tir vers la cible désignée."""
        self.target_player = target_player
        self.orientation = math.radians(player.car.angle)

        # Direction initiale
        self.dir = pygame.math.Vector2(math.sin(self.orientation), math.cos(self.orientation))

        # Position de spawn devant le kart
        car_length = player.car.car_height
        marge = 50.0
        dist = (car_length / 2.0) + (self.item_size / 2.0) + marge

        car_pos = pygame.math.Vector2(player.car.x, player.car.y)
        self.pos = car_pos + self.dir * dist
        self.rect.center = (int(self.pos.x), int(self.pos.y))

        # Vitesse initiale prise entre la vitesse du kart et les bornes autorisées
        car_speed = player.car.calcul_vitesse_abs()
        self.speed = max(self.speed_min, min(car_speed + 2.0, self.speed_max))

    def update(self, circuit, audio_controller) -> None:
        """Mise à jour de la trajectoire par asservissement angulaire à chaque frame."""
        if not self.is_active:
            return

        # Récupération de la position de la target en vecteur 2D
        target_pos = pygame.math.Vector2(self.target_player.car.x, self.target_player.car.y)
        # Création du vecteur entre la blueshell et la target
        to_target = target_pos - self.pos

        # Angle vers la cible dans le repère Pygame
        target_angle = math.atan2(to_target.x, to_target.y)

        # Écart d'angle ramené dans [-pi, pi] 
        error_angle = target_angle - self.orientation
        error_angle = math.atan2(math.sin(error_angle), math.cos(error_angle))

        # Correcteur P avec saturation à max_steer_rate
        rot_opti = self.Kp_rot * error_angle
        rot_speed = max(-self.max_steer_rate, min(rot_opti, self.max_steer_rate))

        # Mise à jour de l'orientation 
        self.orientation += rot_speed
        self.orientation = math.atan2(math.sin(self.orientation), math.cos(self.orientation))

        # Recalcul de la direction
        self.dir = pygame.math.Vector2(math.sin(self.orientation), math.cos(self.orientation))

        # Maj position et recentrage
        self.pos += self.dir * self.speed
        self.rect.center = (int(self.pos.x), int(self.pos.y))
        self.level = self.target_player.car.level  # elle vole : elle rejoint sa cible quel que soit son niveau


    def collision(self, player, audio_controller) -> None:
        """ Collision blue shell et joueur. Le lanceur peut etre touché"""
        # Si le joueur est sous étoile
        if player.car.is_invincible:
            self.to_remove=True
            audio_controller.play_sound("collision_item_while_star")
            return 
        
        # Effet sur le joueur touché
        player.car.big_hit()

        audio_controller.play_sound("explosion_nuke")
        audio_controller.play_sound(f"{player.character_name}_damage")  

        self.to_remove = True

    def use(self, player,  audio_controller, game_model) -> Optional["Item"]:
        """Déclenche le tir depuis le menu d'items"""
        audio_controller.play_sound("drop_blueshell")
        audio_controller.play_sound(f"{player.character_name}_use_item")

        # Détermination du joueur cible à l'aide d'une méthode implémenté dans game_model qui a accès au joueur
        target_player = game_model.get_target_for_blueshell(player)

        # Instanciation blueshell
        shell = BlueShell()
        # Configuration tir
        shell.lancer(player, target_player)
        return shell

class Star(Item):
    """Étoile : rend le kart invincible pendant un moment"""
    def __init__(self, x: float = 0.0, y: float = 0.0):
        """Crée l'étoile et son icône pour le HUD"""
        super().__init__(x, y, image_path=c.SPRITE_STAR)
        self.name = "Star"

    def collision(self, player, audio_controller) -> None:
        """Aucun effet : l'étoile n'est jamais posée sur la piste"""
        # Pas de collision prévue pour cette item car jamais sur le circuit directement, active un état spécial pour le joueur
        pass

    def use(self, player, audio_controller, game_model) -> None:
        """Active l'effet de l'étoile sur le kart du joueur"""
        player.car.special_effect()

        audio_controller.play_sound("use_star")
        audio_controller.play_sound(f"{player.character_name}_happy")  

class Bobomb(Item):
    """Bombe : posée derrière le kart, elle dérive puis explose au contact d'un kart, d'un mur ou à la fin de son compte à rebours"""
    def __init__(self, x: float = 0.0, y: float = 0.0):
        """Crée la bombe, avec une zone de contact plus large que son image"""
        super().__init__(x, y, image_path=c.SPRITE_BOBOMB)
        self.name = "Bobomb"

        # Position et vitesse sous forme de vecteurs 2D
        self.pos = pygame.math.Vector2(x, y)
        self.vel = pygame.math.Vector2(0.0, 0.0)

        # Agrandissement de la hitbox (32x32 -> 62x62 px pour le rayon d'action)
        self.hitbox_padding = 30
        self.rect = self.rect.inflate(self.hitbox_padding, self.hitbox_padding)
        self.rect.center = (int(self.pos.x), int(self.pos.y))

        # Compte à rebours avant explosion et armement
        self.cooldown_delay = 7.0
        self.is_armed = False

        # Coefficient de frottement synthétique pour stabiliser le mouvement brownien
        self.friction = 0.95

    def update(self, circuit, audio_controller) -> None:
        """Fait dériver la bombe au hasard ; elle disparaît dans le vide et explose contre un mur"""
        super().update(circuit=circuit, audio_controller=audio_controller)

        if not self.is_active:
            return
        
        # Déclenchement de l'explosion à la fin du compte à rebours
        if self.is_armed and self.timer == 0.0:
            self.explosion(audio_controller)
            return

        # Injection d'une accélération stochastique 
        accel = pygame.math.Vector2(random.gauss(0.0, 0.2), random.gauss(0.0, 0.2))

        # Update vitesse avec inertie et ammortissement par friction
        self.vel = (self.vel + accel) * self.friction
        self.pos += self.vel

        # Recalcul du centre de la hitbox Pygame
        self.rect.center = (int(self.pos.x), int(self.pos.y))
        self.level = circuit.level_after(self.pos.x, self.pos.y, self.level)

        # Vérification des interactions avec le circuit (vide + mur)
        if circuit.is_void(self.pos.x, self.pos.y, self.level):
            self.to_remove = True
            return
        
        if circuit.is_wall(self.pos.x, self.pos.y, self.level):
            self.explosion(audio_controller)

    def collision(self, player, audio_controller) -> None:
        """Fait exploser la bombe et percute le joueur, sauf s'il est invincible"""
        # Si le joueur est sous étoile
        if player.car.is_invincible:
            audio_controller.play_sound("collision_item_while_star")
            self.explosion(audio_controller)
            return 

        # Explosion de la bombe
        self.explosion(audio_controller, player)
        # Activation de l'effet sur la voiture du joueur
        player.car.big_hit()

    def explosion(self, audio_controller, player=None) -> None:
        """Joue le son de l'explosion et retire la bombe"""
        # Bruit explosion
        audio_controller.play_sound("explosion_bomb2")
        # Si player a été passé en paramètre, cela signifie que la bombe a été déclenché à la suite d'une collision
        if player:
            audio_controller.play_sound(f"{player.character_name}_damage")

        # Désactivation de l'item
        self.to_remove = True 
    
    def use(self, player, audio_controller, game_model) -> Optional["Item"]:
        """ Armement bombe """

        audio_controller.play_sound("drop_bomb")
        audio_controller.play_sound(f"{player.character_name}_use_item")
            
        # Direction basée sur l'angle du kart
        angle_rad = math.radians(player.car.angle)
        direction = pygame.math.Vector2(math.sin(angle_rad), math.cos(angle_rad))

        # Distance d'apparition derrière le kart (marge de 80px)
        car_length = player.car.car_height
        marge = 80.0
        dist = (car_length / 2.0) + (self.item_size / 2.0) + marge

        # Position de drop
        car_pos = pygame.math.Vector2(player.car.x, player.car.y)
        drop_pos = car_pos - (direction * dist)

        # Instanciation et armement
        bomb = Bobomb(x=drop_pos.x, y=drop_pos.y)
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
            # Hitbox pour debug
            pygame.draw.rect(surface, (255, 0, 0), self.rect, 1) 

class BoostPad(Item):
    """
    Gestion Boost Pad
    """
    def __init__(self, x: float = 0, y: float = 0, angle: float = 0, item_size: int = 64):
        """Crée le boost pad, tourné selon l'angle donné"""
        super().__init__(x, y, item_size, image_path=c.SPRITE_BOOST_PAD)
        self.name = "Boost_pad"

        # On tourne le sprite si besoin 
        if angle != 0:
            self.image = pygame.transform.rotate(self.image, angle)
        
        # Durée d'attente entre deux activations de la collision
        self.cooldown_delay = 1.0  

    def collision(self, player, audio_controller) -> None:
        """
        Gestion collision boost pad et kart uniquement
        """
        # Si l'item en cooldown, on l'ignore
        if self.timer > 0:
            return
        
        audio_controller.play_sound("kart_boost")
        audio_controller.play_sound(f"{player.character_name}_boost")

        # Application du boost sur le kart
        player.car.boost()

        # On démarre le timer
        self.timer = self.cooldown_delay

class JumpPad(Item):
    """
    Gestion Jump Pad
    """
    def __init__(self, x: float = 0, y: float = 0, angle: float = 0, power: float = 1.0, item_size: int = 64):
        """Crée le jump pad, tourné selon l'angle donné ; power multiplie la hauteur du saut"""
        super().__init__(x, y, item_size, image_path=c.SPRITE_JUMP_PAD)
        self.name = "Jump_pad"
        self.power = power

        # On tourne le sprite si besoin
        if angle != 0:
            self.image = pygame.transform.rotate(self.image, angle)

    def collision(self, player, audio_controller) -> None:
        """
        Gestion collision jump pad et kart : le kart décolle, s'il roule assez vite
        """
        if player.car.calcul_vitesse_abs() < c.JUMP_MIN_SPEED:
            return

        audio_controller.play_sound(f"{player.character_name}_happy")
        player.car.jump(self.power)

class OilSpill(Item):
    """
    Gestion flaque d'huile
    """
    def __init__(self, x: float = 0, y: float = 0, item_size: int = 48):
        """Crée la flaque d'huile en (x, y)"""
        super().__init__(x, y, item_size, image_path=c.SPRITE_OIL_SPILL)
        self.name = "Oil_spill"

        # Durée d'attente entre deux activations de la collision
        self.cooldown_delay = 3.0 
    
    def collision(self, player, audio_controller) -> None:
        """
        Gestion collision flaque avec kart
        """
        # Si l'item en cooldown, on l'ignore
        if self.timer > 0:
            return

        # Si le joueur est sous étoile
        if player.car.is_invincible:
            audio_controller.play_sound("collision_item_while_star")
            audio_controller.play_sound("drive_oil")
            return 

        # Application de l'effet sur le kart
        player.car.slide()

        # On démarre le timer
        self.timer = self.cooldown_delay
        
        audio_controller.play_sound("drive_oil")
        audio_controller.play_sound(f"{player.character_name}_damage")