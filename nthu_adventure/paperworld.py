"""Native-resolution, matte hand-painted 2D campus renderer. No 3D scene."""
from __future__ import annotations
import math
import random
from . import graphics as pygame
from .constants import ROOT, TILE, WORLD_WIDTH, WORLD_HEIGHT, INTERNAL_WIDTH, INTERNAL_HEIGHT
from .content import (
    BUILDINGS, DORMS, ARCHITECTURE, LANDSCAPES, SCENERY_POINTS, ROADS, WATERS,
    ISLANDS, WALKWAYS, LAKE_FEATURES, SPORTS_FIELDS, SPORTS_FIELD_TRACK_SCALE,
    MAIN_GATE_TILE, NPCS, tile_center,
)
from .content import OUTDOOR_STAGE
from .geometry import (
    pixel_points, smooth_path, smooth_polygon, stroke, distance_to_path,
    draw_stadium_track, stadium_track_bounds,
)
from .architecture import tsinghua_lab, life_science_2
from .character_art import figure
from .game_theme import contact_shadow
from .oblique import FIRST_FLOORS, draw_wall_window, exterior
from .weather_art import draw_rain_impacts

ASSETS = ROOT / "assets" / "painted"
INK = (48, 58, 54)
PAPER = (245, 242, 230)
SAGE = (98, 125, 111)
TREE_CELL = 64
NDX5_LOOK = {"civilian": 4, "gender": 0, "hair_color": 3, "shirt": 4}


def load_image(name):
    return pygame.image.load(str(ASSETS / name)).convert(32,pygame.SRCALPHA)

def crop_cell(sheet, col, row, columns=2, rows=2):
    w, h = sheet.get_width() // columns, sheet.get_height() // rows
    cell = sheet.subsurface((col*w, row*h, w, h)).copy()
    return cell.subsurface(cell.get_bounding_rect(min_alpha=80)).copy()


