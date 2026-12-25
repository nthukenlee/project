"""Deterministic combat, loot and campaign state for the outbreak runs."""

from dataclasses import dataclass, field
from math import ceil
from random import Random

import pygame
from pygame import Vector2

from .outbreak_content import AMMO, ARENAS, BOSSES, EQUIPMENT, ROUTES, SKILLS, SLOTS, TOOLS, TREE, WEAPONS


FIELD = pygame.Rect(69, 131, 1142, 464)
START = Vector2(FIELD.centerx, FIELD.bottom - 57)
LIGHT_CONTROL = Vector2(FIELD.right - 81, FIELD.bottom - 35)
MEDICAL_EXIT = Vector2(FIELD.right - 141, FIELD.bottom - 36)
WARD_DOOR = Vector2(FIELD.centerx, FIELD.top + 81)
MAX_MOBS = 53
KIND_STATS = {
    "wanderer": (37, 69, 8),
    "hunter": (33, 108, 10),
    "mimic": (50, 84, 11),
    "thrower": (51, 58, 9),
    "brute": (111, 47, 16),
}


def aim_at(delta, fallback=(1, 0)):
    vector = Vector2(delta)
    return vector.normalize() if vector.length_squared() > .001 else Vector2(fallback)


def clamp(point, rect=FIELD, margin=14):
    return Vector2(max(rect.left + margin, min(point[0], rect.right - margin)),
                   max(rect.top + margin, min(point[1], rect.bottom - margin)))


def close(a, b, radius):
    return a.distance_squared_to(b) <= radius * radius


@dataclass
class Progress:
    points: int = 0
    victories: int = 0
    tree: dict[str, int] = field(default_factory=dict)
    teacher: str = ""
    completed_campaigns: list[int] = field(default_factory=list)

    @classmethod
    def read(cls, data):
        saved = data.get("tree", {})
        return cls(max(0, int(data.get("points", 0))), max(0, int(data.get("victories", 0))),
                   {key: max(0, min(5, int(saved[key]))) for key in TREE if key in saved},
                   data.get("teacher", "") if data.get("teacher") in ("stage_saved", "stage_wait") else "",
                   [seed for seed in data.get("completed_campaigns", []) if isinstance(seed, int)])

    def buy(self, branch):
        if branch not in TREE or self.points < 1 or self.tree.get(branch, 0) >= 5:
            return False
        self.tree[branch] = self.tree.get(branch, 0) + 1
        self.points -= 1
        return True


@dataclass(eq=False)
class Enemy:
    kind: str
    position: Vector2
    hp: float
    speed: float
    damage: int
    max_hp: float
    elite: bool = False
    boss: str = ""
    facing: str = "down"
    moving: bool = False
    chasing: bool = False
    windup: float = 0.
    cooldown: float = 0.
    concealed: bool = False
    reveal: float = 0.
    stunned: float = 0.
    marked: float = 0.
    slow: float = 0.
    force: Vector2 = field(default_factory=Vector2)
    linked: object = None
    hit: float = 0.
    pattern: int = 0
    phase: int = 1
    target: Vector2 = field(default_factory=Vector2)
    attack: str = ""
    dash: float = 0.
    dash_direction: Vector2 = field(default_factory=Vector2)
    dash_hit: bool = False
    rest: float = 0.
    second_dash: bool = False
    uid: str = ""
    tell_duration: float = 0.


@dataclass(eq=False)
class Shot:
    point: Vector2
    velocity: Vector2
    damage: float
    tint: tuple
    lifetime: float
    style: str = ""
    friendly: bool = True
    bounce: int = 0
    pierce: int = 0
    wait: float = 0.
    hit: set = field(default_factory=set)
    skill: str = ""
    boss_source: bool = False


@dataclass
class Drop:
    kind: str
    point: Vector2
    value: int = 1
    key: str = ""


@dataclass
class Effect:
    kind: str
    point: Vector2
    color: tuple
    lifetime: float
    duration: float
    size: float
    direction: Vector2
    text: str = ""


@dataclass(eq=False)
class Device:
    kind: str
    point: Vector2
    direction: Vector2
    rank: int
    life: float
    wait: float = 0.
    cooldown: float = 0.
    origin: Vector2 = field(default_factory=Vector2)

    @property
    def rect(self):
        return pygame.Rect(round(self.point.x-31), round(self.point.y-10), 62, 20)


@dataclass
class Rescue:
    name: str
    point: Vector2
    goal: Vector2
    active: bool = False
    saved: bool = False
    down: bool = False
    hp: float = 55.
    hit: float = 0.
    pace: float = 98.


