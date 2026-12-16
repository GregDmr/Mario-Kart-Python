import math
import constants as c
from constants import PIXEL_PER_METER as ppm
from tools.degree_trig import sind, cosd
from model.tire_mark import TireMark

class Tire :
    """Pneu : charge verticale, glissement et forces transmises au sol (formule de Pacejka)"""

    def __init__(self, car, offset_width : float, offset_length: float, drived :bool):
        """Crée le pneu à sa position sur la voiture (décalages en m), moteur ou non"""
        self.car = car
        self.offset_width = offset_width
        self.offset_length = offset_length
        self.drived = drived
        self.tire_radius = car.tire_radius
        #charge au repos : part du poids opposée à l'essieu du pneu, partagée entre les 2 pneus de l'essieu
        self.Fz = car.mass * c.GRAVITY * (car.wheelbase - abs(offset_length)) / (2 * car.wheelbase)
        self.Fz_static = self.Fz #charge nominale, ne change jamais
        self.rot_speed_tire = 0.0
        self.rot_speed_car = 0.0
        self.inertia = car.wheel_inertia
        self.def_x = 0.0 #déformation du patch de contact (m), gardée d'une frame à l'autre
        self.def_y = 0.0
        self.last_mark_gen = (0,0)
        
    def compute_forces(self):
        """Calcule les forces du pneu sur le sol et renvoie (Fx, Fy, trace de pneu, résistance au roulement)"""

        tile = self.get_tile()
        if tile is not None:
            friction_coef = c.FRICTION_COEFFS[tile.road_type]
            rolling_res = c.ROLLING_RESISTANCE[tile.road_type]
        else :
            friction_coef = c.FRICTION_COEFFS[1]
            rolling_res = c.ROLLING_RESISTANCE[1]
        self.compute_Fz()

        self.contact_point_vel() 

        sx,sy,s_combined = self.compute_slips()
        tire_mark = self.generate_mark(s_combined,10,10,10)
        
        Fx = self.magic_tire_formulaLONGI(friction_coef, self.Fz, sx, sy, s_combined)
        Fy = self.magic_tire_formulaLATE(friction_coef, self.Fz, sx, sy, s_combined)
        self.compute_rot_speed_tire(Fx)
                        
        
        
        return (Fx,Fy, tire_mark, rolling_res)


    def generate_mark(self,current_slip,r,g,b):
        """Renvoie une trace de pneu si le pneu glisse assez et a avancé depuis la dernière, sinon None"""
        
        pos_x = self.car.x + ppm*self.offset_width*cosd(self.car.angle) + ppm*self.offset_length*sind(self.car.angle)
        pos_y = self.car.y - ppm*self.offset_width*sind(self.car.angle) + ppm*self.offset_length*cosd(self.car.angle)
        dist_to_last = math.sqrt((self.last_mark_gen[0]-pos_x)**2 + (self.last_mark_gen[1] - pos_y)**2)
        if dist_to_last>=2 and current_slip> 0.15:
            self.last_mark_gen = (pos_x,pos_y)
            return TireMark(pos_x,pos_y,400,r,g,b,self.car.level)
        else:
            return None
            
        

    def get_tile(self):
        """Retourne un objet RoadTile pour le pneu contenant les attributs nécéssaires"""

        pos_x = self.car.x + ppm*self.offset_width*cosd(self.car.angle) + ppm*self.offset_length*sind(self.car.angle)
        pos_y = self.car.y - ppm*self.offset_width*sind(self.car.angle) + ppm*self.offset_length*cosd(self.car.angle)
        current_tile = self.car.circuit.get_tile_at_pixel(pos_x,pos_y,self.car.level) #objet RoadTile
        return current_tile

    def compute_rot_speed_tire(self,Fx):
        """Met à jour la vitesse de rotation de la roue selon le couple moteur, le frein et la force du sol"""
        dt = 1/c.FPS
        torque = 0 #couple moteur appliqué à ce pneu
        brake_torque = 0 #couple de freinage, toujours positif
        if self.car.desired_torque>0 and self.drived and self.car.vx>=0: #accélération marche avant
            engine_factor = self.car.engine_behavior(self.rot_speed_tire)
            torque = self.car.desired_torque * self.car.final_drive/2 * engine_factor
        elif self.car.desired_torque>0 and self.car.vx<0: #freinage en marche arrière
            brake_torque = abs(self.car.desired_torque) * self.car.final_drive/4 #sur les 4 pneus, mais valeurs de braking torque arbitraires anyways
        elif self.car.desired_torque<0 and self.car.vx>0: #freinage en marche avant
            brake_torque = abs(self.car.desired_torque) * self.car.final_drive/4 #idem
        elif self.car.desired_torque<0 and self.car.vx<=0 and self.drived: #accélération marche arrière
            engine_factor = self.car.engine_behavior(self.rot_speed_tire)
            torque = self.car.desired_torque*self.car.final_drive/2*engine_factor

        self.rot_speed_tire += (torque - Fx * self.tire_radius) / self.inertia * dt #applique la correction de la force sol->roue quoi qu'il arrive
        #mais n'applique pas de ralentissement lors du freinage, il est fait plus loin

        brake_torque *= 2 * (c.BRAKE_BIAS_FRONT if self.offset_length > 0 else 1 - c.BRAKE_BIAS_FRONT) #répartition av/ar (0.5 = égale)
        #le frein s'oppose à la rotation de la roue, sans la faire repartir dans l'autre sens
        if brake_torque > 0:
            brake_step = brake_torque / self.inertia * dt
            if abs(self.rot_speed_tire) <= brake_step:
                self.rot_speed_tire = 0
            elif self.rot_speed_tire > 0:
                self.rot_speed_tire -= brake_step
            else:
                self.rot_speed_tire += brake_step #le freinage ne peut que s'opposer a la vitesse de la roue.
            
    def contact_point_vel(self):
        """Calcule la vitesse du point de contact du pneu dans le repère de la voiture"""
        self.vcx = self.car.vx + self.car.omegad * -self.offset_width
        self.vcy = self.car.vy + self.car.omegad * self.offset_length


    def magic_tire_formulaLONGI(self,friction, Fz,sx,sy,s_combined): #sy pas utilisé mais c'est pour que les calls soient identique plus haut, idemm pour late
        """Force longitudinale (formule de Pacejka) selon le glissement combiné, projetée sur l'axe x"""
        if s_combined < 1e-6: #évite la division par 0 quand il n'y a aucun glissement
            return 0
        bx = c.PACEJKA_B_LONG * s_combined
        inner = bx - c.PACEJKA_E_LONG * (bx - math.atan(bx))
        F = friction * Fz * math.sin(c.PACEJKA_C_LONG * math.atan(inner)) #Formule magique du pneu, extrait de TireModelingReader 2023 (Igo Besselink, université d'Eindhoven)
        return F * sx / s_combined #part de la force sur l'axe x

    def magic_tire_formulaLATE(self,friction, Fz,sx,sy,s_combined):
        """Force latérale (formule de Pacejka) selon le glissement combiné, projetée sur l'axe y"""
        if s_combined < 1e-6:
            return 0
        by = c.PACEJKA_B_LAT * s_combined
        inner = by - c.PACEJKA_E_LAT * (by - math.atan(by))
        F = friction * Fz * math.sin(c.PACEJKA_C_LAT * math.atan(inner))
        return -F * sy / s_combined #il y a un moins car la vitesse late de la roue est toujrous nulel donc le slip fait -v_late - a opposers

    def compute_Fz(self):
        """Calcule la charge verticale du pneu avec les transferts de charge longitudinal et latéral"""
        car = self.car
        axle_share = (car.wheelbase - abs(self.offset_length)) / car.wheelbase #part du poids portée par l'essieu de ce pneu
        transfer_long = car.mass * car.fz_ax * car.center_grav_z / (2 * car.wheelbase)
        transfer_lat = car.mass * car.fz_ay * car.center_grav_z / car.wheeltrack * axle_share
        if self.offset_length > 0: #avant : se décharge quand on accélère, se charge quand on freine
            transfer_long = -transfer_long
        if self.offset_width > 0: #gauche : se décharge dans un virage à gauche
            transfer_lat = -transfer_lat
        self.Fz = max(self.Fz_static + transfer_long + transfer_lat, 0.1 * self.Fz_static) #plancher : évite un Fz nul ou négatif

    def compute_slips(self) :
        """Renvoie les glissements longitudinal, latéral et combiné du pneu (modèle transitoire)"""

        if self.offset_length>0: #seulement si ce sont les pneus qui sont devant
            v_longi = self.vcx * math.cos(self.car.steering_angle) + self.vcy * math.sin(self.car.steering_angle)
            v_late = -self.vcx * math.sin(self.car.steering_angle) + self.vcy * math.cos(self.car.steering_angle) 
        else :
            v_longi = self.vcx
            v_late = self.vcy

        #vitesses du point de contact du pneu dans le ref de la voiture obtenues -> QUID du pneu lui meme ? Il tourne ou pas ?
        dt = 1 / c.FPS
        v_slide_x = self.rot_speed_tire * self.tire_radius - v_longi

        #modèle transitoire (tiremodelingreader eq 5.11) : deformation du contact patch permettant des forces sans slip
        relax = 1 + max(abs(v_longi), c.RELAX_SPEED_MIN) * dt / c.RELAX_LENGTH #quel ratio de contact patch est remplacé en roulant chaque frame
        self.def_x = (self.def_x + v_slide_x * dt) / relax # numé : Ajoute de la déformation, déno : on en remplace aussi beacoup
        self.def_y = (self.def_y + v_late * dt) / relax

        #au dela de cette déformation le patch glisse sur la route
        def_max = c.MAX_SLIP * c.RELAX_LENGTH
        def_tot = math.sqrt(self.def_x**2 + self.def_y**2)
        if def_tot > def_max:
            self.def_x *= def_max / def_tot
            self.def_y *= def_max / def_tot

        slip_longi = self.def_x / c.RELAX_LENGTH
        slip_late = self.def_y / c.RELAX_LENGTH
        combined_slip = math.sqrt(slip_longi**2 + slip_late**2)
        return slip_longi, slip_late, combined_slip