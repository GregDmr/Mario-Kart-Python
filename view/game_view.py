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
    TIME_TRIAL_LAPS,
    GHOST_ALPHA,
    JUMP_VIEW_SCALE,
    PIXEL_PER_METER,
    CAMERA_SPLIT_MAX_ZOOM,
)
from model.game_model import GameModel
from model.menu import Menu
from tools.best_times import format_time
from view.camera import Camera

MAX_VISIBLE_OPTIONS = 6  # Au-delà, la liste défile
ITEM_HUD_SIZE = 100  # Côté du cadre d'objet du HUD (px)
ITEM_HUD_MARGIN = 20  # Écart entre le cadre d'objet et le bord de l'écran (px)
WORLD_LEVEL_STEP = 0.75  # Rapport de taille entre deux copies réduites successives de la texture du circuit

HINTS = {  # Rappel des touches propre à chaque écran
    GameState.MENU: "↑ ↓ : choisir    Entrée : valider    Echap : quitter    T : introduction",
    GameState.KEYBINDS: "↑ ↓ ← → : choisir    Entrée : modifier    Echap : retour",
    GameState.TRACK_SELECT: "↑ ↓ : choisir    Entrée : choisir les personnages    Echap : retour",
    GameState.CAR_SELECT: "↑ ↓ : choisir    Entrée : valider    Echap : retour",
    GameState.PAUSE: "↑ ↓ : choisir    Entrée : valider    Echap : reprendre",
    GameState.RESULTS: "Entrée : menu principal",
    GameState.LAN: "↑ ↓ : choisir    Entrée : valider    Echap : retour",
    GameState.LAN_HOST: "↑ ↓ : choisir    Entrée : valider    Echap : annuler",
    GameState.LAN_JOIN: "Chiffres et . : adresse IP    Retour arrière : effacer    Entrée : rejoindre    Echap : retour",
    GameState.LAN_WAIT: "Echap : annuler",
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
        self.camera = Camera()  # Cadre la course : tout ce qui est dans le monde est dessiné à travers elle
        self.full_camera = self.camera  # Vue en plein écran (un seul kart suivi, ou tous)
        self.split_cameras = [
            Camera(WINDOW_WIDTH // 2, WINDOW_HEIGHT, index, CAMERA_SPLIT_MAX_ZOOM) for index in range(2)
        ]  # Écran partagé du jeu local à deux : une moitié d'écran et une caméra par joueur
        self.world_texture = None  # Texture du circuit dont les copies réduites sont prêtes
        self.world_levels: list[
            tuple[float, pygame.Surface]
        ] = []  # (échelle, copie de la texture), de la plus grande à la plus petite
        self.scaled_images: dict[
            tuple, tuple
        ] = {}  # Images d'objets déjà mises à la taille du zoom
        self.upper_texture = None  # Texture du niveau supérieur (ponts) dont les tabliers sont découpés
        self.upper_decks: list[
            tuple[pygame.Rect, list]
        ] = []  # Par tablier : sa zone dans le monde et ses copies (échelle, image), de la plus grande à la plus petite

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
            self._draw_results(menu, model)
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

        records = menu.records()
        if records is not None:  # Contre-la-montre : records du circuit sous l'encadré
            self._draw_track_records(records)

        if menu.message:  # Réseau local : adresse à donner aux autres joueurs, attente ou erreur, une ligne par \n
            for i, line in enumerate(menu.message.split("\n")):
                text = self._text(line, TEXT_TITLE)
                self.screen.blit(text, text.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT - 170 + i * 40)))

    def _draw_track_records(self, records: dict):
        """Meilleur tour et meilleur temps sur tous les tours du circuit sélectionné, sous l'encadré"""
        lines = [
            f"Record tour  {format_time(records.get('best_lap'))}",
            f"Record {TIME_TRIAL_LAPS} tours  {format_time(records.get('best_total'))}",
        ]
        for i, line in enumerate(lines):
            text = self._text(line, TEXT_COLOR)
            self.screen.blit(text, text.get_rect(center=(WINDOW_WIDTH * 2 // 3, 697 + i * 36)))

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

    def _draw_results(self, menu: Menu, model: GameModel):
        """Ecran de fin : bandeau d'arrivée, vainqueur (ou temps du contre-la-montre) dans l'encadré, bouton de retour au menu en bas"""
        cx = WINDOW_WIDTH // 2
        self.screen.blit(self._image("arrivee/confettis.png"), (0, 0))
        images = [("arrivee/arrivee.png", 140), ("arrivee/panneau_resultats.png", 460)]
        if model.time_trial is None:  # pas de trophée en contre-la-montre
            images.append(("arrivee/trophee.png", 430))
        for name, y in images:
            image = self._image(name)
            self.screen.blit(image, image.get_rect(center=(cx, y)))
        if model.time_trial is None:
            self._draw_title(menu.title, (cx, 550))
        else:
            self._draw_time_trial_results(model)
        self._draw_button(
            menu.options[0], (cx, WINDOW_HEIGHT - 100), True
        )  # seul bouton, donc toujours sélectionné

    def _draw_time_trial_results(self, model: GameModel):
        """Dans l'encadré : temps de chaque tour, temps total et records du circuit"""
        trial = model.time_trial
        left, right = WINDOW_WIDTH // 2 - 300, WINDOW_WIDTH // 2 + 300
        name = self._text(model.circuit.name.replace("_", " "), TEXT_TITLE)
        self.screen.blit(name, name.get_rect(center=(WINDOW_WIDTH // 2, 300)))

        rows = []  # (texte, temps, couleur, ordonnée)
        y = 345
        for i, lap_time in enumerate(trial.lap_times):
            rows.append((f"Tour {i + 1}", format_time(lap_time), TEXT_COLOR, y))
            y += 38
        rows.append(("Total", format_time(sum(trial.lap_times)), TEXT_TITLE, y + 8))

        # Un record battu est signalé en jaune
        lap_label = "Record tour"
        total_label = f"Record {len(trial.lap_times)} tours"
        lap_color = total_color = TEXT_HINT
        if trial.new_best_lap:
            lap_label, lap_color = lap_label + " (nouveau)", TEXT_TITLE
        if trial.new_best_total:
            total_label, total_color = total_label + " (nouveau)", TEXT_TITLE
        rows.append((lap_label, format_time(trial.best_lap), lap_color, y + 62))
        rows.append((total_label, format_time(trial.best_total), total_color, y + 100))

        for label, value, color, row_y in rows:
            label_text = self._text(label, color)
            value_text = self._text(value, color)
            self.screen.blit(label_text, label_text.get_rect(midleft=(left, row_y)))
            self.screen.blit(value_text, value_text.get_rect(midright=(right, row_y)))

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
        """Dessine la course : le monde en plein écran ou en écran partagé (jeu local à deux), puis le HUD"""
        if model.local_player is None and len(model.players) == 2:
            window = self.screen
            half = WINDOW_WIDTH // 2
            for index, camera in enumerate(self.split_cameras):
                # Chaque joueur a sa moitié d'écran : le monde y est dessiné comme dans une petite fenêtre
                self.camera = camera
                self.screen = window.subsurface((index * half, 0, half, WINDOW_HEIGHT))
                self._draw_world(model)
            self.screen = window
            pygame.draw.line(self.screen, COLOR_BG, (half, 0), (half, WINDOW_HEIGHT), 4)
        else:
            self.camera = self.full_camera
            self._draw_world(model)

        # En pause, les traces ne vieillissent pas
        if model.state == GameState.RACING:
            for player in model.players:
                for tire_mark in player.car.tire_mark_list:
                    tire_mark.lifespan_decount()

        # Affichage de l'interface (objets, tours et décompte)
        if model.time_trial is not None:  # un seul joueur : chronos à gauche, champignon en haut à droite
            self._draw_time_trial_hud(model)
            self._draw_item_slot(
                model.players[0],
                WINDOW_WIDTH - ITEM_HUD_MARGIN - ITEM_HUD_SIZE,
                ITEM_HUD_MARGIN,
            )
        else:
            self._draw_items_hud(model.players)
            self._draw_race_hud(model)
        self._draw_countdown(model)

    def _draw_world(self, model: GameModel) -> None:
        """Dessine le monde vu par la caméra courante : circuit, objets, traces de pneus et karts"""

        self.camera.update(model)
        view = self.camera.view_rect()  # seul ce qui touche cette zone du monde est dessiné
        self._draw_world_texture(model.circuit_texture_render)

        if DEBUG:
            self._draw_checkpoints(model.circuit)

        # Niveau 0 (sol), puis les tabliers des ponts, puis niveau 1 : ce qui roule sous un pont est caché par lui
        floors = (0,) if model.circuit_upper_render is None else (0, 1)
        mark_size = max(1, round(3 * self.camera.zoom))  # la trace fait 3 px dans le monde
        for floor in floors:
            if floor == 1:
                self._draw_upper_texture(model.circuit_upper_render)

            # Objets dessinés avant les karts, pour que les karts passent dessus
            for item in model.items:
                if item.level == floor and view.colliderect(item.rect):
                    self._draw_item(item)

            # Traces de pneus avant les karts, pour qu'elles restent sous les roues
            for player in model.players:
                for tire_mark in player.car.tire_mark_list:
                    if tire_mark.level != floor:
                        continue
                    if view.colliderect(tire_mark.rect):
                        sprite, rect = tire_mark.mark_sprite()
                        if mark_size != sprite.get_width():
                            sprite = pygame.transform.scale(sprite, (mark_size, mark_size))
                        # La trace s'efface en vieillissant
                        alpha = 255 * tire_mark.lifespan // tire_mark.lifespan_init
                        sprite.set_alpha(alpha)
                        self.screen.blit(sprite, sprite.get_rect(center=self.camera.to_screen(*rect.center)))

            # Fantôme du contre-la-montre, transparent et sous les karts
            if model.ghost is not None and model.ghost.visible and model.ghost.car.level == floor and not model.ghost.car.airborne:
                self._draw_car(model.ghost.car, GHOST_ALPHA, view)

            # Affichage des karts
            for player in model.players:
                if player.car.level != floor or player.car.airborne:
                    continue
                # Fondu quand le kart retourne au point de passage
                self._draw_car(player.car, self._kart_alpha(player), view)
                if DEBUG:
                    # Rectangle de collision du kart
                    pygame.draw.rect(self.screen, (255, 0, 0), self._screen_rect(player.car.get_rect()), 1)
                    # Vitesse, angle et braquage, une ligne par joueur
                    surf_texte = player.car.debug_variables(self.font)
                    self.screen.blit(surf_texte, (10, 10 + 30 * player.index))
        # Karts en l'air : par-dessus tout le reste, avec leur ombre
        if model.ghost is not None and model.ghost.visible and model.ghost.car.airborne:
            self._draw_flying_car(model.ghost.car, GHOST_ALPHA, view)
        for player in model.players:
            if player.car.airborne:
                self._draw_flying_car(player.car, self._kart_alpha(player), view)
        if DEBUG:
            # Position de la souris, pratique pour placer les points de passage
            mx, my = pygame.mouse.get_pos()
            mouse_surf = self.font.render(f"Souris: ({mx}, {my})", True, (255, 255, 0))
            self.screen.blit(mouse_surf, (self.camera.width - 200, 10))

    def _world_levels_for(self, texture: pygame.Surface) -> list[tuple[float, pygame.Surface]]:
        """Copies opaques de la texture du circuit, de plus en plus petites, pour dézoomer sans réduire toute l'image à chaque fois"""
        if texture is not self.world_texture:  # nouveau circuit : copies calculées une seule fois
            self.world_texture = texture
            width, height = texture.get_size()
            full = texture.convert()  # sans transparence : se dessine plus vite
            self.world_levels = [(1.0, full)]
            # La plus petite copie montre le monde entier dans la fenêtre
            min_scale = max(WINDOW_WIDTH / width, WINDOW_HEIGHT / height)
            scale = 1.0
            while scale > min_scale + 0.001:
                scale = max(scale * WORLD_LEVEL_STEP, min_scale)
                size = (round(width * scale), round(height * scale))
                self.world_levels.append((size[0] / width, pygame.transform.smoothscale(full, size)))
        return self.world_levels

    def _draw_world_texture(self, texture: pygame.Surface) -> None:
        """Dessine la partie du circuit vue par la caméra, à son zoom"""
        zoom = self.camera.zoom
        # Plus petite copie encore assez détaillée pour ce zoom
        scale, level = self._world_levels_for(texture)[0]
        for level_scale, level_surface in self.world_levels:
            if level_scale >= zoom - 0.001:
                scale, level = level_scale, level_surface
        ratio = zoom / scale  # agrandissement qui reste à appliquer à la copie
        left = (self.camera.x - self.camera.width / (2 * zoom)) * scale
        top = (self.camera.y - self.camera.height / (2 * zoom)) * scale

        if abs(ratio - 1) < 0.001:  # copie déjà à la bonne taille : simple découpe
            area = pygame.Rect(round(left), round(top), self.camera.width, self.camera.height)
            self.screen.blit(level, (0, 0), area.clamp(level.get_rect()))
            return
        # Zone de la copie qui couvre l'écran, arrondie au pixel vers l'extérieur
        area = pygame.Rect(int(left), int(top), int(self.camera.width / ratio) + 2, int(self.camera.height / ratio) + 2)
        area = area.clamp(level.get_rect()).clip(level.get_rect())  # au bord du monde, la zone est ramenée dans la copie
        size = (round(area.width * ratio), round(area.height * ratio))
        if ratio > 1:  # zoom avant : lissé, sinon les pixels grossis scintillent quand la vue bouge
            part = pygame.transform.smoothscale(level.subsurface(area), size)
        else:
            part = pygame.transform.scale(level.subsurface(area), size)
        self.screen.blit(part, (round((area.left - left) * ratio), round((area.top - top) * ratio)))

    def _upper_decks_for(self, texture: pygame.Surface) -> list[tuple[pygame.Rect, list]]:
        """Tabliers de la texture du niveau supérieur : la zone de chacun dans le monde et ses copies de plus en plus petites"""
        if texture is not self.upper_texture:  # nouveau circuit : découpage calculé une seule fois
            self.upper_texture = texture
            self.upper_decks = []
            min_scale = max(WINDOW_WIDTH / texture.get_width(), WINDOW_HEIGHT / texture.get_height())
            # Un rectangle par tablier : le reste de la texture est transparent et n'est jamais dessiné
            for bounds in pygame.mask.from_surface(texture, 0).get_bounding_rects():
                deck = texture.subsurface(bounds)
                levels = [(1.0, deck)]
                scale = 1.0
                while scale > min_scale + 0.001:
                    scale = max(scale * WORLD_LEVEL_STEP, min_scale)
                    size = (max(1, round(bounds.width * scale)), max(1, round(bounds.height * scale)))
                    levels.append((scale, pygame.transform.smoothscale(deck, size)))
                self.upper_decks.append((bounds, levels))
        return self.upper_decks

    def _draw_upper_texture(self, texture: pygame.Surface) -> None:
        """Dessine les tabliers des ponts (texture du niveau supérieur, transparente ailleurs) vus par la caméra"""
        view = self.camera.view_rect()
        for bounds, levels in self._upper_decks_for(texture):
            visible = bounds.clip(view)
            if visible.width == 0 or visible.height == 0:  # tablier hors de l'écran
                continue
            # Plus petite copie encore assez détaillée pour ce zoom
            level = levels[0][1]
            for level_scale, level_surface in levels:
                if level_scale >= self.camera.zoom - 0.001:
                    level = level_surface
            scale_x = level.get_width() / bounds.width
            scale_y = level.get_height() / bounds.height
            # Partie de la copie qui correspond à la zone visible, arrondie au pixel vers l'extérieur
            area = pygame.Rect(
                int((visible.left - bounds.left) * scale_x),
                int((visible.top - bounds.top) * scale_y),
                int(visible.width * scale_x) + 2,
                int(visible.height * scale_y) + 2,
            ).clip(level.get_rect())
            left, top = self.camera.to_screen(bounds.left + area.left / scale_x, bounds.top + area.top / scale_y)
            right, bottom = self.camera.to_screen(bounds.left + area.right / scale_x, bounds.top + area.bottom / scale_y)
            size = (max(1, right - left), max(1, bottom - top))
            part = level.subsurface(area)
            if size[0] > area.width:  # zoom avant : lissé, comme la texture du circuit
                part = pygame.transform.smoothscale(part, size)
            elif size != area.size:
                part = pygame.transform.scale(part, size)
            self.screen.blit(part, (left, top))

    def _blit_world(self, image: pygame.Surface, center: tuple, alpha: int = 255, scale: float = 1) -> None:
        """Dessine une image dont le centre est au point donné du monde, mise à la taille du zoom (et agrandie de scale)"""
        zoom = self.camera.zoom * scale
        if zoom != 1:
            size = (max(1, round(image.get_width() * zoom)), max(1, round(image.get_height() * zoom)))
            image = pygame.transform.smoothscale(image, size)
        image.set_alpha(alpha)
        self.screen.blit(image, image.get_rect(center=self.camera.to_screen(*center)))

    def _draw_car(self, car, alpha: int, view: pygame.Rect) -> None:
        """Dessine un kart (ou le fantôme) avec l'opacité donnée, s'il est dans la zone visible"""
        if not view.inflate(200, 200).collidepoint(car.x, car.y):  # marge : le sprite dépasse du centre du kart
            return
        surf, rect = car.get_rotated_sprite()
        self._blit_world(surf, rect.center, alpha)

    def _draw_flying_car(self, car, alpha: int, view: pygame.Rect) -> None:
        """Dessine un kart en l'air : son ombre sur ce qu'il survole, puis le kart agrandi et décalé vers le haut selon sa hauteur"""
        if not view.inflate(200, 200).collidepoint(car.x, car.y):
            return
        height = car.flight_height()
        surf, rect = car.get_rotated_sprite()
        shadow = pygame.mask.from_surface(surf).to_surface(setcolor=(0, 0, 0, 255), unsetcolor=(0, 0, 0, 0))
        self._blit_world(shadow, rect.center, alpha // 2)
        lifted = (rect.centerx, rect.centery - height * PIXEL_PER_METER / 2)
        self._blit_world(surf, lifted, alpha, 1 + JUMP_VIEW_SCALE * height)

    def _draw_item(self, item) -> None:
        """Dessine un objet de la piste, centré sur sa zone de contact, s'il est actif"""
        if not getattr(item, "is_active", True):  # un objet reçu du réseau (DroppedItem) est toujours actif
            return
        image = item.image
        zoom = self.camera.zoom
        if zoom != 1:  # les images des objets ne changent pas : la version réduite ou agrandie est gardée
            size = (max(1, round(image.get_width() * zoom)), max(1, round(image.get_height() * zoom)))
            key = (id(image), size)
            if key not in self.scaled_images or self.scaled_images[key][0] is not image:
                if len(self.scaled_images) > 2000:
                    self.scaled_images.clear()
                self.scaled_images[key] = (image, pygame.transform.smoothscale(image, size))
            image = self.scaled_images[key][1]
        self.screen.blit(image, image.get_rect(center=self.camera.to_screen(*item.rect.center)))
        if DEBUG:
            # Zone de contact de l'objet
            pygame.draw.rect(self.screen, (255, 0, 0), self._screen_rect(item.rect), 1)

    def _screen_rect(self, rect: pygame.Rect) -> pygame.Rect:
        """Rectangle à l'écran d'un rectangle du monde"""
        left, top = self.camera.to_screen(rect.left, rect.top)
        right, bottom = self.camera.to_screen(rect.right, rect.bottom)
        return pygame.Rect(left, top, right - left, bottom - top)

    def _draw_countdown(self, model: GameModel) -> None:
        """Décompte du départ en haut de l'écran : 3, 2, 1, puis « GO » pendant la première seconde de course"""
        if model.countdown > 0:
            # 3 pendant la première seconde, puis 2, puis 1
            name = f"hud/depart_{(model.countdown + FPS - 1) // FPS}.png"
        elif model.countdown > -GO_DURATION:
            name = "hud/depart_go.png"
        else:
            return
        image = self._image(name)
        self.screen.blit(
            image, image.get_rect(center=(WINDOW_WIDTH // 2, WINDOW_HEIGHT // 4))  # au-dessus du centre, où la caméra place les karts
        )

    def _draw_checkpoints(self, circuit) -> None:
        """Contour des points de passage (numérotés dans l'ordre) et de la ligne d'arrivée, avec leur point de réapparition"""
        zones = [
            (str(i), cp, (255, 0, 255)) for i, cp in enumerate(circuit.checkpoints)
        ]
        zones.append(("arrivée", circuit.finish_line, (255, 255, 255)))
        for label, zone, color in zones:
            rect = self._screen_rect(zone.rect)
            pygame.draw.rect(self.screen, color, rect, 2)
            x, y, _ = zone.respawn_position()
            pygame.draw.circle(self.screen, color, self.camera.to_screen(x, y), 5)
            self.screen.blit(
                self.hint_font.render(label, True, color),
                (rect.right + 4, rect.top),
            )
        # Zones d'accès aux ponts
        for ramp in circuit.ramps:
            pygame.draw.rect(self.screen, (0, 160, 255), self._screen_rect(ramp), 2)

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
        """Tour en cours de chaque joueur, à côté de son slot d'objet"""
        total = model.circuit.laps
        for player in model.players:
            lap = min(player.laps + 1, total)  # pas de "tour 5/4" à l'arrivée
            if total == 4:  # compteurs dessinés pour une course en 4 tours
                text = self._image(f"hud/tour_{lap}.png")
            else:
                text = self._text(f"{player.name}  Tour {lap}/{total}", TEXT_COLOR)
            if player.index == 0:
                rect = text.get_rect(topleft=(20, 130))
            elif player.index == 1:
                rect = text.get_rect(topright=(WINDOW_WIDTH - 20, 130))
            elif player.index == 2:  # J3 et J4 en bas : le tour au-dessus du slot d'objet
                rect = text.get_rect(bottomleft=(20, WINDOW_HEIGHT - 130))
            else:
                rect = text.get_rect(bottomright=(WINDOW_WIDTH - 20, WINDOW_HEIGHT - 130))
            self.screen.blit(text, rect)

    def _draw_time_trial_hud(self, model: GameModel) -> None:
        """Contre-la-montre en haut à gauche : tour, chronos et records du circuit"""
        trial = model.time_trial
        total = model.circuit.laps
        lap = min(len(trial.lap_times) + 1, total)  # pas de "tour 4/3" à l'arrivée
        lines = [
            (f"Tour {lap}/{total}", TEXT_TITLE),
            (f"Tour  {format_time(trial.current_lap_time())}", TEXT_COLOR),
            (f"Total  {format_time(trial.total_time())}", TEXT_COLOR),
            (f"Record tour  {format_time(trial.best_lap)}", TEXT_HINT),
            (f"Record {total} tours  {format_time(trial.best_total)}", TEXT_HINT),
        ]
        y = 20
        for label, color in lines:
            text = self._text(label, color)
            self.screen.blit(text, (20, y))
            y += text.get_height() + 4

    def _draw_items_hud(self, players: list):
        """Affiche le slot d'objet de chaque joueur, un par coin (J1 en haut à gauche, J2 en haut à droite, J3 et J4 en bas)."""
        right = WINDOW_WIDTH - ITEM_HUD_MARGIN - ITEM_HUD_SIZE
        bottom = WINDOW_HEIGHT - ITEM_HUD_MARGIN - ITEM_HUD_SIZE
        hud_positions = [
            (ITEM_HUD_MARGIN, ITEM_HUD_MARGIN),  # J1 en haut à gauche
            (right, ITEM_HUD_MARGIN),  # J2 en haut à droite
            (ITEM_HUD_MARGIN, bottom),  # J3 en bas à gauche
            (right, bottom),  # J4 en bas à droite
        ]
        for index, player in enumerate(players):
            x, y = hud_positions[index]
            self._draw_item_slot(player, x, y)

    def _draw_item_slot(self, player, x: int, y: int):
        """Cadre d'objet du joueur avec coin haut gauche en (x, y), et l'icône de son objet s'il en a un"""
        # Le cadre reste affiché même sans objet
        self.screen.blit(self._image("hud/cadre_objet.png"), (x, y))
        if player.item is not None:  # seulement si le joueur porte un objet
            # Le cadre a une ombre en bas, on remonte un peu le centre de l'icône
            rect = pygame.Rect(x, y, ITEM_HUD_SIZE, ITEM_HUD_SIZE - 3)
            # Icône centrée dans le cadre
            icon_rect = player.item.icon.get_rect(center=rect.center)
            self.screen.blit(player.item.icon, icon_rect)
