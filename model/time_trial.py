from constants import FPS
from tools.best_times import load_best_times, save_best_times


class TimeTrial:
    """Chronomètre du contre-la-montre : temps de chaque tour, et records du circuit"""

    def __init__(self, track_id: str):
        """Prépare un essai sur le circuit donné, avec ses records déjà enregistrés"""
        self.track_id = track_id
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

    def save_records(self) -> None:
        """Compare l'essai aux records et enregistre ceux qui sont battus"""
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
