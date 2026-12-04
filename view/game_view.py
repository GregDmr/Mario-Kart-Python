import os
import json
import pygame
import cv2
from constants import (
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    COLOR_BG,
    COLOR_PANEL_BORDER,
    COLOR_HINT,
    STAT_MAX,
    GameState,
    DEBUG,
    RESPAWN_DURATION,
    RESPAWN_FADE,
    UI_DIRECTORY,
    FPS,
    GO_DURATION,
    INTRO_FPS,
)
from model.game_model import GameModel
from model.menu import Menu

MAX_VISIBLE_OPTIONS = 6  # Au-delà, la liste défile

HINTS = {  # Rappel des touches propre à chaque écran
    GameState.MENU: "↑ ↓ : choisir    Entrée : valider    Echap : quitter    T : introduction",
    GameState.KEYBINDS: "↑ ↓ ← → : choisir    Entrée : modifier    Echap : retour",
    GameState.TRACK_SELECT: "↑ ↓ : choisir    Entrée : choisir les personnages    Echap : retour",
    GameState.CAR_SELECT: "↑ ↓ : choisir    Entrée : valider    Echap : retour",
    GameState.PAUSE: "↑ ↓ : choisir    Entrée : valider    Echap : reprendre",
    GameState.RESULTS: "Entrée : menu principal",
}

TITLE_IMAGES = {  # Titres déjà dessinés, qu'on affiche par les noms (pas les paths)
    "Mafia Kart VI": "logo.png",
    "Commandes": "titres/commandes.png",
    "Choix du circuit": "titres/choix_du_circuit.png",
    "Joueur 1 : choix du personnage": "titres/joueur_1_choix_du_personnage.png",
    "Joueur 2 : choix du personnage": "titres/joueur_2_choix_du_personnage.png",
    "Pause": "titres/pause.png",
    "Chargement...": "titres/chargement.png",
    "Joueur 1 gagne !": "arrivee/vainqueur_joueur_1.png",
    "Joueur 2 gagne !": "arrivee/vainqueur_joueur_2.png",
}

# Couleurs des textes
TEXT_COLOR = (250, 240, 204)
TEXT_SELECTED = (200, 36, 34)  # sur un bouton sélectionné
TEXT_TITLE = (255, 214, 70)
TEXT_HINT = (176, 176, 204)
TEXT_OUTLINE = (10, 8, 14)


