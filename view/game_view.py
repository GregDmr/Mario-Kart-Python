import os
import json
import pygame
from constants import (
    WINDOW_WIDTH, WINDOW_HEIGHT, TILE_SIZE,
    COLOR_BG, COLOR_TEXT, COLOR_ACCENT, COLOR_PANEL, COLOR_PANEL_BORDER, COLOR_HINT, COLOR_HUD, STAT_MAX,
    GameState, DEBUG, RESPAWN_DURATION, RESPAWN_FADE, UI_DIRECTORY
)
from model.game_model import GameModel
from model.menu import Menu

MAX_VISIBLE_OPTIONS = 6  #Au-delà, la liste défile

HINTS = {  #Rappel des touches propre à chaque écran
    GameState.MENU: "↑ ↓ : choisir    Entrée : valider    Echap : quitter",
    GameState.KEYBINDS: "↑ ↓ ← → : choisir    Entrée : modifier    Echap : retour",
    GameState.TRACK_SELECT: "↑ ↓ : choisir    Entrée : choisir les personnages    Echap : retour",
    GameState.CAR_SELECT: "↑ ↓ : choisir    Entrée : valider    Echap : retour",
    GameState.PAUSE: "↑ ↓ : choisir    Entrée : valider    Echap : reprendre",
    GameState.RESULTS: "Entrée : menu principal",
}

TITLE_IMAGES = {  #Titres déjà dessinés, retrouvés par leur texte
    "Jeu de course 2D": "logo.png",
    "Commandes": "titres/commandes.png",
    "Choix du circuit": "titres/choix_du_circuit.png",
    "Joueur 1 : choix du personnage": "titres/joueur_1_choix_du_personnage.png",
    "Joueur 2 : choix du personnage": "titres/joueur_2_choix_du_personnage.png",
    "Pause": "titres/pause.png",
    "Chargement...": "titres/chargement.png",
}

#Couleurs des textes
TEXT_COLOR = (250, 240, 204)
TEXT_SELECTED = (200, 36, 34)  #sur un bouton sélectionné
TEXT_TITLE = (255, 214, 70)
TEXT_HINT = (176, 176, 204)
TEXT_OUTLINE = (10, 8, 14)

