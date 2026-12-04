from model.road_tile import RoadTile
from constants import TILE_SIZE
import json
import os
from tools.track_converter import convert_track
from model.item import ItemBox, BoostPad, OilSpill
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

        # Reconstitution du chemin d'accès à l'image PNG de la texture
        track_dir = os.path.dirname(json_path)
        self.texture_path = os.path.join(track_dir, f"{self.name}.png")

        # La grille est lue sur l'image layout (couleurs unies), pas sur la texture
        layout_path = os.path.join(track_dir, f"{self.name}_layout.png")
        type_grid = convert_track(layout_path)

        # Conversion en matrice 2D d'objets RoadTile
        self.grid: list[list[RoadTile]] = [
            [
                RoadTile(
                    col=col_idx, row=row_idx, road_type=type_grid[row_idx][col_idx]
                )
                for col_idx in range(len(type_grid[0]))
            ]
            for row_idx in range(len(type_grid))
        ]

        # Conversion de l'image PNG en grille 2D de RoadTile
        self.rows = len(self.grid) if self.grid else 0
        self.cols = len(self.grid[0]) if self.grid else 0

    def load_items(self, config):
        """Chargement des items indiqués pour chaque circuit dans le JSON"""
        class_to_key = {
            ItemBox: "item_boxes",
            BoostPad: "boost_pads",
            OilSpill: "oil_spills",
        }
        liste_items = []
        for cls, json_key in class_to_key.items():
            for data in config.get(json_key, []):
                liste_items.append(cls(**data))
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
        )

    def get_tile(self, col: int, row: int) -> RoadTile | None:
        """Récupération d'une tuile, va servir à déterminer l'interaction voiture / sol"""

        # On vérifie si la tuile est bien dans la matrice 2D
        if 0 <= row < self.rows and 0 <= col < self.cols:
            return self.grid[row][col]
        return None

    def get_tile_at_pixel(self, px: float, py: float) -> RoadTile | None:
        """Permet de récupérer la tuile correspondant à une coordonnée (x,y)"""

        # On recalcule la cooordonnée de la tuile
        col = int(px // TILE_SIZE)
        row = int(py // TILE_SIZE)

        # On récupère la tuile associée à (x,y)
        return self.get_tile(col, row)

    def is_wall(self, px: float, py: float) -> bool:
        """Vérifie si la position (px, py) en pixel touche un mur (mur = 2 selon track_converter)"""
        tile = self.get_tile_at_pixel(px, py)
        if tile is None:
            return True
        return tile.road_type == 2

    def is_void(self, px: float, py: float) -> bool:
        """Vérifie si la position (px, py) en pixel est dans le vide (vide = 6 selon track_converter) ou hors de la carte"""
        tile = self.get_tile_at_pixel(px, py)
        if tile is None:
            return True
        return tile.road_type == 6

    def pixel_width(self) -> int:
        """Calcule et retourne la largeur totale du circuit en pixels"""
        return self.cols * TILE_SIZE

    def pixel_height(self) -> int:
        """Calcule et retourne la hauteur totale du circuit en pixels"""
        return self.rows * TILE_SIZE
