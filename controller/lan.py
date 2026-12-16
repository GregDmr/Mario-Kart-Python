"""Partie de 2 à 4 joueurs en réseau local : l'hôte fait tourner la course, les autres lui envoient leurs touches et dessinent l'état reçu"""
import json
import os
import socket

import constants as c
from constants import GameState
from model.snapshot import build_snapshot, apply_snapshot, RACE_STATES

GAME_ID = "mafia-kart-vi"  # vérifié à la connexion, pour refuser tout autre programme qui se connecterait au port
CONNECT_TIMEOUT = 3  # s, attente maximale de l'hôte quand on le rejoint
MAX_OUTBOX = 2_000_000  # octets en attente d'envoi au-delà desquels on considère l'autre machine perdue
DRIVE_ACTIONS = ("accelerate", "decelerate", "turn_left", "turn_right")  # touches maintenues, envoyées à chaque image
RACE_ACTIONS = ("use_item", "klaxon", "respawn")  # touches ponctuelles, envoyées à l'appui
NO_INPUTS = {action: False for action in DRIVE_ACTIONS}  # aucune touche maintenue


def local_ip() -> str:
    """Adresse de cet ordinateur sur le réseau local, celle que les autres joueurs doivent taper"""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # En UDP, connect n'envoie rien : il choisit seulement l'interface réseau qui servirait
        probe.connect(("10.255.255.255", 1))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


class Connection:
    """Échange de messages JSON (un par ligne) sur une socket TCP non bloquante, relevée à chaque image"""

    def __init__(self, sock: socket.socket):
        """Prend en charge la socket déjà connectée"""
        sock.setblocking(False)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # envoi immédiat des petits messages
        self.sock = sock
        self.inbox = b""  # octets reçus dont la ligne n'est pas encore complète
        self.outbox = b""  # octets pas encore acceptés par le système
        self.closed = False

    def send(self, message: dict) -> None:
        """Ajoute le message à la file d'envoi et envoie ce qui peut l'être"""
        self.outbox += (json.dumps(message, separators=(",", ":")) + "\n").encode()
        if len(self.outbox) > MAX_OUTBOX:
            self.closed = True
        self.flush()

    def flush(self) -> None:
        """Envoie la file sans bloquer ; le reste partira à l'image suivante"""
        while self.outbox and not self.closed:
            try:
                sent = self.sock.send(self.outbox)
            except BlockingIOError:
                return
            except OSError:
                self.closed = True
                return
            self.outbox = self.outbox[sent:]

    def receive(self) -> list[dict]:
        """Messages complets arrivés depuis le dernier appel"""
        self.flush()
        while not self.closed:
            try:
                data = self.sock.recv(65536)
            except BlockingIOError:
                break
            except OSError:
                self.closed = True
                break
            if not data:  # l'autre machine a fermé la connexion
                self.closed = True
                break
            self.inbox += data
        *lines, self.inbox = self.inbox.split(b"\n")
        messages = []
        for line in lines:
            try:
                message = json.loads(line)
            except ValueError:  # ligne illisible : ignorée
                continue
            if isinstance(message, dict):
                messages.append(message)
        return messages

    def close(self) -> None:
        """Ferme la connexion ; l'autre machine le verra à sa prochaine lecture"""
        self.closed = True
        self.sock.close()


class RemotePlayer:
    """Joueur d'une autre machine, vu par l'hôte : sa connexion, son personnage et ses touches"""

    def __init__(self, connection: Connection, car: int):
        """Retient la connexion du joueur et le personnage qu'il a choisi"""
        self.connection = connection
        self.car = car
        self.ready = False  # a fini de charger le circuit
        self.inputs = dict(NO_INPUTS)  # touches maintenues


