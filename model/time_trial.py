from constants import FPS
from tools.best_times import load_best_times, save_best_times, load_ghost, save_ghost


class TimeTrial:
    """Chronomètre du contre-la-montre : temps de chaque tour, records du circuit et enregistrement du fantôme"""

    def __init__(self, track_id: str, car_index: int):
        """Prépare un essai sur le circuit donné, avec ses records déjà enregistrés"""
        self.track_id = track_id
        self.car_index = car_index  # voiture du joueur, que le fantôme reprendra
        self.recording: list[list[float]] = []  # pose du kart à chaque image : [x, y, angle, braquage, niveau, hauteur en l'air ou None]
        saved = load_best_times().get(track_id, {})
        self.best_lap: float | None = saved.get("best_lap")  # meilleur tour (s)
        self.best_total: float | None = saved.get("best_total")  # meilleur temps sur tous les tours (s)

        self.frames = 0  # images écoulées depuis le départ (la physique tourne à FPS fixe, donc c'est le temps de jeu)
        self.lap_start = 0  # image où le tour en cours a commencé
        self.lap_times: list[float] = []  # temps des tours terminés (s)
        self.new_best_lap = False
        self.new_best_total = False

    def tick(self) -> None:
        """Avance le chronomètre d'une image"""
        self.frames += 1

    def record(self, car) -> None:
        """Enregistre la pose du kart pour le fantôme (arrondie pour garder un fichier léger)"""
        self.recording.append(
            [round(car.x, 1), round(car.y, 1), round(car.angle, 1), round(car.steering_angle, 3), car.level,
             round(car.z, 2) if car.airborne else None]
        )

    def finish_lap(self) -> None:
        """Enregistre le temps du tour qui vient d'être terminé"""
        self.lap_times.append((self.frames - self.lap_start) / FPS)
        self.lap_start = self.frames

    def current_lap_time(self) -> float:
        """Temps écoulé dans le tour en cours (s)"""
        return (self.frames - self.lap_start) / FPS

    def total_time(self) -> float:
        """Temps écoulé depuis le départ (s)"""
        return self.frames / FPS

    def save_ghost(self) -> None:
        """Garde cette course comme fantôme du circuit s'il n'y en a pas encore ou si elle est plus rapide"""
        total = sum(self.lap_times)
        ghost = load_ghost(self.track_id)
        # On compare au temps du fantôme (pas à best_total) : un record sans fantôme doit quand même en créer un
        if ghost is None or total < ghost["total"]:
            save_ghost(self.track_id, {"car": self.car_index, "total": round(total, 3), "frames": self.recording})

    def save_records(self) -> None:
        """Compare l'essai aux records et enregistre ceux qui sont battus, ainsi que le fantôme"""
        self.save_ghost()
        lap = min(self.lap_times)
        total = sum(self.lap_times)
        self.new_best_lap = self.best_lap is None or lap < self.best_lap
        self.new_best_total = self.best_total is None or total < self.best_total
        if not (self.new_best_lap or self.new_best_total):
            return

        if self.new_best_lap:
            self.best_lap = round(lap, 3)
        if self.new_best_total:
            self.best_total = round(total, 3)

        # On relit le fichier pour garder les records des autres circuits
        records = load_best_times()
        records[self.track_id] = {"best_lap": self.best_lap, "best_total": self.best_total}
        save_best_times(records)