class GameView:

    def __init__(self, screen: pygame.Surface):
        self.screen = screen
        self.font = pygame.font.SysFont("Arial", 24)
        self.title_font = pygame.font.SysFont("Arial", 56, bold=True)  #Police du titre des menus
        font_path = os.path.join(UI_DIRECTORY, "police.ttf")
        self.pixel_font = pygame.font.Font(font_path, 13)  #Police des textes de l'interface, dessinée en gros pixels
        self.hint_font = pygame.font.Font(font_path, 11)  #Police du rappel des touches
        self.name_font = pygame.font.SysFont("Arial", 36, bold=True)  #Police du nom sous l'aperçu
        self.previews: dict[str, pygame.Surface] = {}  #Miniatures déjà calculées, pour ne pas recharger l'image à chaque frame
        self.images: dict[str, pygame.Surface] = {}  #Images de l'interface déjà chargées

    def draw(self, model: GameModel) -> None:
        self.screen.fill(COLOR_BG)
        if model.state in (GameState.RACING, GameState.PAUSE, GameState.RESULTS):  #En pause, la course reste affichée, figée
            self._draw_racing(model)
        else:
            self.screen.blit(self._image("fond_menu.png"), (0, 0))
        menu = model.current_menu()
        if model.state == GameState.PAUSE:
            self._draw_veil()
            self._draw_menu(menu, panel=True)
        elif model.state == GameState.RESULTS:
            self._draw_veil()
            self._draw_results(menu)
        elif model.state == GameState.KEYBINDS:
            self._draw_keybinds_menu(menu)
        elif menu is not None:  #Si on est dans un menu (peu importe lequel)
            self._draw_menu(menu)
        elif model.state == GameState.LOADING:
            self._draw_loading(model.pending_track)

        if model.state in HINTS:
            self._draw_hint(HINTS[model.state])
        pygame.display.flip()

    def _image(self, name: str) -> pygame.Surface:
        """Image de l'interface, chargée une seule fois"""
        if name not in self.images:
            self.images[name] = pygame.image.load(os.path.join(UI_DIRECTORY, name)).convert_alpha()
        return self.images[name]

    def _text(self, label: str, color: tuple, scale: int = 2, font=None) -> pygame.Surface:
        """Texte en police pixel : rendu sans lissage, cerné de noir, puis agrandi"""
        font = font or self.pixel_font
        letters = font.render(label, False, color)
        outline = font.render(label, False, TEXT_OUTLINE)
        text = pygame.Surface((letters.get_width() + 2, letters.get_height() + 2), pygame.SRCALPHA)
        for dx in range(3):
            for dy in range(3):  #contour : les lettres en noir, décalées d'un pixel dans chaque direction
                text.blit(outline, (dx, dy))
        text.blit(letters, (1, 1))
        return pygame.transform.scale(text, (text.get_width() * scale, text.get_height() * scale))

    def _draw_title(self, title: str, center: tuple[int, int]) -> pygame.Rect:
        """Titre d'un écran : son image si elle existe, sinon le texte. Renvoie la zone occupée"""
        if title in TITLE_IMAGES:
            image = self._image(TITLE_IMAGES[title])
        else:
            image = self._text(title.upper(), TEXT_TITLE, 3)
        rect = image.get_rect(center=center)
        self.screen.blit(image, rect)
        return rect

    def _draw_menu(self, menu: Menu, panel: bool = False):
        """Dessine n'importe quel menu : titre, options, aperçu éventuel et rappel des touches"""
        preview = menu.preview_path()
        cx = WINDOW_WIDTH * 3 // 10 if preview else WINDOW_WIDTH // 2  #Avec un aperçu, la liste passe à gauche
        title_y, first_y = 140, 280

        if panel:  #Menu dans un encadré au centre de l'écran (pause)
            box = pygame.Rect(0, 0, 520, 400)
            box.center = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
            pygame.draw.rect(self.screen, COLOR_BG, box, border_radius=12)
            pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, box, 2, border_radius=12)
            title_y, first_y = box.top + 70, box.top + 170

        title = self._draw_title(menu.title, (WINDOW_WIDTH // 2, title_y))  #Le titre dépend du menu (chaque sous-classe a le sien)
        first_y = max(first_y, title.bottom + 80)  #Sous un grand titre (le logo), les boutons descendent

        first = max(0, min(menu.selected - MAX_VISIBLE_OPTIONS // 2, len(menu.options) - MAX_VISIBLE_OPTIONS))  #Première option affichée : la liste défile pour garder la sélection à l'écran
        visible = menu.options[first:first + MAX_VISIBLE_OPTIONS]
        for i, label in enumerate(visible, start=first):  #enumerate donne l'indice i en plus du texte, pour savoir si c'est l'option sélectionnée
            self._draw_button(label, (cx, first_y + (i - first) * 72), i == menu.selected)

        if first > 0:  #Flèches : il reste des options cachées au-dessus ou en dessous
            pygame.draw.polygon(self.screen, COLOR_HINT, [(cx, first_y - 58), (cx - 14, first_y - 42), (cx + 14, first_y - 42)])
        if first + MAX_VISIBLE_OPTIONS < len(menu.options):
            pygame.draw.polygon(self.screen, COLOR_HINT, [(cx, first_y + 418), (cx - 14, first_y + 402), (cx + 14, first_y + 402)])

        if preview:
            if menu.stats() is None:
                self._draw_preview_panel(preview, menu.options[menu.selected])
            else:  #choix des personnages : icône et statistiques
                self._draw_car_panel(preview, menu.options[menu.selected], menu.stats())

    def _draw_button(self, label: str, center: tuple[int, int], is_selected: bool, size: tuple[int, int] = (340, 60)):
        """Bouton d'option, clair s'il est sélectionné"""
        suffix = "_selection" if is_selected else ""
        image = self._image(f"boutons/bouton_{size[0]}x{size[1]}{suffix}.png")
        rect = image.get_rect(center=center)
        self.screen.blit(image, rect)
        text = self._text(label, TEXT_SELECTED if is_selected else TEXT_COLOR)
        self.screen.blit(text, text.get_rect(center=(rect.centerx, rect.centery - 2)))  #le bouton a de l'ombre en bas

    def _draw_keybinds_menu(self, menu: Menu):
        """Menu des commandes : touches du joueur 1 à gauche, du joueur 2 à droite, Réinitialiser et Retour en bas"""
        self._draw_title(menu.title, (WINDOW_WIDTH // 2, 120))

        for column in range(2):
            cx = WINDOW_WIDTH // 2 + (column * 2 - 1) * 340  #340 px à gauche puis à droite du centre
            header = self._text(f"Joueur {column + 1}", TEXT_COLOR, 3)
            self.screen.blit(header, header.get_rect(center=(cx, 215)))
            for row in range(menu.rows):
                index = column * menu.rows + row
                self._draw_button(menu.options[index], (cx, 270 + row * 56), index == menu.selected, (380, 48))
            index = len(menu.entries) + column  #Réinitialiser sous le joueur 1, Retour sous le joueur 2
            self._draw_button(menu.options[index], (WINDOW_WIDTH // 2 + (column * 2 - 1) * 180, 670), index == menu.selected)

        if menu.message:
            message = self._text(menu.message, TEXT_TITLE)
            self.screen.blit(message, message.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT - 90)))

    def _draw_results(self, menu: Menu):
        """Ecran de fin : nom du vainqueur au centre, bouton de retour au menu en bas"""
        title = self.title_font.render(menu.title, True, COLOR_ACCENT)
        self.screen.blit(title, title.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)))

        rect = pygame.Rect(0, 0, 320, 56)
        rect.center = (WINDOW_WIDTH // 2, WINDOW_HEIGHT - 120)
        pygame.draw.rect(self.screen, COLOR_PANEL, rect, border_radius=8)
        pygame.draw.rect(self.screen, COLOR_ACCENT, rect, 3, border_radius=8)  #seul bouton, donc toujours sélectionné
        text = self.font.render(menu.options[0], True, COLOR_ACCENT)
        self.screen.blit(text, text.get_rect(center=rect.center))

    def _draw_hint(self, text: str):
        """Rappel des touches en bas de l'écran"""
        hint = self._text(text, TEXT_HINT, font=self.hint_font)
        self.screen.blit(hint, hint.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT - 40)))

    def _draw_loading(self, track_path: str):
        """Ecran affiché pendant le chargement du circuit"""
        self._draw_title("Chargement...", (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2 - 30))
        with open(track_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                display_name = data.get("track_name", "Circuit").replace("_", " ")
        name = self._text(display_name, TEXT_COLOR, 3)  #basename : on garde "01_test_track.png" sans le dossier
        self.screen.blit(name, name.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2 + 40)))

    def _draw_veil(self):
        """Voile sombre semi-transparent sur tout l'écran"""
        veil = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)  #SRCALPHA : surface qui gère la transparence
        veil.fill((0, 0, 0, 160))  #4e valeur : opacité, de 0 (invisible) à 255 (opaque)
        self.screen.blit(veil, (0, 0))

    def _draw_preview_panel(self, image_path: str, name: str):
        """Encadré à droite : miniature de l'image et nom de l'option sélectionnée"""
        panel = pygame.Rect(0, 0, 620, 440)
        panel.center = (WINDOW_WIDTH * 2 // 3, 450)
        pygame.draw.rect(self.screen, COLOR_PANEL, panel, border_radius=12)
        pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, panel, 2, border_radius=12)

        if image_path not in self.previews:  #Chargement et réduction une seule fois par image
            image = pygame.image.load(image_path).convert_alpha()
            self.previews[image_path] = pygame.transform.smoothscale(image, (560, 317))  #Même proportion que la fenêtre
        preview = self.previews[image_path]
        rect = preview.get_rect(midtop=(panel.centerx, panel.top + 30))
        self.screen.blit(preview, rect)
        pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, rect.inflate(6, 6), 3)

        name_text = self.name_font.render(name, True, COLOR_TEXT)
        self.screen.blit(name_text, name_text.get_rect(center=(panel.centerx, rect.bottom + 45)))

    def _draw_car_panel(self, icon_path: str, name: str, stats: dict[str, int]):
        """Encadré à droite : icône et nom du personnage à gauche, barres de statistiques à droite"""
        panel = pygame.Rect(0, 0, 620, 440)
        panel.center = (WINDOW_WIDTH * 2 // 3, 450)
        pygame.draw.rect(self.screen, COLOR_PANEL, panel, border_radius=12)
        pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, panel, 2, border_radius=12)

        icon_center = (panel.left + 150, panel.centery - 30)
        if os.path.exists(icon_path):  #l'encadré reste affiché tant que l'icône n'est pas ajoutée
            if icon_path not in self.previews:
                self.previews[icon_path] = pygame.image.load(icon_path).convert()  #icône déjà à la bonne taille
            icon = self.previews[icon_path]
            icon_rect = icon.get_rect(center=icon_center)
            self.screen.blit(icon, icon_rect)
            pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, icon_rect.inflate(6, 6), 3)
        name_text = self.name_font.render(name, True, COLOR_TEXT)
        self.screen.blit(name_text, name_text.get_rect(center=(icon_center[0], icon_center[1] + 125)))

        bar_x, bar_width = panel.left + 300, 280
        for i, (label, value) in enumerate(stats.items()):
            y = panel.top + 70 + i * 85
            self.screen.blit(self.font.render(label, True, COLOR_TEXT), (bar_x, y))
            bar = pygame.Rect(bar_x, y + 36, bar_width, 18)
            pygame.draw.rect(self.screen, COLOR_BG, bar, border_radius=6)
            filled = bar.copy()
            filled.width = bar_width * value // STAT_MAX
            pygame.draw.rect(self.screen, COLOR_ACCENT, filled, border_radius=6)
            pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, bar, 2, border_radius=6)

    def _draw_racing(self, model: GameModel) -> None:

        self.screen.blit(model.circuit_texture_render,(0,0))
        
        if model.circuit is None:
            return

        if DEBUG:
            self._draw_checkpoints(model.circuit)

        # Affichage des items sur la piste (avant le kart pour qu'ils soient en dessous de celui ci)
        for item in model.items:
            item.draw(self.screen)

        #affichage des tire marks, avant la voiture pour qu'elles soient dessous
        for player in model.players:
            for tire_mark in player.car.tire_mark_list:
                sprite, rect = tire_mark.mark_sprite()
                alpha = max(0, 255 * tire_mark.lifespan // tire_mark.lifespan_init) #255 = opaque, 0 = invisible
                sprite.set_alpha(alpha)
                self.screen.blit(sprite, rect)
                if model.state == GameState.RACING:
                    tire_mark.lifespan_decount()

        # Affichage des karts
        for player in model.players:
            surf, rect = player.car.get_rotated_sprite()
            surf.set_alpha(self._kart_alpha(player))  #fondu pendant le retour au point de passage
            self.screen.blit(surf, rect)
            # Affichage hitbox voiture pour debug
            if DEBUG:
                pygame.draw.rect(self.screen, (255, 0, 0), player.car.get_rect(), 1)
            # Affichage variables physiques pour debug 
            surf_texte = player.car.debug_variables(self.font)
            if DEBUG:
                self.screen.blit(surf_texte, (10, 10 + 30 * player.index)) #une ligne par joueur
        if DEBUG:
            # Affichage des coordonnées de la souris en temps réel pour le débug
            mx, my = pygame.mouse.get_pos()
            mouse_surf = self.font.render(f"Souris: ({mx}, {my})", True, (255, 255, 0))
            self.screen.blit(mouse_surf, (WINDOW_WIDTH - 200, 10))

        # Affichage interface des objets
        self._draw_items_hud(model.players)
        self._draw_race_hud(model)

    def _draw_checkpoints(self, circuit) -> None:
        """Contour des points de passage (numérotés dans l'ordre) et de la ligne d'arrivée, avec leur point de réapparition"""
        zones = [(str(i), cp, (255, 0, 255)) for i, cp in enumerate(circuit.checkpoints)]
        zones.append(("arrivée", circuit.finish_line, (255, 255, 255)))
        for label, zone, color in zones:
            pygame.draw.rect(self.screen, color, zone.rect, 2)
            x, y, _ = zone.respawn_position()
            pygame.draw.circle(self.screen, color, (x, y), 5)
            self.screen.blit(self.hint_font.render(label, True, color), (zone.rect.right + 4, zone.rect.top))

    def _kart_alpha(self, player) -> int:
        """Opacité du kart (0 : invisible, 255 : opaque) : fondu de disparition, puis de réapparition au point de passage"""
        if not player.is_respawning():
            return 255
        elapsed = RESPAWN_DURATION - player.respawn_timer
        if elapsed < RESPAWN_FADE:  #disparition sur place
            return 255 * (RESPAWN_FADE - elapsed) // RESPAWN_FADE
        if player.respawn_timer <= RESPAWN_FADE:  #réapparition au point de passage
            return 255 * (RESPAWN_FADE - player.respawn_timer) // RESPAWN_FADE
        return 0

    def _draw_race_hud(self, model: GameModel) -> None:
        """Tour en cours de chaque joueur, sous son slot d'objet"""
        total = model.circuit.laps
        for player in model.players:
            lap = min(player.laps + 1, total)  #pas de "tour 4/3" une fois la course finie
            label = f"{player.name}  Tour {lap}/{total}"
            text = self.font.render(label, True, COLOR_TEXT)
            if player.index == 0:
                rect = text.get_rect(topleft=(20, 130))
            else:
                rect = text.get_rect(topright=(WINDOW_WIDTH - 20, 130))
            self.screen.blit(text, rect)

    def _draw_items_hud(self, players: list):
        """Affiche le slot d'objet pour les 2 joueurs (J1 en haut à gauche, J2 en haut à droite)."""
        # Taille de la boîte
        box_size = 100
        # Ecart par rapport au bord
        margin = 20

        # Positions fixes pour les 2 joueurs
        hud_positions = [
            (margin, margin),                          # J1 : Haut Gauche
            (WINDOW_WIDTH - margin - box_size, margin) # J2 : Haut Droite
        ]
        
        for index, player in enumerate(players):
            # On dessine le slot si le joueur a un item et qu'il a un icone
            if player.item is not None and player.item.icon is not None:
                # Récupération des coordonnées et instanciation de l'objet pygame pour le tracé
                x, y = hud_positions[index]
                rect = pygame.Rect(x, y, box_size, box_size)

                # Dessin des contours d'un carré avec coins arrondis pour mettre l'item dedans
                pygame.draw.rect(self.screen, COLOR_HUD, rect, width=3, border_radius=24)

                # Centrage et affichage de l'icône de l'item
                icon_rect = player.item.icon.get_rect(center=rect.center)
                self.screen.blit(player.item.icon, icon_rect)
        
        
