import pygame
from pathlib import Path

FPS = 60
DEBUG = False

TILE_SIZE = 1
GRID_COLS = 120 * 12
GRID_ROWS = 68 * 12

GRAVITY = 9.81  # m/s²

PIXEL_PER_METER = 20  # super important a définir plus tard, permet de lier la physique du modèle car avec le rendu

WINDOW_WIDTH = TILE_SIZE * GRID_COLS
WINDOW_HEIGHT = TILE_SIZE * GRID_ROWS

# Propriétés des ROAD_TILES

FRICTION_COEFFS = [
    1.9,
    1.6,
    1.5,
    0.6,
    1.4,
    1.5,
    1.9,
]  # route, herbe, mur, glace, vibreur, sable, vide (sans effet : on réapparaît)
# facteur de résistance de chaque sol (route = 1), multiplie les 3 termes de résistance ci-dessous. Même ordre que FRICTION_COEFFS
ROLLING_RESISTANCE = [
    1,
    3,
    30,
    0.5,
    2,
    35,
    1,
]  # route, herbe, mur, glace, vibreur, sable, vide
# résistance sur route (facteur 1) : force = const + linéaire * v + quadratique * v²
RESISTANCE_CONST = 35  # N, force constante qui s'oppose au roulement
RESISTANCE_LINEAR = 0.3  # N / (m/s)
RESISTANCE_QUAD = 0.4  # N / (m/s)², air + sol

# Coefficients de la Magic Tire Equation
PACEJKA_B_LONG = 10
PACEJKA_C_LONG = 1.4
PACEJKA_E_LONG = -1
PACEJKA_B_LAT = 10
PACEJKA_C_LAT = 1.3  # palier à environ 0.89 du pic
PACEJKA_E_LAT = (
    -2.2
)  # place le pic à un glissement d'environ 0.15, comme en longitudinal

# Modèle transitoire du pneu (déformation du patch de contact)
RELAX_LENGTH = 0.3  # m, distance roulée pour atteindre 63% de la force
RELAX_SPEED_MIN = (
    1.0  # m/s, sous cette vitesse la déformation se dissipe quand meme lentement
)
MAX_SLIP = 0.2  # glissement max stocké dans le patch (pic de Pacejka vers 0.15)
# Retour au dernier point de passage (touche ou chute dans le vide), en images
RESPAWN_DURATION = 2 * FPS  # le kart disparaît pendant 2 s
RESPAWN_FADE = FPS // 2  # durée du fondu de disparition, puis de celui de réapparition
COUNTDOWN_DURATION = 3 * FPS  # décompte du départ : une seconde par chiffre
GO_DURATION = FPS  # durée d'affichage du « GO », une fois la course lancée
TIME_TRIAL_LAPS = 3  # tours d'un contre-la-montre
TIME_TRIAL_COUNTDOWN = FPS  # décompte du départ en contre-la-montre : 1 seconde
GHOST_ALPHA = 110  # opacité du fantôme du contre-la-montre (0 : invisible, 255 : opaque)
LEVEL_HEIGHT = 2.0  # m, hauteur du tablier d'un pont (niveau 1) au-dessus du sol (niveau 0)
JUMP_SPEED = 5.0  # m/s, vitesse verticale d'un kart qui décolle d'un jump pad
JUMP_GRAVITY = 12.0  # m/s², pesanteur pendant un saut : 0,83 s en l'air et 1 m de haut
JUMP_MIN_SPEED = 3.0  # m/s, vitesse en dessous de laquelle un jump pad ne fait pas sauter
JUMP_VIEW_SCALE = 0.2  # agrandissement d'un kart en l'air, par mètre au-dessus de ce qu'il survole

# Caméra de la course
CAMERA_MAX_ZOOM = 1.5  # zoom le plus fort (px écran par px monde), quand les karts suivis sont groupés
CAMERA_SPLIT_MAX_ZOOM = 1.2  # zoom le plus fort en écran partagé : chaque moitié d'écran montre plus de piste
CAMERA_MARGIN = 220  # px du monde gardés visibles autour des karts suivis
CAMERA_SMOOTHING = 0.08  # part de l'écart à la cible rattrapée à chaque image (1 : sans lissage)
CAMERA_LOOKAHEAD = 0.3  # s, un seul kart suivi : la vue est décalée vers l'endroit où il sera dans ce délai
CAMERA_SPEED_ZOOM = 0.2  # un seul kart suivi : part du zoom perdue à pleine vitesse (recul)
CAMERA_SPEED_REF = 400  # px/s, vitesse à laquelle le recul est complet


