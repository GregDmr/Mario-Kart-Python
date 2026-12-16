import math
import pygame
import constants as c


class Camera:
    """Caméra de la course : centre de la vue dans le monde et zoom, recalculés à chaque image d'après les karts suivis"""

    def __init__(self, width: int = c.WINDOW_WIDTH, height: int = c.WINDOW_HEIGHT, player: int | None = None, max_zoom: float = c.CAMERA_MAX_ZOOM):
        """Place la vue au milieu d'un monde de la taille de la fenêtre, sans zoom ; width et height : taille de la vue à l'écran"""
        self.width = width  # taille de la vue à l'écran (px) : la fenêtre, ou une moitié en écran partagé
        self.height = height
        self.player = player  # index du joueur suivi ; None : celui de cette machine en réseau, sinon tous les karts
        self.max_zoom = max_zoom  # zoom le plus fort
        self.x = c.WINDOW_WIDTH / 2  # centre de la vue (px monde)
        self.y = c.WINDOW_HEIGHT / 2
        self.zoom = 1.0  # px écran par px monde
        self.circuit = None  # circuit cadré à la dernière image
        self.last_position = None  # position du kart suivi à l'image précédente, pour estimer sa vitesse
        self.speed_x = 0.0  # vitesse lissée du kart suivi (px monde par image)
        self.speed_y = 0.0

    def update(self, model) -> None:
        """Vise les karts suivis : placement immédiat sur un nouveau circuit, lissé ensuite"""
        if model.circuit is None or not model.players:
            return
        new_circuit = model.circuit is not self.circuit
        if new_circuit:
            self.circuit = model.circuit
            self.last_position = None
            self.speed_x = self.speed_y = 0.0
        elif model.state != c.GameState.RACING:  # course figée (pause, écran de fin) : la vue aussi
            return

        target_x, target_y, target_zoom = self.target(model)
        smoothing = 1 if new_circuit else c.CAMERA_SMOOTHING
        self.x += (target_x - self.x) * smoothing
        self.y += (target_y - self.y) * smoothing
        self.zoom += (target_zoom - self.zoom) * smoothing
        if abs(target_zoom - self.zoom) < 0.002:  # zoom stable : la texture se dessine sans redimensionnement
            self.zoom = target_zoom

        # La vue ne sort jamais du monde
        half_width = self.width / (2 * self.zoom)
        half_height = self.height / (2 * self.zoom)
        self.x = max(half_width, min(self.x, model.circuit.pixel_width() - half_width))
        self.y = max(half_height, min(self.y, model.circuit.pixel_height() - half_height))

    def target(self, model) -> tuple[float, float, float]:
        """Centre et zoom qui cadrent les karts suivis : celui de la vue ou de cette machine en réseau, sinon tous"""
        followed = model.players
        index = self.player if self.player is not None else model.local_player
        if index is not None and index < len(model.players):
            followed = [model.players[index]]

        # Rectangle englobant les karts suivis, agrandi de la marge
        xs = [player.car.x for player in followed]
        ys = [player.car.y for player in followed]
        width = max(xs) - min(xs) + 2 * c.CAMERA_MARGIN
        height = max(ys) - min(ys) + 2 * c.CAMERA_MARGIN
        x = (min(xs) + max(xs)) / 2
        y = (min(ys) + max(ys)) / 2

        # Zoom le plus fort qui montre ce rectangle, sans dézoomer plus loin que le monde entier
        min_zoom = max(self.width / model.circuit.pixel_width(), self.height / model.circuit.pixel_height())
        max_zoom = max(self.max_zoom, min_zoom)
        zoom = max(min_zoom, min(self.width / width, self.height / height, max_zoom))

        if len(followed) == 1:  # un seul kart : recul avec la vitesse et regard vers l'avant
            self.track_speed(x, y)
            speed = math.hypot(self.speed_x, self.speed_y) * c.FPS  # px/s
            zoom = max(min_zoom, zoom * (1 - c.CAMERA_SPEED_ZOOM * min(speed / c.CAMERA_SPEED_REF, 1)))
            x += self.speed_x * c.FPS * c.CAMERA_LOOKAHEAD
            y += self.speed_y * c.FPS * c.CAMERA_LOOKAHEAD
        return x, y, zoom

    def track_speed(self, x: float, y: float) -> None:
        """Estime la vitesse du kart suivi d'après son déplacement depuis l'image précédente (valable aussi pour un client réseau)"""
        if self.last_position is not None:
            dx = x - self.last_position[0]
            dy = y - self.last_position[1]
            if math.hypot(dx, dy) > c.CAMERA_SPEED_REF / c.FPS * 3:  # téléportation (réapparition, nouvelle course)
                dx = dy = 0.0
            self.speed_x += (dx - self.speed_x) * c.CAMERA_SMOOTHING
            self.speed_y += (dy - self.speed_y) * c.CAMERA_SMOOTHING
        self.last_position = (x, y)

    def to_screen(self, x: float, y: float) -> tuple[int, int]:
        """Position à l'écran du point (x, y) du monde"""
        return (
            round((x - self.x) * self.zoom + self.width / 2),
            round((y - self.y) * self.zoom + self.height / 2),
        )

    def view_rect(self) -> pygame.Rect:
        """Zone du monde visible à l'écran, arrondie vers l'extérieur"""
        width = self.width / self.zoom
        height = self.height / self.zoom
        return pygame.Rect(
            math.floor(self.x - width / 2),
            math.floor(self.y - height / 2),
            math.ceil(width) + 1,
            math.ceil(height) + 1,
        )
