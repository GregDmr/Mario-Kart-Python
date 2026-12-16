from model.road_tile import RoadTile
from constants import TILE_SIZE, WINDOW_WIDTH, WINDOW_HEIGHT
import json
import os
import pygame
from tools.track_converter import convert_track, convert_upper_track, NO_TILE
from model.item import ItemBox, BoostPad, OilSpill, JumpPad
from model.checkpoint import Checkpoint


class Circuit:
    """Circuit : grille de terrains, positions de départ, objets et points de passage"""

    def __init__(self, json_path: str):
        """Initialisation du circuit à partir de son fichier JSON de configuration"""
        self.json_path = json_path

        # Lecture du fichier JSON
        with open(json_path, "r", encoding="utf-8") as f:
            config = json.load(f)

        self.track_id = config.get("track_id")
        self.name = config.get("track_name", "Circuit")
        self.starting_positions = config.get("starting_positions", [])

        # Chargement des items via la méthode définie
        self.items = self.load_items(config)

        # Points de passage dans l'ordre, ligne d'arrivée et nombre de tours
        self.checkpoints = [self.read_checkpoint(cp) for cp in config["checkpoints"]]
        self.finish_line = self.read_checkpoint(config["finish_line"])
        self.laps = config.get("laps", 10)

        # Taille du monde en pixels : "scale" fois la fenêtre dans chaque direction (2 : quatre écrans, 3 : neuf écrans)
        scale = config.get("scale", 1)
        self.width = WINDOW_WIDTH * scale
        self.height = WINDOW_HEIGHT * scale

        # Reconstitution du chemin d'accès à l'image PNG de la texture
        track_dir = os.path.dirname(json_path)
        self.texture_path = os.path.join(track_dir, f"{self.name}.png")

        # La grille est lue sur l'image layout (couleurs unies), pas sur la texture
        layout_path = os.path.join(track_dir, f"{self.name}_layout.png")
        # Tableau numpy des types de terrain : les RoadTile sont créés à la demande, un objet par tuile ne tiendrait pas en mémoire sur un grand circuit
        self.grid = convert_track(layout_path, self.width // TILE_SIZE, self.height // TILE_SIZE)

        # Dimensions de la grille de tuiles
        self.rows, self.cols = self.grid.shape

        # Niveau supérieur (ponts), facultatif : grille des tabliers, texture dessinée par-dessus le niveau 0, zones d'accès
        self.upper_grid = None
        self.upper_texture_path = None
        upper_layout_path = os.path.join(track_dir, f"{self.name}_layout_haut.png")
        if os.path.exists(upper_layout_path):
            self.upper_grid = convert_upper_track(upper_layout_path, self.cols, self.rows)
            self.upper_texture_path = os.path.join(track_dir, f"{self.name}_haut.png")
        self.ramps = [pygame.Rect(ramp["x"], ramp["y"], ramp["width"], ramp["height"]) for ramp in config.get("ramps", [])]

    def load_items(self, config):
        """Chargement des items indiqués pour chaque circuit dans le JSON"""
        class_to_key = {
            ItemBox: "item_boxes",
            BoostPad: "boost_pads",
            OilSpill: "oil_spills",
            JumpPad: "jump_pads",
        }
        liste_items = []
        for cls, json_key in class_to_key.items():
            for data in config.get(json_key, []):
                data = dict(data)
                level = data.pop("level", 0)  # niveau de l'objet (1 : sur un pont), absent des constructeurs
                item = cls(**data)
                item.level = level
                liste_items.append(item)
        return liste_items

    def read_checkpoint(self, data: dict) -> Checkpoint:
        """Crée un Checkpoint à partir de sa description dans le JSON"""
        return Checkpoint(
            data["x"],
            data["y"],
            data["width"],
            data["height"],
            data["angle"],
            data["respawn_x"],
            data["respawn_y"],
            data.get("level"),
        )

    def get_tile(self, col: int, row: int, level: int = 0) -> RoadTile | None:
        """Récupération d'une tuile, va servir à déterminer l'interaction voiture / sol. Au niveau 1, c'est celle du tablier s'il y en a un"""

        # On vérifie si la tuile est bien dans la matrice 2D
        if 0 <= row < self.rows and 0 <= col < self.cols:
            if level == 1 and self.upper_grid is not None and self.upper_grid[row][col] != NO_TILE:
                return RoadTile(col=col, row=row, road_type=int(self.upper_grid[row][col]))
            return RoadTile(col=col, row=row, road_type=int(self.grid[row][col]))
        return None

    def get_tile_at_pixel(self, px: float, py: float, level: int = 0) -> RoadTile | None:
        """Permet de récupérer la tuile correspondant à une coordonnée (x,y), au niveau donné"""

        # On recalcule la cooordonnée de la tuile
        col = int(px // TILE_SIZE)
        row = int(py // TILE_SIZE)

        # On récupère la tuile associée à (x,y)
        return self.get_tile(col, row, level)

    def is_wall(self, px: float, py: float, level: int = 0) -> bool:
        """Vérifie si la position (px, py) en pixel touche un mur (mur = 2 selon track_converter)"""
        tile = self.get_tile_at_pixel(px, py, level)
        if tile is None:
            return True
        return tile.road_type == 2

    def is_void(self, px: float, py: float, level: int = 0) -> bool:
        """Vérifie si la position (px, py) en pixel est dans le vide (vide = 6 selon track_converter) ou hors de la carte"""
        tile = self.get_tile_at_pixel(px, py, level)
        if tile is None:
            return True
        return tile.road_type == 6

    def has_deck(self, px: float, py: float) -> bool:
        """Indique s'il y a un tablier de pont (niveau 1) au-dessus du point (px, py)"""
        if self.upper_grid is None:
            return False
        col = int(px // TILE_SIZE)
        row = int(py // TILE_SIZE)
        if 0 <= row < self.rows and 0 <= col < self.cols:
            return self.upper_grid[row][col] != NO_TILE
        return False

    def level_after(self, px: float, py: float, level: int) -> int:
        """Niveau d'un kart ou d'un objet au sol arrivé en (px, py) : il monte par une zone d'accès, il retombe quand il n'a plus de tablier sous lui"""
        if not self.has_deck(px, py):
            return 0
        if level == 0 and self.on_ramp(px, py):
            return 1
        return level

    def on_ramp(self, px: float, py: float) -> bool:
        """Indique si le point (px, py) est dans une zone d'accès à un pont"""
        for ramp in self.ramps:
            if ramp.collidepoint(px, py):
                return True
        return False

    def pixel_width(self) -> int:
        """Calcule et retourne la largeur totale du circuit en pixels"""
        return self.width

    def pixel_height(self) -> int:
        """Calcule et retourne la hauteur totale du circuit en pixels"""
        return self.height
