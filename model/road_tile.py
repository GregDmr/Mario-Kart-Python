class RoadTile:
    """ Représentation d'une tuile individuelle """
    def __init__(self, col: int, row: int, road_type : int =0):
        """ Initialisation de la tuile"""
        self.col = col # Indice de la colonne
        self.row = row # Indice de la ligne 
        self.road_type = road_type