class Characters:
    def __init__(self):
        self.cache = {}
        self.sheets={}
        self.player_run=None
        self.zombie_frames = {}
        bike_sheet=load_image("cyclists_spaced(1).png")
        frame_width=bike_sheet.get_width()//5
        frame_height=bike_sheet.get_height()//2
        self.bike_right=[]; self.bike_left=[]
        for col in range(5):
            for row,frames in ((0,self.bike_right),(1,self.bike_left)):
                cell=bike_sheet.subsurface((col*frame_width,row*frame_height,frame_width,frame_height)).copy()
                cell=cell.subsurface(cell.get_bounding_rect(min_alpha=80)).copy()
                frames.append(pygame.transform.smoothscale(cell,(68,74)))

    def sprite(self, facing, frame, appearance, *, preview=False, crouching=False):
        key = (facing, frame, preview, crouching, tuple(sorted(appearance.items())))
        if key not in self.cache:
            source = figure(facing, frame, appearance, crouching=crouching)
            size = (135, 203) if preview else (45, 68)
            self.cache[key] = pygame.transform.smoothscale(source, size)
        return self.cache[key]

    def cell(self,name,row,column):
        if name not in self.sheets:
            sheet=load_image(name+".png")
            self.sheets[name]=[[sheet.subsurface((round(x*sheet.get_width()/4)+2,round(y*sheet.get_height()/4)+3,
                                      sheet.get_width()//4-5,sheet.get_height()//4-6))
                                for x in range(4)] for y in range(4)]
        return self.sheets[name][row][column]

    def player(self, target, position, facing, moving, appearance, tick, scale, running, crouching):
        run = self.player_run
        gender = int(bool(appearance.get("gender")))
        pose = run.pose if run else {}
        age = run.clock - pose["start"] if pose else 0.
        attacking = bool(pose) and age < pose["duration"]
        x, y = position
        height = 72 * scale
        step = int(run.stride_phase*2) if run and hasattr(run,"stride_phase") else tick // (79 if running else 119)
        if run:
            last=getattr(run,"lean_tick",tick-16)
            run.lean_tick=tick
            desired=getattr(run,"move_response",pygame.Vector2()) if moving and not attacking else pygame.Vector2()
            run.lean=getattr(run,"lean",pygame.Vector2()).lerp(desired,min(1,max(0,tick-last)/60))
            x+=run.lean.x*3.6
            y+=run.lean.y*2.8
        contact_shadow(target, position, (45, 13), strength=171)
        if attacking:
            dx, dy = pose["d"]
            facing = ("right" if dx > 0 else "left") if abs(dx) > abs(dy) else ("down" if dy > 0 else "up")
            wind = pose["wind"]
            progress = (age - wind) / (pose["duration"] - wind)
            weight=1.42 if pose.get("heavy") else .72 if pose.get("cast") else 1.
            anticipation=min(1,max(0,age/max(.001,wind)))
            reach=weight*(-5*anticipation if progress<0 else 11*(1-progress)**2)
            if progress<0:y+=anticipation*weight*2
            x += dx * reach
            y += dy * reach
        vertical = facing in ("up", "down")
        sign = -1 if facing == "left" else 1
        armed = run and run.state.outbreak and run.weapon == "bat" and not moving and not crouching
        if vertical:
            row = gender * 2 + int(facing == "up")
            sheet = "players-vertical"
            frame = (1, 0, 2, 0)[step % 4] if moving else 0
            if attacking and pose.get("cast"):
                frame = 1 if progress < .5 else 2
            elif armed or attacking:
                sheet = "bat-vertical"
                frame = 0
            height *= 1.055
        else:
            sheet = "players"
            row = gender
            frame = (1, 2, 1, 0)[step % 4] if moving else 0
            if crouching:
                frame = 3
            if attacking and pose.get("cast"):
                frame = 3 if progress < .16 else 2 if progress < .55 else 1
            elif armed or attacking:
                row += 2
                frame = 0
        if attacking and not pose.get("cast"):
            frame = (0 if age < wind * .29 else 1) if progress < 0 else (2 if progress < .5 else 3)
        elif moving and step % 2:
            y -= 1.5
        width = height
        if vertical and crouching:
            height *= .8
        target.survivor(self.cell(sheet, row, frame), (x, y + 1.7 - height/2),
                        (sign * width, height), appearance, row, frame, vertical=vertical)

    @staticmethod
    def civilian_look(actor):
        if actor.kind == "ndx5":
            return NDX5_LOOK.copy()
        roles = {"worker": 2, "technician": 2, "clerk": 3, "stranger": 0,
                 "stage_host": 4, "witness": 1}
        identity = getattr(actor, "identity", -1)
        index = roles.get(actor.kind)
        if index is None:
            index = (1, 4, 5, 6, 7, 3, 0, 2)[max(0, identity) % 8]
        return {"civilian": index, "shirt": index % 6, "gender": index % 2}

    def civilian(self, target, position, facing, moving, appearance, tick, scale, running, stride):
        variant = appearance.get("civilian", appearance.get("shirt", 0) % 8)
        sheet = "campus-staff" if variant < 4 else "campus-students"
        row = variant % 4
        x, y = position
        step = 0
        if moving:
            step = int(stride / 9) if stride is not None else tick // (77 if running else 124)
        sign = -1 if facing == "left" else 1
        if facing in ("up", "down"):
            col = int(facing == "up")
            sign = -1 if step % 4 >= 2 else 1
        else:
            col = 2 + int(step % 4 >= 2)
        h = (70, 66, 69, 67, 71, 68, 67, 65)[variant] * scale
        contact_shadow(target, position)
        center = (x, y + 1 - h/2 - (step % 2)*1.6)
        target.sprite(self.cell(sheet, row, col), center, (sign*h, h))

    def infected(self,target,position,enemy,tick,direction):
        boss=getattr(enemy,"boss","")
        heavy=enemy.kind in ("armored","brute","crawler")
        if boss:
            row=("mimic","porter","zhe","spore").index(boss)
            h=(105,124,109,118)[row]+(5 if enemy.phase==2 else 0)
        else:
            row=2 if heavy else 3 if enemy.kind in ("thrower","caller") else 1 if enemy.kind in ("hunter","stalker") else 0
            h=(68,68,82,66)[row]+(7 if enemy.elite else 0)
        facing = direction or enemy.facing
        side = -1 if facing == "left" else 1
        if boss and self.player_run:
            side=1 if self.player_run.position.x>position[0] else -1
        frame=(tick//(159 if heavy else 110))%2 if enemy.moving else 0
        if enemy.windup:frame=2
        elif getattr(enemy,"dash",0) or getattr(enemy,"rest",0)>.24 or .92<getattr(enemy,"cooldown",0)<=1.1:frame=3
        x,y=position
        recoil=getattr(enemy,"hit",0)
        if not boss and hasattr(enemy,"hit_until") and self.player_run:
            recoil=max(0,enemy.hit_until-self.player_run.state.elapsed-2.21)
        if enemy.concealed:return
        if enemy.stunned:frame=1
        contact_shadow(target,(x,y),(int(h*.79),int(h*.23)),strength=167)
        color=(255,165,131,255) if recoil else (130,210,255,255) if enemy.slow else (255,173,147,255) if boss and enemy.phase>1 else (255,255,255,255)
        if frame==3:x+=side*h*.11
        x-=side*recoil*38
        sheet = "witnesses" if boss else "infected"
        if not boss and facing in ("up", "down"):
            sheet = "infected-vertical"
            step = tick // (184 if heavy else 128) if enemy.moving and not enemy.stunned else 0
            frame = (2 if facing == "up" else 0) + step % 2
            y -= step % 2
            if enemy.windup:
                y += (1 if facing == "up" else -1) * 3
            if getattr(enemy, "dash", 0):
                y += (-1 if facing == "up" else 1) * h * .11
        target.sprite(self.cell(sheet,row,frame),(x,y-h/2+1),(side*h,h),side*(recoil*65-6*bool(enemy.stunned)),color)

    def draw(self, target, position, facing, moving, appearance, tick, scale=1, *, player=False, running=False, stride=None,
             crouching=False):
        if player and hasattr(target,"survivor"):
            return self.player(target,position,facing,moving,appearance,tick,scale,running,crouching)
        if hasattr(target, "survivor"):
            return self.civilian(target, position, facing, moving, appearance, tick, scale, running, stride)
        cadence = 157 if crouching else 73 if running else 106
        motion = int(stride / 7) if stride is not None else tick // cadence
        frame = 1 + motion % 8 if moving else 0
        sprite = self.sprite(facing, frame, appearance, crouching=crouching)
        if scale != 1:
            sprite = pygame.transform.smoothscale(sprite, (round(sprite.get_width()*scale),
                                                             round(sprite.get_height()*scale)))
        x, y = map(round, position)
        contact_shadow(target, (x, y))
        target.blit(sprite, sprite.get_rect(midbottom=(x, y)))

    def draw_stage_host(self, target, position, tick, actor):
        appearance = self.civilian_look(actor)
        if actor.status != "passing" or hasattr(target, "survivor"):
            self.draw(target, position, actor.facing, actor.moving, appearance, tick,
                      running=bool(actor.flee_from), stride=actor.stride)
            return
        phase = tick * math.tau / 940
        sway = math.sin(phase)
        lift = 3 + abs(sway) * 7
        facing = "down" if abs(sway) < .66 else "right" if sway > 0 else "left"
        sprite = self.sprite(facing, 1 + tick // 117 % 8, appearance)
        sprite = pygame.transform.rotozoom(sprite, sway * 12, 1)
        x, y = position
        contact_shadow(target, (x, y + 1))
        target.blit(sprite, sprite.get_rect(midbottom=(round(x+9*sway), round(y-lift))))
        note_x, note_y = round(x+23+4*sway), round(y-61-9*abs(sway))
        color = (246, 197, 111)
        pygame.draw.ellipse(target, color, (note_x-5, note_y, 7, 5))
        pygame.draw.line(target, color, (note_x+1,note_y+2), (note_x+1,note_y-10), 2)
        pygame.draw.line(target, color, (note_x+1,note_y-10), (note_x+7,note_y-7), 2)

    def draw_collapsed_student(self, target, position):
        if hasattr(target, "survivor"):
            x, y = position
            contact_shadow(target, (x, y-6), (65, 23))
            target.sprite(self.cell("campus-staff",1,2), (x,y-11), (-66,66), 79)
            return
        appearance = {"shirt": 1, "hair_color": 0, "hair_style": 3}
        sprite = pygame.transform.rotozoom(self.sprite("down", 0, appearance), -79, 1)
        x, y = position
        contact_shadow(target, (x, y-6), (65, 23))
        target.blit(sprite, sprite.get_rect(center=(round(x), round(y-10))))

    def draw_bike(self, target, position, facing, moving, tick, appearance=None):
        contact_shadow(target, position, (65, 18))
        if facing in ("up","down") and hasattr(target,"survivor"):
            x, y = position
            pygame.draw.ellipse(target, INK, (x-4, y-31, 8, 31), 3)
            pygame.draw.line(target, (177,180,164), (x-13,y-31), (x+13,y-31), 2)
            self.player(target,(x,y-9),facing,moving,appearance,tick,.86,False,False)
            return
        if appearance is None:
            frames = self.bike_right if facing == "right" else self.bike_left
            sprite = frames[tick // 150 % len(frames) if moving else 0]
            target.blit(sprite, sprite.get_rect(midbottom=position))
            return
        x, y = map(round, position)
        direction = 1 if facing == "right" else -1
        rear, front = (x-21*direction, y-13), (x+23*direction, y-13)
        crank, saddle = (x+1*direction, y-12), (x-8*direction, y-31)
        handle = (x+18*direction, y-35)
        for wheel in (rear, front):
            pygame.draw.circle(target, (34, 44, 42), wheel, 12, 3)
            pygame.draw.circle(target, (115, 130, 121), wheel, 9, 1)
            angle = tick * .012 if moving else .3
            for phase in (angle, angle + math.pi / 2):
                dx, dy = round(math.cos(phase) * 8), round(math.sin(phase) * 8)
                pygame.draw.aaline(target, (117, 134, 127),
                                   (wheel[0]-dx, wheel[1]-dy), (wheel[0]+dx, wheel[1]+dy))
        pygame.draw.lines(target, (146, 106, 69), False, (rear, saddle, crank, rear), 3)
        pygame.draw.lines(target, (146, 106, 69), False, (crank, handle, front), 3)
        sprite = self.sprite(facing, tick // 145 % 4 if moving else 0, appearance)
        rider = pygame.transform.smoothscale(sprite, (sprite.get_width(), 49))
        target.blit(rider, rider.get_rect(midbottom=(x-2*direction, y-17)))
        pygame.draw.line(target, (42, 57, 53), handle, (handle[0]+6*direction, handle[1]), 3)

    def zombie_sprite(self, variant, facing, frame, windup):
        proportions = {
            "wanderer": (.91, 1.02, (121, 137, 105), 1, 1),
            "hunter": (1.12, 1.06, (152, 106, 83), 2, 1),
            "caller": (.84, 1.20, (154, 138, 93), 4, 1),
            "mimic": (.96, 1.03, (137, 141, 150), 3, 3),
            "armored": (1.39, 1.09, (104, 135, 126), 5, 1),
            "crawler": (1.66, .61, (137, 104, 143), 3, 1),
            "brute": (1.77, 1.32, (121, 104, 97), 2, 1),
            "hidden": (1.12, .78, (102, 115, 94), 5, 0),
            "stalker": (.86, 1.18, (99, 91, 121), 4, 3),
            "thrower": (1.31, 1.07, (151, 121, 75), 2, 0),
        }
        sx, sy, tint, shirt, hair = proportions.get(variant, proportions["wanderer"])
        base = self.sprite(facing, frame, {"shirt": shirt, "hair_color": hair})
        width, height = base.get_size()
        sprite = pygame.Surface((width + 24, height + 3), pygame.SRCALPHA)
        center = sprite.get_width() // 2
        edge = -1 if facing == "left" else 1
        color = (65, 68, 61)
        if variant == "crawler":
            for side in (-1, 1):
                pygame.draw.lines(sprite, color, False, ((center + side*6, 30),
                                  (center + side*15, 41), (center + side*19, 59-frame%2*6)), 5)
                pygame.draw.line(sprite, tint, (center + side*15, 41), (center + side*19, 59-frame%2*6), 2)
        elif variant in ("brute", "armored"):
            for side in (-1, 1):
                extra = 6 if variant == "brute" and side == 1 else 0
                pygame.draw.polygon(sprite, color, ((center+side*4, 20-extra), (center+side*12, 17-extra),
                                    (center+side*17, 26), (center+side*12, 40), (center+side*5, 33)))
                pygame.draw.line(sprite, tint, (center+side*12, 20-extra), (center+side*15, 28), 3)
        sprite.blit(base, (12, 0))
        strength = .31 if variant == "mimic" else .61
        for y in range(sprite.get_height()):
            for x in range(sprite.get_width()):
                red, green, blue, alpha = sprite.get_at((x, y))
                if alpha:
                    shade = (red + green + blue) / 390
                    rgb = tuple(round(min(255, v * (1-strength) + tone * shade * strength))
                                for v, tone in zip((red, green, blue), tint))
                    sprite.set_at((x, y), (*rgb, alpha))
        if variant == "hunter":
            elbow = (center + 13*edge, 33)
            pygame.draw.lines(sprite, (82, 73, 57), False, ((center + 4*edge, 22), elbow,
                              (center + (14 + frame)*edge, 40)), 4)
        if variant == "thrower":
            hand = (center + 14*edge, 8 if windup else 38)
            pygame.draw.lines(sprite, (104, 82, 51), False, ((center+4*edge, 24),
                              (center+12*edge, 20 if windup else 32), hand), 5)
            pygame.draw.circle(sprite, (166, 144, 103), hand, 3)
        if variant == "stalker":
            pygame.draw.lines(sprite, (63, 56, 78), False, ((center-5, 9), (center, 5), (center+5, 9)), 3)
        if variant == "caller":
            pygame.draw.arc(sprite, (176, 128, 76), (center-5, 13, 11, 12), math.pi, math.tau, 2)
        elif variant in ("brute", "crawler", "armored"):
            for i in range(3):
                pygame.draw.line(sprite, tint, (center+2+i, 27+i*4), (center+8-i, 23+i*5), 2)
        if facing != "up":
            injury = (93, 44, 56) if variant == "mimic" else (124, 52, 62)
            pygame.draw.lines(sprite, injury, False, ((center+1, 8), (center-1, 13), (center+3, 18)), 2)
        sprite = sprite.subsurface(sprite.get_bounding_rect()).copy()
        sprite = pygame.transform.smoothscale(sprite, (round(sprite.get_width()*sx), round(sprite.get_height()*sy)))
        stride_tilt = (-2, 4, 1, -5)[frame]
        lean = {"hunter": 9, "caller": -5, "crawler": 8, "mimic": 0, "brute": 3}.get(variant, 2)
        return pygame.transform.rotozoom(sprite, edge * (-14 if windup else stride_tilt - lean), 1)

    def draw_zombie(self, target, position, enemy, tick, *, direction=None):
        current=self.player_run
        plan=getattr(getattr(current,"state",None),"boss_plan",{})
        if getattr(enemy,"boss","") and plan.get("echo"):
            self.player_run=None
            try:
                self.draw(target,position,direction or enemy.facing,enemy.moving,plan["echo"]["look"],tick,1.18,player=True)
            finally:
                self.player_run=current
            return
        if hasattr(target,"sprite") and getattr(enemy,"boss","") in ("","mimic","porter","spore","zhe"):
            return self.infected(target,position,enemy,tick,direction)
        variant = getattr(enemy, "kind", "wanderer")
        cadence = {"hunter": 126, "crawler": 111, "brute": 254, "mimic": 158}.get(variant, 212)
        frame = tick // cadence % 4 if enemy.moving else 0
        key = (variant, direction or enemy.facing, frame, bool(enemy.windup))
        if key not in self.zombie_frames:
            self.zombie_frames[key] = self.zombie_sprite(*key)
        sprite = self.zombie_frames[key]
        if boss := getattr(enemy, "boss", ""):
            boss_key = (*key, boss)
            if boss_key not in self.zombie_frames:
                body = pygame.transform.smoothscale_by(sprite, 1.34 if boss == "porter" else 1.23)
                costume = pygame.Surface((body.get_width()+40, body.get_height()+10), pygame.SRCALPHA)
                costume.blit(body, body.get_rect(midbottom=costume.get_rect().midbottom))
                x, y = costume.get_width()//2, costume.get_height()
                side = -1 if enemy.facing == "left" else 1
                if boss == "spore":
                    for dx,dy,r in ((-14,-61,9),(13,-50,7),(-6,-70,7),(18,-43,5),(-16,-44,5)):
                        pygame.draw.circle(costume,(60,79,48),(x+dx,y+dy),r)
                        pygame.draw.circle(costume,(154,174,84),(x+dx,y+dy-2),r-2)
                        pygame.draw.circle(costume,(222,211,139),(x+dx-2,y+dy-4),2)
                elif boss == "mimic":
                    # A battered campus recorder with a loose microphone cable.
                    px = x + 13*side
                    pygame.draw.lines(costume, (58, 52, 68), False, ((x,y-46),(px,y-39),(px+6*side,y-28)), 2)
                    pygame.draw.rect(costume, (47, 49, 54), (px-4,y-45,9,14), border_radius=2)
                    pygame.draw.circle(costume, (217, 158, 162), (px,y-41), 2)
                elif boss == "porter":
                    pygame.draw.line(costume, (218, 156, 77), (x-10,y-53),(x+10,y-48), 4)
                    px = x + 24*side
                    pygame.draw.lines(costume, (105, 113, 110), True,
                                      ((px-9,y-36),(px+12,y-45),(px+10,y-18),(px-7,y-11)), 3)
                    pygame.draw.line(costume, (204, 177, 123), (px-8,y-24),(px+11,y-33), 2)
                else:
                    pygame.draw.lines(costume, (160, 125, 77), False, ((x-8,y-57),(x+3,y-41),(x+10,y-58)), 2)
                    pygame.draw.rect(costume, (222, 210, 178), (x,y-43,7,9), border_radius=1)
                self.zombie_frames[boss_key] = costume
            sprite = self.zombie_frames[boss_key]
        x, y = map(round, position)
        size = (58, 19) if variant in ("brute", "armored") else (47, 16)
        contact_shadow(target, (x, y), size)
        if getattr(enemy, "concealed", False):
            sprite = pygame.transform.smoothscale(sprite, (sprite.get_width()+7, max(13, sprite.get_height()//3)))
        elif getattr(enemy, "stunned", 0):
            sprite = pygame.transform.rotozoom(sprite, -25, 1)
        elif getattr(enemy, "reveal", 0):
            rise = 1 - min(.55, enemy.reveal * .78)
            sprite = pygame.transform.smoothscale(sprite, (sprite.get_width(), round(sprite.get_height()*rise)))
        target.blit(sprite, sprite.get_rect(midbottom=(x, y)))


class PaperWorld:
    def __init__(self):
        self.characters=Characters()
        self.collision_rects=[pygame.Rect(b["rect"].pixels()).inflate(4,4) for b in BUILDINGS]
        self.tree_cells = {}
        self.water_shapes=[(spec,smooth_polygon(spec['points'])) for spec in WATERS]
        self.island_shapes=[(spec,smooth_polygon(spec['points'])) for spec in ISLANDS]
        self.paths=[(spec,pixel_points(spec['points'])) for spec in ROADS+WALKWAYS]
        self.body_masks={}
        # One-bit water collision, with the actual shores, islands and bridges.
        water=pygame.Surface((WORLD_WIDTH,WORLD_HEIGHT),depth=8)
        water.fill((0,0,0)); water.set_colorkey((0,0,0))
        for _,points in self.water_shapes: pygame.draw.polygon(water,(255,255,255),points)
        for _,points in self.island_shapes: pygame.draw.polygon(water,(0,0,0),points)
        for spec,points in self.paths:
            if spec in WALKWAYS:
                stroke(
                    water,
                    (0,0,0),
                    smooth_path(points, closed=spec.get('closed',False)),
                    spec['width']*TILE,
                    closed=spec.get('closed',False),
                )
        for feature in LAKE_FEATURES:
            if feature['kind']=='pier':
                x,y=feature['tile']; pygame.draw.rect(water,(0,0,0),(x*TILE-22,y*TILE-16,65,32))
        self.water_mask=pygame.mask.from_surface(water)
        del water
        self.facades={}
        atlas=load_image("dorm-facades-v5.png")
        # Authored cutouts use their actual gutters, avoiding clipping towers.
        w,h=atlas.get_size()
        cuts={"shi_hall":(.55,.065,.445,.435),"li_hall":(0,.52,.60,.445),"yi_hall":(.625,.52,.37,.445)}
        for key,(x,y,cw,ch) in cuts.items():
            cell=atlas.subsurface(pygame.Rect(round(x*w),round(y*h),round(cw*w),round(ch*h))).copy()
            self.facades[key]=cell.subsurface(cell.get_bounding_rect(min_alpha=90)).copy()
        ren=load_image("ren-facade-v5.png")
        ren=ren.subsurface(ren.get_bounding_rect(min_alpha=90)).copy()
        # Correct the generated three-row wing to the four visible storeys in
        # the official facade reference, by repeating its authored window bay.
        band_top,band_height=round(ren.get_height()*.44),round(ren.get_height()*.245)
        four_storeys=pygame.Surface((ren.get_width(),ren.get_height()+band_height),pygame.SRCALPHA)
        four_storeys.blit(ren,(0,0),(0,0,ren.get_width(),band_top))
        four_storeys.blit(ren,(0,band_top),(0,band_top,ren.get_width(),band_height))
        four_storeys.blit(ren,(0,band_top+band_height),(0,band_top,ren.get_width(),ren.get_height()-band_top))
        self.facades["ren_hall"]=four_storeys
        xin=load_image('xin-facade-v6.png')
        self.facades['xin_hall']=xin.subsurface(xin.get_bounding_rect(min_alpha=90)).copy()
        atlases={}
        for key,spec in ARCHITECTURE.items():
            if spec.get('renderer')=='tsinghua_lab':
                self.facades[key]=tsinghua_lab()
                continue
            if spec.get('renderer')=='life_science_2':
                self.facades[key]=life_science_2()
                continue
            if spec['art'] not in atlases: atlases[spec['art']]=load_image(spec['art'])
            sheet=atlases[spec['art']]; w,h=sheet.get_size()
            x,y,cw,ch=spec['crop']
            cell=sheet.subsurface(pygame.Rect(round(x*w),round(y*h),round(cw*w),round(ch*h))).copy()
            self.facades[key]=cell.subsurface(cell.get_bounding_rect(min_alpha=90)).copy()
        missing={b['id'] for b in BUILDINGS}-self.facades.keys()
        if missing: raise ValueError(f'Missing photo-referenced building facades: {sorted(missing)}')
        tree_sheet=load_image("trees-v5.png")
        self.tree_images=[crop_cell(tree_sheet,i%2,i//2) for i in range(4)]
        self.rooms=None
        materials=load_image("ground-materials-v5.png")
        self.materials=[pygame.transform.smoothscale(crop_cell(materials,i%2,i//2),(256,256)) for i in range(4)]
        self.ground=pygame.Surface((WORLD_WIDTH,WORLD_HEIGHT))
        self.trees=[]
        self.building_layers={}
        self._build()

    def _build(self):
        rng=random.Random(10426)
        # High-resolution hand-painted material swatches, not pixel-art tiles.
        for y in range(0,WORLD_HEIGHT,256):
            for x in range(0,WORLD_WIDTH,256):
                self.ground.blit(pygame.transform.rotate(self.materials[0],rng.choice((0,90,180,270))),(x,y))
        self._landscapes(rng)

        # Draw all roads (fill only)
        for spec,points in self.paths:
            if spec in ROADS: self._paint_path(points,spec['width']*TILE,rng,mode='fill',closed=spec.get('closed',False))

        for _,points in self.water_shapes:
            self._paint_water(points,rng)
        for _,points in self.island_shapes:
            pygame.draw.polygon(self.ground,(164,166,129),points)
            pygame.draw.lines(self.ground,(124,145,120),True,points,5)

        # Draw all walkways (fill only)
        for spec,points in self.paths:
            if spec in WALKWAYS:
                self._paint_path(points,spec['width']*TILE,rng,spec.get('bridge',False),mode='fill',closed=spec.get('closed',False))

        for island in ISLANDS:
            if island.get('pavilion'): self._pavilion(pixel_points([island['center']])[0],21)
        for feature in LAKE_FEATURES: self._lake_feature(feature,rng)
        baseball_center=(57*TILE,40*TILE)
        baseball_radius=9*TILE
        baseball_start=math.pi/2
        baseball_stop=math.pi
        baseball_points=[baseball_center]
        for i in range(91):
            angle=baseball_start+(baseball_stop-baseball_start)*i/90
            baseball_points.append((
                round(baseball_center[0]+baseball_radius*math.cos(angle)),
                round(baseball_center[1]+baseball_radius*math.sin(angle)),
            ))
        pygame.draw.polygon(self.ground,(130,152,110),baseball_points)
        # Keep the existing baselines and foul territory. Add a raked infield,
        # batter's boxes, pitcher's mound, and scuffed chalk on the same footprint.
        bx,by=baseball_center
        clay=(169,121,88)
        pygame.draw.rect(self.ground,clay,(bx-141,by-12,153,153),border_radius=17)
        pygame.draw.rect(self.ground,(125,146,101),(bx-114,by+14,100,100),border_radius=17)
        pygame.draw.circle(self.ground,clay,(bx-64,by+64),16)
        grit=random.Random(415)
        for _ in range(4200):
            x,y=grit.randint(-288,0),grit.randint(0,288)
            if x*x+y*y>288**2:continue
            px,py=bx+x,by+y
            color=self.ground.get_at((px,py))
            lum=grit.randint(-16,13)
            pygame.draw.line(self.ground,tuple(max(0,min(255,n+lum)) for n in color[:3]),(px,py),(px+grit.randrange(4),py))
        for point in ((bx,by+128),(bx-128,by+128),(bx-128,by)):
            pygame.draw.circle(self.ground,clay,point,17)
            pygame.draw.rect(self.ground,(237,225,192),(point[0]-5,point[1]-5,10,10))
        pygame.draw.circle(self.ground,clay,(bx,by),22)
        for delta in (-13,5):
            pygame.draw.rect(self.ground,(227,209,170),(bx+delta,by-5,9,19),1)
        pygame.draw.line(self.ground,(236,225,202),(bx-67,by+61),(bx-61,by+67),3)
        baseball_rect=(baseball_center[0]-baseball_radius,baseball_center[1]-baseball_radius,
                       2*baseball_radius,2*baseball_radius)
        pygame.draw.arc(self.ground,(237,232,211),baseball_rect,math.pi,math.pi*3/2,3)
        pygame.draw.line(self.ground,(237,232,211),
                         baseball_center,baseball_points[-1],3)
        pygame.draw.line(self.ground,(237,232,211),
                         baseball_center,(baseball_center[0],baseball_center[1]+baseball_radius),3)
        pygame.draw.line(self.ground,(237,232,211),
                         (53*TILE,40*TILE),(53*TILE,44*TILE),3)
        pygame.draw.line(self.ground,(237,232,211),
                         (53*TILE,44*TILE),(57*TILE,44*TILE),3)
        for field in SPORTS_FIELDS:
            rect=pygame.Rect(field.pixels())
            draw_stadium_track(self.ground,rect,(142,164,123),
                               track_scale=SPORTS_FIELD_TRACK_SCALE)
        self.draw_outdoor_stage()
        for building in BUILDINGS: self._building(building,rng)
        forbidden=list(self.collision_rects)
        forbidden += [pygame.Rect(b['rect'].pixels()).inflate(140,180) for b in BUILDINGS]
        forbidden += [stadium_track_bounds(v.pixels(), track_scale=SPORTS_FIELD_TRACK_SCALE)
                       for v in SPORTS_FIELDS]
        forbidden.append(pygame.Rect(OUTDOOR_STAGE.pixels()).inflate(110,120))
        forbidden += [pygame.Rect(48*TILE,40*TILE,9*TILE,9*TILE)]
        forbidden += [pygame.Rect(round(self.door(b).x)-60,round(self.door(b).y)-15,120,120) for b in BUILDINGS]
        forbidden += [pygame.Rect(*tile_center(n['tile']),1,1).inflate(75,75) for n in NPCS]
        forbidden += [pygame.Rect(round(p['tile'][0]*TILE),round(p['tile'][1]*TILE),1,1).inflate(140,150) for p in LAKE_FEATURES]
        for shape in LANDSCAPES:
            points=pixel_points(shape['points'])
            forbidden.append(pygame.Rect(min(p.x for p in points),min(p.y for p in points),max(p.x for p in points)-min(p.x for p in points),max(p.y for p in points)-min(p.y for p in points)).inflate(30,30))
        for i in range(1500):
            x,y=rng.randrange(40,WORLD_WIDTH-40),rng.randrange(60,WORLD_HEIGHT-30)
            if any(r.colliderect(pygame.Rect(x-14,y-14,28,28)) for r in forbidden): continue
            if self.collides(pygame.Rect(x-14,y-14,28,28)): continue
            if any(distance_to_path((x,y),points)<spec['width']*TILE/2+45 for spec,points in self.paths): continue
            base=self.tree_images[i%4]
            h=rng.randrange(95,150); w=round(base.get_width()/base.get_height()*h)
            image=pygame.transform.smoothscale(base,(w,h))
            self.trees.append((x,y,image))
        for x, y, image in self.trees:
            contact_shadow(self.ground,(x+12,y-3),(image.get_width(),41),strength=95)
            contact_shadow(self.ground,(x,y),(37,17),strength=145)
            width = round(image.get_height() * .18)
            trunk = pygame.Rect(x - width // 2, y - 10, width, 20)
            for cell in self.tree_buckets(trunk):
                self.tree_cells.setdefault(cell, []).append(trunk)
        for rect,_,_ in self.building_layers.values():
            contact_shadow(self.ground,(rect.centerx+14,rect.bottom-2),(rect.width+120,54),strength=107)
        self._entrance_details()
        self.minimap=pygame.transform.smoothscale(self.ground,(480,672))
        # Include symbolic foliage on the map without perspective or artwork UI.
        for x,y,_ in self.trees: pygame.draw.circle(self.minimap,(106,133,104),(round(x/WORLD_WIDTH*480),round(y/WORLD_HEIGHT*672)),1)

    def _landscapes(self,rng):
        for shape in LANDSCAPES:
            points=pixel_points(shape['points'])
            color=(143,165,117) if shape['kind']=='lawn' else (205,205,189)
            pygame.draw.polygon(self.ground,color,points)
            mask=pygame.Surface((WORLD_WIDTH,WORLD_HEIGHT),depth=8)
            # Clip small original brush marks to the authored open lawn/plaza.
            mask.fill((0,0,0));pygame.draw.polygon(mask,(255,255,255),points)
            bounds=pygame.Rect(min(p.x for p in points),min(p.y for p in points),max(p.x for p in points)-min(p.x for p in points),max(p.y for p in points)-min(p.y for p in points))
            if shape['kind']=='lawn':
                for _ in range(bounds.width*bounds.height//160):
                    x,y=rng.randrange(bounds.left,bounds.right),rng.randrange(bounds.top,bounds.bottom)
                    if mask.get_at((x,y)).r:
                        pygame.draw.aaline(self.ground,rng.choice(((133,156,108),(151,171,126),(139,162,114))),(x,y),(x+rng.randrange(3,9),y-1))
            else:
                for y in range(bounds.top,bounds.bottom,26):
                    for x in range(bounds.left,bounds.right,48):
                        if mask.get_at((x,y)).r: pygame.draw.line(self.ground,(186,190,175),(x,y),(x+25,y),1)
            del mask

    def draw_outdoor_stage(self):
        rect = pygame.Rect(OUTDOOR_STAGE.pixels())
        surface = self.ground
        pygame.draw.rect(surface, (124, 132, 110), rect.move(2,3), border_radius=13)
        pygame.draw.rect(surface, (173, 141, 121), rect, border_radius=13)
        left, right = rect.left, rect.right
        top, bottom = rect.top, rect.bottom
        for y in range(top+8, bottom-6, 9):
            pygame.draw.line(surface, (148, 121, 108), (left+7,y), (right-8,y))
            for x in range(left+19+(y%2)*8,right-10,17):
                pygame.draw.line(surface, (147,119,106), (x,y), (x,y+8))
        platform = pygame.Rect(left+57, top+30, rect.width-109, 42)
        pygame.draw.rect(surface, (119, 110, 98), platform.move(0,4), border_radius=3)
        pygame.draw.rect(surface, (198, 182, 158), platform, border_radius=3)
        pygame.draw.line(surface, (232, 214, 182), platform.topleft, platform.topright, 3)
        for dy in (5,10):
            pygame.draw.line(surface, (207, 188, 158), (platform.left+36,platform.top-dy),
                             (platform.right-36,platform.top-dy), 3)
        # The approach at the side is a ramp, with open paved space facing the food court.
        pygame.draw.polygon(surface, (181, 171, 153),
                            ((platform.right,platform.top+7),(right-16,top+20),
                             (right-16,top+36),(platform.right,platform.top+26)))
        for x in (left+21, right-24):
            for y in (top+13, bottom-16):
                pygame.draw.circle(surface, (106, 99, 81), (x,y), 9)
                pygame.draw.circle(surface, (146, 158, 111), (x,y), 6)
            bench_x = x-11
            pygame.draw.rect(surface, (90, 78, 65), (bench_x,top+30,22,23), border_radius=3)
            for offset in (0,5,10,15):
                pygame.draw.line(surface, (171, 133, 97),
                                 (bench_x+2,top+32+offset),(bench_x+20,top+32+offset), 2)

    def _entrance_details(self):
        # The north gate is an open green plaza with the book-shaped monument,
        # not a fantasy arch across the access road. Draw original flat 2D details.
        x,y=149*TILE,39*TILE
        pygame.draw.ellipse(self.ground,(166,176,150),(x-45,y-12,90,34))
        for index in range(3):
            px=x-19+index*14
            pygame.draw.rect(self.ground,(225+index*5,225+index*5,207+index*5),(px,y-152,12,153))
            pygame.draw.line(self.ground,(175,184,167),(px,y-151),(px,y),1)
            for py in (y-122,y-54): pygame.draw.line(self.ground,(185,191,175),(px,py),(px+12,py),3)
        font=pygame.font.SysFont('microsoftjhenghei',11)
        for index,char in enumerate('國立清華大學'):
            self.ground.blit(font.render(char,True,(75,87,69)),(x-3,y-117+index*13))
        # Open plaza seating, planted edges and the Campus Green flag platform.
        for tx,ty in ((140,36),(146,44),(120,51),(118,59)):
            bx,by=tx*TILE,ty*TILE
            pygame.draw.rect(self.ground,(112,119,97),(bx-27,by-3,54,13),border_radius=2)
            for dy in (0,4,8): pygame.draw.line(self.ground,(174,158,126),(bx-25,by+dy),(bx+25,by+dy),2)
        fx,fy=121*TILE,53*TILE
        pygame.draw.ellipse(self.ground,(193,191,167),(fx-26,fy-9,52,22))
        pygame.draw.line(self.ground,(117,125,113),(fx,fy),(fx,fy-97),3)
        pygame.draw.polygon(self.ground,(126,97,109),[(fx+2,fy-97),(fx+35,fy-93),(fx+28,fy-76),(fx+2,fy-80)])
        cx,cy=107*TILE,71*TILE
        pygame.draw.polygon(self.ground,(145,153,131),[(cx-18,cy+7),(cx+18,cy+7),(cx+7,cy-39),(cx-7,cy-39)])
        pygame.draw.circle(self.ground,(224,221,197),(cx,cy-39),15)
        pygame.draw.circle(self.ground,(104,119,103),(cx,cy-39),15,2)
        pygame.draw.line(self.ground,(72,91,76),(cx,cy-39),(cx,cy-48),2)
        pygame.draw.line(self.ground,(72,91,76),(cx,cy-39),(cx+7,cy-36),2)

    def _paint_path(self,points,width,rng,wood=False,mode='both',closed=False):
        color=(169,143,110) if wood else (207,200,178)
        points=smooth_path(points,closed=closed)
        # Borderless rendering: Ignore edge mode, only draw fill.
        if mode in ('fill', 'both'):
            stroke(self.ground,color,points,width,end_caps=not closed,closed=closed)
            for a,b in zip(points,points[1:]):
                segment=b-a
                if not segment.length_squared(): continue
                tangent=segment.normalize(); normal=pygame.Vector2(-tangent.y,tangent.x)
                for step in range(0,round(segment.length()),10 if wood else 22):
                    center=a+tangent*step
                    extent=width*.45 if wood else rng.uniform(.15,.42)*width
                    shade=(130,112,89) if wood else (191+rng.randrange(10),188,168)
                    pygame.draw.aaline(self.ground,shade,center-normal*extent,center+normal*extent)
                if wood:
                    for side in (-1,1):
                        rail_a,rail_b=a+normal*(width/2+2)*side,b+normal*(width/2+2)*side
                        pygame.draw.line(self.ground,(102,111,94),rail_a,rail_b,3)
                        for step in range(0,round(segment.length()),36):
                            point=rail_a+tangent*step
                            pygame.draw.line(self.ground,(93,104,88),point,point+(0,-9),3)

    def _paint_water(self,points,rng):
        rect=pygame.Rect(min(x for x,y in points),min(y for x,y in points),1,1)
        rect.width=max(x for x,y in points)-rect.x+1
        rect.height=max(y for x,y in points)-rect.y+1
        local=[(x-rect.x,y-rect.y) for x,y in points]
        texture=pygame.Surface(rect.size,pygame.SRCALPHA)
        # Broad matte washes avoid the visible square seams of repeating water tiles.
        texture.fill((103,148,150))
        wash=pygame.Surface(rect.size,pygame.SRCALPHA)
        for _ in range(90):
            x,y=rng.randrange(-100,rect.width),rng.randrange(-40,rect.height)
            color=rng.choice(((163,178,156,10),(57,119,134,12),(127,164,156,12)))
            pygame.draw.ellipse(wash,color,(x,y,rng.randrange(90,340),rng.randrange(25,130)))
        texture.blit(wash,(0,0))
        for _ in range(rect.width*rect.height//650):
            x,y=rng.randrange(rect.width),rng.randrange(rect.height)
            pygame.draw.aaline(texture,(149,178,169),(x,y),(x+rng.randrange(5,20),y))
        mask=pygame.Surface(rect.size,pygame.SRCALPHA)
        pygame.draw.polygon(mask,(255,255,255),local)
        texture.blit(mask,(0,0),special_flags=pygame.BLEND_RGBA_MULT)
        pygame.draw.lines(self.ground,(138,157,129),True,points,18)
        self.ground.blit(texture,rect)
        pygame.draw.aalines(self.ground,(168,185,157),True,points)
        # Sparse reeds and flowers follow the authored shoreline, never a box.
        for index in range(0,len(points),5):
            x,y=points[index]
            for _ in range(4):
                px,py=x+rng.randrange(-13,14),y+rng.randrange(-10,11)
                pygame.draw.line(self.ground,(121,145,110),(px,py),(px+rng.randrange(-3,4),py-rng.randrange(4,12)),1)
            if index%15==0:
                pygame.draw.circle(self.ground,rng.choice(((191,173,146),(162,151,158),(199,193,154))),(x+5,y-6),2)

    def _pavilion(self,center,radius=26):
        x,y=map(round,center)
        pygame.draw.ellipse(self.ground,(127,133,107),(x-radius,y-8,radius*2,20))
        for dx in (-radius*.65,radius*.65): pygame.draw.line(self.ground,(103,98,77),(x+dx,y),(x+dx,y-27),4)
        roof=[(x+math.cos(i*math.tau/8)*radius,y-27+math.sin(i*math.tau/8)*radius*.45) for i in range(8)]
        pygame.draw.polygon(self.ground,(112,114,91),roof)
        pygame.draw.aalines(self.ground,(77,91,76),True,roof)
        for point in roof: pygame.draw.aaline(self.ground,(147,143,111),(x,y-32),point)

    def _lake_feature(self,feature,rng):
        x,y=pixel_points([feature['tile']])[0]
        kind=feature['kind']
        if kind=='pavilion': self._pavilion((x,y),30)
        elif kind=='pier':
            pygame.draw.rect(self.ground,(157,132,99),(x-22,y-16,65,32))
            for px in range(round(x-22),round(x+43),8): pygame.draw.line(self.ground,(118,113,91),(px,y-16),(px,y+16),1)
        elif kind=='steps':
            for i in range(6):
                pygame.draw.arc(self.ground,(189-i*5,182-i*4,154-i*3),(x-65+i*6,y-38+i*5,130-i*12,76-i*8),0,math.pi,4)
        else:
            for _ in range(30):
                px,py=x+rng.randrange(-38,39),y+rng.randrange(-26,27)
                pygame.draw.circle(self.ground,rng.choice(((178,167,133),(159,141,144),(126,150,108))),(round(px),round(py)),3)

    def _building(self,b,rng):
        rect=pygame.Rect(b["rect"].pixels())
        if b.get("under_construction"):
            self.draw_worksite(rect)
            return
        pygame.draw.rect(self.ground,(204,200,179),(rect.left-3,rect.bottom-3,rect.width+6,12),border_radius=3)
        original=self.facades[b["id"]]
        if b["id"] in FIRST_FLOORS:
            silhouette = rect.inflate(0, 26).move(0,-13)
            sprite = exterior(b["id"],original,silhouette.size)
            faded = sprite.copy()
            faded.set_alpha(135)
            far=pygame.Vector2(27,17)
            cast=pygame.Surface((rect.w+54,rect.h+60),pygame.SRCALPHA)
            foot=pygame.Rect(4,5,rect.w,rect.h)
            pygame.draw.polygon(cast,(22,32,34,71),(foot.topleft,foot.topright,far+foot.topright,far+foot.bottomright,far+foot.bottomleft,foot.bottomleft))
            self.ground.blit(cast,(rect.x-4,rect.y-5))
            shadow = pygame.Surface((rect.width+16,23),pygame.SRCALPHA)
            pygame.draw.ellipse(shadow,(52,62,49,100),shadow.get_rect())
            self.ground.blit(shadow,(rect.left-4,rect.bottom-19))
            self.building_layers[b["id"]] = (silhouette, sprite, faded)
        else:
            self.ground.blit(pygame.transform.smoothscale(original,rect.size),rect)
        door=self.door(b)
        pygame.draw.rect(self.ground,(220,215,194),(door.x-27,rect.bottom-3,54,13))
        pygame.draw.line(self.ground,(174,171,153),(door.x-27,rect.bottom+4),(door.x+27,rect.bottom+4),1)
        # Explicit approaches follow the plan; never draw a shortcut through a lake.
        points=[door]+pixel_points(b.get('access',[]))
        if len(points)>1:
            self._paint_path(points,23,rng)
            self.paths.append(({'width':23/TILE},points))

    def draw_worksite(self, rect):
        surface = self.ground
        pygame.draw.rect(surface, (150, 133, 110), rect, border_radius=4)
        slab = rect.inflate(-28,-38).move(0,-6)
        pygame.draw.rect(surface, (104, 100, 94), slab.move(0,9))
        pygame.draw.rect(surface, (157, 155, 146), slab)
        for y in (slab.top+4, slab.centery, slab.bottom-4):
            pygame.draw.line(surface, (112, 113, 105), (slab.left,y), (slab.right,y), 3)
            for x in range(slab.left+8,slab.right,33):
                pygame.draw.rect(surface, (95, 98, 92), (x-2,y-15,8,20))
                pygame.draw.line(surface, (205, 204, 188), (x,y-15), (x,y+2), 3)
                pygame.draw.line(surface, (110, 68, 52), (x+2,y-21), (x+2,y-13), 2)
        for i in range(5):
            step = pygame.Rect(rect.centerx-30+i*2, slab.bottom-13+i*4, 50-i*2, 4)
            pygame.draw.rect(surface, (182-i*8, 178-i*8, 159-i*7), step)
        fence = pygame.Rect(rect.left+2, rect.bottom-21, rect.width-4, 20)
        pygame.draw.rect(surface, (76, 100, 88), fence)
        pygame.draw.rect(surface, (106, 127, 111), rect, 2)
        for x in range(fence.left+2, fence.right, 5):
            pygame.draw.line(surface, (99, 117, 105), (x,fence.top+1), (x,fence.bottom-2))
        pygame.draw.line(surface, (211, 165, 88), (fence.left,fence.top),(fence.right,fence.top), 2)
        gate = pygame.Rect(rect.centerx-23,fence.top+3,46,16)
        pygame.draw.rect(surface, (61, 69, 64), gate)
        pygame.draw.line(surface, (214, 173, 88), gate.topleft, gate.bottomright, 2)
        pygame.draw.line(surface, (214, 173, 88), gate.bottomleft, gate.topright, 2)

    def door(self,b):
        rect=pygame.Rect(b["rect"].pixels())
        return pygame.Vector2(rect.centerx,rect.bottom+17)

    def facade_window_sill(self, key, world_x):
        rect, sprite, _ = self.building_layers[key]
        x = round(world_x - rect.x)
        if not 15 <= x < rect.width - 15:
            return None
        for y in range(rect.height - 21, round(rect.height * .60), -3):
            if all(sprite.get_at((sx, sy)).a > 190
                   for sx in (x-14, x, x+14) for sy in (y-19, y-9, y+3)):
                return rect.x + x, rect.y + y
        return None

    @staticmethod
    def tree_buckets(rect):
        for y in range(rect.top // TREE_CELL, (rect.bottom - 1) // TREE_CELL + 1):
            for x in range(rect.left // TREE_CELL, (rect.right - 1) // TREE_CELL + 1):
                yield x, y

    def collides(self,rect):
        if rect.left<10 or rect.top<10 or rect.right>WORLD_WIDTH-10 or rect.bottom>WORLD_HEIGHT-10: return True
        if rect.collidelist(self.collision_rects)>=0: return True
        if any(rect.collidelist(self.tree_cells.get(cell, ())) >= 0 for cell in self.tree_buckets(rect)): return True
        size=rect.size
        if size not in self.body_masks: self.body_masks[size]=pygame.Mask(size,fill=True)
        return self.water_mask.overlap(self.body_masks[size],rect.topleft) is not None

    def camera_for(self,x,y):
        return pygame.Rect(max(0,min(WORLD_WIDTH-INTERNAL_WIDTH,round(x-INTERNAL_WIDTH/2))),max(0,min(WORLD_HEIGHT-INTERNAL_HEIGHT,round(y-INTERNAL_HEIGHT/2))),INTERNAL_WIDTH,INTERNAL_HEIGHT)

    def draw_view(self,target,camera,actors,state,moving,tick,riding_bike=False,enemies=(),survivors=(), *,
                  clear_view=False, windows=None, rain_strength=0):
        if hasattr(target,"ground"): target.ground(self.ground,camera)
        else: target.blit(self.ground,(0,0),camera)
        if getattr(self,"underfoot",None):self.underfoot()
        if rain_strength:
            draw_rain_impacts(target, camera, self.water_mask, tick, rain_strength)
        layers=[]
        for key, (rect, solid, faded) in self.building_layers.items():
            if camera.colliderect(rect):
                points = ((round(state.player_x)-rect.x, round(state.player_y)-rect.y-h) for h in (6, 23, 44))
                local = solid.get_rect()
                occludes = state.player_y < rect.bottom and any(
                    local.collidepoint(point) and solid.get_at(point).a > 140 for point in points
                )
                layers.append((rect.bottom,"building",(key, rect, faded if occludes else solid)))
        tree_view=camera.inflate(280,320)
        for x,y,image in self.trees:
            if tree_view.collidepoint(x,y): layers.append((y,"tree",(x,y,image)))
        for actor in actors:
            x,y=tile_center(actor["tile"])
            if camera.inflate(100,100).collidepoint(x,y): layers.append((y,"npc",actor))
        for actor in survivors:
            if camera.inflate(100,100).collidepoint(actor.position):
                layers.append((actor.position[1],"survivor",actor))
        for enemy in enemies:
            if camera.inflate(160,160).collidepoint(enemy.position):
                layers.append((enemy.position[1],"zombie",enemy))
        layers.append((state.player_y,"player",None))
        for _,kind,value in sorted(layers, key=lambda layer:layer[0]):
            if kind=="tree":
                x,y,image=value
                rect = image.get_rect(midbottom=(x, y + 12))
                player_x, player_y = round(state.player_x), round(state.player_y)
                occludes = player_y <= y and any(
                    rect.collidepoint(player_x, player_y - height)
                    and image.get_at((player_x - rect.x, player_y - height - rect.y)).a > 120
                    for height in (12, 35, 54)
                )
                if occludes:
                    image.set_alpha(107)
                target.blit(image, rect.move(-camera.x, -camera.y))
                if occludes:
                    image.set_alpha(255)
            elif kind=="building":
                key, rect, image = value
                target.blit(image,rect.move(-camera.x,-camera.y))
                if windows and key in windows:
                    sill, status = windows[key]
                    point = pygame.Vector2(sill) - camera.topleft
                    draw_wall_window(target, point-(13, 0), point+(13, 0), status)
            elif kind=="zombie":
                self.characters.draw_zombie(target,pygame.Vector2(value.position)-pygame.Vector2(camera.topleft),value,tick)
            elif kind=="survivor" and value.kind=="stage_host":
                self.characters.draw_stage_host(target, pygame.Vector2(value.position)-camera.topleft, tick, value)
            elif kind=="survivor" and value.status=="collapsed":
                self.characters.draw_collapsed_student(target, pygame.Vector2(value.position)-camera.topleft)
            else:
                if kind=="player": x,y=state.player_x,state.player_y; appearance=state.appearance; facing=state.facing
                elif kind=="survivor":
                    x,y=value.position
                    appearance=self.characters.civilian_look(value)
                    facing=value.facing
                else:
                    x,y=tile_center(value["tile"])
                    appearance={"civilian": sum(map(ord,value["id"])) % 8}
                    facing="down"
                if kind=="player" and riding_bike:
                    bike_facing = facing
                    self.characters.draw_bike(target,(x-camera.x,y-camera.y),bike_facing,moving,tick,appearance)
                else:
                    self.characters.draw(target,(x-camera.x,y-camera.y),facing,moving if kind=="player" else value.moving if kind=="survivor" else False,appearance,tick,
                                         player=kind=="player",running=(kind=="player" and getattr(state, "running", False)
                                                  or kind=="survivor" and bool(getattr(value, "flee_from", ()))),
                                         stride=getattr(value, "stride", None) if kind=="survivor" else None,
                                         crouching=kind=="player" and getattr(state, "crouching", False))
        # Sparse restrained ripple motion, not floating pickup sparkles.
        for spec,points in self.water_shapes:
            water=pygame.Rect(min(x for x,y in points),min(y for x,y in points),1,1)
            water.width=max(x for x,y in points)-water.x
            water.height=max(y for x,y in points)-water.y
            if not water.colliderect(camera): continue
            for i in range(10):
                x=water.left+(i*83+tick//120)%max(1,water.width)
                y=water.top+(i*67)%max(1,water.height)
                if self.water_mask.get_at((x,y)) and self.water_mask.get_at((min(WORLD_WIDTH-1,x+12),y)):
                    pygame.draw.aaline(target,(153,183,177),(x-camera.x,y-camera.y),(x-camera.x+12,y-camera.y))

    def room_image(self,building,size):
        if self.rooms is None:
            room_sheet=load_image("room-plans-v5.png")
            w,h=room_sheet.get_width()//2,room_sheet.get_height()//2
            self.rooms=[room_sheet.subsurface((i%2*w,i//2*h,w,h)).copy() for i in range(4)]
        style=building.get("style","")
        index=0 if building["id"] in DORMS else 1 if "library" in building["id"] else 2 if style in ("dining","activity") else 3
        return pygame.transform.smoothscale(self.rooms[index],size)
