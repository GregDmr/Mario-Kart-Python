"""Génère les circuits de test plus grands que l'écran : grille de terrains, texture et fichier JSON.

Lancer depuis la racine du projet : python tools/make_circuits.py
Chaque circuit de CIRCUITS est décrit par les coins de son tracé (segments horizontaux et verticaux,
reliés par des virages arrondis). Les étapes sont séparées pour pouvoir en ajouter : ligne centrale
(Centerline), grille de terrains (build_layout), texture (build_texture), description JSON (build_json).
Un pont (clé bridge) ajoute un niveau supérieur : grille et texture du tablier, zones d'accès dans le JSON.
Les jump pads (clé jump_pads) se posent par rangées, devant un mur (barriers) ou une coupure de vide (void) ;
un raccourci (shortcuts) est un bout de route droit en plus du tracé. Le script dessine aussi l'image du jump pad.
"""
import json
import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from constants import WINDOW_WIDTH, WINDOW_HEIGHT, PATH_TRACKS, PATH_ITEMS, PIXEL_PER_METER  # noqa: E402

# Terrains, dans l'ordre des identifiants de tools/track_converter.py
ROAD, GRASS, WALL, ICE, KERB, SAND, VOID = range(7)
LAYOUT_COLORS = [(48, 48, 48), (0, 255, 0), (127, 51, 0), (0, 255, 255), (255, 0, 0), (255, 216, 0), (128, 0, 255)]

ROAD_WIDTH = 180  # px
HALF_ROAD = ROAD_WIDTH // 2
DEFAULT_RADIUS = 210  # rayon d'un virage sur la ligne centrale (rayon intérieur : 120 px)
KERB_WIDTH = 16  # vibreur posé contre le bord intérieur du virage
KERB_OVERRUN = 24  # longueur dont le vibreur dépasse du virage, à l'entrée et à la sortie
BORDER_WALL = 24  # épaisseur du mur qui entoure le monde
INNER_WALL = 22  # épaisseur des murs intérieurs
WALL_CLEARANCE = 30  # herbe minimale entre un mur intérieur et le bord de la route
MIN_ROAD_GAP = 60  # herbe minimale entre deux portions de route voisines
STEP = 2  # px entre deux points calculés de la ligne centrale
CENTERLINE_SPACING = 40  # px entre deux points de la ligne centrale écrite dans le JSON
CHECKPOINT_DEPTH = 30  # épaisseur d'un point de passage dans le sens de la course
CHECKPOINT_REACH = 220  # débord maximal d'un point de passage de chaque côté de la route
CHECKPOINT_MIN_STRAIGHT = 150  # ligne droite minimale pour y poser un point de passage
START_ROW_GAP = 70  # px entre les deux rangées de la grille de départ
START_SIDE = 42  # écart latéral d'un kart par rapport au milieu de la route
FINISH_AHEAD = 40  # px entre la première rangée et la ligne d'arrivée
FINISH_DEPTH = 34
MAX_PNG_SIZE = 5_000_000  # octets
NO_DECK = 255  # valeur de la grille du haut là où il n'y a pas de tablier
BRIDGE_SPAN = ROAD_WIDTH + 2 * WALL_CLEARANCE  # px de tablier au-dessus de la route inférieure
BRIDGE_RAMP = 150  # longueur de la rampe, de chaque côté de la travée
PARAPET = 12  # épaisseur des parapets du tablier
ACCESS_DEPTH = 72  # profondeur des zones d'accès, aux deux bouts du tablier : plus que la plus longue voiture
BARRIER_WIDTH = 16  # épaisseur d'un mur posé en travers de la route
PAD_SIZE = 64  # côté d'un boost pad ou d'un jump pad sur la piste
PAD_ROW = (-60, 0, 60)  # écarts latéraux d'une rangée de pads : elle barre toute la route
JUMP_AIR_TIME = 2 * 5.0 / 12.0  # s en l'air pour un saut de puissance 1 (JUMP_SPEED et JUMP_GRAVITY du moteur)
JUMP_SPEEDS = (8, 24)  # m/s : chaque saut est vérifié entre ces deux vitesses de décollage
JUMP_EARLY = PAD_SIZE // 2 + 31  # px avant le centre du pad où la plus longue voiture le déclenche déjà
JUMP_PAD_SPRITE = 256  # côté de l'image du jump pad

