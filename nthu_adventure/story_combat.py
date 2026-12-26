"""Roguelike encounters played on the original story's campus geometry."""

from collections import deque
from dataclasses import replace
from math import ceil

from . import graphics as pygame
from pygame import Vector2

from .combat_animation import CombatAnimation
from .survival import FACING
from . import vfx_and_ui as ui
from .campus_roguelike import Growth, snapshot, recover, restore
from .story_bosses import CAMPAIGN_BOSSES, PATTERNS, ROSTER, TELLS, draw_cover
from .outbreak_content import AMMO, EQUIPMENT, QUALITY, SLOTS, TOOLS, WEAPONS, Arena
from .outbreak_run import FIELD, OutbreakRun, Shot, aim_at, clamp, direction_name

SKILLS=ui.ALL
FIGHTS = {"echo_log":(5,), "lock_log":(6,), "sealed":(6,8)}
PAPER = (240, 235, 218)
MUTED = (174, 185, 169)
GOLD = (233, 184, 106)
RED = (230, 117, 94)
BLUE = (114, 181, 197)
INK = (23, 33, 34)
BOSS_COLORS = {"spore":(181,216,105), "mimic": (211, 163, 220), "porter": (230, 177, 98), "zhe": (241, 110, 94)}
BOSS_ANIMATIONS = {"spore":"skill_spores","mimic": "voice", "porter": "rack", "zhe": "door"}
CUTIN_TIME = 1.37
PLAYBACK = {
    "chalk":("chalk",1.),"mend":("mend",1.),"slash": ("player", 2.56), "dodge": ("dodge", 1.62), "signal": ("voice", 2.10),
    "rack": ("rack", 1.07), "door": ("door", 1.19), "line": ("dodge", .95),
    "ring": ("hit", 1.85), "sparks": ("hit", 1.50),
}
GRID_STEP = 24
DIRECTIONS = ((GRID_STEP, 0), (-GRID_STEP, 0), (0, GRID_STEP), (0, -GRID_STEP))


def danger_disk(enemy):
    if enemy.attack.startswith("echo_"):
        skill=enemy.attack[5:]
        if skill in ("pulse","frost","plasma","brace","latch"):return enemy.position,136
        return enemy.target,104 if skill in ("fire","gravity","slam") else 78
    if enemy.attack=="pool":
        return enemy.target, 104 if enemy.phase==1 else 130
    if enemy.attack=="signal":
        return enemy.target, 92 if enemy.phase==1 else 122
    if enemy.attack in ("call","breach"):
        return enemy.target,69
    return enemy.position,65

def tell_progress(enemy):
    return 1.-enemy.windup/max(.001,enemy.windup,enemy.tell_duration or .8)

