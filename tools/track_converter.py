"""Conversion d'une image de circuit en matrice d'ID de tuiles.

La matrice est générée à chaque lancement du jeu, à partir de l'image choisie.
"""
import numpy as np
import pygame
from constants import TILE_SIZE

references = [(48, 48, 48), (0, 255, 0), (127, 51, 0), (0,255,255), (255,0,0), (255,216,0), (128,0,255)]      #route, herbe, mur, glace, vibreur, sable, vide
WALL_MAX_ERROR = 100 # erreur max (somme des carrés) pour qu'une tuile soit classée mur
ROWS_PER_BLOCK = 256 # lignes de tuiles traitées à la fois, pour borner la mémoire sur les grands circuits
NO_TILE = 255 # identifiant réservé : pas de tuile à cet endroit (niveau supérieur, hors des tabliers des ponts)

def convert_track(chosen_track_path : str, cols : int, rows : int) -> np.ndarray:
    """Convertit une image de circuit en matrice d'ID de tuiles.

    L'image est redimensionnée à la taille du monde (cols * TILE_SIZE par
    rows * TILE_SIZE). Pour chaque tuile, la couleur moyenne (r, g, b)
    est comparée aux couleurs de référence par somme des erreurs au carré, et
    l'ID de la référence la plus proche est retenu.

    Args:
        chosen_track_path: chemin de l'image du circuit (PNG 24 ou 32 bits).
        cols: nombre de colonnes de tuiles du monde.
        rows: nombre de lignes de tuiles du monde.

    Returns:
        Tableau numpy de rows lignes et cols colonnes, accessible par
        matrix[row][col]. IDs : 0 = route, 1 = herbe, 2 = mur, 3 = glace,
        4 = vibreur, 5 = sable, 6 = vide.
    """
    image = pygame.image.load(chosen_track_path) #doit etre 24 bits ou plus
    resized = pygame.transform.smoothscale(image, (cols * TILE_SIZE, rows * TILE_SIZE))
    pixels = pygame.surfarray.array3d(resized).swapaxes(0, 1)  # surfarray range en [x][y] : on repasse en [ligne][colonne]

    matrix = np.zeros((rows, cols), dtype=np.uint8)
    nb_pixels = TILE_SIZE * TILE_SIZE
    for first_row in range(0, rows, ROWS_PER_BLOCK):
        block = pixels[first_row * TILE_SIZE : (first_row + ROWS_PER_BLOCK) * TILE_SIZE].astype(np.int32)
        block_rows = block.shape[0] // TILE_SIZE
        # moyenne r, g, b de chaque tuile
        if TILE_SIZE > 1:
            block = block.reshape(block_rows, TILE_SIZE, cols, TILE_SIZE, 3).sum(axis=(1, 3)) // nb_pixels
        average_color = [np.ascontiguousarray(block[:, :, channel]) for channel in range(3)]
        # référence la plus proche de la moyenne (erreur au carré)
        best_match_id = matrix[first_row : first_row + block_rows]
        best_error = np.full((block_rows, cols), 999999999, dtype=np.int32)
        for i in range(len(references)) :
            r,g,b = references[i]
            error_red = (average_color[0] - r)**2
            error_green = (average_color[1] - g)**2
            error_blue = (average_color[2] - b)**2
            error_tot = error_blue + error_green + error_red
            closer = error_tot < best_error
            if i == 2:
                closer &= error_tot <= WALL_MAX_ERROR # un mélange de couleurs (bord de vibreur, sable...) ne doit pas devenir un mur
            np.copyto(best_match_id, i, where=closer)
            np.copyto(best_error, error_tot, where=closer)
    return matrix


def convert_upper_track(chosen_track_path : str, cols : int, rows : int) -> np.ndarray:
    """Convertit l'image du niveau supérieur (tabliers des ponts) en matrice d'ID de tuiles.

    Même conversion que convert_track, mais les pixels qui ne sont pas opaques
    donnent NO_TILE : il n'y a pas de tablier à cet endroit.
    """
    matrix = convert_track(chosen_track_path, cols, rows)
    image = pygame.image.load(chosen_track_path)
    resized = pygame.transform.smoothscale(image, (cols * TILE_SIZE, rows * TILE_SIZE))
    alpha = pygame.surfarray.array_alpha(resized).swapaxes(0, 1)
    if TILE_SIZE > 1:
        alpha = alpha.reshape(rows, TILE_SIZE, cols, TILE_SIZE).mean(axis=(1, 3))
    matrix[alpha < 255] = NO_TILE  # bord adouci par le redimensionnement : couleur mélangée, donc ignoré
    return matrix