class LanHost:
    """Hôte : accueille de 1 à 3 autres joueurs, puis fait tourner la course et leur envoie son état à chaque image"""

    role = "host"
    disconnect_message = "Les autres joueurs se sont déconnectés"

    def __init__(self, controller):
        """Ouvre le port de la partie ; lève OSError s'il est déjà pris"""
        self.controller = controller
        self.model = controller.model
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.server.bind(("", c.LAN_PORT))
            self.server.listen(c.LAN_MAX_PLAYERS)
        except OSError:
            self.server.close()
            raise
        self.server.setblocking(False)
        self.open = True  # le salon accepte des joueurs, jusqu'à ce que l'hôte lance la partie
        self.pending: list[Connection] = []  # machines connectées qui ne se sont pas encore présentées (message hello)
        self.guests: list[RemotePlayer] = []  # autres joueurs dans l'ordre d'arrivée : joueurs 2, 3 et 4
        self.clients_ready = False  # tous les joueurs ont fini de charger le circuit : le décompte peut partir
        self.closed = False
        # Les bruitages joués ici sont notés pour être rejoués chez les autres joueurs
        self.audios = (self.model.audio_controller, controller.audio_handler)
        for audio in self.audios:
            audio.sound_log = []

    def update(self) -> None:
        """Accueille les joueurs tant que le salon est ouvert, puis lit les messages de chacun"""
        if self.open:
            if self.model.state == GameState.LAN_HOST:
                self.accept()
            else:  # l'hôte a lancé la partie : plus personne ne peut la rejoindre
                self.lock()
        for guest in self.guests:
            for message in guest.connection.receive():
                self.handle(guest, message)
        self.remove_gone()

    def accept(self) -> None:
        """Prend les machines qui se connectent, et fait entrer dans le salon celles qui se présentent"""
        while True:
            try:
                sock, _ = self.server.accept()
            except BlockingIOError:
                break
            self.pending.append(Connection(sock))
        for connection in list(self.pending):
            messages = connection.receive()
            if messages:
                self.welcome(connection, messages[0])
        self.pending = [connection for connection in self.pending if not connection.closed]

    def welcome(self, connection: Connection, message: dict) -> None:
        """Premier message d'une machine : elle devient un joueur si c'est bien notre jeu et qu'il reste une place"""
        self.pending.remove(connection)
        car = message.get("car")
        if message.get("type") != "hello" or message.get("game") != GAME_ID or car not in c.SELECTABLE_CARS:
            connection.close()  # pas notre jeu : on raccroche
        elif len(self.guests) >= c.LAN_MAX_PLAYERS - 1:
            connection.send({"type": "full"})
            connection.close()
        else:
            self.guests.append(RemotePlayer(connection, car))
            self.send_lobby()

    def send_lobby(self) -> None:
        """Met à jour le salon de l'hôte et annonce à chaque joueur son numéro et le nombre de joueurs connectés"""
        count = len(self.guests) + 1
        self.model.menus[GameState.LAN_HOST].set_players(count)
        for index, guest in enumerate(self.guests, start=1):
            guest.connection.send({"type": "lobby", "index": index, "players": count})

    def lock(self) -> None:
        """Ferme le salon : le port n'écoute plus et les machines qui ne se sont pas présentées sont raccrochées"""
        self.open = False
        self.server.close()
        for connection in self.pending:
            connection.close()
        self.pending = []

    def remove_gone(self) -> None:
        """Joueurs déconnectés : en course leur kart reste immobile sur la piste, sinon ils sont retirés de la partie"""
        if self.model.state in RACE_STATES:
            for guest in self.guests:
                if guest.connection.closed:
                    guest.inputs = dict(NO_INPUTS)
                    guest.ready = True  # on ne l'attend pas pour le départ
            self.check_ready()
        else:
            count = len(self.guests)
            self.guests = [guest for guest in self.guests if not guest.connection.closed]
            if self.open and len(self.guests) != count:
                self.send_lobby()
        # Partie lancée et plus personne en face : elle s'arrête
        if not self.open and all(guest.connection.closed for guest in self.guests):
            self.closed = True

    def handle(self, guest: RemotePlayer, message: dict) -> None:
        """Traite un message d'un autre joueur"""
        kind = message.get("type")
        if kind == "inputs":
            guest.inputs = {action: bool(message.get(action)) for action in DRIVE_ACTIONS}
        elif kind == "action" and message.get("action") in RACE_ACTIONS:
            if self.model.state == GameState.RACING:
                self.controller.do_action(self.guests.index(guest) + 1, message["action"])
        elif kind == "pause":  # Echap d'un autre joueur : met en pause ou reprend
            if self.model.state == GameState.RACING:
                self.model.change_state(GameState.PAUSE)
            elif self.model.state == GameState.PAUSE:
                self.model.change_state(GameState.RACING)
        elif kind == "ready":
            guest.ready = True
            self.check_ready()

    def check_ready(self) -> None:
        """Lance le décompte quand toutes les machines ont chargé le circuit : le 3-2-1 part en même temps partout"""
        if not self.clients_ready and all(guest.ready for guest in self.guests):
            self.clients_ready = True
            self.model.start_countdown()

    def remote_inputs(self) -> list[dict]:
        """Touches maintenues des autres joueurs, dans l'ordre des joueurs 2, 3 et 4"""
        return [guest.inputs for guest in self.guests]

    def start_race(self) -> None:
        """Envoie le circuit et les personnages aux autres joueurs, charge la course et attend qu'ils soient prêts"""
        self.clients_ready = False
        cars = [self.model.chosen_cars[0]] + [guest.car for guest in self.guests]
        self.model.chosen_cars[:len(cars)] = cars
        self.model.player_count = len(cars)
        self.model.local_player = 0
        for index, guest in enumerate(self.guests, start=1):
            guest.ready = False
            guest.inputs = dict(NO_INPUTS)
            guest.connection.send({
                "type": "start",
                "track": os.path.basename(self.model.pending_track),
                "cars": cars,
                "index": index,  # numéro du joueur de cette machine, suivi par sa caméra
            })
        self.model.load_circuit(self.model.pending_track)
        self.model.change_state(GameState.RACING)
        self.model.countdown = c.COUNTDOWN_DURATION  # « 3 » affiché, figé et sans son, jusqu'aux messages ready

    def send_state(self) -> None:
        """Envoie l'état de la course et les bruitages de cette image aux joueurs encore connectés"""
        sounds = []
        for audio in self.audios:
            sounds += audio.sound_log
            audio.sound_log.clear()
        if self.clients_ready and self.model.state in RACE_STATES and not self.closed:
            snapshot = build_snapshot(self.model)
            snapshot["sounds"] = sounds
            for guest in self.guests:
                if not guest.connection.closed:
                    guest.connection.send(snapshot)

    def close(self) -> None:
        """Ferme la partie"""
        for audio in self.audios:
            audio.sound_log = None
        for guest in self.guests:
            guest.connection.close()
        if self.open:
            self.lock()
        self.closed = True