CIRCUITS = [
    {
        "id": "ID_101",
        "name": "Grand_Tour",
        "scale": 2,  # monde de 2 x 2 écrans
        "laps": 3,
        # Coins du tracé dans le sens de la course ; la ligne droite de départ va du coin 0 au coin 1
        "corners": [(250, 1460), (2710, 1460), (2710, 170), (1500, 170), (1500, 600), (2260, 600), (2260, 1030),
                    (1050, 1030), (1050, 170), (250, 170), (250, 600), (680, 600), (680, 1030), (250, 1030)],
        "radii": {1: 450, 2: 350},  # virages plus larges que DEFAULT_RADIUS, par numéro de coin
        "start": 0.22,  # position de la grille sur la ligne droite de départ (0 : début, 1 : fin)
        "kerbs": [3, 4, 5, 6, 7, 8, 10, 11, 12, 13],  # coins avec un vibreur à l'intérieur
        "sand": [(2720, 1480, 260, 230), (2740, 150, 230, 200)],  # ellipses (centre x, y, demi-axes), hors route
        "ice": [(6, 0.56, 0.82)],  # (ligne droite, début, fin) : la ligne droite n part du coin n
        "walls": [[(24, 815), (390, 815)], [(1300, 1245), (2000, 1245)], [(1275, 330), (1275, 830)]],
        "item_boxes": [(0, 0.75), (2, 0.3), (6, 0.2), (7, 0.22)],  # (ligne droite, position) : rangée de trois cubes
        "boost_pads": [(0, 0.45), (1, 0.3), (8, 0.25)],
        "oil_spills": [(1, 0.74, -30), (2, 0.8, -40)],  # (ligne droite, position, décalage latéral)
    },
    {
        "id": "ID_102",
        "name": "Circuit_Geant",
        "scale": 3,  # monde de 3 x 3 écrans
        "laps": 2,
        "corners": [(300, 2278), (4150, 2278), (4150, 1430), (3300, 1430), (3300, 1850), (2400, 1850), (2400, 1010),
                    (4150, 1010), (4150, 170), (2900, 170), (2900, 590), (1900, 590), (1900, 170), (300, 170),
                    (300, 1010), (1900, 1010), (1900, 1850), (1000, 1850), (1000, 1430), (300, 1430)],
        "radii": {0: 300, 1: 500, 2: 300, 7: 300, 8: 400, 13: 350},
        "start": 0.12,
        "kerbs": [3, 4, 5, 6, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19],
        "sand": [(4170, 2300, 300, 260), (4180, 150, 260, 220), (270, 150, 240, 210)],
        "ice": [(6, 0.2, 0.44), (12, 0.25, 0.45)],
        "walls": [[(2500, 2064), (3300, 2064)], [(1100, 2064), (1800, 2064)], [(600, 1220), (1300, 1220)],
                  [(2150, 1150), (2150, 1750)], [(3300, 500), (3700, 500), (3700, 750)]],
        "item_boxes": [(0, 0.78), (6, 0.1), (10, 0.25), (12, 0.12), (14, 0.62), (16, 0.25)],
        "boost_pads": [(0, 0.3), (6, 0.75), (8, 0.7), (14, 0.2)],
        "oil_spills": [(4, 0.3, 35), (12, 0.72, -40), (15, 0.3, 30)],
    },
    {
        "id": "ID_103",
        "name": "Pont_Huit",
        "scale": 2,
        "laps": 3,
        # Tracé en huit : la ligne droite de départ croise la ligne droite 3 (vers le bas) au milieu du monde
        "corners": [(250, 816), (2630, 816), (2630, 170), (1440, 170), (1440, 1460), (250, 1460)],
        "start": 0.1,
        "kerbs": [0, 1, 2, 3, 4, 5],
        "sand": [(2660, 150, 230, 200), (230, 1490, 230, 200), (760, 420, 300, 170), (2120, 1240, 300, 170)],
        "walls": [[(420, 150), (1100, 150)], [(1790, 1482), (2460, 1482)], [(1130, 330), (1130, 560)],
                  [(1750, 1080), (1750, 1310)]],
        "bridge": (0, 3),  # (ligne droite qui porte le tablier, ligne droite qui passe dessous)
        # (ligne droite, position[, niveau]) ; le premier est sur le pont, le cinquième dessous
        "checkpoints": [(0, 0.4923, 1), (0, 0.8), (1, 0.4), (2, 0.5), (3, 0.3977, 0), (4, 0.5), (5, 0.4)],
        "item_boxes": [(0, 0.4439, 1), (0, 0.9), (2, 0.25), (3, 0.5701)],  # avec un niveau : cubes posés sur le pont
        "boost_pads": [(0, 0.2), (4, 0.2)],
        "oil_spills": [(2, 0.75, -35), (4, 0.75, 30)],
    },
    {
        "id": "ID_104",
        "name": "Grand_Saut",
        "scale": 2,
        "laps": 3,
        # Départ vers le bas, côté gauche ; en haut, le tracé fait un détour (coins 4 à 7) que le raccourci évite
        "corners": [(250, 170), (250, 1460), (2710, 1460), (2710, 170), (1190, 170), (1190, 650), (730, 650),
                    (730, 170)],
        "start": 0.3,
        "kerbs": [0, 1, 2, 3, 4, 5, 6, 7],
        "sand": [(2740, 1480, 230, 200), (2740, 150, 220, 190), (230, 1490, 230, 200)],
        "walls": [[(1400, 1180), (2200, 1180)], [(480, 600), (480, 1050)]],
        # Bout de route tout droit qui évite le détour, avec sa rangée de jump pads (px depuis le début)
        "shortcuts": [{"from": (1400, 170), "to": (520, 170), "jump_pads": [396]}],
        "void": [(1940, 24, 84, 410)],  # rectangles (x, y, largeur, hauteur) : le ravin qui coupe la ligne droite 3
        # Murs en travers : celui du saut obligatoire rejoint le ravin pour qu'on ne le contourne pas, puis
        # celui du raccourci, qui descend au milieu de l'îlot du détour
        "barriers": [[(1044, 1620), (1044, 900), (1982, 900), (1982, 420)], [(960, 24), (960, 500)]],
        "checkpoints": [(0, 0.8), (1, 0.0123), (1, 0.66), (2, 0.5), (3, 0.0273), (3, 0.873), (7, 0.25)],
        "item_boxes": [(1, 0.55), (2, 0.3), (5, 0.5)],
        "boost_rows": [(1, 0.20098)],  # (ligne droite, position) : rangée de trois boost pads, l'élan avant le mur
        "jump_pads": [(1, 0.26471), (3, 0.4, 1.5)],  # (ligne droite, position[, puissance]) : rangée de trois
        "oil_spills": [(1, 0.78, -30), (2, 0.7, 30)],
    },
]


def heading_angle(dx: float, dy: float) -> int:
    """Angle d'un kart (degrés) qui roule dans la direction (dx, dy) : 90 vers +x, 0 vers +y"""
    return round(math.degrees(math.atan2(dx, dy))) % 360


class Centerline:
    """Ligne centrale du tracé : points régulièrement espacés, lignes droites et virages"""

    def __init__(self, corners: list, radii: dict, start: float):
        """Calcule la ligne à partir des coins ; elle commence à la grille de départ, sur la ligne droite 0"""
        count = len(corners)
        self.arcs = []  # un virage par coin : centre, rayon, directions d'entrée et de sortie
        for i, corner in enumerate(corners):
            radius = radii.get(i, DEFAULT_RADIUS)
            d_in = self.direction(corners[i - 1], corner)
            d_out = self.direction(corner, corners[(i + 1) % count])
            center = (corner[0] + (d_out[0] - d_in[0]) * radius, corner[1] + (d_out[1] - d_in[1]) * radius)
            self.arcs.append({"center": center, "radius": radius, "d_in": d_in, "d_out": d_out,
                              "entry": (corner[0] - d_in[0] * radius, corner[1] - d_in[1] * radius),
                              "exit": (corner[0] + d_out[0] * radius, corner[1] + d_out[1] * radius)})

        # Ligne droite n : de la sortie du virage n à l'entrée du virage n + 1
        self.straights = []
        for i in range(count):
            begin, end = self.arcs[i]["exit"], self.arcs[(i + 1) % count]["entry"]
            direction = self.arcs[i]["d_out"]
            length = (end[0] - begin[0]) * direction[0] + (end[1] - begin[1]) * direction[1]
            if length < 0:
                raise ValueError(f"Ligne droite {i} trop courte pour les rayons de ses deux virages")
            self.straights.append({"begin": begin, "direction": direction, "length": length})

        # Points de la ligne, tous les STEP px : (x, y, dx, dy), en partant du début de la ligne droite 0
        points = []
        for i in range(count):
            straight = self.straights[i]
            straight["s"] = len(points) * STEP  # abscisse du début de la ligne droite, avant décalage du départ
            for k in range(round(straight["length"] / STEP)):
                points.append(self.straight_point(i, k * STEP))
            arc = self.arcs[(i + 1) % count]
            arc["s"] = len(points) * STEP
            steps = max(1, round(arc["radius"] * math.pi / 2 / STEP))
            arc["points"] = [self.arc_point(arc, math.pi / 2 * k / steps) for k in range(steps)]
            points += arc["points"]

        # La ligne commence à la grille de départ : on décale les points et les abscisses
        shift = round(self.straights[0]["length"] * start / STEP)
        self.points = points[shift:] + points[:shift]
        self.length = len(points) * STEP
        for piece in self.straights + self.arcs:
            piece["s"] = (piece["s"] - shift * STEP) % self.length
        self.start_offset = shift * STEP  # distance entre le début de la ligne droite 0 et la grille

    @staticmethod
    def direction(a: tuple, b: tuple) -> tuple:
        """Direction unitaire de a vers b, qui doivent être alignés sur un axe"""
        dx, dy = b[0] - a[0], b[1] - a[1]
        if (dx == 0) == (dy == 0):
            raise ValueError(f"Segment {a} -> {b} ni horizontal ni vertical")
        return ((dx > 0) - (dx < 0), (dy > 0) - (dy < 0))

    def straight_point(self, index: int, distance: float) -> tuple:
        """Point (x, y, dx, dy) à la distance donnée du début de la ligne droite"""
        straight = self.straights[index]
        (x, y), (dx, dy) = straight["begin"], straight["direction"]
        return (x + dx * distance, y + dy * distance, dx, dy)

    @staticmethod
    def arc_point(arc: dict, t: float) -> tuple:
        """Point (x, y, dx, dy) du virage au paramètre t, de 0 (entrée) à pi / 2 (sortie)"""
        (cx, cy), radius, d_in, d_out = arc["center"], arc["radius"], arc["d_in"], arc["d_out"]
        x = cx + radius * (-d_out[0] * math.cos(t) + d_in[0] * math.sin(t))
        y = cy + radius * (-d_out[1] * math.cos(t) + d_in[1] * math.sin(t))
        dx = d_out[0] * math.sin(t) + d_in[0] * math.cos(t)
        dy = d_out[1] * math.sin(t) + d_in[1] * math.cos(t)
        return (x, y, dx, dy)

    def at(self, s: float) -> tuple:
        """Point (x, y, dx, dy) à l'abscisse s (px parcourus depuis la grille de départ)"""
        return self.points[round(s / STEP) % len(self.points)]

    def on_straight(self, index: int, fraction: float, side: float = 0) -> tuple:
        """Point (x, y, dx, dy) d'une ligne droite, à la fraction donnée, décalé de side px vers la droite"""
        x, y, dx, dy = self.straight_point(index, self.straights[index]["length"] * fraction)
        return (x - dy * side, y + dx * side, dx, dy)

    def polyline(self, points: list = None) -> np.ndarray:
        """Points (les siens par défaut) au format des fonctions de dessin d'OpenCV"""
        points = self.points if points is None else points
        return np.array([[round(p[0]), round(p[1])] for p in points], dtype=np.int32).reshape(-1, 1, 2)