class OutbreakRun:
    roster=BOSSES
    def __init__(self, seed, progress, external=False, weapon="bat"):
        self.sfx = []
        self.active_skill = ""
        self.rng = Random(seed)
        self.seed = seed
        self.external = external
        self.tree = dict(progress.tree)
        self.previous_teacher = progress.teacher
        self.status = "intro"
        self.route = ""
        self.result = ""
        self.reason = ""
        self.awarded = False
        self.section = 0
        self.hp = 100.
        self.infection = 0.
        self.position = Vector2(START)
        self.look = Vector2(0, -1)
        self.moving = False
        self.attack_wait = self.dodge_wait = self.safe = self.freeze = self.shake = 0.
        self.heavy_windup = 0.
        self.committed_aim = Vector2()
        self.clock = 0.
        self.level = 1
        self.xp = self.scrap = self.kills = self.chain = self.best = 0
        self.chain_time = 0.
        self.weapon = weapon if weapon in WEAPONS else "bat"
        self.weapons = {self.weapon}
        self.weapon_level = {}
        self.ammo = "bank"
        self.ammunition = 6.
        self.skills = {"counter": 1}
        self.tools = {"bandage": 1, "chalk": 1}
        self.charges = {"bandage": 3, "chalk": 3}
        self.skill_order = ["counter"]
        self.tool_order = ["bandage", "chalk"]
        self.skill_wait = {}
        self.tool_wait = 0.
        self.gear = {}
        self.owned_gear = {}
        self.offer = []
        self.has_dose = True
        self.shared_dose = False
        self.pickup = None
        self.bonus_counter = 0.
        self.gold_vest = True
        self.gold_feet = False
        self.gold_hands = False
        self.light_shift = 0.
        self.votes = "1"
        self.load_arena("stage" if external else "lawn")

    @property
    def arena(self):
        return ARENAS[self.arena_key]

    @property
    def xp_target(self):
        return 9 + 4 * self.level

    @property
    def stage_clear(self):
        return self.status in ("route", "decision", "result", "stage_choice", "boss_choice")

    def stat(self, slot):
        rank = self.gear.get(slot)
        return EQUIPMENT[slot][-1][rank] / 100 if rank is not None else 0.

    def load_arena(self, key):
        self.arena_key = key
        self.wave = 0
        self.pending = []
        self.spawn_wait = 0.
        self.break_time = 1.25
        self.boss_started = False
        self.boss_defeated = False
        self.recovery_time = 10.
        self.light_shift = 0.
        self.position = Vector2(START)
        self.enemies = []
        self.shots = []
        self.devices = []
        self.effects = []
        self.drops = []
        self.rescues = []
        self.props = [pygame.Rect(rect) for rect in self.arena.props]
        self.case_point = Vector2(FIELD.left+152, FIELD.centery+4) if key == "clinic" else None
        self.case_carried = self.case_delivered = False
        self.attack_wait = self.heavy_windup = self.freeze = 0.
        self.status = "battle"
        self.pickup = None
        if key == "stage":
            self.position.x += -180 if self.votes == "1" else 180
            groups = ("一號組", "二號組")
            sides = (Vector2(164, 330), Vector2(1110, 320))
            for index in range(2):
                point = sides[index if self.votes == "1" else 1-index]
                self.rescues.append(Rescue(groups[index], point, Vector2(665, 566)))
        elif key in ("zhe", "clinic", "gate"):
            keyname = "柏廷" if key == "zhe" else "傷者"
            self.rescues.append(Rescue(keyname, Vector2(133, 348), Vector2(790, 565),
                                       hp=75 if self.shared_dose else 54, pace=141 if self.shared_dose else 107))
            if key == "gate" and self.previous_teacher:
                self.rescues.append(Rescue("野台組", Vector2(1121, 328), Vector2(934, 560), pace=133))

    def begin(self, vote="1"):
        self.votes = vote
        self.load_arena("stage" if self.external else "lawn")
        if self.external:
            self.infection = 14.

    def take_route(self, key):
        if self.status != "route" or key not in ROUTES:
            return
        self.route = key
        self.section = 1
        self.load_arena("porter" if key == "clinic" else "gym")

    def help_wounded(self, donate):
        if self.status != "decision":
            return
        self.has_dose = not donate
        self.shared_dose = donate
        self.hp = min(100., self.hp + (12 if donate else 20))
        self.section = 2
        self.load_arena(self.route)

    def complete(self, use_dose=False):
        if self.external:
            self.result = "stage_saved" if all(ally.saved for ally in self.rescues) else "stage_wait"
        elif self.route == "zhe":
            self.result = "zhe_saved" if use_dose and self.has_dose else "zhe_left"
            if use_dose:
                self.has_dose = False
        else:
            self.result = self.route if all(ally.saved for ally in self.rescues) else self.route+"_wait"
        self.status = "result"

    def effect(self, kind, point, color, life=.38, size=35, direction=(1, 0), text=""):
        self.effects.append(Effect(kind, Vector2(point), color, life, life, size, Vector2(direction), text))

    def spend(self, kind, key):
        cost = 3 if kind == "weapon" else max(2, 4 - self.tree.get("gear", 0) // 2)
        if self.scrap < cost:
            return False
        if kind == "weapon" and key in self.weapons and self.weapon_level.get(key, 1) < 3:
            self.weapon_level[key] = self.weapon_level.get(key, 1) + 1
        elif kind == "tool" and key in self.tools and self.tools[key] < 3:
            self.learn("tool", key)
        else:
            return False
        self.scrap -= cost
        return True

    def equip(self, key):
        if key in self.weapons:
            self.weapon = key
            self.heavy_windup = 0.
            return True
        if key in self.owned_gear:
            self.gear[key] = self.owned_gear[key]
            return True
        return False

    def learn(self, kind, key):
        if kind == "skill":
            self.skills[key] = min(3, self.skills.get(key, 0) + 1)
            if key not in self.skill_order and len(self.skill_order) < 3:
                self.skill_order.append(key)
        elif kind == "tool":
            self.tools[key] = min(3, self.tools.get(key, 0) + 1)
            self.charges[key] = min(6, self.charges.get(key, 0) + 3)
            if key not in self.tool_order and len(self.tool_order) < 2:
                self.tool_order.append(key)
        elif kind == "weapon":
            self.weapons.add(key)
            self.weapon_level[key] = min(3, self.weapon_level.get(key, 0) + 1)
        elif kind == "heal":
            self.hp = min(100., self.hp + 24)
            self.infection = max(0., self.infection - 14)

    def assign(self, kind, index, key):
        available, equipped = (self.skills, self.skill_order) if kind == "skill" else (self.tools, self.tool_order)
        if key not in available or index >= (3 if kind == "skill" else 2):
            return
        if key in equipped:
            old = equipped.index(key)
            if index < len(equipped):
                equipped[index], equipped[old] = equipped[old], equipped[index]
        elif index < len(equipped):
            equipped[index] = key
        elif index == len(equipped):
            equipped.append(key)

    def collect(self, drop):
        if drop not in self.drops:
            return False
        if drop.kind == "xp":
            self.xp += drop.value
        elif drop.kind == "scrap":
            self.scrap += drop.value
        elif drop.kind == "gear":
            self.owned_gear[drop.key] = max(drop.value, self.owned_gear.get(drop.key, -1))
            self.equip(drop.key)
        elif drop.kind == "weapon":
            self.learn("weapon", drop.key)
            self.equip(drop.key)
        elif drop.kind == "tool":
            self.learn("tool", drop.key)
        self.drops.remove(drop)
        if self.pickup is drop:
            self.pickup = None
        return True

    def light_switch_available(self):
        return (self.arena_key == "stage" and self.light_shift <= 0
                and close(self.position, LIGHT_CONTROL, 52)
                and any(enemy.boss == "spotlight" for enemy in self.enemies))

    def interact(self):
        if self.status != "battle":
            return False
        if self.light_switch_available():
            self.light_shift = 3.3
            self.effect("ring", LIGHT_CONTROL, (255, 212, 133), .55, 105)
            return True
        if self.case_carried and close(self.position, MEDICAL_EXIT, 57):
            self.case_carried = False
            self.case_delivered = True
            self.effect("ring", MEDICAL_EXIT, (137, 232, 191), .8, 96)
            return True
        if self.case_point is not None and not self.case_carried and not self.case_delivered and close(
                self.position, self.case_point, 63):
            self.case_carried = True
            return True
        for ally in self.rescues:
            if not (ally.saved or ally.down or ally.active) and close(self.position, ally.point, 60):
                ally.active = True
                self.effect("ring", ally.point, (116, 235, 184), .6, 88)
                return True
        if self.pickup:
            return self.collect(self.pickup)
        return False

    def drop_case(self):
        if self.status != "battle" or not self.case_carried:
            return False
        self.case_carried = False
        self.case_point = Vector2(self.position)
        return True

    def make_offer(self):
        pool = [("skill", key) for key in SKILLS if self.skills.get(key, 0) < 3]
        pool.extend(("tool", key) for key in TOOLS if self.tools.get(key, 0) < 3)
        pool.extend(("weapon", key) for key in WEAPONS if self.weapon_level.get(key, 0) < 3)
        self.rng.shuffle(pool)
        current = [choice for choice in pool if choice[1] in self.skills or choice[1] in self.tools
                   or choice == ("weapon", self.weapon)]
        self.offer = list(dict.fromkeys(current[:1] + pool + [("heal", "heal")]))[:3]
        self.status = "upgrade"

    def choose(self, index):
        if self.status != "upgrade" or not 0 <= index < len(self.offer):
            return
        self.learn(*self.offer[index])
        self.offer = []
        self.status = "battle"

    def obstacles(self):
        yield from self.props
        yield from (device.rect for device in self.devices if device.kind == "barricade")

    def blocked(self, point, size=11):
        return any(rect.inflate(size, size).collidepoint(point) for rect in self.obstacles())

    def bound(self,point,margin=14):
        return clamp(point,margin=margin)

    def move(self, position, motion, size=11):
        result = Vector2(position)
        step = motion / max(1, ceil(motion.length() / 12))
        for _ in range(max(1, ceil(motion.length() / 12))):
            dest = self.bound(result + step)
            if not self.blocked(dest, size):
                result = dest
            else:
                if not self.blocked((dest.x, result.y), size):
                    result.x = dest.x
                if not self.blocked((result.x, dest.y), size):
                    result.y = dest.y
        return result

    def pursuit_direction(self, origin, target):
        return aim_at(target - origin)

    def advance(self, position, direction, distance, size=11):
        return self.move(position, direction * distance, size)

    def clear_distance(self, origin, heading, distance, size):
        """Distance available along a straight path, without sliding."""
        probes = max(1, ceil(distance / 4))
        last = 0.
        for index in range(1, probes + 1):
            reach = distance * index / probes
            point = origin + heading * reach
            if self.bound(point) != point or self.blocked(point, size):
                return last
            last = reach
        return distance

    def dodge(self, direction):
        if self.status != "battle" or self.dodge_wait > 0:
            return False
        heading = aim_at(direction, self.look)
        start = Vector2(self.position)
        reach = (136 if self.gold_feet else 105)*(1+self.stat("feet"))
        reach *= .72 if self.case_carried else 1.
        end = self.advance(start, heading, reach)
        if start.distance_to(end) < reach * .38:
            # Diagonal candidates slide along the obstruction when the direct route is blocked.
            options = [end, *(self.advance(start, heading.rotate(angle), reach * .75)
                              for angle in (-55, 55))]
            end = max(options, key=start.distance_squared_to)
        delta = end - start
        if delta.length_squared() < 8**2:
            return False
        heading = delta.normalize()
        self.position = end
        self.gold_feet = False
        self.dodge_wait = 1.65
        self.safe = .32
        self.effect("dodge", start.lerp(self.position, .5), (100, 223, 236), .39, self.position.distance_to(start), heading)
        if any(close(start, enemy.position, 49) and enemy.windup > 0 for enemy in self.enemies):
            self.bonus_counter = 2.3
            self.gold_feet = self.gear.get("feet") == 3
        return True

    def start_attack(self, point, heavy):
        if self.status != "battle" or self.attack_wait > 0 or self.heavy_windup:
            return False
        if heavy and self.case_carried:
            return False
        direction = aim_at(Vector2(point) - self.position, self.look)
        self.look = direction
        if heavy:
            self.heavy_windup = .14 if self.gold_hands else .26
            self.gold_hands = False
            self.committed_aim = direction
            self.effect("ring", self.position, WEAPONS[self.weapon][-1], .30, 37)
        else:
            self.attack(direction, False)
        return True

    def attack(self, direction, heavy):
        power = (1 + self.stat("hands")) * (1 + .15 * (self.weapon_level.get(self.weapon, 1) - 1)
                                              + .06 * self.tree.get("weapon", 0))
        weapon = self.weapon
        self.sfx.append("blade" if weapon=="knife" else "swing_heavy" if heavy else "swing")
        self.attack_wait = (.52 if heavy else .26) if weapon != "knife" else (.44 if heavy else .175)
        damage = (54 if heavy else 28) * power
        color = WEAPONS[weapon][-1]
        if self.bonus_counter > 0:
            damage *= 1.24
            self.bonus_counter = 0.
        if weapon == "racket":
            if self.ammunition < 1:
                self.strike(self.position, direction, 60, damage*.72, 34, color)
                return
            self.ammunition -= 1
            speed = 610 if heavy else 500
            ammo = self.ammo
            self.shots.append(Shot(Vector2(self.position) + direction*12, direction*speed, damage, color,
                                   3., ammo, bounce=3 if heavy and ammo == "bank" else int(ammo == "bank"),
                                   pierce=2 if heavy else 0, wait=.62 if ammo == "echo" else 0.))
            self.effect("line", self.position, color, .25, 75, direction)
        elif weapon == "cart" and heavy:
            self.shots.append(Shot(Vector2(self.position) + direction*18, direction*420, damage, color, 1.62,
                                   "cart", bounce=1, pierce=15))
        elif weapon == "knife":
            if heavy:
                self.position = self.advance(self.position, direction, 66)
                self.safe = max(.12, self.safe)
            kills = self.kills
            self.strike(self.position, direction, 67 if heavy else 52, damage*.92, 45, color, cone=.18)
            if self.kills != kills:
                self.bonus_counter = max(self.bonus_counter, 1.2)
        elif weapon == "pole":
            if heavy:
                self.position = self.advance(self.position, direction, 87)
                self.strike(self.position, direction, 103, damage, 106, color, cone=-.85)
            else:
                self.strike(self.position, direction, 136, damage, 45, color, cone=.84)
        elif weapon == "flag":
            if heavy:
                self.strike(self.position, direction, 133, damage, 217, color, cone=-.05, spin=True)
            else:
                self.strike(self.position, direction, 137, damage*.78, -125, color, cone=.69)
        else:
            self.strike(self.position, direction, 119 if heavy else 82, damage, 235 if heavy else 78,
                        color, cone=-.05 if heavy else .05)

    def strike(self, point, direction, radius, damage, impulse, color, *, cone=-1., spin=False):
        self.effect("ring" if cone <= -.8 else "slash", point, color, .28, radius, direction)
        hits = 0
        for enemy in self.enemies:
            delta = enemy.position - point
            if enemy.hp <= 0 or delta.length_squared() > radius*radius:
                continue
            heading = aim_at(delta, direction)
            if hasattr(self,"line_clear") and not self.line_clear(point,enemy.position):continue
            if heading.dot(direction) < cone or (self.blocked((point+enemy.position)/2) and not enemy.boss):
                continue
            if spin:
                heading = heading.rotate(85)
            self.hurt_enemy(enemy, damage, heading * impulse, color)
            hits += 1
        if hits:
            self.freeze = max(self.freeze,min(.043, .018 + hits*.0023))
            self.shake = max(self.shake, min(13., 2.4 + hits*.8 + abs(impulse)*.02))
        return hits

    def wall_rebound(self, origin):
        distances = (origin.x - FIELD.left, FIELD.right - origin.x,
                     origin.y - FIELD.top, FIELD.bottom - origin.y)
        if min(distances) > 150:
            return None
        return Vector2(((1, 0), (-1, 0), (0, 1), (0, -1))[distances.index(min(distances))])

    def latch_door(self, origin):
        doors = (Vector2(FIELD.left+19, FIELD.centery), Vector2(FIELD.right-19, FIELD.centery),
                 Vector2(FIELD.centerx, FIELD.top+18), Vector2(FIELD.centerx, FIELD.bottom-18))
        return min(doors, key=origin.distance_squared_to)

    def use_skill(self, index, point):
        if self.status != "battle" or not 0 <= index < len(self.skill_order):
            return False
        name = self.skill_order[index]
        if self.skill_wait.get(name, 0) > 0:
            return False
        self.active_skill = name
        sound_index = len(self.sfx)
        try:
            cast = self._cast(index, point)
        finally:
            self.active_skill = ""
        if cast:
            self.sfx.insert(sound_index, "cast_" + name)
            if not hasattr(self, "rules"):
                direction = self.look
                self.effect("skill_"+name,self.position,(200,229,249),.48,235,direction)
        return cast

    def hurt_with_skill(self, name, enemy, damage, force, color):
        previous = self.active_skill
        self.active_skill = name
        try:
            self.hurt_enemy(enemy, damage, force, color)
        finally:
            self.active_skill = previous

    def _cast(self, index, point):
        name = self.skill_order[index]
        direction = aim_at(Vector2(point)-self.position, self.look)
        rank = self.skills[name]
        power = (1+.23*(rank-1)) * (1+self.stat("head")+.07*self.tree.get("skill", 0))
        color = (118, 222, 251)
        origin = Vector2(self.position)
        if name == "wall":
            braced = self.wall_rebound(origin) is not None
            reach = 128 + rank*28 if braced else 84 + rank*18
            self.position = self.advance(origin, direction, reach)
            self.strike(self.position, direction, 110+rank*10, (72 if braced else 58)*power, 140, color)
            if braced and rank == 3:
                self.strike(origin, direction, 83, 31*power, 94, color)
        elif name == "counter":
            self.position = self.advance(origin, direction.rotate(90), 51+rank*10)
            self.safe = .43
            kills = self.kills
            self.strike(self.position, direction, 111, 44*power, 125, color, cone=-.32)
            if rank == 3 and self.kills > kills:
                self.safe = max(self.safe,.65)
        elif name == "brace":
            self.safe = .65+rank*.10
            hits = self.strike(origin, direction, 123, 56*power, 222, color, cone=-.1)
            if hits and rank == 3:
                self.bonus_counter = 4.
        elif name == "relay":
            targets = [enemy for enemy in self.enemies if (enemy.stunned or enemy.marked) and enemy.hp > 0 and close(origin, enemy.position, 255)
                       and (enemy.position-origin).dot(direction) >= 0
                       and (not hasattr(self,"line_clear") or self.line_clear(origin,enemy.position))]
            if targets:
                target = min(targets, key=lambda enemy: origin.distance_squared_to(enemy.position))
                heading = aim_at(target.position-origin)
                self.position = self.advance(origin, heading, max(0., origin.distance_to(target.position)-30))
                self.hurt_enemy(target, 82*power, heading*(260+rank*42), color)
                if rank == 3:
                    self.strike(target.position, heading, 105, 33*power, 183, color, cone=.18)
            else:
                self.position = self.advance(origin, direction, 76+rank*18)
                self.strike(self.position, direction, 106, 52*power, 180, color, cone=.15)
        elif name == "pulse":
            self.strike(origin, direction, 110+rank*24, 38*power, 121, color)
            for enemy in self.enemies:
                if (close(origin, enemy.position, 130+rank*17)
                        and (not hasattr(self,"line_clear") or self.line_clear(origin,enemy.position))):
                    if enemy.boss and (enemy.windup or enemy.dash) and hasattr(self,"cue"):
                        enemy.rest=.55+rank*.12
                        enemy.second_dash=False
                        self.cue("interrupt","break",.75)
                        self.sfx.append("break_guard")
                    enemy.windup = enemy.dash = 0.
                    enemy.stunned = .55+rank*.22
            if rank == 3:
                self.devices.append(Device("pulse", origin, direction, rank, 1.1, wait=.64))
        elif name == "zigzag":
            if self.external:
                self.position = self.advance(origin, direction.rotate(-82), 75+rank*12)
                self.safe = .42
                self.strike(self.position, direction, 97+rank*7, 39*power, 238 if rank == 3 else 105,
                            (240, 174, 249), spin=True)
            else:
                self.position = self.advance(origin, direction.rotate(-65), 71+rank*15)
                self.strike(self.position, direction, 70, 28*power, 120, color)
                self.position = self.advance(self.position, direction.rotate(42), 92+rank*18)
                self.safe = .34
                self.strike(self.position, direction, 93, 47*power if rank == 3 else 34*power, 160, color)
        elif name == "slam":
            self.position = self.advance(origin, direction, min(165, origin.distance_to(point)))
            self.safe = .30
            self.strike(self.position, direction, 99+rank*11, 46*power, 144, color)
            if rank == 3:
                self.shots.append(Shot(Vector2(self.position), direction*410, 38*power, color, .48, "shock", pierce=7, skill=name))
        elif name == "return":
            projectiles = [shot for shot in self.shots
                           if not shot.friendly and close(shot.point, origin, 110+rank*20)
                           and (not hasattr(self, "line_clear") or self.line_clear(origin, shot.point))]
            self.effect("ring", origin, color, .44, 130+rank*14)
            if not projectiles:
                self.shots.append(Shot(origin.copy(), direction * 510, (28+5*rank)*power,
                                       (205,164,251), .42, "deflect", pierce=rank-1, skill=name))
            for shot in projectiles:
                shot.friendly = True
                shot.damage = (78 if rank == 3 else 55)*power
                shot.velocity = direction*650
                shot.tint = color
                shot.lifetime = 1.35
                shot.pierce = rank
                shot.style = "deflect"
                shot.skill = name
        elif name == "latch":
            door = self.latch_door(origin)
            braced = (door is not None and close(door, origin, 240)
                      and (not hasattr(self, "line_clear") or self.line_clear(origin, door)))
            self.strike(origin, direction, (115 if braced else 94)+rank*20,
                        (76 if braced else 57)*power, 247 if braced else 159, color, cone=-.3)
            self.safe = .42 if braced else .31
            if braced and rank == 3:
                self.attack_wait = 0.
        else:
            self.position = self.advance(origin, direction, 113+rank*17)
            marked = any(enemy.marked > 0 and close(self.position, enemy.position, 82) for enemy in self.enemies)
            kills = self.kills
            self.safe = .37
            self.strike(self.position, direction, 83, 48*power*(1.55 if marked else 1), 94, color, cone=.16)
            if rank == 3 and self.kills > kills:
                self.safe = .8
        self.look = direction
        displacement = self.position-origin
        if displacement:
            self.effect("line", origin, color, .37, displacement.length(), displacement.normalize())
        cooldown = (5.5 if name in ("pulse", "slam") else 4.1) - (rank-1)*.44
        self.skill_wait[name] = cooldown * (1-.03*self.tree.get("skill", 0))
        if self.gear.get("head") == 3 and any(enemy.boss and enemy.rest > 0 for enemy in self.enemies):
            self.skill_wait[name] *= .72
        return True

    def use_tool(self, index, point):
        if self.status != "battle" or self.tool_wait or not 0 <= index < len(self.tool_order):
            return False
        name = self.tool_order[index]
        rank = self.tools[name]
        if name == "timer" and rank >= 3:
            delayed = next((device for device in self.devices if device.kind == "timer" and device.wait > 0), None)
            if delayed:
                delayed.wait = 0.
                return True
        if self.charges.get(name, 0) <= 0:
            return False
        heading = aim_at(Vector2(point)-self.position, self.look)
        distance = min(210., Vector2(point).distance_to(self.position))
        destination = self.advance(self.position, heading, distance, 22)
        color = (176, 236, 160)
        power = 1 + .07 * self.tree.get("gear", 0)
        if name == "chalk":
            radius = 108+rank*26
            self.effect("ring", destination, (231, 215, 174), .65, radius)
            for enemy in self.enemies:
                if close(destination, enemy.position, radius):
                    enemy.marked = (3+rank*1.8)*power
                    enemy.concealed = False
                    enemy.reveal = .36
        elif name == "bandage":
            ally = next((ally for ally in self.rescues if not ally.saved and close(self.position, ally.point, 85)
                         and (ally.down or ally.hp < 49)), None)
            if rank == 3 and ally:
                ally.hp = 38*power
                ally.down = False
                ally.active = True
            else:
                self.hp = min(100., self.hp+(13+rank*6)*power)
            self.effect("ring", self.position, color, .65, 74)
        elif name == "box":
            start = Vector2(self.position)
            self.position = self.advance(start, heading, 102+rank*20)
            self.effect("line", start, (194, 224, 148), .38, start.distance_to(self.position), heading)
            self.safe = .35
            self.strike(self.position, heading, 79+rank*10, (20 if rank < 3 else 49)*power, 120, color)
        elif name == "strap":
            recalled = [shot for shot in self.shots if shot.friendly and close(destination, shot.point, 104+rank*38)]
            barricade = next((device for device in self.devices if device.kind == "barricade"
                              and close(destination, device.point, 90)), None)
            if not recalled and not barricade:
                return False
            if barricade:
                self.devices.remove(barricade)
                self.charges["barricade"] = min(6, self.charges.get("barricade", 0)+1)
            for shot in recalled:
                heading_back = aim_at(self.position-shot.point)
                self.effect("line", shot.point, color, .32, self.position.distance_to(shot.point), heading_back)
                shot.velocity = heading_back*670
                shot.lifetime = min(.75, self.position.distance_to(shot.point)/670)
                shot.damage = (22+rank*9)*power
                shot.hit.clear()
        else:
            lives = {"launcher": 4.5, "projector": 4.4, "confetti": 3.0, "mat": 7.2,
                     "barricade": 6.5, "timer": 5.1}
            self.devices.append(Device(name, destination, heading, rank, lives[name]+rank*.75,
                                       wait=2.2 if name == "timer" else 0., origin=Vector2(destination)))
            self.effect("ring", destination, color, .4, 78)
        self.tool_wait = .66
        self.charges[name] -= 1
        return True

    def hurt_enemy(self, enemy, damage, force, color):
        if enemy.hp <= 0:
            return
        if enemy.boss and enemy.windup > .13:
            damage *= .8
        enemy.hp -= damage*(1.14 if enemy.marked > 0 else 1)
        if self.active_skill:
            self.sfx.append("impact_" + self.active_skill)
        enemy.hit = .14
        enemy.concealed = False
        enemy.force += force * (.17 if enemy.boss else 1.)
        if force.length_squared() > 15100 and not enemy.boss:
            enemy.stunned = max(enemy.stunned, .29)
        if enemy.linked and enemy.linked.hp > 0 and close(enemy.position, enemy.linked.position, 180):
            enemy.linked.force += force * .88
        if self.rng.random() < .28 or enemy.boss:
            self.effect("number", enemy.position, color, .64, 23, text=str(round(damage)))
        self.effect("sparks", enemy.position, color, .34, min(72, 26+damage*.45), aim_at(force))
        if enemy.hp <= 0:
            self.kills += 1
            self.chain = self.chain+1 if self.chain_time > 0 else 1
            self.best = max(self.chain, self.best)
            self.chain_time = 2.0
            self.drops.append(Drop("xp", Vector2(enemy.position), 9 if enemy.boss else 3 if enemy.elite else 1))
            if enemy.elite or self.rng.random() < .20:
                self.drops.append(Drop("scrap", enemy.position+Vector2(8, 0), 3 if enemy.elite else 1))
            if enemy.elite and self.rng.random() < .65:
                quality = min(3, self.rng.choices((0, 1, 2), (5, 3, 1))[0] + self.section)
                self.drop_gear(enemy.position, quality)
            elif enemy.elite:
                self.drops.append(Drop("weapon", Vector2(enemy.position), key=self.rng.choice(tuple(WEAPONS))))
            if self.gear.get("hands") == 3:
                self.gold_hands = True
            self.effect("ring", enemy.position, color, .32, 48 if not enemy.boss else 112)
            if enemy.boss:
                self.boss_defeated = True
                self.drop_gear(enemy.position, 3)
                self.shake = 18.

    def drop_gear(self, position, quality):
        missing = [key for key in SLOTS if key not in self.owned_gear]
        key = self.rng.choice(missing or SLOTS)
        self.drops.append(Drop("gear", Vector2(position) + (0, 10), quality, key))

    def hurt_player(self, damage, bite=0, *, source=None, boss=False):
        if getattr(self,"creator",False) or self.safe > 0 or self.status != "battle":
            return
        if self.gold_vest and self.gear.get("body") == 3 and bite:
            self.gold_vest = False
            self.safe = .60
            self.effect("ring", self.position, (255, 195, 99), .60, 90)
            return
        self.safe = .56
        self.hp -= damage*(1-self.stat("body"))
        self.infection = min(100., self.infection + bite)
        self.shake = max(9, self.shake)
        self.effect("ring", self.position, (246, 92, 89), .38, 72)
        if self.hp <= 0 or self.infection >= 100:
            self.status = "result"
            self.result = "death"
            self.reason = "infection" if self.infection >= 100 else "injury"

    def new_enemy(self, kind, point, elite=False):
        hp, speed, damage = KIND_STATS[kind]
        hp *= 1+.19*self.section
        if elite:
            hp *= 1.85
        enemy = Enemy(kind, Vector2(point), hp, speed, damage, hp, elite=elite, concealed=kind == "mimic")
        enemy.cooldown = self.rng.uniform(.08, 1.0)
        self.enemies.append(enemy)

    def spawn_position(self):
        edge = self.rng.randrange(4)
        if edge < 2:
            return Vector2(FIELD.left+24 if edge == 0 else FIELD.right-24, self.rng.randrange(FIELD.top+28, FIELD.bottom-25))
        return Vector2(self.rng.randrange(FIELD.left+25, FIELD.right-25), FIELD.top+24 if edge == 2 else FIELD.bottom-24)

    def boss_entry(self, hp):
        return Vector2(FIELD.centerx, FIELD.top + 162), hp

    def spawn_boss(self):
        name = self.arena.boss
        _, _, kind, hp, color, _ = self.roster[name]
        point, health = self.boss_entry(hp)
        self.enemies.append(Enemy(kind, point, health, 98, 18, health, boss=name, cooldown=.8))
        self.boss_started = True
        self.effect("ring", self.enemies[-1].position, color, 1.05, 188)

    def finish_arena(self):
        if self.arena_key == "lawn":
            self.status = "route"
        elif self.section == 1:
            self.status = "decision"
        elif self.route == "zhe" and self.has_dose:
            self.status = "boss_choice"
        else:
            self.complete()

    def wave_supply_point(self, x, y):
        return Vector2(x, y)

    def advance_waves(self, dt):
        if self.pending:
            self.spawn_wait -= dt
            if self.spawn_wait <= 0 and len(self.enemies) < MAX_MOBS:
                for _ in range(min(4, len(self.pending), MAX_MOBS-len(self.enemies))):
                    kind, elite = self.pending.pop()
                    point = self.spawn_position()
                    self.new_enemy(kind, point, elite)
                    self.effect("ring", point, (184, 89, 85), .50, 28)
                self.spawn_wait = .19
            return
        if self.enemies:
            return
        self.break_time -= dt
        if self.break_time > 0:
            return
        self.break_time = 1.15
        if self.wave < len(self.arena.waves):
            total = self.arena.waves[self.wave]
            self.wave += 1
            weighted = ["wanderer"]*8 + ["hunter"]*4 + ["mimic", "thrower", "brute"]
            if self.wave >= 2 or self.section:
                weighted += ["thrower", "hunter", "mimic", "brute"]
            self.pending = [(self.rng.choice(weighted), index == 0 and self.wave > 1) for index in range(total)]
            if self.wave > 1:
                self.drops.append(Drop("tool", self.wave_supply_point(688, 538), key=self.rng.choice(tuple(TOOLS))))
            if self.wave == 2:
                missing = [key for key in WEAPONS if key not in self.weapons]
                self.drops.append(Drop("weapon", self.wave_supply_point(575, 531), key=self.rng.choice(missing or tuple(WEAPONS))))
                if not self.section and not self.owned_gear:
                    self.drop_gear(self.wave_supply_point(627, 527), 0)
            return
        if self.arena.boss and not self.boss_started:
            self.spawn_boss()
            return
        if self.arena_key == "clinic" and not self.case_delivered:
            return
        if self.boss_defeated and self.rescues and self.recovery_time > 0 and any(
                not (ally.saved or ally.down) for ally in self.rescues):
            self.recovery_time -= dt
            return
        for drop in tuple(self.drops):
            if drop.kind in ("xp", "scrap", "gear"):
                self.collect(drop)
        if self.xp >= self.xp_target:
            self.advance_level()
            return
        self.finish_arena()

    def advance_level(self):
        if self.xp >= self.xp_target:
            self.xp -= self.xp_target
            self.level += 1
            self.make_offer()

    def lure(self, enemy):
        allowed = [device for device in self.devices if device.kind in ("projector", "timer") and device.wait <= 0
                   and close(device.point, enemy.position, 320 if enemy.kind == "mimic" else 210)]
        allowed.extend(shot for shot in self.shots if shot.style == "echo" and shot.wait > 0
                       and close(shot.point, enemy.position, 175))
        return min(allowed, key=lambda item: enemy.position.distance_squared_to(item.point)).point if allowed else None

    def step_enemy(self, enemy, dt, crowd):
        for key in ("hit", "stunned", "marked", "slow", "reveal", "cooldown"):
            setattr(enemy, key, max(0., getattr(enemy, key)-dt))
        enemy.moving = False
        if enemy.force.length_squared() > 20:
            prior = Vector2(enemy.position)
            enemy.position = self.move(enemy.position, enemy.force*dt, 18 if enemy.boss else 10)
            if not enemy.boss and enemy.force.length_squared() > 33500:
                for other in crowd:
                    if other is not enemy and other.hp > 0 and close(enemy.position, other.position, 24):
                        self.hurt_enemy(other, 15, enemy.force*.50, (251, 172, 97))
                        enemy.force *= .60
                        break
            enemy.force *= max(0., 1-dt*(8 if close(prior, enemy.position, .5) else 4.))
        if enemy.boss:
            self.step_boss(enemy, dt)
            return
        if enemy.stunned > 0:
            return
        lure = self.lure(enemy)
        ally = min((actor for actor in self.rescues if actor.active and not actor.saved and not actor.down),
                   key=lambda actor: enemy.position.distance_squared_to(actor.point), default=None)
        target = (lure if lure is not None else ally.point if ally and close(enemy.position, ally.point, 90)
                  and not close(enemy.position, self.position, 85) else self.position)
        delta = target-enemy.position
        dist = delta.length()
        direction = aim_at(delta)
        enemy.facing = direction_name(direction)
        enemy.chasing = dist < 245
        if enemy.concealed and (dist < 128 or enemy.marked):
            enemy.concealed = False
            enemy.reveal = .44
        if enemy.windup:
            enemy.windup = max(0., enemy.windup-dt)
            if enemy.windup:
                return
            if enemy.kind == "thrower":
                fire = aim_at(enemy.target-enemy.position, direction)
                self.shots.append(Shot(Vector2(enemy.position)+fire*13, fire*288, enemy.damage,
                                       (235, 117, 108), 2.8, "hostile", friendly=False))
            else:
                if enemy.kind == "hunter":
                    heading = aim_at(enemy.target-enemy.position)
                    length = min(41, max(0., enemy.position.distance_to(enemy.target)-12))
                    enemy.position = self.advance(enemy.position, heading, length)
                if close(enemy.position, self.position, 28):
                    self.hurt_player(enemy.damage, 13 if enemy.kind == "brute" else 10,source=enemy.position)
                elif ally and close(enemy.position, ally.point, 30) and ally.hit <= 0:
                    ally.hp -= enemy.damage
                    ally.hit = .45
                    ally.down = ally.hp <= 0
            enemy.cooldown = .84 if enemy.kind == "hunter" else 1.08
            return
        reach = 241 if enemy.kind == "thrower" else 53 if enemy.kind == "hunter" else 25
        if enemy.cooldown <= 0 and dist <= reach and lure is None:
            enemy.windup = .34 if enemy.kind == "hunter" else .54
            enemy.target = Vector2(target)
            return
        if dist < 18 or enemy.kind == "thrower" and 145 < dist < reach:
            return
        separation = Vector2()
        for other in crowd:
            if other is not enemy and close(enemy.position, other.position, 26):
                separation += aim_at(enemy.position-other.position, direction.rotate(90))
        heading = aim_at(self.pursuit_direction(enemy.position, target) + separation*.56)
        speed = enemy.speed * (.39 if enemy.slow else 1.)
        step = speed * dt
        new = self.advance(enemy.position, heading, step)
        if close(new, enemy.position, step*.25):
            for angle in (55, -55, 105, -105):
                new = self.advance(enemy.position, heading.rotate(angle), step)
                if not close(new, enemy.position, step*.3):
                    break
        enemy.position = new
        enemy.moving = True

    def prepare_boss(self, enemy):
        name, phase, count = enemy.boss, enemy.phase, enemy.pattern
        enemy.pattern += 1
        if name in ("coach", "spotlight"):
            attacks = ("dash", "double", "ring") if name == "coach" else ("spot", "ring", "spot")
        elif name in ("porter", "transfer"):
            attacks = ("sweep", "dash", "sweep") if name == "porter" else ("sweep", "beds", "ring")
        elif name == "zhe":
            attacks = ("dash", "ring", "double") if phase == 1 else ("double", "breach", "sweep")
        else:
            attacks = ("call", "spot", "call") if phase == 1 else ("call", "double", "triad")
        enemy.attack = attacks[count % len(attacks)]
        if name == "spotlight" and enemy.attack == "spot" and self.light_shift > 0:
            enemy.target = Vector2(FIELD.left+209, FIELD.top+94)
        else:
            enemy.target = Vector2(self.position)
        enemy.windup = .74 if enemy.attack in ("sweep", "beds", "triad", "call") else .66
        enemy.facing = direction_name(enemy.target-enemy.position)

    def step_boss(self, enemy, dt):
        delta = self.position-enemy.position
        direction = aim_at(delta)
        if enemy.phase == 1 and enemy.hp <= enemy.max_hp*.50:
            enemy.phase = 2
            self.effect("ring", enemy.position, self.roster[enemy.boss][-2], .86, 211)
            self.shake = 15.
            needed = 8 if enemy.boss in ("zhe", "mimic") else 5
            if hasattr(self,"rules"):needed=max(1,round(needed*self.rules.density))
            self.pending.extend(("hunter" if i % 3 == 0 else "wanderer", False) for i in range(needed))
            if enemy.boss == "coach" and self.props:
                self.props.pop(0)
        if enemy.rest > 0:
            enemy.rest = max(0., enemy.rest-dt)
            return
        if enemy.dash > 0:
            enemy.moving = True
            speed = 474 if enemy.phase == 1 else 570
            requested = speed * min(dt, enemy.dash)
            distance = self.clear_distance(enemy.position, enemy.dash_direction, requested, 18)
            enemy.position += enemy.dash_direction * distance
            if (not enemy.dash_hit and close(enemy.position, self.position, 41)
                    and (not hasattr(self, "line_clear") or self.line_clear(enemy.position, self.position))):
                self.hurt_player(21, 17,source=enemy.position,boss=True)
                enemy.dash_hit = True
            enemy.dash = max(0., enemy.dash-dt) if distance == requested else 0.
            if not enemy.dash:
                if enemy.second_dash:
                    enemy.second_dash = False
                    enemy.target = Vector2(self.position)
                    enemy.attack = "dash"
                    enemy.tell_duration = enemy.windup = .44*(self.rules.tell if hasattr(self,"rules") else 1)
                else:
                    recovery = self.rules.recovery if hasattr(self,"rules") else 1
                    enemy.rest = .65*recovery
                    enemy.cooldown = .64*recovery
            return
        if enemy.windup > 0:
            enemy.windup = max(0., enemy.windup-dt)
            if not enemy.windup:
                self.boss_attack(enemy)
            return
        if enemy.cooldown <= 0:
            self.prepare_boss(enemy)
        elif not hasattr(self,"rules") and enemy.boss == "zhe" and enemy.pattern % 2 == 0 and not close(enemy.position, WARD_DOOR, 20):
            heading = aim_at(WARD_DOOR-enemy.position)
            enemy.position = self.advance(enemy.position, heading, 116*dt)
            enemy.facing = direction_name(heading)
            enemy.moving = True
        elif not close(enemy.position, self.position, 98 if enemy.boss == "zhe" else 148):
            heading = self.pursuit_direction(enemy.position, self.position)
            enemy.position = self.advance(enemy.position, heading, enemy.speed*dt, 21)
            enemy.facing = direction_name(direction)
            enemy.moving = True

    def sweep_origin(self, enemy, shift):
        start = Vector2(FIELD.left+15, enemy.target.y+shift*80)
        if enemy.pattern % 2:
            start.x = FIELD.right-15
        return start, Vector2(1 if start.x < FIELD.centerx else -1, 0)

    def boss_attack(self, enemy):
        name = enemy.attack
        direction = aim_at(enemy.target-enemy.position)
        color = self.roster[enemy.boss][-2]
        if name in ("dash", "double", "spot"):
            enemy.dash_direction = direction
            enemy.dash = .51 if name == "spot" else .41
            enemy.second_dash = name == "double"
            enemy.dash_hit = False
            reach = (474 if enemy.phase == 1 else 570) * enemy.dash
            distance = self.clear_distance(enemy.position, direction, reach, 18)
            self.effect("line", enemy.position, color, .55, distance, direction)
            return
        if name in ("sweep", "beds"):
            shifts = (-1, 1) if name == "beds" else (0,)
            for shift in shifts:
                start, heading = self.sweep_origin(enemy, shift)
                self.shots.append(Shot(clamp(start), heading*(539 if enemy.phase == 2 else 434), 23, color,
                                       2.8, "bed", False, pierce=1))
                self.effect("line", start, color, .45, 131, heading)
        elif name in ("call", "breach"):
            count = 7 if enemy.phase == 2 else 5
            if hasattr(self,"rules"):count=max(1,round(count*self.rules.density))
            self.pending.extend(("mimic" if name == "call" and i%3 == 0 else "hunter", False) for i in range(count))
            self.effect("ring", enemy.target, color, .82, 119)
            if close(enemy.target, self.position, 69):
                self.hurt_player(14, 10,source=enemy.target,boss=True)
        else:
            count = 9 if enemy.phase == 2 else 6
            for index in range(count):
                heading = direction.rotate(index*360/count)
                self.shots.append(Shot(enemy.position+heading*28, heading*(264+enemy.phase*36), 16, color,
                                       3.1, "hostile", False))
            self.effect("ring", enemy.position, color, .60, 123)
            if close(enemy.position, self.position, 65):
                self.hurt_player(17, 12,source=enemy.position,boss=True)
        enemy.rest = .53
        enemy.cooldown = .65

    def step_shots(self, dt):
        for shot in tuple(self.shots):
            shot.lifetime -= dt
            if shot.wait > 0:
                shot.wait = max(0., shot.wait-dt)
                if shot.wait > 0:
                    continue
            future = shot.point + shot.velocity*dt
            sample = self.bound(future, margin=6)
            if future != sample:
                if shot.bounce:
                    shot.bounce -= 1
                    if sample.x != future.x:
                        shot.velocity.x *= -1
                    if sample.y != future.y:
                        shot.velocity.y *= -1
                else:
                    shot.lifetime = 0.
            if (not shot.friendly and hasattr(self,"line_clear")) or shot.style == "deflect":
                size = 18 if shot.style == "bed" else 6
                delta = sample-shot.point
                distance = delta.length()
                if self.clear_distance(shot.point, aim_at(delta), distance, size) < distance:
                    shot.lifetime = 0.
            if shot.friendly and shot.style not in ("cart", "shock") and self.blocked(sample, 4):
                if shot.bounce:
                    shot.bounce -= 1
                    if self.blocked((sample.x, shot.point.y), 4):
                        shot.velocity.x *= -1
                    if self.blocked((shot.point.x, sample.y), 4):
                        shot.velocity.y *= -1
                    sample = shot.point
                else:
                    shot.lifetime = 0.
            shot.point = sample
            if shot.lifetime > 0:
                if shot.friendly:
                    self.hit_shot(shot)
                elif close(shot.point, self.position, 34 if shot.style == "bed" else 18):
                    self.hurt_player(shot.damage, 10,source=shot.point-shot.velocity*.2,boss=shot.boss_source)
                    shot.lifetime = 0.
            if shot.lifetime <= 0:
                self.shots.remove(shot)

    def hit_shot(self, shot):
        for enemy in self.enemies:
            radius = (33 if enemy.boss else 20) + (13 if shot.style == "cart" else 0)
            if enemy.hp <= 0 or enemy in shot.hit or not close(enemy.position, shot.point, radius):
                continue
            force = aim_at(shot.velocity)
            impulse = force * (262 if shot.style == "cart" else 87)
            if shot.skill:
                self.hurt_with_skill(shot.skill, enemy, shot.damage, impulse, shot.tint)
            else:
                self.hurt_enemy(enemy, shot.damage, impulse, shot.tint)
            shot.hit.add(enemy)
            if shot.style == "chalk":
                self.effect("ring", shot.point, (239, 221, 187), .55, 89)
                for other in self.enemies:
                    if close(other.position, shot.point, 91):
                        other.marked = 5.4
                        other.concealed = False
            elif shot.style == "ribbon":
                partner = min((other for other in self.enemies if other is not enemy and other.hp > 0
                               and close(other.position, enemy.position, 155)),
                              key=lambda other: other.position.distance_squared_to(enemy.position), default=None)
                if partner:
                    enemy.linked = partner
                    partner.linked = enemy
                    self.effect("line", enemy.position, shot.tint, .45, enemy.position.distance_to(partner.position),
                                aim_at(partner.position-enemy.position))
            if shot.pierce <= 0:
                shot.lifetime = 0.
                return
            shot.pierce -= 1

    def step_devices(self, dt):
        for device in tuple(self.devices):
            device.life -= dt
            device.wait = max(0., device.wait-dt)
            device.cooldown = max(0., device.cooldown-dt)
            if device.life <= 0:
                self.devices.remove(device)
                if device.kind == "barricade" and device.rank == 3:
                    self.charges["barricade"] = min(5, self.charges.get("barricade", 0)+1)
                continue
            if device.wait or device.cooldown:
                continue
            rank = device.rank
            if device.kind == "launcher":
                direction = device.direction.rotate((int(device.life*4) % 3-1)*17 if rank == 3 else 0)
                self.shots.append(Shot(device.point+direction*11, direction*515, 21+rank*6,
                                       (182, 244, 134), 1.45, "bank", bounce=int(rank >= 2)))
                device.cooldown = .61-(rank-1)*.09
            elif device.kind == "projector" and rank == 3:
                device.point = self.bound(device.origin + device.direction * ((device.life % 2.)*56))
            elif device.kind in ("confetti", "mat"):
                radius = 77+rank*19
                for enemy in self.enemies:
                    if close(device.point, enemy.position, radius):
                        enemy.slow = .37
                        if device.kind == "mat" and (enemy.kind == "hunter" or rank == 3) and not enemy.boss:
                            self.hurt_enemy(enemy, 5*rank, aim_at(enemy.position-device.point)*94, (144, 232, 190))
                            enemy.stunned = .26
                device.cooldown = .34
            elif device.kind == "pulse":
                self.active_skill = "pulse"
                try:
                    self.strike(device.point, device.direction, 114, 28, 118, (118, 222, 251))
                finally:
                    self.active_skill = ""
                device.life = 0.
            elif device.kind == "barricade":
                crowd = sum(close(enemy.position, device.point, 65) for enemy in self.enemies)
                device.life -= crowd*.6
                device.cooldown = .20

    def step_rescues(self, dt):
        for ally in self.rescues:
            ally.hit = max(0., ally.hit-dt)
            if ally.down or not ally.active or ally.saved:
                continue
            if close(ally.point, ally.goal, 26):
                ally.saved = True
                self.effect("ring", ally.goal, (132, 245, 174), .65, 89)
            else:
                heading = aim_at(ally.goal-ally.point)
                old = ally.point
                ally.point = self.advance(old, heading, ally.pace*dt)
                if close(old, ally.point, ally.pace*dt*.25):
                    for angle in (55, -55, 85, -85):
                        ally.point = self.advance(old, heading.rotate(angle), ally.pace*dt)
                        if not close(old, ally.point, ally.pace*dt*.3):
                            break

    def step_drops(self, dt):
        self.pickup = None
        for drop in tuple(self.drops):
            if drop.kind in ("xp", "scrap"):
                if close(drop.point, self.position, 27):
                    self.collect(drop)
                elif close(drop.point, self.position, 135):
                    drop.point += aim_at(self.position-drop.point)*310*dt
            elif close(drop.point, self.position, 65):
                if self.pickup is None or self.position.distance_squared_to(drop.point) < self.position.distance_squared_to(self.pickup.point):
                    self.pickup = drop

    def step(self, dt, move, aim, sprint=False, crouch=False):
        if self.status != "battle":
            return
        if self.freeze > 0:
            self.freeze = max(0., self.freeze-dt)
            dt *= .42
        self.clock += dt
        for name in ("attack_wait", "dodge_wait", "safe", "chain_time", "bonus_counter", "tool_wait", "light_shift"):
            setattr(self, name, max(0., getattr(self, name)-dt))
        self.shake = max(0., self.shake - dt*31)
        for entry in self.skill_wait:
            self.skill_wait[entry] = max(0., self.skill_wait[entry]-dt)
        self.ammunition = min(6., self.ammunition + dt*1.55)
        for effect in self.effects:
            effect.lifetime -= dt
        self.effects = [effect for effect in self.effects if effect.lifetime > 0]
        movement = Vector2(move)
        start = Vector2(self.position)
        if movement.length_squared() > 0:
            pace = 289. if sprint else 126. if crouch else 226.
            if hasattr(self,"state"):
                pace*=self.state.movement_factor
                if self.state.area=="campus":pace*=self.state.climate.movement
            if getattr(self,"rush",0)>0: pace*=1.45
            if self.case_carried:
                pace *= .75
            self.position = self.advance(self.position, movement.normalize(), pace*dt*(.7 if self.heavy_windup else 1))
        self.moving = self.position != start
        self.look = aim_at(Vector2(aim)-self.position, self.look)
        if self.heavy_windup:
            self.heavy_windup = max(0., self.heavy_windup-dt)
            if not self.heavy_windup:
                self.attack(self.committed_aim, True)
        self.step_devices(dt)
        self.step_shots(dt)
        crowd = tuple(enemy for enemy in self.enemies if enemy.hp > 0)
        for enemy in crowd:
            if self.status != "battle":
                break
            self.step_enemy(enemy, dt, crowd)
        self.enemies = [enemy for enemy in self.enemies if enemy.hp > 0]
        if self.status != "battle":
            return
        self.step_rescues(dt)
        self.step_drops(dt)
        self.advance_level()
        if self.status == "battle":
            self.advance_waves(dt)


def direction_name(vector):
    if abs(vector.x) > abs(vector.y):
        return "right" if vector.x > 0 else "left"
    return "down" if vector.y > 0 else "up"
