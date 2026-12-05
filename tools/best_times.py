import json
import os

from constants import PATH_BEST_TIMES, PATH_GHOSTS


def load_best_times() -> dict:
    """Lit le fichier des records, {} s'il n'existe pas encore ou s'il est illisible"""
    if not os.path.exists(PATH_BEST_TIMES):
        return {}
    try:
        with open(PATH_BEST_TIMES, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def save_best_times(records: dict) -> None:
    """Écrit les records dans le fichier JSON"""
    with open(PATH_BEST_TIMES, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)


def load_ghost(track_id: str) -> dict | None:
    """Lit le fantôme du circuit ({"car", "total", "frames"}), None s'il n'existe pas encore ou s'il est illisible"""
    path = PATH_GHOSTS / f"{track_id}.json"
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def save_ghost(track_id: str, ghost: dict) -> None:
    """Écrit le fantôme du circuit, sans indentation pour garder un fichier compact"""
    os.makedirs(PATH_GHOSTS, exist_ok=True)
    with open(PATH_GHOSTS / f"{track_id}.json", "w", encoding="utf-8") as f:
        json.dump(ghost, f)


def format_time(seconds: float | None) -> str:
    """Temps en secondes -> 'm:ss.cc', ou '--:--.--' s'il n'y a pas encore de temps"""
    if seconds is None:
        return "--:--.--"
    hundredths = int(round(seconds * 100))
    minutes = hundredths // 6000
    secs = (hundredths // 100) % 60
    return f"{minutes}:{secs:02d}.{hundredths % 100:02d}"