class GameState:
    """États possibles du jeu, un par écran"""

    MENU = "menu"
    INTRO = "intro"
    KEYBINDS = "keybinds"
    TRACK_SELECT = "track_select"
    CAR_SELECT = "car_select"
    LOADING = "loading"
    RACING = "racing"
    PAUSE = "pause"
    RESULTS = "results"
    QUIT = "quit"
    LAN = "lan"  # réseau local : héberger ou rejoindre une partie
    LAN_HOST = "lan_host"  # salon de l'hôte : il attend les autres joueurs puis lance la partie
    LAN_JOIN = "lan_join"  # un joueur tape l'adresse IP de l'hôte
    LAN_WAIT = "lan_wait"  # le joueur est connecté et attend que l'hôte lance la course


LAN_PORT = 50555  # port TCP des parties en réseau local
LAN_MAX_PLAYERS = 4  # joueurs d'une partie en réseau local, hôte compris (2 au minimum)


# --- Couleurs UI ---
COLOR_BG = (15, 15, 25)
COLOR_PANEL_BORDER = (60, 60, 100)
COLOR_HINT = (150, 150, 170)

# Charactéristiques des voitures : [voiture test jaune, DK, WL, YO, RK, PE, BW]
# voiture test = petite sportive, karts = karts haut de gamme (rapport poids/puissance élevé, CG bas, empattement court)
RWD = [1, 1, 1, 1, 1, 0, 1]  # bool, true si propulsion, false si traction
STEERING_VELOCITY = [
    0.1,
    0.12,
    0.14,
    0.16,
    0.13,
    0.15,
    0.11,
]  # Vitesse de rotation du volant, valeur sans unité
STEERING_RANGE = [
    0.6,
    0.5,
    0.5,
    0.5,
    0.5,
    0.5,
    0.5,
]  # angle max de rotation des roues , RADIAN
STEERING_SPEED_REF = 12  # vitesse (m/s) à laquelle le braquage est divisé par 2
WHEEL_BASE = [
    2.8,
    1.0,
    1.0,
    1.0,
    1.0,
    0.95,
    1.0,
]  # entraxe des roues longitudinal, METRE
WHEEL_TRACK = [
    1.65,
    1.15,
    1.15,
    1.15,
    1.3,
    1.3,
    1.4,
]  # entraxe des roues latéral, METRE
WHEEL_DRAW_OFFSET = [
    0,
    0.28,
    0.22,
    0.3,
    0.3,
    0.3,
    0.28,
]  # m, décalage vers l'avant des roues dessinées sur le sprite, purement visuel
MAX_ENGINE_TORQUE = [250, 125, 117, 106, 122, 104, 135]  # couple max du moteur , N * m
MAX_BRAKING_TORQUE = [950, 275, 255, 230, 268, 229, 297]
BRAKE_BIAS_FRONT = 0.8  # part du freinage sur l'essieu avant (0.5 = répartition égale), élevé pour que l'arrière ne bloque pas en premier
CENTER_GRAVITY_Z = [0.45, 0.2, 0.2, 0.2, 0.2, 0.19, 0.22]  # hauteur du CG en m
CENTER_GRAVITY_X = [
    0.05,
    -0.1,
    -0.1,
    -0.12,
    -0.1,
    0.05,
    -0.12,
]  # position longitudinale du CG a partir du centre geométrique de la voiture (pos ou neg), PE vers l'avant car traction
MASS = [
    900,
    195,
    180,
    165,
    190,
    160,
    215,
]  # masse en kg (pilote compris pour les karts)
CAR_WIDTH = [2, 1.5, 1.5, 1.5, 1.5, 1.5, 1.5]  # m
CAR_HEIGHT = [4.7, 2, 2.5, 2, 2, 2, 2]  # m, sprites en 60x80 (WL en 60x100)
COLISION_RADIUS = [
    22,
    16,
    16,
    16,
    16,
    16,
    16,
]  # px, cercle de collision entre voitures : un peu au-dessus de la demi-largeur, donc trop court sur la longueur (voulu)
WHEEL_LENGTH = [
    0.65,
    0.38,
    0.38,
    0.38,
    0.38,
    0.38,
    0.42,
]  # m, taille de la roue vue de dessus, dans le sens de roulage
WHEEL_WIDTH = [0.25, 0.25, 0.25, 0.25, 0.25, 0.25, 0.3]  # m
TIRE_RADIUS = [
    0.3,
    0.15,
    0.15,
    0.15,
    0.15,
    0.15,
    0.15,
]  # m, rayon de roulement (sert au glissement et au régime moteur)
WHEEL_INERTIA = [
    1.2,
    0.3,
    0.3,
    0.3,
    0.3,
    0.3,
    0.3,
]  # KG * m², inertie d'une roue en rotation
FINAL_DRIVE = [
    4,
    2,
    2,
    2,
    2,
    2,
    2,
]  # rapport de transmission moteur -> roues, proportionnel au rayon pour garder la même vitesse max et la même force aux roues
CAR_IZZ = [1100, 72, 68, 60, 72, 60, 84]  # KG * m²
CAR_SPRITE = [
    "01_yellow_test.png",
    "02_DK.png",
    "03_WL.png",
    "04_YO.png",
    "05_RK.png",
    "06_PE.png",
    "07_BW.png",
]
CAR_SPRITES_DIRECTORY = "assets/sprites/cars"
CAR_ICONS_DIRECTORY = "assets/sprites/icons"  # icônes du choix des personnages, même nom de fichier que le sprite
UI_DIRECTORY = "assets/ui"  # images et police des menus, du HUD et de l'écran de fin
# vidéo d'introduction en deux parties : l'ouverture, jouée seule au lancement du jeu, puis la suite ; T rejoue les deux depuis le menu principal
INTRO_VIDEOS = ["assets/video/intro_ouverture.mp4", "assets/video/intro_suite.mp4"]
INTRO_FPS = 30  # images par seconde de la vidéo d'introduction
CAR_NAMES = ["Voiture test", "DK", "WL", "YO", "RK", "PE", "BW"]
CHARACTER_NAMES = [
    "Mii",
    "DK",
    "Waluigi",
    "Yoshi",
    "RK",
    "Peach",
    "Bowser",
]  # noms affichés dans le menu, et préfixe des sons (même casse que les fichiers)
SELECTABLE_CARS = [1, 2, 3, 4, 5, 6]  # indices des voitures proposées dans le menu
# statistiques sur 10 affichées dans le choix des personnages (provisoires, sans effet sur la physique)
CAR_STATS = [
    {"Vitesse": 9, "Accélération": 6, "Poids": 10, "Maniabilité": 3},
    {"Vitesse": 8, "Accélération": 5, "Poids": 9, "Maniabilité": 4},
    {"Vitesse": 7, "Accélération": 7, "Poids": 7, "Maniabilité": 6},
    {"Vitesse": 6, "Accélération": 8, "Poids": 5, "Maniabilité": 8},
    {"Vitesse": 8, "Accélération": 6, "Poids": 8, "Maniabilité": 5},
    {"Vitesse": 6, "Accélération": 8, "Poids": 4, "Maniabilité": 8},
    {"Vitesse": 9, "Accélération": 4, "Poids": 10, "Maniabilité": 3},
]
STAT_MAX = 10