class GameView:
    """Vue : dessine les menus, le chargement, la course et la vidéo d'introduction"""

    def __init__(self, screen: pygame.Surface):
        """Garde l'écran et charge les polices de l'interface"""
        self.screen = screen
        self.font = pygame.font.SysFont("Arial", 24)  # Police des informations de debug
        font_path = os.path.join(UI_DIRECTORY, "police.ttf")  # Path de la police
        self.pixel_font = pygame.font.Font(
            font_path, 13
        )  # Police des textes de l'interface, dessinée en gros pixels
        self.hint_font = pygame.font.Font(font_path, 11)  # Police du rappel des touches
        self.previews: dict[
            str, pygame.Surface
        ] = {}  # Miniatures déjà calculées, pour ne pas recharger l'image à chaque frame
        self.images: dict[
            str, pygame.Surface
        ] = {}  # Images de l'interface déjà chargées
        self.intro_finished = (
            False  # Vrai quand la vidéo d'introduction a été lue jusqu'au bout
        )

    def draw(self, model: GameModel) -> None:
        """Dessine l'écran qui correspond à l'état du jeu"""
        self.screen.fill(COLOR_BG)
        if model.state in (
            GameState.RACING,
            GameState.PAUSE,
            GameState.RESULTS,
        ):  # En pause, la course reste affichée, figée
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
        elif menu is not None:  # Si on est dans un menu (peu importe lequel)
            self._draw_menu(menu)
        elif model.state == GameState.LOADING:
            self._draw_loading(model.pending_track)
        elif model.state == GameState.INTRO:
            self._draw_intro()

        if model.state in HINTS:
            self._draw_hint(HINTS[model.state])
        pygame.display.flip()

    def _image(self, name: str) -> pygame.Surface:
        """Image de l'interface, chargée une seule fois (on cache l'image)"""
        if name not in self.images:
            self.images[name] = pygame.image.load(
                os.path.join(UI_DIRECTORY, name)
            ).convert_alpha()
        return self.images[name]

    def _text(
        self, label: str, color: tuple, scale: int = 2, font=None
    ) -> pygame.Surface:
        """Texte en police pixel : rendu sans lissage, cerné de noir, puis agrandi"""
        font = font or self.pixel_font
        letters = font.render(label, False, color)
        outline = font.render(label, False, TEXT_OUTLINE)
        text = pygame.Surface(
            (letters.get_width() + 2, letters.get_height() + 2), pygame.SRCALPHA
        )
        # On dessine le contour en décalant les lettres noires d'un pixel autour
        for dx in range(3):
            for dy in range(3):
                text.blit(outline, (dx, dy))
        text.blit(letters, (1, 1))
        return pygame.transform.scale(
            text, (text.get_width() * scale, text.get_height() * scale)
        )

    def _draw_title(self, title: str, center: tuple[int, int]) -> pygame.Rect:
        """Titre d'un écran : son image si elle existe, sinon le texte. Renvoie la zone occupée"""
        if title in TITLE_IMAGES:
            image = self._image(TITLE_IMAGES[title])
        else:
            image = self._text(title.upper(), TEXT_TITLE, 3)
        rect = image.get_rect(center=center)
        self.screen.blit(image, rect)
        return rect

    def start_intro(self, videos: list[str]) -> None:
        """Lance la lecture des vidéos données, l'une après l'autre, et retient l'instant du lancement"""
        self.intro_videos = list(videos)  # vidéos qui restent à lire
        self.intro = cv2.VideoCapture(self.intro_videos.pop(0))
        self.intro_start = pygame.time.get_ticks()
        self.intro_count = 0  # nombre d'images déjà lues
        self.intro_image = None
        self.intro_finished = False

    def _draw_intro(self) -> None:
        """Affiche en plein écran l'image de la vidéo qui correspond au temps écoulé"""
        # On calcule l'image qu'on devrait voir d'après le temps écoulé
        expected = (pygame.time.get_ticks() - self.intro_start) * INTRO_FPS // 1000
        # Si la vidéo est en retard sur la musique, on lit plusieurs images d'un coup
        while self.intro_count <= expected and not self.intro_finished:
            ok, frame = self.intro.read()
            if ok:
                self.intro_count += 1
                # On agrandit la vidéo (960 x 540) à la taille de la fenêtre
                frame = cv2.resize(frame, (WINDOW_WIDTH, WINDOW_HEIGHT))
                # OpenCV range les couleurs en bleu, vert, rouge
                self.intro_image = pygame.image.frombuffer(
                    frame.tobytes(), (WINDOW_WIDTH, WINDOW_HEIGHT), "BGR"
                )
            elif self.intro_videos:  # Si la vidéo est finie, on passe à la suivante
                self.intro = cv2.VideoCapture(self.intro_videos.pop(0))
            else:  # Plus rien à lire, on revient au menu
                self.intro_finished = True
        self.screen.blit(self.intro_image, (0, 0))

    def _draw_menu(self, menu: Menu, panel: bool = False):
        """Dessine n'importe quel menu : titre, options et aperçu éventuel"""
        preview = menu.preview_path()
        # Avec un aperçu, on décale la liste à gauche
        cx = WINDOW_WIDTH * 3 // 10 if preview else WINDOW_WIDTH // 2
        title_y, first_y = 140, 280

        if panel:  # Menu de pause dans un encadré au centre
            box = pygame.Rect(0, 0, 520, 400)
            box.center = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
            pygame.draw.rect(self.screen, COLOR_BG, box, border_radius=12)
            pygame.draw.rect(self.screen, COLOR_PANEL_BORDER, box, 2, border_radius=12)
            title_y, first_y = box.top + 70, box.top + 170

        # Sous un grand titre (le logo), les boutons descendent
        title = self._draw_title(menu.title, (WINDOW_WIDTH // 2, title_y))
        first_y = max(first_y, title.bottom + 80)

        # S'il y a trop d'options, la liste défile pour garder la sélection au milieu
        first = max(
            0,
            min(
                menu.selected - MAX_VISIBLE_OPTIONS // 2,
                len(menu.options) - MAX_VISIBLE_OPTIONS,
            ),
        )
        visible = menu.options[first : first + MAX_VISIBLE_OPTIONS]
        # On démarre i à first pour garder le vrai numéro de l'option
        for i, label in enumerate(visible, start=first):
            self._draw_button(
                label, (cx, first_y + (i - first) * 72), i == menu.selected
            )

        if first > 0:  # On affiche des flèches s'il reste des options cachées
            pygame.draw.polygon(
                self.screen,
                COLOR_HINT,
                [(cx, first_y - 58), (cx - 14, first_y - 42), (cx + 14, first_y - 42)],
            )
        if first + MAX_VISIBLE_OPTIONS < len(menu.options):
            pygame.draw.polygon(
                self.screen,
                COLOR_HINT,
                [
                    (cx, first_y + 418),
                    (cx - 14, first_y + 402),
                    (cx + 14, first_y + 402),
                ],
            )

        if preview:
            if menu.stats() is None:
                self._draw_preview_panel(preview, menu.options[menu.selected])
            else:  # Choix des personnages avec icône et statistiques
                self._draw_car_panel(preview, menu.options[menu.selected], menu.stats())

    def _draw_button(
        self,
        label: str,
        center: tuple[int, int],
        is_selected: bool,
        size: tuple[int, int] = (340, 60),
    ):
        """Bouton d'option, clair s'il est sélectionné"""
        suffix = "_selection" if is_selected else ""
        image = self._image(f"boutons/bouton_{size[0]}x{size[1]}{suffix}.png")
        rect = image.get_rect(center=center)
        self.screen.blit(image, rect)
        text = self._text(label, TEXT_SELECTED if is_selected else TEXT_COLOR)
        # On remonte un peu le texte car le bouton a une ombre en bas
        self.screen.blit(text, text.get_rect(center=(rect.centerx, rect.centery - 2)))

    def _draw_keybinds_menu(self, menu: Menu):
        """Menu des commandes : touches du joueur 1 à gauche, du joueur 2 à droite, Réinitialiser et Retour en bas"""
        self._draw_title(menu.title, (WINDOW_WIDTH // 2, 120))

        for column in range(2):
            # 340 px à gauche du centre pour J1, à droite pour J2
            cx = WINDOW_WIDTH // 2 + (column * 2 - 1) * 340
            header = self._text(f"Joueur {column + 1}", TEXT_COLOR, 3)
            self.screen.blit(header, header.get_rect(center=(cx, 215)))
            for row in range(menu.rows):
                index = column * menu.rows + row
                self._draw_button(
                    menu.options[index],
                    (cx, 270 + row * 56),
                    index == menu.selected,
                    (380, 48),
                )
            index = len(menu.entries) + column  # Réinitialiser sous J1, Retour sous J2
            self._draw_button(
                menu.options[index],
                (WINDOW_WIDTH // 2 + (column * 2 - 1) * 180, 670),
                index == menu.selected,
            )

        if menu.message:
            message = self._text(menu.message, TEXT_TITLE)
            self.screen.blit(
                message,
                message.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT - 90)),
            )

    def _draw_results(self, menu: Menu):
        """Ecran de fin : bandeau d'arrivée, vainqueur dans l'encadré, bouton de retour au menu en bas"""
        cx = WINDOW_WIDTH // 2
        self.screen.blit(self._image("arrivee/confettis.png"), (0, 0))
        for name, y in (
            ("arrivee/arrivee.png", 140),
            ("arrivee/panneau_resultats.png", 460),
            ("arrivee/trophee.png", 430),
        ):
            image = self._image(name)
            self.screen.blit(image, image.get_rect(center=(cx, y)))
        self._draw_title(menu.title, (cx, 550))
        self._draw_button(
            menu.options[0], (cx, WINDOW_HEIGHT - 100), True
        )  # seul bouton, donc toujours sélectionné

    def _draw_hint(self, text: str):
        """Rappel des touches en bas de l'écran"""
        hint = self._text(text, TEXT_HINT, font=self.hint_font)
        self.screen.blit(
            hint, hint.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT - 40))
        )

    def _draw_loading(self, track_path: str):
        """Ecran affiché pendant le chargement du circuit"""
        self._draw_title("Chargement...", (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2 - 30))
        # On lit le nom dans le JSON du circuit
        with open(track_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            display_name = data.get("track_name", "Circuit").replace("_", " ")
        name = self._text(display_name, TEXT_COLOR, 3)
        self.screen.blit(
            name, name.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2 + 40))
        )

    def _draw_veil(self):
        """Voile sombre semi-transparent sur tout l'écran"""
        # SRCALPHA permet de gérer la transparence
        veil = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 160))  # Noir à moitié transparent (160 sur 255)
        self.screen.blit(veil, (0, 0))

    def _draw_preview_panel(self, image_path: str, name: str):
        """Encadré à droite : miniature de l'image et nom de l'option sélectionnée"""
        panel = pygame.Rect(0, 0, 620, 440)
        panel.center = (WINDOW_WIDTH * 2 // 3, 450)
        self.screen.blit(self._image("panneau_info.png"), panel)

        if image_path not in self.previews:  # On ne la charge qu'une fois
            image = pygame.image.load(image_path).convert_alpha()
            # On garde les proportions de la fenêtre
            self.previews[image_path] = pygame.transform.smoothscale(image, (560, 317))
        preview = self.previews[image_path]
        rect = preview.get_rect(midtop=(panel.centerx, panel.top + 30))
        self.screen.blit(preview, rect)
        frame = self._image("cadre_apercu.png")
        self.screen.blit(frame, frame.get_rect(center=rect.center))

        name_text = self._text(name, TEXT_COLOR, 3)
        self.screen.blit(
            name_text, name_text.get_rect(center=(panel.centerx, rect.bottom + 45))
        )

    def _draw_car_panel(self, icon_path: str, name: str, stats: dict[str, int]):
        """Encadré à droite : icône et nom du personnage à gauche, barres de statistiques à droite"""
        panel = pygame.Rect(0, 0, 620, 440)
        panel.center = (WINDOW_WIDTH * 2 // 3, 450)
        self.screen.blit(self._image("panneau_info.png"), panel)

        icon_center = (panel.left + 150, panel.centery - 30)
        if icon_path not in self.previews:
            # L'icône est déjà à la bonne taille
            self.previews[icon_path] = pygame.image.load(icon_path).convert()
        icon = self.previews[icon_path]
        icon_rect = icon.get_rect(center=icon_center)
        self.screen.blit(icon, icon_rect)
        frame = self._image("cadre_icone.png")
        self.screen.blit(frame, frame.get_rect(center=icon_rect.center))
        name_text = self._text(name, TEXT_COLOR, 3)
        self.screen.blit(
            name_text, name_text.get_rect(center=(icon_center[0], icon_center[1] + 125))
        )

        bar_x, bar_width = panel.left + 300, 280
        for i, (label, value) in enumerate(stats.items()):
            y = panel.top + 70 + i * 85
            self.screen.blit(self._text(label, TEXT_COLOR), (bar_x, y - 4))
            self.screen.blit(self._image("jauge_vide.png"), (bar_x, y + 36))
            filled = pygame.Rect(0, 0, bar_width * value // STAT_MAX, 18)
            # On ne dessine que le début de la jauge pleine, selon la statistique
            self.screen.blit(self._image("jauge_pleine.png"), (bar_x, y + 36), filled)

    def _draw_racing(self, model: GameModel) -> None:
        """Dessine la course : circuit, objets, traces de pneus, karts et HUD"""

        self.screen.blit(model.circuit_texture_render, (0, 0))

        if DEBUG:
            self._draw_checkpoints(model.circuit)

        # Objets dessinés avant les karts, pour que les karts passent dessus
        for item in model.items:
            item.draw(self.screen)

        # Traces de pneus avant les karts, pour qu'elles restent sous les roues
        for player in model.players:
            for tire_mark in player.car.tire_mark_list:
                sprite, rect = tire_mark.mark_sprite()
                # La trace s'efface en vieillissant
                alpha = 255 * tire_mark.lifespan // tire_mark.lifespan_init
                sprite.set_alpha(alpha)
                self.screen.blit(sprite, rect)
                # En pause, les traces ne vieillissent pas
                if model.state == GameState.RACING:
                    tire_mark.lifespan_decount()

        # Affichage des karts
        for player in model.players:
            surf, rect = player.car.get_rotated_sprite()
            # Fondu quand le kart retourne au point de passage
            surf.set_alpha(self._kart_alpha(player))
            self.screen.blit(surf, rect)
            if DEBUG:
                # Rectangle de collision du kart
                pygame.draw.rect(self.screen, (255, 0, 0), player.car.get_rect(), 1)
                # Vitesse, angle et braquage, une ligne par joueur
                surf_texte = player.car.debug_variables(self.font)
                self.screen.blit(surf_texte, (10, 10 + 30 * player.index))
        if DEBUG:
            # Position de la souris, pratique pour placer les points de passage
            mx, my = pygame.mouse.get_pos()
            mouse_surf = self.font.render(f"Souris: ({mx}, {my})", True, (255, 255, 0))
            self.screen.blit(mouse_surf, (WINDOW_WIDTH - 200, 10))

        # Affichage de l'interface (objets, tours et décompte)
        self._draw_items_hud(model.players)
        self._draw_race_hud(model)
        self._draw_countdown(model)

    def _draw_countdown(self, model: GameModel) -> None:
        """Décompte du départ au centre de l'écran : 3, 2, 1, puis « GO » pendant la première seconde de course"""
        if model.countdown > 0:
            # 3 pendant la première seconde, puis 2, puis 1
            name = f"hud/depart_{(model.countdown + FPS - 1) // FPS}.png"
        elif model.countdown > -GO_DURATION:
            name = "hud/depart_go.png"
        else:
            return
        image = self._image(name)
        self.screen.blit(
            image, image.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2))
        )

    def _draw_checkpoints(self, circuit) -> None:
        """Contour des points de passage (numérotés dans l'ordre) et de la ligne d'arrivée, avec leur point de réapparition"""
        zones = [
            (str(i), cp, (255, 0, 255)) for i, cp in enumerate(circuit.checkpoints)
        ]
        zones.append(("arrivée", circuit.finish_line, (255, 255, 255)))
        for label, zone, color in zones:
            pygame.draw.rect(self.screen, color, zone.rect, 2)
            x, y, _ = zone.respawn_position()
            pygame.draw.circle(self.screen, color, (x, y), 5)
            self.screen.blit(
                self.hint_font.render(label, True, color),
                (zone.rect.right + 4, zone.rect.top),
            )

    def _kart_alpha(self, player) -> int:
        """Opacité du kart (0 : invisible, 255 : opaque) : fondu de disparition, puis de réapparition au point de passage"""
        if not player.is_respawning():
            return 255
        elapsed = RESPAWN_DURATION - player.respawn_timer
        if elapsed < RESPAWN_FADE:  # disparition sur place
            return 255 * (RESPAWN_FADE - elapsed) // RESPAWN_FADE
        if player.respawn_timer <= RESPAWN_FADE:  # réapparition au point de passage
            return 255 * (RESPAWN_FADE - player.respawn_timer) // RESPAWN_FADE
        return 0

    def _draw_race_hud(self, model: GameModel) -> None:
        """Tour en cours de chaque joueur, sous son slot d'objet"""
        total = model.circuit.laps
        for player in model.players:
            lap = min(player.laps + 1, total)  # pas de "tour 5/4" à l'arrivée
            if total == 4:  # compteurs dessinés pour une course en 4 tours
                text = self._image(f"hud/tour_{lap}.png")
            else:
                text = self._text(f"{player.name}  Tour {lap}/{total}", TEXT_COLOR)
            if player.index == 0:
                rect = text.get_rect(topleft=(20, 130))
            else:
                rect = text.get_rect(topright=(WINDOW_WIDTH - 20, 130))
            self.screen.blit(text, rect)

    def _draw_items_hud(self, players: list):
        """Affiche le slot d'objet pour les 2 joueurs (J1 en haut à gauche, J2 en haut à droite)."""
        box_size = 100
        margin = 20
        hud_positions = [
            (margin, margin),  # J1 en haut à gauche
            (WINDOW_WIDTH - margin - box_size, margin),  # J2 en haut à droite
        ]

        for index, player in enumerate(players):
            x, y = hud_positions[index]
            # Le cadre reste affiché même sans objet
            self.screen.blit(self._image("hud/cadre_objet.png"), (x, y))
            if player.item is not None:  # seulement si le joueur porte un objet
                # Le cadre a une ombre en bas, on remonte un peu le centre de l'icône
                rect = pygame.Rect(x, y, box_size, box_size - 3)
                # Icône centrée dans le cadre
                icon_rect = player.item.icon.get_rect(center=rect.center)
                self.screen.blit(player.item.icon, icon_rect)
