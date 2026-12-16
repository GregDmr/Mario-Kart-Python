"""État de la course en réseau local : l'hôte le construit à chaque image, le client le recopie dans son modèle pour le dessiner"""
import pygame

from constants import GameState
from model.item import Item, Banana, FakeItemBox, GreenShell, BlueShell, Bobomb, Mushroom, Star
from model.tire_mark import TireMark

RACE_STATES = (GameState.RACING, GameState.PAUSE, GameState.RESULTS)  # écrans où la course est affichée

# Objets qu'un joueur peut porter ou poser sur la piste : nom envoyé -> classe.
# Liste fermée : le client ne crée jamais autre chose à partir d'un nom reçu du réseau
ITEM_CLASSES = {cls.__name__: cls for cls in (Banana, FakeItemBox, GreenShell, BlueShell, Bobomb, Mushroom, Star)}
_item_examples: dict[str, Item] = {}  # un exemplaire de chaque objet, pour son icône et son image, chargées une seule fois


def item_example(kind) -> Item | None:
    """Exemplaire de l'objet nommé (pour le dessiner), None si le nom est inconnu"""
    if kind not in ITEM_CLASSES:
        return None
    if kind not in _item_examples:
        _item_examples[kind] = ITEM_CLASSES[kind]()
    return _item_examples[kind]


class DroppedItem:
    """Objet posé ou lancé sur la piste, vu par le client : seulement une image à dessiner"""

    def __init__(self, image: pygame.Surface, x: int, y: int, level: int = 0):
        """Place l'image centrée en (x, y), au niveau donné du circuit"""
        self.image = image
        self.level = level
        self.rect = image.get_rect(center=(x, y))

    def draw(self, surface: pygame.Surface) -> None:
        """Même interface que Item.draw, appelée par la vue"""
        surface.blit(self.image, self.rect)


def build_snapshot(model) -> dict:
    """État de la course vu par l'hôte, à envoyer au client"""
    # Cubes, boosts et flaques du circuit : toujours en tête de model.items et jamais retirés, seul leur état change
    static = len(model.circuit.items)
    return {
        "type": "state",
        "state": model.state,
        "countdown": model.countdown,
        "pause_selected": model.menus[GameState.PAUSE].selected,
        "title": model.menus[GameState.RESULTS].title,
        "players": [player_state(player, model.state == GameState.RACING) for player in model.players],
        "boxes": [item.is_active for item in model.items[:static]],
        "drops": [[type(item).__name__, *item.rect.center, item.level] for item in model.items[static:]],
    }


def player_state(player, racing: bool) -> dict:
    """Position du kart, tours, retour au point de passage, objet porté et traces de pneus apparues à cette image"""
    car = player.car
    marks = []
    if racing:
        # La vue de l'hôte use les traces d'une image à chaque affichage : une trace encore intacte vient d'apparaître
        for mark in car.tire_mark_list:
            if mark.lifespan == mark.lifespan_init:
                color = mark.sprite.get_at((0, 0))
                marks.append([*mark.rect.center, mark.lifespan_init, color.r, color.g, color.b, mark.level])
    return {
        "x": round(car.x, 2),
        "y": round(car.y, 2),
        "angle": round(car.angle, 2),
        "steer": round(car.steering_angle, 3),
        "level": car.level,
        "z": round(car.z, 2) if car.airborne else None,  # hauteur pendant un saut
        "laps": player.laps,
        "respawn": player.respawn_timer,
        "item": type(player.item).__name__ if player.item is not None else None,
        "marks": marks,
    }


def apply_snapshot(model, snapshot: dict) -> None:
    """Recopie l'état reçu de l'hôte dans le modèle du client, qui ne calcule rien lui-même"""
    if snapshot["state"] in RACE_STATES:
        model.state = snapshot["state"]
    model.countdown = snapshot["countdown"]
    model.menus[GameState.PAUSE].selected = snapshot["pause_selected"]
    model.menus[GameState.RESULTS].title = snapshot["title"]

    for player, data in zip(model.players, snapshot["players"]):
        car = player.car
        car.x, car.y, car.angle, car.steering_angle = data["x"], data["y"], data["angle"], data["steer"]
        car.level = data["level"]
        car.airborne = data["z"] is not None
        car.z = data["z"] or 0.0
        player.laps = data["laps"]
        player.respawn_timer = data["respawn"]
        player.item = item_example(data["item"])
        # Le client ne fait pas tourner la physique : il retire lui-même les traces effacées et ajoute les nouvelles
        car.tire_mark_list = [mark for mark in car.tire_mark_list if mark.lifespan > 0]
        car.tire_mark_list += [TireMark(*mark) for mark in data["marks"]]

    for item, active in zip(model.circuit.items, snapshot["boxes"]):
        item.is_active = active
    drops = []
    for kind, x, y, level in snapshot["drops"]:
        example = item_example(kind)
        if example is not None:
            drops.append(DroppedItem(example.image, x, y, level))
    model.items = model.circuit.items + drops