# Touches par défaut de chaque joueur (action -> touches)
DEFAULT_KEYBINDS = [
    {
        "accelerate": [pygame.K_z, pygame.K_w],
        "decelerate": [pygame.K_s],
        "turn_left": [pygame.K_q, pygame.K_a],
        "turn_right": [pygame.K_d],
        "use_item": [pygame.K_SPACE],
        "klaxon": [pygame.K_LSHIFT],
        "respawn": [pygame.K_r],
    },
    {
        "accelerate": [pygame.K_UP],
        "decelerate": [pygame.K_DOWN],
        "turn_left": [pygame.K_LEFT],
        "turn_right": [pygame.K_RIGHT],
        "use_item": [pygame.K_RETURN],
        "klaxon": [pygame.K_RSHIFT],
        "respawn": [pygame.K_m],
    },
]

# -- PATH --
BASE_DIR = Path(__file__).parent
ASSETS_DIR = BASE_DIR / "assets"

# Dossiers spécifiques
PATH_ITEMS = ASSETS_DIR / "items"
PATH_TRACKS = ASSETS_DIR / "tracks"
PATH_BEST_TIMES = BASE_DIR / "tools" / "best_times.json"  # records du contre-la-montre
PATH_GHOSTS = BASE_DIR / "tools" / "ghosts"  # fantômes du contre-la-montre, un fichier JSON par circuit

# Sprites des items
SPRITE_ITEMBOX = PATH_ITEMS / "sprite_itembox.webp"
SPRITE_FAKEITEMBOX = PATH_ITEMS / "sprite_fake_itembox.webp"
SPRITE_BANANA = PATH_ITEMS / "sprite_banane.webp"
SPRITE_MUSHROOM = PATH_ITEMS / "sprite_mushroom.webp"
SPRITE_GREEN_SHELL = PATH_ITEMS / "sprite_green_shell.webp"
SPRITE_BLUE_SHELL = PATH_ITEMS / "sprite_blue_shell.webp"
SPRITE_STAR = PATH_ITEMS / "sprite_star.webp"
SPRITE_BOBOMB = PATH_ITEMS / "sprite_bobomb.webp"
SPRITE_BOOST_PAD = PATH_ITEMS / "sprite_boost_pad.webp"
SPRITE_OIL_SPILL = PATH_ITEMS / "sprite_oil_spill.webp"
SPRITE_JUMP_PAD = PATH_ITEMS / "sprite_jump_pad.png"