class Bridge:
    """Pont du circuit : tablier posé sur une ligne droite, au-dessus d'une autre ligne droite qu'elle croise"""

    def __init__(self, line: Centerline, over: int, under: int):
        """Centre le tablier de la ligne droite over sur son croisement avec la ligne droite under"""
        upper, lower = line.straights[over], line.straights[under]
        (x, y), (dx, dy) = upper["begin"], upper["direction"]
        (lx, ly), (ldx, ldy) = lower["begin"], lower["direction"]
        middle = (lx - x) * dx + (ly - y) * dy  # distance du début de la ligne droite au croisement
        self.half = BRIDGE_SPAN // 2 + BRIDGE_RAMP  # demi-longueur du tablier
        self.center = (x + dx * middle, y + dy * middle)
        self.direction = (dx, dy)
        crossing = (self.center[0] - lx) * ldx + (self.center[1] - ly) * ldy
        if dx * ldx + dy * ldy != 0 or not HALF_ROAD + PARAPET <= crossing <= lower["length"] - HALF_ROAD - PARAPET:
            raise ValueError(f"Les lignes droites {over} et {under} ne se croisent pas à angle droit")
        if not self.half <= middle <= upper["length"] - self.half:
            raise ValueError(f"Ligne droite {over} trop courte pour porter le tablier")
        self.s = (upper["s"] + middle) % line.length  # abscisse du milieu du pont sur la ligne centrale

    def along(self, xs, ys):
        """Distance signée au milieu du pont, dans le sens de la course"""
        return (xs - self.center[0]) * self.direction[0] + (ys - self.center[1]) * self.direction[1]

    def lateral(self, xs, ys):
        """Distance à l'axe du pont"""
        return np.abs((xs - self.center[0]) * self.direction[1] - (ys - self.center[1]) * self.direction[0])

    def ground_points(self, line: Centerline) -> list:
        """Points de la ligne centrale qui ne sont pas sur le tablier, dans l'ordre, depuis la sortie du pont"""
        count = len(line.points)
        first = round((self.s + self.half) / STEP)
        return [line.points[(first + k) % count] for k in range(count - round(2 * self.half / STEP) + 1)]

    def rect(self, begin: int, end: int) -> dict:
        """Rectangle du JSON couvrant la chaussée du tablier entre deux distances à son milieu (incluses)"""
        (cx, cy), (dx, dy) = self.center, self.direction
        xa, ya = cx + dx * begin - dy * HALF_ROAD, cy + dy * begin - dx * HALF_ROAD
        xb, yb = cx + dx * end + dy * HALF_ROAD, cy + dy * end + dx * HALF_ROAD
        return {"x": round(min(xa, xb)), "y": round(min(ya, yb)),
                "width": round(abs(xb - xa)) + 1, "height": round(abs(yb - ya)) + 1}

    def ramps(self) -> list:
        """Zones d'accès du JSON : les premiers pixels du tablier, à chaque bout"""
        depth = ACCESS_DEPTH - 1
        return [self.rect(-self.half, -self.half + depth), self.rect(self.half - depth, self.half)]

    def carve(self, types: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
        """Pose le pont sur la grille du bas (mur sous les rampes) et renvoie la grille du haut"""
        along, lateral = np.abs(self.along(xs, ys)), self.lateral(xs, ys)
        deck = (along <= self.half) & (lateral <= HALF_ROAD + PARAPET)
        parapet = deck & (lateral > HALF_ROAD)
        access = deck & (along > self.half - ACCESS_DEPTH)
        # Sous la travée, la grille du bas garde la route inférieure ; ailleurs seules les zones d'accès s'ouvrent
        types[deck & (along > BRIDGE_SPAN // 2)] = WALL
        types[access & ~parapet] = ROAD
        upper = np.full(types.shape, NO_DECK, dtype=np.uint8)
        upper[deck] = ROAD
        upper[parapet] = WALL
        return upper


def stroke(shape: tuple, polyline: np.ndarray, thickness: int) -> np.ndarray:
    """Masque booléen d'un trait de l'épaisseur donnée le long de la ligne brisée"""
    mask = np.zeros(shape, dtype=np.uint8)
    cv2.polylines(mask, [polyline], False, 255, thickness, cv2.LINE_8)
    return mask > 0


def build_layout(circuit: dict, line: Centerline, width: int, height: int, bridge: Bridge = None) -> dict:
    """Grille de terrains du circuit, avec les cartes utiles au dessin de la texture"""
    shape = (height, width)
    xs = np.arange(width, dtype=np.float32)[None, :]
    ys = np.arange(height, dtype=np.float32)[:, None]

    # Distance de chaque pixel à la ligne centrale : la route est tout ce qui est à moins d'une demi-largeur
    not_line = np.full(shape, 255, dtype=np.uint8)
    if bridge is None:
        cv2.polylines(not_line, [line.polyline()], True, 0, 1, cv2.LINE_8)
    else:  # la route du bas s'arrête aux deux bouts du tablier
        cv2.polylines(not_line, [line.polyline(bridge.ground_points(line))], False, 0, 1, cv2.LINE_8)
    for shortcut in circuit.get("shortcuts", []):
        cv2.line(not_line, shortcut["from"], shortcut["to"], 0, 1, cv2.LINE_8)
    distance = cv2.distanceTransform(not_line, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    road = distance <= HALF_ROAD

    types = np.full(shape, GRASS, dtype=np.uint8)
    for cx, cy, rx, ry in circuit.get("sand", []):
        types[((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2 <= 1] = SAND

    walls = np.zeros(shape, dtype=bool)
    walls[:BORDER_WALL, :] = walls[-BORDER_WALL:, :] = walls[:, :BORDER_WALL] = walls[:, -BORDER_WALL:] = True
    inner_walls = np.zeros(shape, dtype=bool)
    for wall in circuit.get("walls", []):
        inner_walls |= stroke(shape, np.array(wall, dtype=np.int32).reshape(-1, 1, 2), INNER_WALL)
    if (distance[inner_walls] < HALF_ROAD + WALL_CLEARANCE).any():
        raise ValueError(f"{circuit['name']} : un mur intérieur est trop près de la route")
    if (distance[walls] < HALF_ROAD + WALL_CLEARANCE).any():
        raise ValueError(f"{circuit['name']} : la route est trop près du bord du monde")
    types[walls | inner_walls] = WALL
    types[road] = ROAD
    # Obstacles à sauter, posés par-dessus la route : coupures de vide, puis murs en travers
    for x, y, void_width, void_height in circuit.get("void", []):
        types[y:y + void_height, x:x + void_width] = VOID
    for barrier in circuit.get("barriers", []):
        types[stroke(shape, np.array(barrier, dtype=np.int32).reshape(-1, 1, 2), BARRIER_WIDTH)] = WALL

    for index, begin, end in circuit.get("ice", []):
        # Rectangle en travers de la route, entre les deux positions de la ligne droite
        side = HALF_ROAD + 4
        corners = [line.on_straight(index, fraction, offset)[:2]
                   for fraction, offset in ((begin, -side), (begin, side), (end, side), (end, -side))]
        patch = np.zeros(shape, dtype=np.uint8)
        cv2.fillPoly(patch, [np.array(corners, dtype=np.int32).reshape(-1, 1, 2)], 255)
        types[(patch > 0) & road] = ICE

    # Vibreurs : bande contre le bord de la route, à l'intérieur du virage ; la parité sert aux rayures de la texture
    stripes = np.zeros(shape, dtype=np.uint8)
    band = (distance > HALF_ROAD) & (distance <= HALF_ROAD + KERB_WIDTH)
    for corner in circuit.get("kerbs", []):
        arc = line.arcs[corner]
        (cx, cy), radius, d_in, d_out = arc["center"], arc["radius"], arc["d_in"], arc["d_out"]
        inside = (xs - cx) ** 2 + (ys - cy) ** 2 < radius ** 2
        # Quart de plan du virage, vu de son centre, prolongé de KERB_OVERRUN px sur les lignes droites
        sector = (((xs - cx) * -d_out[0] + (ys - cy) * -d_out[1] >= -KERB_OVERRUN)
                  & ((xs - cx) * d_in[0] + (ys - cy) * d_in[1] >= -KERB_OVERRUN))
        kerb = band & inside & sector
        types[kerb] = KERB
        around = np.arctan2(ys - cy, xs - cx) * (radius - HALF_ROAD)  # px parcourus le long du vibreur
        stripes[kerb] = (np.floor(around / 22) % 2).astype(np.uint8)[kerb]
    maps = {"types": types, "distance": distance, "stripes": stripes}
    if bridge is not None:
        maps["upper"] = bridge.carve(types, xs, ys)
        maps["upper_distance"] = bridge.lateral(xs, ys)
    return maps


def reach(maps: dict, point: tuple, side: int) -> int:
    """Distance jusqu'où une zone posée en travers de la route peut déborder d'un côté (1 : droite, -1 : gauche).
    Elle s'arrête à un mur, au bord du monde, ou à mi-chemin d'une autre portion de route"""
    x, y, dx, dy = point
    height, width = maps["types"].shape
    for t in range(HALF_ROAD, HALF_ROAD + CHECKPOINT_REACH):
        px, py = round(x - dy * side * t), round(y + dx * side * t)
        if not (0 <= px < width and 0 <= py < height) or maps["types"][py, px] == WALL:
            return t - 1
        if maps["distance"][py, px] < t - 1.5:  # une autre portion de route est plus proche que celle-ci
            return t - 4
    return HALF_ROAD + CHECKPOINT_REACH


def zone(line: Centerline, maps: dict, s: float, depth: int, level: int = None) -> dict:
    """Zone en travers de la route à l'abscisse s (point de passage ou ligne d'arrivée), au format du JSON.
    Avec un niveau, la zone ne compte qu'à ce niveau ; au niveau 1 elle s'arrête aux parapets du tablier"""
    point = line.at(s)
    x, y, dx, dy = point
    if level == 1:
        maps = {"types": maps["upper"], "distance": maps["upper_distance"]}
    right, left = reach(maps, point, 1), reach(maps, point, -1)
    # Coins de la zone : depth dans le sens de la course, de -left à +right en travers
    xa, ya = x + dy * left, y - dx * left
    xb, yb = x - dy * right + dx * depth, y + dx * right + dy * depth
    area = {"x": round(min(xa, xb)), "y": round(min(ya, yb)),
            "width": round(abs(xb - xa)), "height": round(abs(yb - ya)),
            "angle": heading_angle(dx, dy),
            "respawn_x": round(x + dx * depth / 2), "respawn_y": round(y + dy * depth / 2)}
    return area if level is None else {**area, "level": level}


def pad_row(point: tuple) -> list:
    """Rangée de pads en travers de la route au point (x, y, dx, dy), tournés dans le sens de la course"""
    x, y, dx, dy = point
    # Le sprite d'un pad pointe vers le haut de l'écran : on le tourne dans le sens de la course
    angle = (heading_angle(dx, dy) + 180) % 360
    return [{"x": round(x - dy * side), "y": round(y + dx * side), "angle": angle} for side in PAD_ROW]


def build_json(circuit: dict, line: Centerline, maps: dict, bridge: Bridge = None) -> dict:
    """Description du circuit au format des fichiers ID_xxx.json"""
    x, y, dx, dy = line.at(0)
    angle = heading_angle(dx, dy)
    starts = []
    for row in range(2):  # joueurs 1 et 2 devant, 3 et 4 derrière ; numéros impairs à droite
        for side in (1, -1):
            starts.append({"player_id": len(starts) + 1,
                           "x": round(x - dx * row * START_ROW_GAP - dy * side * START_SIDE),
                           "y": round(y - dy * row * START_ROW_GAP + dx * side * START_SIDE),
                           "angle": angle})

    # Un point de passage au milieu de chaque ligne droite assez longue, dans l'ordre de la course
    finish_s = FINISH_AHEAD
    checkpoints = []
    for index, straight in enumerate([] if "checkpoints" in circuit else line.straights):
        begin, length = straight["s"], straight["length"]
        if index == 0:  # la ligne droite de départ : seulement la partie après la ligne d'arrivée
            begin, length = finish_s + 200, length - line.start_offset - finish_s - 200
        if length >= CHECKPOINT_MIN_STRAIGHT:
            checkpoints.append(zone(line, maps, begin + length / 2 - CHECKPOINT_DEPTH / 2, CHECKPOINT_DEPTH))
    for index, fraction, *level in circuit.get("checkpoints", []):  # points de passage placés à la main
        straight = line.straights[index]
        checkpoints.append(zone(line, maps, straight["s"] + straight["length"] * fraction, CHECKPOINT_DEPTH, *level))

    boxes = []
    for index, fraction, *level in circuit.get("item_boxes", []):
        for side in (-55, 0, 55):
            px, py, _, _ = line.on_straight(index, fraction, side)
            boxes.append({"x": round(px), "y": round(py), **({"level": level[0]} if level else {})})
    pads = []
    for index, fraction in circuit.get("boost_pads", []):
        px, py, pdx, pdy = line.on_straight(index, fraction)
        # Le sprite du boost pointe vers le haut de l'écran : on le tourne dans le sens de la course
        pads.append({"x": round(px), "y": round(py), "angle": (heading_angle(pdx, pdy) + 180) % 360})
    for index, fraction in circuit.get("boost_rows", []):
        pads += pad_row(line.on_straight(index, fraction))
    jump_pads = []
    for index, fraction, *power in circuit.get("jump_pads", []):
        jump_pads += [{**pad, **({"power": power[0]} if power else {})}
                      for pad in pad_row(line.on_straight(index, fraction))]
    for shortcut in circuit.get("shortcuts", []):
        (x, y), end = shortcut["from"], shortcut["to"]
        dx, dy = Centerline.direction(shortcut["from"], end)
        for distance in shortcut.get("jump_pads", []):
            jump_pads += pad_row((x + dx * distance, y + dy * distance, dx, dy))
    spills = []
    for index, fraction, side in circuit.get("oil_spills", []):
        px, py, _, _ = line.on_straight(index, fraction, side)
        spills.append({"x": round(px), "y": round(py)})

    spacing = CENTERLINE_SPACING // STEP
    description = {
        "track_name": circuit["name"],
        "track_id": circuit["id"],
        "laps": circuit["laps"],
        "scale": circuit["scale"],
        "starting_positions": starts,
        "checkpoints": checkpoints,
        "finish_line": zone(line, maps, finish_s, FINISH_DEPTH),
        "item_boxes": boxes,
        "boost_pads": pads,
        "oil_spills": spills,
    }
    if jump_pads:
        description["jump_pads"] = jump_pads
    if bridge is not None:
        description["ramps"] = bridge.ramps()
    description["centerline"] = [[round(p[0]), round(p[1])] for p in line.points[::spacing]]
    return description


def cell_noise(rng, height: int, width: int, cell: int, levels: int) -> np.ndarray:
    """Bruit en carrés de cell px, valeurs de 0 à levels - 1 (de gros pixels, qui se compressent bien en PNG)"""
    small = rng.integers(0, levels, size=(height // cell + 1, width // cell + 1), dtype=np.uint8)
    return np.repeat(np.repeat(small, cell, axis=0), cell, axis=1)[:height, :width]


def paint(texture: np.ndarray, mask: np.ndarray, colors: list, noise: np.ndarray) -> None:
    """Peint les pixels du masque avec les couleurs données, choisies par le bruit"""
    palette = np.array(colors, dtype=np.uint8)
    texture[mask] = palette[noise[mask] % len(colors)]


def build_texture(circuit: dict, line: Centerline, maps: dict, description: dict) -> np.ndarray:
    """Image affichée pendant la course (rouge, vert, bleu), dessinée à partir de la grille de terrains"""
    types, distance = maps["types"], maps["distance"]
    height, width = types.shape
    xs = np.arange(width, dtype=np.int32)[None, :]
    ys = np.arange(height, dtype=np.int32)[:, None]
    rng = np.random.default_rng(int(circuit["id"][3:]))  # graine fixe : la même image à chaque génération
    texture = np.zeros((height, width, 3), dtype=np.uint8)

    # Herbe : trois verts en gros pixels, bandes de tonte en diagonale, liseré sombre contre la route
    grass = types == GRASS
    mowing = ((xs + ys) // 96 % 2).astype(np.uint8) * 3
    noise = cell_noise(rng, height, width, 6, 3)
    paint(texture, grass, [(62, 142, 56), (56, 134, 52), (68, 150, 60), (70, 152, 64), (64, 144, 60), (76, 160, 68)],
          noise + mowing)
    texture[grass & (distance <= HALF_ROAD + 5)] = (44, 104, 44)

    # Route : asphalte en gros pixels, lignes blanches sur les bords, pointillés jaunes au milieu
    road = types == ROAD
    paint(texture, road, [(60, 60, 66), (56, 56, 62), (64, 64, 70)], cell_noise(rng, height, width, 6, 3))
    texture[road & (distance > HALF_ROAD - 10) & (distance <= HALF_ROAD - 5)] = (226, 226, 226)
    dashes = np.zeros(types.shape, dtype=np.uint8)
    dash, period = 40 // STEP, 100 // STEP
    for first in range(0, len(line.points) - dash, period):
        cv2.polylines(dashes, [line.polyline(line.points[first:first + dash])], False, 255, 4, cv2.LINE_8)
    for shortcut in circuit.get("shortcuts", []):
        (x, y), end = shortcut["from"], shortcut["to"]
        dx, dy = Centerline.direction(shortcut["from"], end)
        for first in range(0, abs(end[0] - x) + abs(end[1] - y) - 40, 100):
            cv2.line(dashes, (x + dx * first, y + dy * first), (x + dx * (first + 40), y + dy * (first + 40)), 255, 4)
    texture[road & (dashes > 0)] = (232, 196, 64)

    # Vibreurs rouges et blancs, sable, glace striée
    kerb = types == KERB
    texture[kerb] = np.array([(204, 40, 36), (240, 240, 240)], dtype=np.uint8)[maps["stripes"][kerb]]
    sand_colors = [(224, 198, 122), (216, 188, 112), (230, 206, 134)]
    paint(texture, types == SAND, sand_colors, cell_noise(rng, height, width, 6, 3))
    ice = types == ICE
    paint(texture, ice, [(168, 222, 240), (182, 230, 246), (160, 214, 236)], cell_noise(rng, height, width, 12, 3))
    texture[ice & ((xs - ys) % 46 < 3)] = (236, 250, 255)

    # Murs en briques, cernés d'un trait sombre
    wall = types == WALL
    row = ys // 12
    mortar = (ys % 12 < 2) | ((xs + 12 * (row % 2)) % 24 < 2)
    texture[wall] = (126, 78, 44)
    texture[wall & mortar] = (84, 50, 30)
    inner = cv2.erode(wall.astype(np.uint8), np.ones((5, 5), dtype=np.uint8), borderValue=1) > 0
    texture[wall & ~inner] = (52, 30, 18)

    # Vide : fond sombre, plus clair sur quelques pixels le long du bord pour dessiner la falaise
    void = types == VOID
    if void.any():
        depth = cv2.distanceTransform(void.astype(np.uint8), cv2.DIST_L2, 3)
        texture[void] = (16, 12, 28)
        texture[void & (depth <= 14)] = (40, 30, 58)
        texture[void & (depth <= 6)] = (78, 62, 100)

    # Ligne d'arrivée en damier et marques de la grille de départ
    finish = description["finish_line"]
    cells = (xs - finish["x"]) // 17 + (ys - finish["y"]) // 17
    in_finish = (road & (xs >= finish["x"]) & (xs < finish["x"] + finish["width"])
                 & (ys >= finish["y"]) & (ys < finish["y"] + finish["height"]))
    texture[in_finish & (cells % 2 == 0)] = (240, 240, 240)
    texture[in_finish & (cells % 2 == 1)] = (24, 24, 28)
    marks = np.zeros(types.shape, dtype=np.uint8)
    _, _, dx, dy = line.at(0)
    for start in description["starting_positions"]:
        front = (start["x"] + dx * 28, start["y"] + dy * 28)  # trait devant le kart, avec deux retours vers l'arrière
        for side in (-1, 1):
            corner = (round(front[0] - dy * side * 20), round(front[1] + dx * side * 20))
            cv2.line(marks, (round(front[0]), round(front[1])), corner, 255, 3)
            cv2.line(marks, corner, (round(corner[0] - dx * 14), round(corner[1] - dy * 14)), 255, 3)
    texture[road & (marks > 0)] = (226, 226, 226)
    return texture


def build_upper_texture(circuit: dict, bridge: Bridge, upper: np.ndarray) -> np.ndarray:
    """Image du niveau supérieur (rouge, vert, bleu, transparence) : le tablier, et son ombre portée sur le bas"""
    height, width = upper.shape
    xs = np.arange(width, dtype=np.float32)[None, :]
    ys = np.arange(height, dtype=np.float32)[:, None]
    rng = np.random.default_rng(int(circuit["id"][3:]) + 1000)
    along, lateral = bridge.along(xs, ys), bridge.lateral(xs, ys)
    rise = np.clip((bridge.half - np.abs(along)) / BRIDGE_RAMP, 0, 1)  # hauteur : 0 aux bouts, 1 sur la travée
    color = np.zeros((height, width, 3), dtype=np.uint8)

    # Chaussée plus claire que la route du bas, mêmes marquages, rainures sur les rampes et joints de la travée
    road = upper == ROAD
    paint(color, road, [(84, 84, 94), (80, 80, 90), (88, 88, 98)], cell_noise(rng, height, width, 6, 3))
    color[road & (lateral > HALF_ROAD - 10) & (lateral <= HALF_ROAD - 5)] = (226, 226, 226)
    color[road & (lateral <= 2) & (along % 100 < 40)] = (232, 196, 64)
    color[road & (np.abs(along) > BRIDGE_SPAN // 2) & (np.abs(along) % 18 < 2)] = (58, 58, 66)
    color[road & (np.abs(np.abs(along) - BRIDGE_SPAN // 2) <= 2)] = (36, 36, 42)

    # Parapets en béton clair, avec des poteaux et des arêtes sombres
    parapet = upper == WALL
    color[parapet] = (198, 198, 206)
    color[parapet & (along % 30 < 6)] = (150, 150, 162)
    color[parapet & ((lateral <= HALF_ROAD + 2) | (lateral > HALF_ROAD + PARAPET - 2))] = (70, 70, 80)

    # Les rampes s'assombrissent vers le sol : c'est ce qui fait lire la pente
    texture = np.zeros((height, width, 4), dtype=np.uint8)
    texture[:, :, :3] = np.round(color * (0.62 + 0.38 * rise)[:, :, None])
    deck = upper != NO_DECK
    texture[deck, 3] = 255

    # Ombre du tablier, plus large vers le bas ou la droite de l'image, et d'autant plus longue que le tablier est haut
    side = (xs - bridge.center[0]) * abs(bridge.direction[1]) + (ys - bridge.center[1]) * abs(bridge.direction[0])
    length = np.where(side > 0, 40, 12) * rise
    strength = np.clip(1 - (lateral - HALF_ROAD - PARAPET) / np.maximum(length, 0.001), 0, 1)
    shadow = ~deck & (np.abs(along) <= bridge.half)
    texture[shadow, 3] = np.round(140 * strength[shadow])
    return texture


def build_jump_pad_sprite() -> np.ndarray:
    """Image du jump pad (rouge, vert, bleu, transparence) : un tremplin bleu dont les chevrons pointent vers le haut"""
    size = JUMP_PAD_SPRITE * 4  # dessiné quatre fois plus grand, puis réduit pour lisser les bords
    image = np.zeros((size, size, 4), dtype=np.uint8)

    def plate(margin: float, radius: float, color: tuple) -> np.ndarray:
        """Peint un carré aux coins arrondis (marge et rayon en fractions du côté) et renvoie son masque"""
        m, r = round(margin * size), round(radius * size)
        mask = np.zeros((size, size), dtype=np.uint8)
        cv2.rectangle(mask, (m + r, m), (size - m - r, size - m), 255, -1)
        cv2.rectangle(mask, (m, m + r), (size - m, size - m - r), 255, -1)
        for cx in (m + r, size - m - r):
            for cy in (m + r, size - m - r):
                cv2.circle(mask, (cx, cy), r, 255, -1)
        image[mask > 0] = color + (255,)
        return mask > 0

    plate(0.02, 0.12, (34, 36, 58))  # cadre sombre, comme celui du boost pad
    plate(0.06, 0.09, (96, 104, 142))
    inside = plate(0.09, 0.07, (0, 0, 0))
    # Dégradé du bas (bleu profond) vers le haut (bleu clair) : le tremplin monte vers sa sortie
    ramp = np.linspace(1, 0, size)[:, None, None]
    colors = ramp * np.array((86, 214, 255)) + (1 - ramp) * np.array((22, 62, 186))
    image[:, :, :3][inside] = np.broadcast_to(colors, (size, size, 3))[inside].astype(np.uint8)
    # Bande de danger rayée au bord de sortie
    ys, xs = np.mgrid[0:size, 0:size]
    lip = inside & (ys < 0.22 * size)
    image[:, :, :3][lip] = (40, 40, 56)
    image[:, :, :3][lip & ((xs + ys) // round(0.07 * size) % 2 == 0)] = (250, 212, 48)
    # Deux chevrons clairs cernés de bleu sombre
    for top in (0.30, 0.56):
        points = [(0.5, top), (0.84, top + 0.2), (0.84, top + 0.34), (0.5, top + 0.14), (0.16, top + 0.34),
                  (0.16, top + 0.2)]
        chevron = np.array([[round(px * size), round(py * size)] for px, py in points], dtype=np.int32)
        cv2.fillPoly(image, [chevron], (255, 246, 176, 255))
        cv2.polylines(image, [chevron], True, (14, 34, 110, 255), round(0.022 * size), cv2.LINE_AA)
    return cv2.resize(image, (JUMP_PAD_SPRITE, JUMP_PAD_SPRITE), interpolation=cv2.INTER_AREA)


def write_png(path: str, rgb: np.ndarray) -> None:
    """Enregistre en PNG une image (rouge, vert, bleu, et transparence s'il y a un quatrième canal)"""
    order = cv2.COLOR_RGBA2BGRA if rgb.shape[2] == 4 else cv2.COLOR_RGB2BGR
    cv2.imwrite(path, cv2.cvtColor(rgb, order), [cv2.IMWRITE_PNG_COMPRESSION, 9])


def write_json(path: str, description: dict) -> None:
    """Écrit le JSON du circuit, une ligne par élément de liste comme dans les circuits existants"""
    lines = []
    for key, value in description.items():
        if key == "centerline" or not isinstance(value, list):
            lines.append(f"  {json.dumps(key)}: {json.dumps(value)}")
        else:
            items = ",\n".join("    " + json.dumps(item) for item in value)
            lines.append(f"  {json.dumps(key)}: [\n{items}\n  ]")
    with open(path, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(lines) + "\n}\n")


def read_grid(path: str, width: int, height: int) -> np.ndarray:
    """Relit une grille de terrains : NO_DECK pour un pixel transparent, ValueError hors de la palette"""
    image = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if image.shape[:2] != (height, width):
        raise ValueError(f"{path} fait {image.shape}, pas {width} x {height}")
    packed = image[:, :, 2].astype(np.int32) << 16 | image[:, :, 1].astype(np.int32) << 8 | image[:, :, 0]
    types = np.full(packed.shape, NO_DECK, dtype=np.uint8)
    for terrain, (r, g, b) in enumerate(LAYOUT_COLORS):
        types[packed == (r << 16 | g << 8 | b)] = terrain
    if image.shape[2] == 4:  # grille du haut : opaque ou transparente, rien entre les deux
        alpha = image[:, :, 3]
        if ((alpha != 0) & (alpha != 255)).any():
            raise ValueError(f"{path} : transparence partielle dans la grille")
        opaque = alpha == 255
        types[~opaque] = NO_DECK
    else:
        opaque = np.ones(types.shape, dtype=bool)
    if (types[opaque] == NO_DECK).any():
        raise ValueError(f"{path} contient des couleurs hors palette")
    return types


def in_rects(rects: list, xs, ys):
    """Vrai pour les points (x, y) situés dans l'un des rectangles du JSON"""
    inside = np.zeros(np.broadcast(xs, ys).shape, dtype=bool)
    for rect in rects:
        inside |= ((xs >= rect["x"]) & (xs < rect["x"] + rect["width"])
                   & (ys >= rect["y"]) & (ys < rect["y"] + rect["height"]))
    return inside


def line_levels(line: Centerline, description: dict, upper: np.ndarray) -> np.ndarray:
    """Niveau d'un kart qui suit la ligne centrale, en chaque point, avec les deux règles du moteur"""
    levels = np.zeros(len(line.points), dtype=np.int32)
    if upper is None:
        return levels
    level = 0
    for index, (x, y, _, _) in enumerate(line.points):
        deck = upper[round(y), round(x)] != NO_DECK
        if level == 0 and deck and in_rects(description["ramps"], x, y):
            level = 1  # règle 1 : centre dans une zone d'accès, là où il y a un tablier
        elif level == 1 and not deck:
            level = 0  # règle 2 : plus de tablier sous le kart
        levels[index] = level
    return levels


def check_bridge(name: str, description: dict, types: np.ndarray, upper: np.ndarray) -> None:
    """Vérifie les zones d'accès, les parapets et le mur sous les rampes (ValueError sinon)"""
    height, width = types.shape
    xs = np.arange(width)[None, :]
    ys = np.arange(height)[:, None]
    deck = upper != NO_DECK
    access = in_rects(description["ramps"], xs, ys)
    if (access & ~deck).any() or (types[access] != ROAD).any() or (upper[access] != ROAD).any():
        raise ValueError(f"{name} : une zone d'accès n'est pas de la route aux deux niveaux")
    # Parapets : le bord du tablier est en mur, sauf là où une zone d'accès l'ouvre
    border = deck & ~(cv2.erode(deck.astype(np.uint8), np.ones((3, 3), dtype=np.uint8)) > 0)
    if (border & ~access & (upper != WALL)).any():
        raise ValueError(f"{name} : le tablier a un bord sans parapet hors des zones d'accès")
    # Sous le tablier, la partie du bas reliée à une zone d'accès ne mène nulle part ailleurs
    _, labels = cv2.connectedComponents((deck & (types != WALL)).astype(np.uint8), connectivity=8)
    if (np.isin(labels, np.unique(labels[access])) & ~access).any():
        raise ValueError(f"{name} : une zone d'accès est joignable par en dessous")


def jump_range(pad: dict) -> tuple:
    """Distances au centre du pad (px) de l'atterrissage le plus court et du plus long, sur la plage de vitesses"""
    reach_per_speed = JUMP_AIR_TIME * pad.get("power", 1) * PIXEL_PER_METER  # px en l'air par m/s
    return (-JUMP_EARLY + JUMP_SPEEDS[0] * reach_per_speed, PAD_SIZE // 2 + JUMP_SPEEDS[1] * reach_per_speed)


def flown_over(description: dict, x: float, y: float) -> bool:
    """Vrai si un kart survole forcément le point : devant un pad, avant son atterrissage le plus court"""
    for pad in description.get("jump_pads", []):
        dx, dy = math.sin(math.radians(pad["angle"] + 180)), math.cos(math.radians(pad["angle"] + 180))
        ahead = (x - pad["x"]) * dx + (y - pad["y"]) * dy
        aside = (x - pad["x"]) * dy - (y - pad["y"]) * dx
        if 0 <= ahead <= jump_range(pad)[0] and abs(aside) <= PAD_SIZE // 2:
            return True
    return False


def check_jumps(name: str, description: dict, types: np.ndarray) -> list:
    """Vérifie chaque jump pad sur toute la plage de vitesses, tout droit et un peu de travers (ValueError sinon).
    Renvoie par pad : distance du pad à la fin de l'obstacle, atterrissage le plus court, le plus long (px)"""
    height, width = types.shape
    report = []
    for pad in description.get("jump_pads", []):
        heading = pad["angle"] + 180
        near, far = jump_range(pad)
        for skew in (0, -5, 5):
            dx, dy = math.sin(math.radians(heading + skew)), math.cos(math.radians(heading + skew))
            path = []  # terrain sous le kart, px par px, du pad à l'atterrissage le plus long
            for t in range(math.ceil(far) + 1):
                x, y = round(pad["x"] + dx * t), round(pad["y"] + dy * t)
                path.append(int(types[y, x]) if 0 <= x < width and 0 <= y < height else WALL)
            obstacle = [t for t, terrain in enumerate(path) if terrain in (WALL, VOID)]
            if not obstacle:
                raise ValueError(f"{name} : pas d'obstacle derrière le jump pad {pad}")
            if obstacle[-1] >= near:
                raise ValueError(f"{name} : à {JUMP_SPEEDS[0]} m/s, le saut de {pad} retombe dans l'obstacle")
            if skew == 0:
                if any(terrain not in (ROAD, ICE) for terrain in path[math.floor(near):]):
                    raise ValueError(f"{name} : le saut de {pad} ne retombe pas toujours sur la route")
                report.append((obstacle[-1], round(near), round(far)))
    return report


def check_circuit(circuit: dict, line: Centerline) -> dict:
    """Relit les fichiers générés et vérifie qu'ils sont jouables (ValueError sinon). Renvoie quelques mesures"""
    name = circuit["name"]
    json_path = os.path.join(PATH_TRACKS, f"{circuit['id']}.json")
    with open(json_path, "r", encoding="utf-8") as f:
        description = json.load(f)
    width, height = WINDOW_WIDTH * description["scale"], WINDOW_HEIGHT * description["scale"]

    # Grille : bonne taille, et uniquement les couleurs de la palette
    types = read_grid(os.path.join(PATH_TRACKS, f"{name}_layout.png"), width, height)
    upper = None
    if "ramps" in description:
        upper = read_grid(os.path.join(PATH_TRACKS, f"{name}_layout_haut.png"), width, height)
        check_bridge(name, description, types, upper)
    levels = line_levels(line, description, upper)  # niveau du kart en chaque point de la ligne centrale
    if upper is not None:
        covered = np.array([upper[round(y), round(x)] != NO_DECK for x, y, _, _ in line.points])
        if not (levels == 1).any() or not (covered & (levels == 0)).any():
            raise ValueError(f"{name} : la ligne centrale ne passe pas à la fois sur le tablier et dessous")

    def terrain_at(x, y, level=0):
        if level == 1 and upper[round(y), round(x)] != NO_DECK:
            return int(upper[round(y), round(x)])
        return int(types[round(y), round(x)])

    # Ligne centrale sur la route (ou la glace), départs et points de réapparition sur la route
    for (x, y), level in zip(description["centerline"], levels[::CENTERLINE_SPACING // STEP]):
        if terrain_at(x, y, level) not in (ROAD, ICE) and not flown_over(description, x, y):
            raise ValueError(f"{name} : la ligne centrale quitte la route en ({x}, {y})")
    for start in description["starting_positions"]:
        if terrain_at(start["x"], start["y"]) != ROAD:
            raise ValueError(f"{name} : départ {start['player_id']} hors de la route")
    zones = description["checkpoints"] + [description["finish_line"]]
    for area in zones:
        if terrain_at(area["respawn_x"], area["respawn_y"], area.get("level", 0)) != ROAD:
            raise ValueError(f"{name} : point de réapparition hors de la route dans {area}")

    # Aucun objet sur un point de réapparition : un kart qui revient ne doit pas tomber sur un boost ou de l'huile
    for key in ("item_boxes", "boost_pads", "oil_spills", "jump_pads"):
        for item in description.get(key, []):
            if terrain_at(item["x"], item["y"], item.get("level", 0)) not in (ROAD, ICE):
                raise ValueError(f"{name} : objet de {key} hors de la route en ({item['x']}, {item['y']})")
            for area in zones:
                if (item.get("level", 0) == area.get("level", 0)
                        and math.hypot(item["x"] - area["respawn_x"], item["y"] - area["respawn_y"]) < 90):
                    raise ValueError(f"{name} : objet de {key} sur le point de réapparition de {area}")

    # Chaque zone est traversée une seule fois par tour, dans le bon sens, et dans l'ordre de la course
    xs = np.array([p[0] for p in line.points])
    ys = np.array([p[1] for p in line.points])
    first, last = len(line.points), -1  # rangs, sur la ligne centrale, du premier et du dernier point de passage vus
    skipped = []  # rangs entre lesquels un raccourci quitte puis rejoint la ligne centrale
    for shortcut in circuit.get("shortcuts", []):
        skipped.append(sorted(int(np.argmin(np.hypot(xs - x, ys - y))) for x, y in (shortcut["from"], shortcut["to"])))
    for area in zones:
        inside = ((xs >= area["x"]) & (xs < area["x"] + area["width"])
                  & (ys >= area["y"]) & (ys < area["y"] + area["height"]))
        if "level" in area:  # une zone avec niveau ne voit que les karts de ce niveau
            inside &= levels == area["level"]
        indexes = np.flatnonzero(inside)
        if len(indexes) == 0 or indexes[-1] - indexes[0] != len(indexes) - 1:
            raise ValueError(f"{name} : la zone {area} n'est pas traversée exactement une fois")
        if area is description["finish_line"]:  # juste devant la grille, donc avant le premier point de passage
            if indexes[0] >= first:
                raise ValueError(f"{name} : la ligne d'arrivée n'est pas devant la grille de départ")
        elif indexes[0] <= last:
            raise ValueError(f"{name} : la zone {area} n'est pas dans l'ordre de la course")
        else:
            first, last = min(first, indexes[0]), indexes[0]
        _, _, dx, dy = line.points[indexes[0]]
        if heading_angle(dx, dy) != area["angle"]:
            raise ValueError(f"{name} : mauvais angle de réapparition dans {area}")
        if any(begin < indexes[0] < end for begin, end in skipped):
            raise ValueError(f"{name} : le raccourci fait manquer la zone {area}")

    # Deux portions de route différentes ne se touchent pas : MIN_ROAD_GAP d'herbe au moins entre elles
    coarse = np.array([[p[0], p[1]] for p in line.points[::10]])
    gaps = np.hypot(coarse[:, None, 0] - coarse[None, :, 0], coarse[:, None, 1] - coarse[None, :, 1])
    along = np.abs(np.arange(len(coarse))[:, None] - np.arange(len(coarse))[None, :]) * 10 * STEP
    along = np.minimum(along, line.length - along)
    ground = levels[::10] == 0  # un tablier a le droit de passer au-dessus d'une autre route
    closest = float(gaps[(along > 2 * DEFAULT_RADIUS) & ground[:, None] & ground[None, :]].min())
    if closest < ROAD_WIDTH + MIN_ROAD_GAP:
        raise ValueError(f"{name} : deux portions de route sont à {closest:.0f} px l'une de l'autre")

    sizes = {}
    for suffix in ("", "_layout") + (("_haut", "_layout_haut") if upper is not None else ()):
        path = os.path.join(PATH_TRACKS, f"{name}{suffix}.png")
        sizes[suffix] = os.path.getsize(path)
        if sizes[suffix] > MAX_PNG_SIZE:
            raise ValueError(f"{path} dépasse {MAX_PNG_SIZE} octets")
    if upper is not None:  # la texture du haut couvre tout le tablier, sans trou
        image = cv2.imread(os.path.join(PATH_TRACKS, f"{name}_haut.png"), cv2.IMREAD_UNCHANGED)
        if image.shape != (height, width, 4) or (image[:, :, 3][upper != NO_DECK] != 255).any():
            raise ValueError(f"{name} : la texture du haut ne couvre pas le tablier")
    return {"length": line.length, "checkpoints": len(description["checkpoints"]),
            "jumps": check_jumps(name, description, types),
            "closest": closest, "texture": sizes[""], "layout": sizes["_layout"],
            "upper": sizes.get("_haut", 0) + sizes.get("_layout_haut", 0), "climbs": int((np.diff(levels) == 1).sum())}


def make_circuit(circuit: dict) -> None:
    """Génère les fichiers d'un circuit, puis les vérifie"""
    width, height = WINDOW_WIDTH * circuit["scale"], WINDOW_HEIGHT * circuit["scale"]
    line = Centerline(circuit["corners"], circuit.get("radii", {}), circuit["start"])
    bridge = Bridge(line, *circuit["bridge"]) if "bridge" in circuit else None
    maps = build_layout(circuit, line, width, height, bridge)
    description = build_json(circuit, line, maps, bridge)
    texture = build_texture(circuit, line, maps, description)

    name = circuit["name"]
    write_png(os.path.join(PATH_TRACKS, f"{name}_layout.png"), np.array(LAYOUT_COLORS, dtype=np.uint8)[maps["types"]])
    write_png(os.path.join(PATH_TRACKS, f"{name}.png"), texture)
    write_json(os.path.join(PATH_TRACKS, f"{circuit['id']}.json"), description)
    if bridge is not None:
        # Grille du haut : mêmes couleurs que celle du bas, transparente là où il n'y a pas de tablier
        colors = np.array(LAYOUT_COLORS + [(0, 0, 0)] * (NO_DECK + 1 - len(LAYOUT_COLORS)), dtype=np.uint8)
        opaque = np.where(maps["upper"] == NO_DECK, 0, 255).astype(np.uint8)
        write_png(os.path.join(PATH_TRACKS, f"{name}_layout_haut.png"), np.dstack([colors[maps["upper"]], opaque]))
        write_png(os.path.join(PATH_TRACKS, f"{name}_haut.png"), build_upper_texture(circuit, bridge, maps["upper"]))

    report = check_circuit(circuit, line)
    print(f"{circuit['id']} {name} : {width} x {height}, ligne centrale {report['length']} px, "
          f"{report['checkpoints']} points de passage, portions de route à {report['closest']:.0f} px au plus près, "
          f"texture {report['texture'] // 1024} Ko, grille {report['layout'] // 1024} Ko"
          + (f", niveau du haut {report['upper'] // 1024} Ko, {report['climbs']} montée par tour" if bridge else ""))
    for end, near, far in report["jumps"][::len(PAD_ROW)]:
        print(f"  saut : obstacle fini à {end} px du pad, atterrissage entre {near} et {far} px")


if __name__ == "__main__":
    for circuit_description in CIRCUITS:
        make_circuit(circuit_description)
    write_png(str(PATH_ITEMS / "sprite_jump_pad.png"), build_jump_pad_sprite())