class LanClient:
    """Joueur qui rejoint la partie : envoie ses touches à l'hôte et dessine l'état de la course qu'il reçoit"""

    role = "client"

    def __init__(self, controller, address: str):
        """Se connecte à l'hôte et se présente avec son personnage ; lève OSError si personne ne répond"""
        self.controller = controller
        self.model = controller.model
        sock = socket.create_connection((address, c.LAN_PORT), timeout=CONNECT_TIMEOUT)
        self.connection = Connection(sock)
        self.connection.send({"type": "hello", "game": GAME_ID, "car": self.model.chosen_cars[1]})
        self.disconnect_message = "L'hôte a quitté la partie"
        self.racing = False  # le circuit est chargé : on peut appliquer l'état reçu
        self.closed = False

    def update(self) -> None:
        """Applique les messages de l'hôte, puis lui envoie les touches maintenues"""
        for message in self.connection.receive():
            kind = message.get("type")
            try:
                if kind == "start":
                    self.start_race(message)
                elif kind == "state" and self.racing:
                    apply_snapshot(self.model, message)
                    for sound in message.get("sounds", []):
                        self.controller.audio_handler.play_sound(str(sound))
                elif kind == "lobby":  # numéro donné par l'hôte et nombre de joueurs dans son salon
                    self.model.menus[GameState.LAN_WAIT].message = (
                        f"Connecté : vous êtes le joueur {int(message['index']) + 1} sur {int(message['players'])}\n"
                        "En attente du départ donné par l'hôte..."
                    )
                elif kind == "full":
                    self.disconnect_message = f"La partie est complète ({c.LAN_MAX_PLAYERS} joueurs)"
            except (KeyError, TypeError, ValueError):  # message mal formé : ignoré
                continue
        if self.model.state == GameState.RACING:
            inputs = self.controller.local_inputs()
            self.connection.send({"type": "inputs", **{action: inputs[action] for action in DRIVE_ACTIONS}})
        self.closed = self.connection.closed

    def start_race(self, message: dict) -> None:
        """Charge le circuit et les personnages choisis par l'hôte, puis le prévient qu'on est prêt"""
        track = os.path.join(c.PATH_TRACKS, os.path.basename(str(message["track"])))
        cars = message["cars"]
        valid_cars = (
            isinstance(cars, list)
            and 2 <= len(cars) <= c.LAN_MAX_PLAYERS
            and all(car in c.SELECTABLE_CARS for car in cars)
        )
        index = message["index"]
        valid_index = isinstance(index, int) and valid_cars and 1 <= index < len(cars)
        if not track.endswith(".json") or not os.path.exists(track) or not valid_index:
            self.connection.close()
            return
        self.model.chosen_cars[:len(cars)] = cars
        self.model.player_count = len(cars)
        self.model.local_player = index
        self.model.time_trial_mode = False
        self.model.pending_track = track
        self.model.change_state(GameState.LOADING)
        self.controller.render()  # écran de chargement affiché avant de charger, comme chez l'hôte
        self.model.load_circuit(track)
        self.model.change_state(GameState.RACING)
        self.model.countdown = c.COUNTDOWN_DURATION  # en attendant le premier état de l'hôte
        self.racing = True
        self.connection.send({"type": "ready"})

    def send(self, message: dict) -> None:
        """Envoie une touche ponctuelle (objet, klaxon, respawn, pause) à l'hôte"""
        self.connection.send(message)

    def close(self) -> None:
        """Quitte la partie"""
        self.connection.close()
        self.closed = True