class CampusBattle(Growth,OutbreakRun):
    roster=CAMPAIGN_BOSSES
    def __init__(self, state, key, progress, collision, entry, doors=()):
        self.prepare(state)
        self.notice=("",0.)
        self.pose={}
        self.swing={}
        self.queued=None
        self.bonus_supply=None
        self.collision = collision
        self.doors = tuple(doors)
        self.nodes = ()
        self.paths = {}
        self.path_target = None
        waves = FIGHTS.get(key,())
        plan=state.boss_plan if key in FIGHTS else {}
        self.boss=plan.get("boss","")
        waves=() if plan.get("second") else tuple(max(1,round(n*self.rules.density)) for n in waves)
        self.layout = Arena(("", ""), plan.get("place",state.goal_area), key, waves, tuple(plan.get("cover",())), self.boss)
        weapon = "knife" if state.pack.get("knife") and not state.pack.get("bat") else "bat"
        super().__init__(f"{state.seed}/{key}", progress, weapon=weapon)
        self.section = int(key in ("lock_log", "sealed"))
        self.gold_vest = False
        recover(self,state.combat_build)
        self.last_hp=self.hp
        self.weapons.update(key for key in ("bat", "knife") if state.pack.get(key))
        self.add_layout(entry)

    @property
    def arena(self):
        return self.layout

    def add_layout(self, entry):
        field = FIELD.inflate(-36, -36)
        points = {(x, y) for x in range(field.left, field.right, GRID_STEP)
                  for y in range(field.top, field.bottom, GRID_STEP) if not self.blocked((x, y), 21)}
        if points:
            start = min(points, key=lambda point: (entry.distance_squared_to(point), point))
            neighbors = {point: tuple(self.links(point, points)) for point in sorted(points)}
            reachable = {start}
            queue = deque([start])
            while queue:
                for point in neighbors[queue.popleft()]:
                    if point not in reachable:
                        reachable.add(point)
                        queue.append(point)
            self.nodes = tuple(sorted(reachable))
            self.links_by_point = {point: neighbors[point] for point in self.nodes}
            self.position = Vector2(start)
        else:
            self.position = clamp(entry)

    def links(self, point, points):
        for dx, dy in DIRECTIONS:
            neighbor = point[0] + dx, point[1] + dy
            middle = point[0] + dx / 2, point[1] + dy / 2
            if neighbor in points and not self.blocked(middle, 21):
                yield neighbor

    def wall_rebound(self, origin):
        for reach in (24, 42, 62):
            for side in (Vector2(0,-1), Vector2(1,0), Vector2(0,1), Vector2(-1,0)):
                if self.blocked(origin+side*reach, 15) and not self.blocked(origin-side*30, 15):
                    return -side
        return super().wall_rebound(origin)

    def latch_door(self, origin):
        if self.doors:
            door = min(self.doors, key=origin.distance_squared_to)
            if origin.distance_squared_to(door) <= 240**2:
                return door
        return super().latch_door(origin)

    def use_tool(self,index,point):
        if self.status!="battle" or not 0<=index<len(self.tool_order):return False
        key=self.tool_order[index]
        def note(zh,en):
            self.notice=((zh,en),self.clock+1.65)
        if self.tool_wait:
            note("稍等一下再用","Tool cooling down")
            return False
        if not self.charges.get(key,0):
            note("已用完","No charges left")
            return False
        if key not in ("bandage","chalk"):return super().use_tool(index,point)
        rank=self.tools[key]
        power=1+.07*self.tree.get("gear",0)
        if key=="bandage":
            if self.hp>=100 and self.infection<=0 and self.state.injury_until<=self.state.elapsed:
                note("沒有傷口，已保留繃帶","No wounds. Bandage kept.")
                return False
            heal=min(100-self.hp,(30+8*(rank-1))*power)
            clean=min(self.infection,15+5*(rank-1))
            self.hp+=heal
            self.infection-=clean
            self.state.injury_until=0
            self.effect("mend",self.position,ui.MINT,.65,112)
            note(f"包紮   生命 +{heal:.0f}   感染 -{clean:.0f}",f"Bandage   HP +{heal:.0f}   INF −{clean:.0f}")
            self.sfx.append("quest")
        else:
            dest=self.advance(self.position,aim_at(Vector2(point)-self.position,self.look),min(210,self.position.distance_to(point)),14)
            radius=108+rank*26
            hits=[e for e in self.enemies if e.hp>0 and e.position.distance_to(dest)<=radius and self.line_clear(dest,e.position)]
            if not hits:
                note("落點附近沒有目標，已保留粉筆袋","No target in range. Chalk kept.")
                return False
            for e in hits:
                e.marked=(3+rank*1.8)*power
                e.concealed=False
                e.slow=max(e.slow,1.6+.4*rank)
            self.effect("chalk",dest,ui.GOLD,.58,radius*2)
            note(f"標記 {len(hits)} 名   緩速・受傷 +14%",f"Marked {len(hits)}   Slow / damage +14%")
            self.sfx.append("power")
        self.tool_wait=.66
        self.charges[key]-=1
        return True

    def directed_action(self, heading, direction, *, skill=None, heavy=False, tap=True):
        """Freeze the input at windup. Indoor hits use floor coordinates, poses use screen axes."""
        if skill is None:
            accepted = self.start_attack(self.position + direction * 100, heavy)
            recovering = 0 < self.attack_wait <= .23
            finishing_swing = 0 < self.swing.get("delay", 0) <= .12
            if (not accepted and tap and self.status == "battle"
                    and not self.heavy_windup and not self.case_carried
                    and (recovering or finishing_swing)):
                self.queued = (heading, Vector2(direction), heavy)
        else:
            if not 0 <= skill < len(self.skill_order):
                return False
            name=self.skill_order[skill]
            if self.skill_wait.get(name,0)>0:
                self.cue(name,"wait",.28)
                self.sfx.append("denied")
                return False
            reach = 225
            if self.skill_order[skill] in ("fire", "gravity"):
                # Keep the landing point on the chosen axis, even at close range.
                depths = []
                for e in self.enemies:
                    delta = e.position - self.position
                    depth = delta.dot(direction)
                    if (e.hp > 0 and 0 < depth <= 345 and abs(delta.cross(direction)) < 78
                            and self.line_clear(self.position,e.position)):
                        depths.append(depth)
                if depths:
                    reach = min(depths)
            accepted = self.use_skill(skill, self.position + direction * reach)
        if accepted:
            self.queued=None
            self.pose["d"] = list(FACING[heading])
        return accepted

    def start_attack(self,point,heavy):
        if self.status!="battle" or self.attack_wait>0 or self.swing or self.heavy_windup:return False
        if heavy and self.case_carried:return False
        self.look=aim_at(Vector2(point)-self.position,self.look)
        wind=(.14 if self.gold_hands else .26) if heavy else (.056 if self.weapon=="knife" else .09)
        if self.rush:wind*=.6
        if heavy:self.gold_hands=False
        self.swing=dict(delay=wind,heavy=bool(heavy),d=list(self.look))
        self.pose=dict(start=self.clock,wind=wind,d=list(self.look),duration=wind+(.31 if heavy else .16),heavy=bool(heavy))
        return True

    def use_skill(self,index,point):
        if not super().use_skill(index,point):return False
        self.swing={}
        self.cue(self.skill_order[index],"cast",.23)
        self.pose=dict(start=self.clock,wind=.025,d=list(self.look),duration=.32,cast=True)
        return True

    def _cast(self, index, point):
        if not 0 <= index < len(self.skill_order):
            return False
        key = self.skill_order[index]
        if key in ui.EXTRA:
            return ui.cast(self,key,point)
        origin = Vector2(self.position)
        first_effect = len(self.effects)
        if not super()._cast(index, point):
            return False
        if key in ("zigzag", "stalk", "wall", "relay") and origin != self.position:
            direction = (self.position-origin).normalize()
            center = origin.lerp(self.position, .5) if key in ("zigzag","stalk") else self.position.copy()
        else:
            direction = Vector2(self.look)
            center = Vector2(self.position)
        self.effects[first_effect:] = [effect for effect in self.effects[first_effect:]
                                       if effect.kind in ("number", "sparks")]
        radius={"latch":115+20*self.skills[key],"wall":110+10*self.skills[key],"return":110+20*self.skills[key],"counter":111,"brace":123,"pulse":110+24*self.skills[key],"slam":99+11*self.skills[key]}.get(key,97)
        self.effect("skill_"+key, center, (255, 230, 165), .49 if key!="pulse" else .69, radius*2.45, direction)
        self.skill_wait[key]*=self.state.factor("cooldown")*.91**self.mods.get(key,{}).get("haste",0)
        return True

    def line_clear(self,a,b):
        n=max(1,ceil(Vector2(a).distance_to(b)/9))
        return all(not self.blocked(Vector2(a).lerp(b,i/n),6) for i in range(1,n))

    def attack(self,direction,heavy):
        self.power_swing=heavy
        super().attack(direction,heavy)
        self.power_swing=False
        if self.rush>0:self.attack_wait*=.6

    def step(self,dt,move,aim,sprint=False,crouch=False):
        if self.status!="battle":return
        if self.swing:
            self.swing["delay"]-=dt*(.42 if self.freeze else 1.)
            if self.swing["delay"]<=0:
                direction=Vector2(self.swing["d"])
                heavy=self.swing["heavy"]
                self.swing={}
                self.attack(direction,heavy)
                self.attack_wait=max(.04,self.attack_wait-self.pose.get("wind",0))
                if self.pose:self.pose["start"]=self.clock-self.pose.get("wind",0)
        previous={k for k,v in self.skill_wait.items() if v>0}
        dodge_wait=self.dodge_wait
        ui.animate(self,dt)
        super().step(dt,move,aim,sprint,crouch)
        if self.status!="battle":
            self.queued=None
            return
        if self.queued and not (self.attack_wait or self.swing or self.heavy_windup):
            heading,direction,heavy=self.queued
            self.queued=None
            self.directed_action(heading,direction,heavy=heavy,tap=False)
        if dodge_wait and not self.dodge_wait:self.cue("dodge","ready",.32)
        for k in previous:
            if not self.skill_wait[k] and k in self.skill_order:
                self.cue(k,"ready",.48)
                self.sfx.append("ready")

    def blocked(self, point, size=11):
        x, y = point
        return (self.collision(pygame.Rect(round(x-size/2), round(y-size/3), size, max(8, size*2//3)))
                or super().blocked(point, size))

    def nearest_node(self, point):
        return min(self.nodes, key=Vector2(point).distance_squared_to)

    def pursuit_direction(self, origin, target):
        delta = target - origin
        distance = delta.length()
        if not self.nodes or self.clear_distance(origin, aim_at(delta), distance, 21) >= distance:
            return aim_at(delta)
        endpoint = self.nearest_node(target)
        if endpoint != self.path_target:
            self.path_target = endpoint
            self.paths = {endpoint: endpoint}
            queue = deque([endpoint])
            while queue:
                point = queue.popleft()
                for neighbor in self.links_by_point[point]:
                    if neighbor not in self.paths:
                        self.paths[neighbor] = point
                        queue.append(neighbor)
        source = self.nearest_node(origin)
        candidates = (source, self.paths[source], *self.links_by_point[source])
        reachable = []
        for point in dict.fromkeys(candidates):
            offset = Vector2(point) - origin
            distance = offset.length()
            if distance > 2 and self.clear_distance(origin, aim_at(offset), distance, 21) >= distance:
                reachable.append(point)
        waypoint = self.paths[source]
        if reachable:
            if waypoint not in reachable:
                waypoint = min(reachable, key=Vector2(self.paths[source]).distance_squared_to)
            return aim_at(Vector2(waypoint) - origin, aim_at(delta))
        return aim_at(delta)

    def spawn_position(self):
        if not self.nodes:
            return self.position.copy()
        points = [point for point in self.nodes if 112**2 <= self.position.distance_squared_to(point) <= 290**2]
        if not points:
            return Vector2(max(self.nodes, key=self.position.distance_squared_to))
        return Vector2(self.rng.choice(points))

    def new_enemy(self,kind,point,elite=False):
        super().new_enemy(kind,point,elite)
        e=self.enemies[-1]
        e.hp=e.max_hp=e.max_hp*self.state.factor("hp")
        e.speed*=self.state.factor("speed")
        if self.state.area=="campus":e.speed*=self.state.climate.infected_movement

    def boss_entry(self, hp):
        return self.spawn_position(), self.state.factor("boss_hp")*{"mimic": 265, "porter": 340, "zhe": 435,"spore":355}[self.boss]

    def sweep_origin(self, enemy, shift):
        if not self.nodes:
            return super().sweep_origin(enemy, shift)
        target = enemy.target + Vector2(0, shift*65)
        points = [point for point in self.nodes if 90**2 <= target.distance_squared_to(point) <= 215**2]
        point = Vector2(min(points, key=lambda p: abs(p[1]-target.y)) if points else enemy.position)
        return point, aim_at(target-point)

    def prepare_boss(self, enemy):
        # Each boss changes its tells and attack order after half health.
        attacks=PATTERNS[enemy.boss][enemy.phase-1]
        if self.rules.combos and enemy.phase==2: attacks+=("ring","double")
        plan=self.state.boss_plan
        if plan.get("activity") in ("sound_decoy","verify","recruit") and enemy.boss=="mimic":attacks+=("signal",)
        if plan.get("material")=="timber" and enemy.boss=="spore":attacks+=("pool",)
        offset=plan.get("pattern",0)
        enemy.attack=attacks[(enemy.pattern+offset)%len(attacks)]
        if plan.get("echo"):
            skills=plan["echo"]["skills"]
            enemy.attack="echo_"+skills[enemy.pattern%len(skills)]
        enemy.pattern += 1
        self.sfx.append("tell_"+enemy.boss)
        enemy.target = Vector2(self.position)
        enemy.facing = direction_name(enemy.target-enemy.position)
        enemy.tell_duration = enemy.windup = self.rules.tell*{"pool":1.05,"signal": .94, "rack": .9, "breach": .8, "double": .72}.get(enemy.attack, .66)

    def rack_lanes(self, enemy):
        return [self.sweep_origin(enemy, shift) for shift in ((-1, 1) if enemy.phase == 1 else (-1, 0, 1))]

    def boss_attack(self, enemy):
        shots_before=len(self.shots)
        self.sfx.append("boss_strike")
        center, radius = danger_disk(enemy)
        self.effect("impact",center,BOSS_COLORS[enemy.boss],.47,radius*2.65)
        self.shock=(enemy.target.copy(),aim_at(enemy.target-enemy.position))
        if enemy.attack.startswith("echo_"):
            skill=enemy.attack[5:]
            heading=aim_at(enemy.target-enemy.position)
            self.sfx.append("cast_"+skill)
            self.effect("skill_"+skill,center,ui.ICE,.68,radius*2.45,heading)
            if skill in ("wall","relay","zigzag","stalk","counter","rush","slam"):
                enemy.position=self.advance(enemy.position,heading,min(200,enemy.position.distance_to(center)),18)
            if skill=="fire":
                self.zones.append(dict(key="spores",p=list(center),age=0.,life=2.7,tick=0.,r=radius,power=1))
            if self.position.distance_to(center)<=radius and self.line_clear(center,self.position) and self.line_clear(enemy.position,center):
                self.hurt_player(16+enemy.phase*2,6,source=enemy.position,boss=True)
                if skill in ("gravity","frost","plasma","pulse") and not self.state.creator:
                    self.position=self.move(self.position,aim_at(self.position-center)*(-48 if skill=="gravity" else 32))
            enemy.rest,enemy.cooldown=.68,.89
        elif enemy.attack=="pool":
            self.zones.append(dict(key="spores",p=list(enemy.target),age=0,life=4.2,tick=0,r=radius,power=1))
            self.effect("skill_spores",enemy.target,BOSS_COLORS["spore"],1.2,radius*2.4)
            enemy.rest,enemy.cooldown=.57,.82
        elif enemy.attack == "signal":
            tone = BOSS_COLORS["mimic"]
            self.effect("signal", enemy.target, tone, .58, radius)
            if self.position.distance_to(enemy.target) <= radius and self.line_clear(enemy.target,self.position):
                self.hurt_player(18, 9,source=enemy.target,boss=True)
            enemy.rest, enemy.cooldown = .59, .72
        elif enemy.attack == "rack":
            tone = BOSS_COLORS["porter"]
            for origin, heading in self.rack_lanes(enemy):
                self.shots.append(Shot(origin, heading * (430 + 58*enemy.phase), 19, tone, .78,
                                       "bed", friendly=False, pierce=1))
                self.effect("rack", origin + heading*85, tone, .78, 270, heading)
            enemy.rest, enemy.cooldown = .63, .8
        else:
            if enemy.boss in ("mimic", "zhe"):
                name = BOSS_ANIMATIONS[enemy.boss]
                direction = aim_at(enemy.target-enemy.position)
                pivot = enemy.target if enemy.attack in ("call", "breach") else enemy.position + direction*31
                kind = "signal" if name == "voice" else "door"
                self.effect(kind, pivot, BOSS_COLORS[enemy.boss], .88, 150 if kind == "door" else 102, direction)
            super().boss_attack(enemy)

        for shot in self.shots[shots_before:]:shot.boss_source=True
        enemy.rest*=self.rules.recovery
        enemy.cooldown*=self.rules.recovery

    def interact(self):
        plan=self.state.boss_plan
        if plan.get("echo"):
            boss=next((e for e in self.enemies if e.boss and e.phase==2 and e.hp>0),None)
            if boss and self.position.distance_to(boss.position)<116 and self.line_clear(self.position,boss.position):
                self.state.event_progress["old_rescue"]=True
                self.effect("mend",boss.position,ui.MINT,.82,135)
                self.enemies.remove(boss)
                self.boss_defeated=True
                self.sfx.append("quest")
                return True
        if plan.get("kit") and self.position.distance_to(plan["kit"])<=51:
            k=plan.get("supply","bandage")
            self.charges[k]=min(6,self.charges.get(k,0)+2)
            plan["kit"]=[]
            self.sfx.append("quest")
            self.notice=(("拿到"+TOOLS[k][0],"Picked up "+TOOLS[k][1]),self.clock+1.6)
            return True
        return super().interact()

    def wave_supply_point(self, x, y):
        return Vector2(self.nearest_node((x, y))) if self.nodes else self.position.copy()

    def finish_arena(self):
        for drop in tuple(self.drops):
            self.collect(drop)
        self.status = "cleared"

    def build(self):
        return snapshot(self)


class StoryCombat:
    def __init__(self, game):
        self.game = game
        self.run = None
        self.camera = self.floor = None
        self.battle_room = None
        self.battle_cover = ()
        self.battle_closed = ()
        self.offset = Vector2()
        self.animation = CombatAnimation()
        self.cutin = 0.
        self.cutin_phase = 0
        self.page = ""
        self.tab = "weapon"
        self.selection = ""
        self.chain = 0
        self.chain_until = 0.

    @property
    def canvas(self):
        return self.game.canvas

    def t(self, chinese, english):
        return english if self.game.localizer.language == "en" else chinese

    def name(self, record):
        return self.t(record[0], record[1])

    @property
    def facing(self):
        return getattr(self, "walk_facing", None) or direction_name(self.run.look)

    def to_world(self, point):
        if self.floor is not None:
            return self.floor.move_direction(Vector2(point) - self.floor.origin) / self.floor.scale
        return Vector2(point) + self.offset

    def to_screen(self, point):
        return self.floor.point(point) if self.floor is not None else Vector2(point) - self.offset

    def collides(self, rect):
        if self.battle_room is None:
            return self.game.world.collides(rect.move(self.offset))
        if self.floor:
            point = self.to_world(rect.center)
            up = self.to_world((rect.centerx,rect.top))-point
            side = self.to_world((rect.left,rect.centery))-point
            rect = pygame.Rect(0,0,max(6,round(2*(abs(up.x)+abs(side.x)))),
                                     max(6,round(2*(abs(up.y)+abs(side.y)))))
            rect.center = point
        return (self.battle_room.hit(rect,combat_cover=self.battle_cover)
                or any(section.bounds.colliderect(rect) for section in self.battle_closed))

    def start(self, key, action=""):
        state = self.game.run_state
        if key in state.cleared_fights:
            if state.pending_fight == key:
                state.pending_fight = state.fight_action = ""
                state.boss_save = {}
            return False
        if key not in FIGHTS:
            self.game.field.encounter(key)
            return False
        plan=self.game.director.plan(state,key,action)
        if plan.get("tracking"):return True
        self.camera = self.game.world.camera_for(*state.position) if state.area == "campus" else None
        self.offset = Vector2(self.camera.topleft) if self.camera is not None else Vector2()
        self.floor = self.game.first_floors.get(state.area)
        self.battle_room = self.game.rooms.get(state.area)
        self.battle_closed = self.game.closed_sections()
        self.battle_cover = ()
        if self.battle_room:
            if "furniture" not in plan:
                plan["furniture"] = [] if "cover" in plan else self.battle_room.battle_cover(state.position,self.battle_closed)
            self.battle_cover = tuple(pygame.Rect(rect) for rect in plan["furniture"])
        if state.area == "campus":
            doors = [point for point in self.game.slots.doors.values() if self.camera.collidepoint(point)]
        else:
            room = self.game.rooms[state.area]
            doors = [room.entry, *(section.approach for section in room.sections.values())]
            if state.area in self.game.slots.side_entries:
                doors.append(self.game.slots.side_entries[state.area])
        self.game.director.terrain(plan,self.to_screen(state.position),self.collides)
        if self.game.field.run: self.game.field.save(state)
        self.run = CampusBattle(state, key, self.game.outbreak.progress, self.collides,
                                self.to_screen(state.position), (self.to_screen(point) for point in doors))
        if self.run.nodes and "kit" not in plan:
            candidates=[node for node in self.run.nodes if 98<self.run.position.distance_to(node)<222]
            if candidates:plan["kit"]=list(candidates[plan["seed"]%len(candidates)])
        if state.boss_save:
            restore(self.run,state.boss_save)
        elif plan["second"]:
            self.run.spawn_boss()
            boss=self.run.enemies[-1]
            boss.hp,boss.max_hp,boss.phase=plan["hp"],plan["maximum"],2
        state.pending_fight, state.fight_action = key, action
        self.walk_facing = state.facing
        self.game.scene = "combat"
        self.game.buttons.clear()
        self.animation.load()
        self.cutin = 0.
        self.cutin_phase = state.boss_save.get("cutin_phase",0)
        self.cutin=state.boss_save.get("cutin",0.)
        self.game.store.save(state)
        self.page = ""
        self.selection = ""
        self.chain = 0
        self.chain_until = 0
        self.game.sound("warning")
        return True

    def finish(self):
        state = self.game.run_state
        key, action = state.pending_fight, state.fight_action
        state.pending_fight = state.fight_action = ""
        plan=state.boss_plan
        state.position=tuple(plan["start"])
        state.area=plan["start_area"]
        if self.run.status!="result":
            state.boss_history.append(plan["boss"])
            state.event_progress.setdefault("sightings",[]).append(dict(
                name=list(self.game.director.identity(state)),event=plan["event"],place=plan.get("origin_place",plan["place"])))
        state.boss_plan={}
        state.boss_save={}
        state.trail.clear()
        if self.run.status == "result":
            state.death = "bite" if self.run.reason == "infection" else "combat"
            self.game.resume_run = None
            self.game.scene = "death"
        else:
            state.cleared_fights.append(key)
            state.combat_build = self.run.build()
            self.game.field.bind(state)
            self.game.field.run.safe=2.
            self.game.remember_skills(self.run.state,self.run.skills)
            self.game.scene = "play"
            if action:
                self.game.resolve(action)
            elif key == "opening":
                self.game.notify("route.outbreak")
                self.game.announce_infection_phase()
            else:
                self.game.read_story(key)
            self.game.sound("quest")
        self.game.store.save(state)
        self.run = None
        self.game.buttons.clear()

    def movement(self):
        keys = self.game.desktop.keys if self.game.desktop else pygame.key.get_pressed()
        move = Vector2(int(keys[pygame.K_d] or keys[pygame.K_RIGHT])-int(keys[pygame.K_a] or keys[pygame.K_LEFT]),
                       int(keys[pygame.K_s] or keys[pygame.K_DOWN])-int(keys[pygame.K_w] or keys[pygame.K_UP]))
        return move, bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]), bool(keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL])

    @property
    def zoom(self):
        return 1.105 if self.game.desktop and self.floor else 1.

    def aim(self,mouse):
        center=Vector2(640,360)
        return center+(Vector2(mouse)-center)/self.zoom

    def update(self, dt):
        run = self.run
        if run.status in ("result","cleared"):
            self.finish()
            return
        if self.page:
            run.queued=None
            return
        if self.cutin > 0:
            run.queued=None
            self.cutin = max(0, self.cutin-dt)
            return
        if run.status!="battle":return
        move, running, crouching = self.movement()
        if move:
            self.walk_facing = direction_name(move)
        aim = run.position + Vector2(FACING[self.facing])*225
        before = tuple((enemy, enemy.hp) for enemy in run.enemies)
        health = run.hp
        if self.game.attack_pointer_clear(self.game.mouse()):
            left, _, right = self.game.desktop.buttons if self.game.desktop else pygame.mouse.get_pressed()
            if left or right:
                self.directed(heavy=right,tap=False)
        running=running and self.game.run_state.stamina>2
        weather=run.state.climate if run.state.area=="campus" else None
        cost=15*(weather.sprint_cost if weather else 1)
        recovery=0 if run.dodge_wait>.85 else 10*run.state.stamina_gain
        run.state.stamina=max(0,min(100,run.state.stamina+dt*(-cost if running and move else recovery)))
        start=run.position.copy()
        run.step(dt, move, aim, running, crouching)
        if move:self.game.footsteps(run,start.distance_to(run.position),running,crouching)
        run.move_response=Vector2(move).normalize() if move else Vector2()
        ui.audio(self.game,run)
        if run.status=="upgrade" or int(run.clock/8)!=int((run.clock-dt)/8):self.game.store.save(self.game.run_state)
        hits = sum(enemy.hp < hp for enemy, hp in before)
        if hits:
            self.chain = self.chain + hits if run.clock < self.chain_until else hits
            self.chain_until = run.clock + 1.45
        if run.hp < health:
            if run.hp<=30:self.game.phone.data["crack"]=True
            self.chain=0
        boss = next((enemy for enemy in run.enemies if enemy.boss), None)
        # A pending draft must be confirmed before a phase transition can detach this battle.
        if run.status=="upgrade":return
        if boss and boss.phase > self.cutin_phase:
            self.game.run_state.boss_plan["phase"]=boss.phase
            if boss.phase==2 and self.game.director.retreat(run,boss):return
            if boss.phase==2 and run.props and boss.boss in ("porter","zhe"):
                broken=run.props.pop(0)
                run.effect("skill_slam",broken.center,GOLD,.7,162)
                self.game.run_state.boss_plan["cover"]=[list(o) for o in run.props]
                pos=run.position.copy()
                run.add_layout(pos)
                run.position=pos
                run.path_target=None
            self.cutin_phase = boss.phase
            self.cutin = CUTIN_TIME if boss.phase == 1 else CUTIN_TIME*.72
            self.game.store.save(self.game.run_state)
            self.game.sound("tell_"+boss.boss)
        if run.status in ("result", "cleared"):
            self.finish()

    def key(self, key):
        run = self.run
        if self.cutin:
            if key in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_SPACE):
                self.cutin = 0.
            return
        if key == pygame.K_ESCAPE:
            run.queued=None
            self.page = "" if self.page else "pause"
        elif self.page == "bag":
            if key == pygame.K_b:
                self.page = ""
        elif not self.page:
            numbers = (pygame.K_1, pygame.K_2, pygame.K_3)
            if run.status == "upgrade":
                if key in numbers:
                    self.select_upgrade(numbers.index(key))
                elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.confirm_upgrade()
                return
            if key == pygame.K_b:
                self.page = "bag"
            elif key == pygame.K_SPACE:
                move, _, _ = self.movement()
                run.dodge(move or Vector2(FACING[self.facing]))
            elif key in (pygame.K_q,pygame.K_e,pygame.K_c):
                self.directed(skill=(pygame.K_q,pygame.K_e,pygame.K_c).index(key))
                ui.audio(self.game,run)
            elif key in (pygame.K_z, pygame.K_x):
                run.use_tool(int(key == pygame.K_x), self.aim(self.game.mouse()))
            elif key in (pygame.K_f, pygame.K_RETURN):
                run.interact()
            elif key == pygame.K_r:
                weapons = sorted(run.weapons)
                run.equip(weapons[(weapons.index(run.weapon)+1) % len(weapons)])
            elif key == pygame.K_t:
                ammo = tuple(AMMO)
                run.ammo = ammo[(ammo.index(run.ammo)+1) % len(ammo)]

    def directed(self, **action):
        self.walk_facing = self.game.attack_facing(self.facing)
        return self.run.directed_action(self.walk_facing, Vector2(FACING[self.walk_facing]), **action)

    def attack(self, mouse, button):
        if not self.page and not self.cutin and self.game.attack_pointer_clear(mouse):
            self.directed(heavy=button == 3)

    def select_upgrade(self, index):
        r=self.run
        if r.status=="upgrade" and 0<=index<len(r.choices):
            r.choice_index=index
            self.game.store.save(self.game.run_state)

    def choose(self,index):
        self.run.choose(index)
        self.game.remember_skills(self.run.state,self.run.skills)
        self.game.store.save(self.game.run_state)

    def confirm_upgrade(self):
        from types import SimpleNamespace
        r=self.run
        if r.status!="upgrade" or not 0<=r.choice_index<len(r.choices):
            return
        preview=SimpleNamespace(state=r.state,choices=list(r.choices),skills=dict(r.skills),choice_index=r.choice_index)
        self.choose(r.choice_index)
        self.game.buttons.clear()
        if self.game.desktop:
            self.game.desktop.buttons[:]=[False]*3
        self.game.upgrade_fade=(self,preview,.26)

    def action(self, command):
        verb, _, value = command.partition("/")
        if verb in ("pause", "bag", "resume"):
            self.page = "" if verb == "resume" else verb
        elif verb == "title":
            self.game.action("title")
            self.run = None
        elif verb == "pick":
            self.select_upgrade(int(value))
        elif verb == "confirm_pick":
            self.confirm_upgrade()
        elif verb == "tab":
            self.tab, self.selection = value, ""
        elif verb == "select":
            self.selection = value
        elif verb == "equip":
            self.run.equip(self.selection)
        elif verb == "assign":
            if self.tab!="skill" or (self is self.game.field and self.safe_room()):
                self.run.assign(self.tab,int(value),self.selection)
                self.game.store.save(self.game.run_state)
        elif verb == "spend":
            self.run.spend(self.tab, self.selection)

    def button(self, rect, label, action, mouse, **style):
        self.game.button(rect, label, "combat/" + action, mouse, **style)

    def draw(self, mouse):
        run = self.run
        state = self.game.run_state
        tick = pygame.time.get_ticks()
        outdoors = self.camera is not None
        self.game.world.characters.player_run=run
        self.game.world.underfoot=None
        if outdoors:
            enemies = [replace(enemy, position=enemy.position+self.offset) for enemy in run.enemies if not enemy.concealed]
            player = self.game.paper_actor(run.position+self.offset, self.facing)
            from .weather_art import RAIN_STRENGTH
            self.game.world.underfoot=lambda:self.ground_fx(Vector2)
            try:
                self.game.world.draw_view(self.canvas,self.camera,(),player,run.moving,tick,enemies=enemies,
                                          rain_strength=RAIN_STRENGTH.get(state.weather,0)*state.factor("visual"))
            finally:
                self.game.world.underfoot=None
        else:
            self.game.draw_interior(self.floor, tick, self.battle_closed, lighting=False, combat=self)
        plan=state.boss_plan
        draw_cover(self.canvas,run.props,not outdoors,plan.get("material","road"))
        if plan.get("kit"):
            from .ink_hud import image
            kit=plan["kit"]
            image(self.game,6 if plan.get("supply")=="bandage" else 7,kit,32)
            if run.position.distance_to(kit)<52:
                self.game.words(self.t("F 補給","F Take"),Vector2(kit)-(0,25),15,PAPER,True,"center")
        self.draw_effects()
        ui.feedback(self.game,run,Vector2)
        if self.game.desktop:self.canvas.fx.zoom=self.zoom
        self.game.paint_campus_light(tick, run.position, indoors=not outdoors)
        if self.cutin:
            self.draw_cutin()
            return
        self.draw_hud(mouse)
        if self.page == "pause":
            self.game.shade()
            self.game.panel((406, 207, 468, 326), INK)
            self.game.words(self.t("暫停", "Paused"), (640, 240), 28, PAPER, True, "center")
            self.button((442, 283, 396, 48), self.t("繼續戰鬥", "Resume fight"), "resume", mouse, accent=True)
            self.button((442, 349, 396, 48), self.t("儲存並回到首頁", "Save and return to title"), "title", mouse)
            self.game.button((442,412,396,48),self.game.tr("ui.settings"),"settings",mouse)
            self.game.words(self.t("讀檔後從目前戰況繼續", "Resume from this moment"), (640,493),
                            16, MUTED, False, "center")
        elif self.page == "bag":
            self.draw_bag(mouse)
        elif run.status == "upgrade":
            self.draw_upgrade(mouse)

    def draw_cutin(self):
        run = self.run
        boss = next((enemy for enemy in run.enemies if enemy.boss), None)
        if boss is None:
            return
        self.game.buttons.clear()
        name,hint=self.game.director.identity(self.game.run_state),ROSTER[boss.boss][1]
        duration = CUTIN_TIME if self.cutin_phase == 1 else CUTIN_TIME*.72
        phase = 1 - self.cutin / duration
        opacity = min(1, phase*7, (1-phase)*4)
        center = Vector2(640,360)+(boss.position-(640,360))*self.zoom
        self.game.shade((16, 24, 26, round(128*opacity)))
        self.animation.frame(self.canvas, BOSS_ANIMATIONS[boss.boss], center, 312, phase)
        self.game.world.characters.draw_zombie(self.canvas, center, replace(boss,windup=.3), pygame.time.get_ticks())
        tone = BOSS_COLORS[boss.boss]
        from .ink_hud import wash
        wash(self.game,(186,477,908,174))
        pygame.draw.rect(self.canvas, tone, (605, 520, 70, 2), border_radius=1)
        self.game.words(self.name(name), (640, 539), 29, PAPER, True, "midtop")
        label = self.name(hint) if self.cutin_phase == 1 else self.name(TELLS[PATTERNS[boss.boss][1][0]])
        if self.game.run_state.boss_plan.get("recognized"):label=self.t("是照片裡那個人。阿哲！","The one from the photograph. A-Zhe!")
        if self.game.run_state.boss_plan.get("echo"):
            label=self.t("這件外套你見過。半血後靠近按 F，試著叫醒對方。","That jacket looks familiar. At half health, approach and press F to bring them back.")
        self.game.words(label, (640, 588), 17, tone, True, "center")

    def ground_fx(self,project):
        r=self.run
        for z in r.zones:
            if z["key"]=="arc":continue
            p=project(z["p"])
            scale=(project(Vector2(z["p"])+(1,0))-p).length()
            width=round(z.get("r",0)*scale*2)
            if z["key"]=="fire" and z["age"]>.48:
                self.animation.frame(self.canvas,"embers",p,width*1.14,z["age"]%.99)
            if z["key"]=="spores":
                self.animation.cue(self.canvas,"disk",p,(width,width),BOSS_COLORS["spore"])
                self.animation.frame(self.canvas,"skill_spores",p,width*1.22,(z["age"]*.9)%.96)
        for e in r.effects:
            if e.kind in ("skill_frost","skill_slam","skill_pulse","skill_gravity","chalk","mend","skill_spores","ring"):
                p=project(e.point)
                d=project(e.point+e.direction)-p
                size=e.size*d.length()
                name=PLAYBACK.get(e.kind,(e.kind,1))[0]
                self.animation.frame(self.canvas,name,p,size,1-e.lifetime/e.duration)

    def draw_effects(self):
        run = self.run
        for enemy in run.enemies:
            if not enemy.boss or not enemy.windup:
                continue
            tone = BOSS_COLORS[enemy.boss]
            point = enemy.position
            direction = aim_at(enemy.target-point)
            progress=tell_progress(enemy)
            def lane(origin,heading,length,width):
                if self.game.desktop:
                    self.canvas.warning(6,origin+heading*length*.5,(length,width),tone,progress,heading.as_polar()[1])
                else:
                    self.animation.cue(self.canvas,"lane",origin,(ceil(length),width),tone,heading)
            if enemy.attack in ("dash","double","spot"):
                reach=(.51 if enemy.attack=="spot" else .41)*(474 if enemy.phase==1 else 570)
                distance = run.clear_distance(point,direction,reach,18)
                if distance > 2:
                    lane(point,direction,distance,82)
            elif enemy.attack in ("sweep","beds","rack"):
                lanes=run.rack_lanes(enemy) if enemy.attack=="rack" else [
                    run.sweep_origin(enemy,i) for i in ((-1,1) if enemy.attack=="beds" else (0,))]
                length=.78*(430+58*enemy.phase) if enemy.attack=="rack" else 2.8*(539 if enemy.phase==2 else 434)
                for origin,heading in lanes:
                    distance = run.clear_distance(origin,heading,length,18)
                    if distance > 2:
                        lane(origin,heading,distance,68)
            else:
                center,radius=danger_disk(enemy)
                if self.game.desktop:
                    if enemy.attack=="ring":
                        n=6 if enemy.phase==1 else 9
                        for i in range(n):
                            ray=direction.rotate(i*360/n)
                            lane(center+ray*radius,ray,158,22)
                    self.canvas.warning(5,center,(radius*2,radius*2),tone,progress)
                else:
                    self.animation.cue(self.canvas,"disk",center,(radius*2,radius*2),tone)

        for enemy in run.enemies:
            p=enemy.position
            if enemy.marked:ui.mark(self.game,p,enemy.marked,enemy.boss)
            if not enemy.boss and not enemy.concealed and (enemy.hp<enemy.max_hp or enemy.elite or p.distance_to(self.aim(self.game.mouse()))<52):
                ui.bar(self.game,p.x-22,p.y-68,44,4,enemy.hp/enemy.max_hp,GOLD if enemy.elite else RED)
        for device in run.devices:
            pygame.draw.rect(self.canvas, (87, 117, 109), device.rect, border_radius=4)
            pygame.draw.rect(self.canvas, (186, 208, 177), device.rect, 1, border_radius=4)
        for drop in run.drops:
            color = BLUE if drop.kind == "xp" else GOLD
            x, y = drop.point
            span = 3 if drop.kind in ("xp", "scrap") else 7
            pygame.draw.polygon(self.canvas, color, ((x,y-span),(x+span,y),(x,y+span),(x-span,y)))
        for shot in run.shots:
            if shot.style == "deflect":
                ui.draw_deflect(self.animation, self.canvas, shot.point, shot.velocity)
            elif shot.style == "bed":
                self.animation.frame(self.canvas, "rack", shot.point, 95, .31, aim_at(shot.velocity))
            else:
                if not shot.friendly:
                    pygame.draw.circle(self.canvas,INK,shot.point,10)
                    pygame.draw.circle(self.canvas,RED,shot.point,9)
                    pygame.draw.circle(self.canvas,PAPER,shot.point,5)
                else:
                    pygame.draw.circle(self.canvas,shot.tint,shot.point,5)
        for effect in run.effects:
            if effect.kind in ("skill_frost","skill_slam","skill_pulse","skill_gravity","chalk","mend","skill_spores","ring"):continue
            phase = 1 - effect.lifetime/effect.duration
            if effect.kind=="impact" and self.game.desktop:
                self.canvas.warning(7,effect.point,(effect.size,effect.size),effect.color,phase)
            elif effect.kind == "number":
                position = effect.point-(0, 53+27*phase)
                self.game.words(effect.text, position+(1, 2), 18, INK, True, "center")
                self.game.words(effect.text, position, 18, effect.color, True, "center")
            elif effect.kind.startswith("skill_"):
                self.animation.frame(self.canvas, effect.kind, effect.point-(0,29 if effect.kind=="skill_arc" else 0), effect.size, phase, None if effect.kind in ("skill_fire","skill_plasma") else effect.direction)
            elif effect.kind in PLAYBACK:
                name, scale = PLAYBACK[effect.kind]
                self.animation.frame(self.canvas, name, effect.point-(0,26 if effect.kind in ("slash","sparks") else 0), effect.size*scale, phase, effect.direction)

    def meter(self, rect, value, color):
        x, y, w, h = rect
        pygame.draw.rect(self.canvas, (59, 72, 70), rect, border_radius=3)
        if value > 0:
            pygame.draw.rect(self.canvas, color, (x,y,round(w*min(1, value)),h), border_radius=3)

    def draw_hud(self, mouse):
        run = self.run
        state = self.game.run_state
        g = self.game
        ui.vitals(self,25,23)

        if state.area != "campus":
            place = g.campus_name(state.area)
        elif state.boss_plan.get("second") or state.pending_fight == "opening":
            place = g.tr("ui.setting_campus")
        else:
            place = g.campus_name(state.goal_area)
        from .ink_hud import wash
        wash(g,(916,-9,434,128),(7,14,17,147))
        g.words(place, (1238, 35), 19, PAPER, True, "topright")
        if run.boss_started:
            g.words(self.t("追擊決戰","Final pursuit") if state.boss_plan.get("second") else self.t("封鎖區","Containment zone"),(1238,67),15,MUTED,False,"topright")
        else:g.words(self.t(f"清開前路  ·  第 {max(1,run.wave)} / {len(run.arena.waves)} 波",
                       f"Clear the way  ·  Wave {max(1,run.wave)} / {len(run.arena.waves)}"),
                (1238, 67), 15, MUTED, False, "topright")


        boss = next((enemy for enemy in run.enemies if enemy.boss), None)
        if boss:
            name,hint=self.game.director.identity(self.game.run_state),ROSTER[boss.boss][1]
            tone = BOSS_COLORS[boss.boss]
            wash(g,(306,-18,673,122),(7,15,19,192))
            g.words(self.name(name), (391, 37), 21, PAPER, True)
            g.words(self.t(f"第 {boss.phase} 階段", f"Phase {boss.phase}"), (891, 44), 14, tone, False, "topright")
            self.meter((392, 67, 496, 8), boss.hp/boss.max_hp, tone)
            if boss.windup:
                progress=tell_progress(boss)
                near_top=min(run.position.y,boss.position.y)<225
                y=551 if near_top and max(run.position.y,boss.position.y)<510 else 96
                wash(g,(426,y-21,428,57),(17,12,15,235),2)
                warning=self.name(ui.ALL[boss.attack[5:]]) if boss.attack.startswith("echo_") else self.name(TELLS.get(boss.attack,hint))
                g.words(warning, (640,y), 17, PAPER, True, "center")
                self.meter((495,y+17,290,4),progress,RED if progress>.7 else tone)
        if state.boss_plan.get("echo") and boss and boss.phase==2:
            g.fit_words(self.t("靠近按 F 喊出名字，救回對方","Move close and press F to call their name"),(640,594),17,560,GOLD,True,"center")
        if self.chain >= 2 and run.clock < self.chain_until:
            g.words(self.t(f"{self.chain} 連擊", f"{self.chain} hits"), (1219, 142), 28, GOLD, True, "topright")

        ui.slots(self,28,636)
        ui.tools(self,("Z","X"))
        if run.pickup:
            record = {"gear": EQUIPMENT, "weapon": WEAPONS, "tool": TOOLS}[run.pickup.kind][run.pickup.key]
            g.words("F  ·  "+self.name(record), (640, 606), 19, GOLD, True, "center")
        elif run.clock < 3.9:
            g.words(self.t("左鍵攻擊  ·  右鍵重擊  ·  空白鍵閃避", "LMB attack  ·  RMB heavy  ·  Space dodge"),
                    (640, 607), 17, PAPER, True, "center")

    def draw_upgrade(self,mouse):
        ui.upgrade(self,mouse)

    def draw_bag(self, mouse):
        g, run = self.game, self.run
        g.shade()
        from .field_notes import paper,PEN,GREY,STAMP,rule
        from .ink_hud import item,wash
        paper(g,(194,108,892,502))
        rule(g,230,173,815,GREY)
        from .field_notes import corners
        g.panel((644,234,396,282))
        corners(g,(644,234,396,282),(212,173,108))
        g.interface.mono(g.canvas,"NTHU   /   FIELD KIT",(230,567),14,STAMP)
        item(g,"pack",(254,142),48)
        g.words(self.t("戰鬥背包", "Combat kit"), (294, 126), 26, PEN, True)
        g.words(self.t(f"零件 {run.scrap}", f"{run.scrap} parts"), (1041, 138), 17, STAMP, True, "topright")
        tabs = (
            ("weapon", self.t("武器", "Weapons"), sorted(run.weapons), WEAPONS),
            ("skill", self.t("技能", "Skills"), list(run.skills), SKILLS),
            ("tool", self.t("道具", "Tools"), list(run.tools), TOOLS),
            ("gear", self.t("裝備", "Gear"), [key for key in SLOTS if key in run.owned_gear], EQUIPMENT),
        )
        for i, (key, title, items, records) in enumerate(tabs):
            self.button((230+i*204, 184, 180, 36), title, "tab/"+key, mouse, accent=self.tab == key)
        _, _, items, records = next(row for row in tabs if self.tab == row[0])
        if items and self.selection not in items:self.selection=items[0]
        if not items:g.words(self.t("尚未拾獲裝備","No equipment yet"),(235,251),17,GREY)
        for i, key in enumerate(items):
            x, y = 230 + (i%2)*201, 233+(i//2)*39
            rect=pygame.Rect(x,y,186,34)
            chosen=key==self.selection
            if chosen or rect.collidepoint(mouse):wash(g,rect,(142,55,37,185) if chosen else (60,92,84,188),2)
            item(g,key,(x+40,y+17),31)
            order=run.skill_order if self.tab=="skill" else run.tool_order if self.tab=="tool" else []
            label=("QEC" if self.tab=="skill" else "ZX")[order.index(key)] if key in order else "·"
            g.words(label,(x+9,y+16),15,STAMP,True,"midleft")
            g.fit_words(self.name(records[key]),(x+62,y+16),15,123,STAMP if chosen else PEN,chosen,"midleft")
            g.buttons.append((rect,"combat/select/"+key,True))
        if self.selection in items:
            record = records[self.selection]
            g.fit_words(self.name(record),(670,251),21,277,PAPER,True)
            item(g,self.selection,(988,269),51)
            if self.tab == "gear":
                rank = run.owned_gear[self.selection]
                g.words(self.name(QUALITY[rank]), (670, 295), 17, GOLD)
            else:
                g.lines(self.t(record[2], record[3]), (670, 292), 17, 348, MUTED)
            if self.tab=="skill":
                k=self.selection
                g.interface.mono(g.canvas,f"LV {run.skills[k]}   /   {ui.cooldown(run,k):.1f} s",(671,454),15,GOLD)
            if self.tab in ("weapon", "gear"):
                self.button((670, 386, 350, 39), self.t("裝備", "Equip"), "equip", mouse)
            if self.tab in ("weapon", "tool"):
                self.button((670, 442, 350, 39), self.t("用零件強化", "Improve with parts"), "spend", mouse)
            if self.tab in ("skill", "tool"):
                slots = ("Q", "E", "C") if self.tab == "skill" else ("Z","X")
                if self.tab=="skill":
                    slots=slots[:len(run.skill_order)]
                    if self is not self.game.field or not self.safe_room():
                        g.words(self.t("進入沒有感染者的室內才能調整順序","Reorder in a clear room"),(670,399),16,PAPER)
                        slots=()
                for index, slot in enumerate(slots):
                    self.button((670+index*109, 386, 96, 39), slot, "assign/"+str(index), mouse)
        self.button((815, 544, 205, 38), self.t("收起", "Close"), "resume", mouse, accent=True)

