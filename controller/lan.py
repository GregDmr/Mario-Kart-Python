"""Partie à deux en réseau local : l'hôte fait tourner la course, le joueur 2 lui envoie ses touches et dessine l'état reçu"""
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


def local_ip() -> str:
    """Adresse de cet ordinateur sur le réseau local, celle que le joueur 2 doit taper"""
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


class LanHost:
    """Hôte : attend le joueur 2, puis fait tourner la course et lui envoie son état à chaque image"""

    role = "host"
    disconnect_message = "Le joueur 2 s'est déconnecté"

    def __init__(self, controller):
        """Ouvre le port de la partie ; lève OSError s'il est déjà pris"""
        self.controller = controller
        self.model = controller.model
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.server.bind(("", c.LAN_PORT))
            self.server.listen(1)
        except OSError:
            self.server.close()
            raise
        self.server.setblocking(False)
        self.connection: Connection | None = None
        self.joined = False  # le joueur 2 s'est présenté (message hello)
        self.client_ready = False  # le joueur 2 a fini de charger le circuit : le décompte peut partir
        self.remote_inputs = {action: False for action in DRIVE_ACTIONS}  # touches maintenues du joueur 2
        self.closed = False
        # Les bruitages joués ici sont notés pour être rejoués chez le joueur 2
        self.audios = (self.model.audio_controller, controller.audio_handler)
        for audio in self.audios:
            audio.sound_log = []

    def update(self) -> None:
        """Accepte le joueur 2 ou lit ses messages"""
        if self.connection is None:
            try:
                sock, _ = self.server.accept()
            except BlockingIOError:
                return
            self.connection = Connection(sock)
        for message in self.connection.receive():
            self.handle(message)
            if self.connection is None:  # inconnu raccroché : ses autres messages sont ignorés
                return
        if self.connection.closed:
            if self.joined:
                self.closed = True
            else:  # partie pas encore rejointe : on attend quelqu'un d'autre
                self.connection = None

    def handle(self, message: dict) -> None:
        """Traite un message du joueur 2"""
        kind = message.get("type")
        if not self.joined:
            car = message.get("car")
            if kind == "hello" and message.get("game") == GAME_ID and car in c.SELECTABLE_CARS:
                self.joined = True
                self.server.close()  # un seul joueur 2
                self.model.chosen_cars[1] = car
                self.model.change_state(GameState.TRACK_SELECT)
            else:  # pas notre jeu : on raccroche et on attend quelqu'un d'autre
                self.connection.close()
                self.connection = None
            return

        if kind == "inputs":
            self.remote_inputs = {action: bool(message.get(action)) for action in DRIVE_ACTIONS}
        elif kind == "action" and message.get("action") in RACE_ACTIONS:
            if self.model.state == GameState.RACING:
                self.controller.do_action(1, message["action"])
        elif kind == "pause":  # Echap du joueur 2 : met en pause ou reprend
            if self.model.state == GameState.RACING:
                self.model.change_state(GameState.PAUSE)
            elif self.model.state == GameState.PAUSE:
                self.model.change_state(GameState.RACING)
        elif kind == "ready" and not self.client_ready:
            self.client_ready = True
            self.model.start_countdown()  # les deux machines ont chargé : le 3-2-1 part en même temps

    def start_race(self) -> None:
        """Envoie le circuit et les personnages au joueur 2, charge la course et attend qu'il soit prêt"""
        self.client_ready = False
        self.connection.send({
            "type": "start",
            "track": os.path.basename(self.model.pending_track),
            "cars": self.model.chosen_cars[:2],
        })
        self.model.load_circuit(self.model.pending_track)
        self.model.change_state(GameState.RACING)
        self.model.countdown = c.COUNTDOWN_DURATION  # « 3 » affiché, figé et sans son, jusqu'au message ready

    def send_state(self) -> None:
        """Envoie l'état de la course et les bruitages de cette image"""
        sounds = []
        for audio in self.audios:
            sounds += audio.sound_log
            audio.sound_log.clear()
        if self.client_ready and self.model.state in RACE_STATES and not self.closed:
            snapshot = build_snapshot(self.model)
            snapshot["sounds"] = sounds
            self.connection.send(snapshot)

    def close(self) -> None:
        """Ferme la partie"""
        for audio in self.audios:
            audio.sound_log = None
        if self.connection is not None:
            self.connection.close()
        if not self.joined:
            self.server.close()
        self.closed = True


class LanClient:
    """Joueur 2 : envoie ses touches à l'hôte et dessine l'état de la course qu'il reçoit"""

    role = "client"
    disconnect_message = "L'hôte a quitté la partie"

    def __init__(self, controller, address: str):
        """Se connecte à l'hôte et se présente avec son personnage ; lève OSError si personne ne répond"""
        self.controller = controller
        self.model = controller.model
        sock = socket.create_connection((address, c.LAN_PORT), timeout=CONNECT_TIMEOUT)
        self.connection = Connection(sock)
        self.connection.send({"type": "hello", "game": GAME_ID, "car": self.model.chosen_cars[1]})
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
        valid_cars = isinstance(cars, list) and len(cars) == 2 and all(car in c.SELECTABLE_CARS for car in cars)
        if not track.endswith(".json") or not os.path.exists(track) or not valid_cars:
            self.connection.close()
            return
        self.model.chosen_cars[:2] = cars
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
