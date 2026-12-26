"""Rules and persistent state for the single campus survival adventure."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import asdict, dataclass, field
import json
import math
import os
from pathlib import Path
from random import Random, SystemRandom
import shutil
import time

import pygame
from pygame import Vector2

from .constants import APP_FOLDER, WORLD_HEIGHT, WORLD_WIDTH
from .content import BUILDINGS, CONSTRUCTION_SITES, ROADS, SPAWN_TILE, STAGE_HOST_TILE, WALKWAYS, tile_center
from .expedition import (
    DEMO_STEPS, ENEMY_SPEED, MAIN_STEPS, MINUTE_SECONDS, NAMES, OUTBREAK_SITES, OUTDOOR_CLUES, ROOM_EVENTS,
    SIGNAL_MINUTE, START_MINUTE, STOP_MINUTE, STORY_STEPS, Encounter, choose_events, demo_route, main_route,
    outbreak_site, valid_route,
)

ENDING = "last_name"
EVACUATION_ENDING = "evacuation"
STOCK_ENDING = "cure_stock"
COMPANION_ENDING = "cure_companion"
PATIENT_ZERO_ENDING = "patient_zero"
WARD_ENDING = "ward_rescue"
WARD_STOCK_ENDING = "ward_and_stock"
BREACH_ENDING = "ward_breach"
PATIENT_ZERO_CHANCE = 4
STORY_ROOMS = ("education", "main_library", "xin_hall")
LOCATIONS = tuple(ROOM_EVENTS)
CAMPUS_BUILDINGS = {b["id"]: b for b in BUILDINGS}
GEAR = ("food", "water", "key", "bike", "knife", "bandage")
PREVIOUS_GEAR = ("food", "water", "bat", "key", "bike", "knife", "bandage")
WEAPON_STATS = {"knife": (47, 11, 1)}
CROUCH_SPEED = 77
HEAVY_KNIFE = (50, 25, 3)
OLD_GEAR = ("food", "water", "bat", "lamp", "cell", "bike")
LEGACY_EVIDENCE = ("evacuation", "recording", "playback", "dispatch")
OBSERVATIONS = ("storm", "lawn", "exhibit", *STORY_STEPS)
STYLE_LIMITS = {"skin": 4, "hair_style": 4, "hair_color": 5, "shirt": 6, "gender": 2}
APPEARANCE = {"skin": 1, "hair_style": 0, "hair_color": 0, "shirt": 0, "gender": 0}
FACING = {"up": (0, -1), "right": (1, 0), "down": (0, 1), "left": (-1, 0)}
KINDS = {
    "hunter": (110, 210, .47, (213, 102, 71)),
    "hidden": (98, 145, .62, (167, 166, 127)),
    "stalker": (91, 215, .65, (156, 149, 191)),
    "thrower": (68, 240, .76, (212, 157, 94)),
}
MUTATIONS = ("stalker", "hidden")
SPREAD_DELAY = 20
MUTATION_DELAY = 78
LEGACY_INFECTED = {"wanderer": "hunter", "caller": "thrower", "mimic": "hidden",
                   "armored": "stalker", "crawler": "hidden", "brute": "thrower"}
INFECTION_SECONDS = 5.5
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))

@dataclass(frozen=True)
class WeatherEffects:
    movement: float = 1
    sprint_cost: float = 1
    sprint_thirst: float = 1
    sighting_range: float = 1
    infected_vision: float = 1
    noise_range: float = 1
    infected_movement: float = 1


WEATHER_EFFECTS = {
    "clear": WeatherEffects(sprint_thirst=1.28, sighting_range=1.15),
    "cloud": WeatherEffects(sprint_cost=.85, sighting_range=.9),
    "rain": WeatherEffects(movement=.90, sighting_range=.9, noise_range=.70, infected_movement=.96),
    "storm": WeatherEffects(movement=.80, sighting_range=.72, infected_vision=.86, noise_range=.48,
                            infected_movement=.92),
    "fog": WeatherEffects(sighting_range=.63, infected_vision=.70),
    "snow": WeatherEffects(movement=.86, sighting_range=.78, infected_vision=.80,
                           noise_range=.74, infected_movement=.87),
}
WEATHER_WEIGHTS = {"clear": 3, "cloud": 4, "rain": 3, "storm": 2, "fog": 2, "snow": 1}
RAIN_WEATHER = ("rain", "storm")
INDOOR_WEATHER = WeatherEffects()


@dataclass
class Profile:
    language: str = "zh_TW"
    fullscreen: bool = False
    demo_mode: bool = False
    sound: bool = True
    scares: bool = True
    name: str = ""
    appearance: dict = field(default_factory=lambda: APPEARANCE.copy())
    tutorial_seen: bool = False
    creator: bool = False
    shake: int = 2

    def __post_init__(self):
        if self.shake not in (0,1,2):self.shake=2
        self.appearance = {
            key: max(0, min(STYLE_LIMITS[key] - 1, value))
            for key, default in APPEARANCE.items()
            for value in (self.appearance.get(key, default),)
        }


@dataclass
class Actor:
    kind: str
    position: tuple
    area: str = "campus"
    status: str = "waiting"
    facing: str = "down"
    moving: bool = False
    windup: float = 0
    target: str = ""
    cooldown: float = 0
    chasing: bool = False
    alerted: float = 0
    infection: float = 0
    choice: str = ""
    carried: bool = False
    home: tuple = ()
    identity: int = -1
    last_seen: tuple = ()
    linger: float = 0
    spawn_delay: float = 0
    entry_delay: float = 0
    stride: float = 0
    stunned: float = 0
    carried_key: bool = False
    concealed: bool = False
    reveal: float = 0
    throw_target: tuple = ()
    guard_door: str = ""
    follow_stall: float = 0
    betrayal_checked: bool = False
    bait_until: float = 0
    injury_until: float = 0
    weapon_damage: int = 0
    max_hp: float = 0
    hp: float = -1
    slow: float = 0
    marked: float = 0
    elite: bool = False
    hit_until: float = 0
    entry_gate: str = ""
    flee_from: tuple = ()
    flee_until: float = 0
    walk_to: tuple = ()
    walk_leg: int = 0
    walk_retry: float = 0

    scaled: bool = False

    def __post_init__(self):
        if self.infected and not self.max_hp:
            self.max_hp={"stalker":100,"thrower":60,"hidden":64}.get(self.kind,76)*(1.7 if self.elite else 1)
            self.hp=max(1,self.max_hp-19*self.weapon_damage)
        if not self.home:
            self.home = self.position

    @property
    def infected(self):
        return self.status != "disguised" and (self.kind in KINDS or self.status == "turned")


@dataclass
class Cache:
    id: str
    area: str
    position: tuple
    item: str
    taken: bool = False
    container: str = "cabinet"


@dataclass
class Projectile:
    area: str
    position: tuple
    velocity: tuple
    contaminated: bool
    injury_roll: float
    infection_roll: float
    remaining: float = .85


@dataclass
class Run:
    seed: int
    position: tuple
    area: str = "campus"
    facing: str = "down"
    elapsed: float = 0
    intro: bool = True
    observations: list = field(default_factory=list)
    pack: dict = field(default_factory=lambda: dict.fromkeys(GEAR, 0))
    hunger: float = 100
    thirst: float = 100
    riding: bool = False
    stamina: float = 100
    exhausted: bool = False
    injury_until: float = 0
    stagger_until: float = 0
    infection_until: float = 0
    infection_cause: str = "bite"
    patient_zero: bool = False
    immunity_seen: bool = False
    projectiles: list[Projectile] = field(default_factory=list)
    throws: int = 0
    locked: list[str] = field(default_factory=list)
    access_ready: bool = False
    event_progress: dict = field(default_factory=dict)
    station_uses: list[str] = field(default_factory=list)
    open_rooms: dict[str, list[str]] = field(default_factory=dict)
    closed_gates: list[str] = field(default_factory=list)
    powered_side_gates: list[str] = field(default_factory=list)
    windows: dict[str, str] = field(default_factory=dict)
    window_crossings: int = 0
    selected: int = 0
    trail: list = field(default_factory=list)
    actors: dict[str, Actor] = field(default_factory=dict)
    caches: list[Cache] = field(default_factory=list)
    supply_layout: int = 0
    encounters: dict[str, Encounter] = field(default_factory=dict)
    outbreak: bool = False
    outbreak_at: float = -1
    blackout: bool = False
    storm_until: float = 0
    weather_kind: str = "cloud"
    weather_until: float = 0
    weather_cycle: int = 0
    shortcuts: list[str] = field(default_factory=list)
    latched: dict[str, float] = field(default_factory=dict)
    lure_area: str = ""
    lure_point: tuple = ()
    lure_until: float = 0
    heard_event: str = ""
    heard_voice: str = "female"
    route: dict[str, str] = field(default_factory=dict)
    incident_site: str = ""
    ending: str | None = None
    death: str | None = None
    cleared_fights: list[str] = field(default_factory=list)
    difficulty: str = "normal"
    sandbox: dict = field(default_factory=dict)

    def factor(self, key):
        return self.sandbox.get(key,100)/100

    @property
    def climate(self):
        weather = WEATHER_EFFECTS[self.weather]
        power = self.factor("effects")
        if power == 1:return weather
        if not power:return INDOOR_WEATHER
        return WeatherEffects(**{k:1+(v-1)*power for k,v in asdict(weather).items()})

    @property
    def dusk(self):
        light=self.sandbox.get("light","auto")
        return light=="dusk" or (light=="auto" and self.minute>=17*60+30)

    creator: bool = False
    traits: list = field(default_factory=list)

    run_id: str = ""
    field_save: dict = field(default_factory=dict)
    boss_plan: dict = field(default_factory=dict)
    boss_history: list = field(default_factory=list)
    boss_save: dict = field(default_factory=dict)
    unlocked: list = field(default_factory=lambda:["arc","frost"])
    alarm: float = 0
    hordes: int = 0
    evac_until: float = 0
    combat_build: dict = field(default_factory=dict)
    pending_fight: str = ""
    fight_action: str = ""
    exit_prepared: bool = False
    cure_encounter_started: bool = False
    cure_recipient: str = ""
    cure_carrier: str = ""
    cure_plan: str = ""
    cure_box_point: tuple = ()
    cure_protected_route: bool = False
    cured_companion: str = ""
    reserved_dose: bool = False
    service_verified: bool = False
    service_exit_open: bool = False
    guard_companion: str = ""
    guard_state: str = ""
    ward_route: str = ""
    ward_open: bool = False
    ward_survivors: list[str] = field(default_factory=list)
    ward_rescued: list[str] = field(default_factory=list)
    isolated_residents: list[str] = field(default_factory=list)
    phase_layout_ready: bool = False

    @property
    def stamina_gain(self):
        return 1.25 if "breath" in self.traits else 1.

    @property
    def movement_factor(self):
        return 1.10 if "runner" in self.traits else 1.

    def drain_needs(self, seconds, thirst_factor=1.):
        if self.creator:
            return
        food = .155 * (1.25 if "hungry" in self.traits else 1.)
        water = .225 * (1.2 if "thirsty" in self.traits else 1.)
        self.hunger = max(0, self.hunger - seconds * food * self.factor("hunger"))
        self.thirst = max(0, self.thirst - seconds * water * thirst_factor * self.factor("thirst"))

    def __post_init__(self):
        if self.difficulty == "sandbox":
            from .sandbox import validated
            self.sandbox = validated(self.sandbox)
        else:
            self.sandbox = {}
        if isinstance(self.route, dict):
            finale = self.route.get("sealed")
            if isinstance(finale, str) and finale in CONSTRUCTION_SITES and not self.ending:
                self.cure_encounter_started = self.cure_protected_route = self.ward_open = False
                self.service_exit_open = self.service_verified = False
                self.cure_plan = self.cure_carrier = self.ward_route = ""
                self.cure_box_point = ()
                self.ward_survivors.clear()
                self.ward_rescued.clear()
            for step, place in self.route.items():
                if isinstance(place, str) and place in CONSTRUCTION_SITES:
                    available = sorted(set(ROOM_EVENTS) - {p for p in self.route.values() if isinstance(p, str)})
                    self.route[step] = Random(f"construction-route/{self.seed}/{step}").choice(available)
        if not valid_route(self.route):
            self.route = main_route(self.seed)
        if self.incident_site not in OUTBREAK_SITES:
            self.incident_site = outbreak_site(self.seed)
        if self.weather_kind not in WEATHER_EFFECTS:
            raise ValueError("invalid weather")
        if not self.weather_until:
            self.weather_until = self.elapsed + self.weather_duration()

    def observe(self, key):
        if key in OBSERVATIONS + LEGACY_EVIDENCE and key not in self.observations:
            self.observations.append(key)

    @property
    def minute(self):
        return START_MINUTE + int(self.elapsed / MINUTE_SECONDS)

    @property
    def clock(self):
        hour, minute = divmod(self.minute % 1440, 60)
        return f"{hour:02d}:{minute:02d}"

    def start_outbreak(self):
        if self.outbreak_at >= 0:
            return
        self.outbreak = self.blackout = True
        self.outbreak_at = self.elapsed
        self.release_infected()
        contact_homes = {tuple(actor.home) for key, actor in self.actors.items()
                         if key.startswith("contact_") and actor.area == "campus"}
        for key, actor in self.actors.items():
            if actor.status == "passing":
                stays = actor.kind == "stage_host" or key.startswith("passer_") and tuple(actor.home) not in contact_homes
                actor.status = "waiting" if stays else "gone"

    def release_infected(self):
        if self.outbreak_at < 0:
            return
        for key, actor in self.actors.items():
            if actor.status == "dormant" and self.elapsed - self.outbreak_at >= actor.spawn_delay:
                if key.startswith("mutation_") and actor.concealed and actor.area == self.area != "campus":
                    # A safe room does not gain a new ambush while the player is inside it.
                    continue
                actor.status = "hostile"

    @property
    def infection_phase(self):
        if not self.outbreak or self.outbreak_at < 0:
            return 0
        elapsed = self.elapsed - self.outbreak_at
        return 3 if elapsed >= MUTATION_DELAY else 2 if elapsed >= SPREAD_DELAY else 1

    @property
    def mutation_kind(self):
        return Random(f"infection-direction/{self.seed}").choice(MUTATIONS)

    @property
    def weather(self):
        if self.sandbox.get("sky")=="fixed":return self.sandbox["fixed"]
        if self.sandbox.get("sky")=="cycle":return self.weather_kind
        if self.elapsed < self.storm_until:
            return "storm"
        return "cloud" if self.night and self.weather_kind == "clear" else self.weather_kind

    def weather_duration(self):
        return Random(f"weather-length/{self.seed}/{self.weather_cycle}").randint(6, 10) * MINUTE_SECONDS / self.factor("rate")

    def next_weather(self):
        if self.sandbox.get("sky")=="fixed":return self.sandbox["fixed"]
        if self.sandbox.get("sky")=="cycle":
            choices=self.sandbox["cycle"]
            return choices[(choices.index(self.weather_kind)+1)%len(choices)] if self.weather_kind in choices else choices[0]
        current = "cloud" if self.night and self.weather_kind == "clear" else self.weather_kind
        candidates = [kind for kind in WEATHER_EFFECTS
                      if kind != current and (not self.night or kind != "clear")]
        rng = Random(f"weather-type/{self.seed}/{self.weather_cycle + 1}")
        return rng.choices(candidates, weights=[WEATHER_WEIGHTS[kind] for kind in candidates])[0]

    def advance_weather(self):
        while self.elapsed >= self.weather_until:
            self.weather_kind = self.next_weather()
            self.weather_cycle += 1
            self.weather_until += self.weather_duration()

    @property
    def night(self):
        light=self.sandbox.get("light","auto")
        if light!="auto":return light=="night"
        return "playback" in self.observations or self.blackout

    @property
    def team(self):
        return [key for key, actor in self.actors.items() if actor.status in ("joined", "bitten")
                and actor.choice in ("join", "trust", "escort", "lawn_fast", "lawn_slow", "ward")]

    @property
    def goal(self):
        return next((clue for clue in self.route if clue not in self.observations), MAIN_STEPS[-1])

    @property
    def goal_area(self):
        return self.route[self.goal]

    def expose_player(self, cause):
        if self.creator or not self.sandbox.get("infection",True):
            return ""
        if self.patient_zero:
            if not self.immunity_seen:
                self.immunity_seen = True
                return "immunity_seen"
            return ""
        self.infection_until = self.elapsed + 1.35
        self.infection_cause = cause
        return "throw_infected" if cause == "contamination" else "infection_started"

    def start_cure_encounter(self, lookout=""):
        if not self.cure_encounter_started:
            self.cure_encounter_started = True
            self.cure_recipient = next((key for key in self.team if key != lookout
                                        and (key != self.guard_companion or self.guard_state != "kept")), "")
            if self.cure_recipient:
                ally = self.actors[self.cure_recipient]
                if ally.status != "bitten":
                    ally.status, ally.infection = "bitten", INFECTION_SECONDS
        return self.cure_candidate

    @property
    def cure_candidate(self):
        key = self.cure_recipient
        return key if key in self.team and self.actors[key].status == "bitten" else ""

    def use_cure(self):
        return self.treat_companion(self.cure_candidate)

    def treat_companion(self, key):
        if key in self.team and self.actors[key].status == "bitten":
            ally = self.actors[key]
            ally.status, ally.infection, ally.choice = "joined", 0, "join"
            self.cured_companion = key
            return True
        return False

    def alternate_clue_site(self):
        if tuple(self.route) in (MAIN_STEPS, DEMO_STEPS):
            return None
        checkpoint = tuple(self.route)[2]
        current = self.route[checkpoint]
        occupied = set(self.route.values())
        if current in ROOM_EVENTS:
            candidates = OUTDOOR_CLUES.keys() - occupied
        elif (occupied - {current}) & OUTDOOR_CLUES.keys():
            candidates = ROOM_EVENTS.keys() - occupied
        else:
            candidates = OUTDOOR_CLUES.keys() - occupied
        return Random(f"backup-route/{self.seed}").choice(sorted(candidates))

    def spend_time(self, seconds):
        self.elapsed += seconds
        self.advance_weather()
        self.drain_needs(seconds)

    def add_gear(self, item):
        if item in ("key", "bike", "knife"):
            self.pack[item] = 1
        else:
            self.pack[item] += 1

    @classmethod
    def read(cls, payload):
        payload = dict(payload)
        payload.pop("battery", None)
        payload.pop("bat_uses", None)
        payload.pop("lamp_on", None)
        old_exit_prepared = payload.pop("evacuation_report", False)
        legacy_exit = "exit_prepared" not in payload
        payload.setdefault("exit_prepared", old_exit_prepared)
        payload.setdefault("service_verified", payload.get("service_exit_open", False))
        if "weather_kind" not in payload and ("playback" in payload.get("observations", ()) or payload.get("elapsed", 0) > 260):
            payload["weather_kind"] = "storm"
        if not isinstance(payload.get("pack"), dict):
            raise ValueError("invalid inventory")
        if "lamp" in payload["pack"] or "cell" in payload["pack"]:
            slot = payload.get("selected", 0)
            selected = OLD_GEAR[slot] if 0 <= slot < len(OLD_GEAR) else "food"
        else:
            saved_gear = PREVIOUS_GEAR if "bat" in payload["pack"] else GEAR
            slot = payload.get("selected", 0)
            selected = saved_gear[slot] if 0 <= slot < len(saved_gear) else "food"
        payload["selected"] = GEAR.index(selected) if selected in GEAR else 0
        payload["pack"] = {item: payload["pack"].get(item, 0) for item in GEAR}
        state = cls(**payload)
        state.event_progress.pop("waypoint", None)
        if state.patient_zero:
            state.infection_until = 0
        state.actors = {}
        for key, old_actor in payload.get("actors", {}).items():
            actor = dict(old_actor)
            actor.pop("health", None)
            actor["kind"] = LEGACY_INFECTED.get(actor["kind"], actor["kind"])
            if actor["status"] == "bitten":
                actor["infection"] = min(INFECTION_SECONDS, actor["infection"])
            state.actors[key] = Actor(**actor)
        state.caches = [
            Cache(**{**value, "item": "" if value["item"] in ("lamp", "cell", "bat") else value["item"]})
            for value in state.caches
            if not (value["item"] == "bat" and value.get("container", "cabinet") == "ground")
        ]
        state.projectiles = [Projectile(**value) for value in state.projectiles]
        state.encounters = {key: Encounter(**value) for key, value in state.encounters.items()}
        if legacy_exit and any(e.status == "resolved" and e.outcome == "route_verified"
                               for e in state.encounters.values()):
            state.exit_prepared = True
        state.encounters = choose_events(state.seed, state.encounters)
        current_actors = {event.actor_id for event in state.encounters.values()}
        state.actors = {key: actor for key, actor in state.actors.items()
                        if not key.startswith("enc_") or actor.status not in ("waiting", "disguised")
                        or key in current_actors}
        if not state.outbreak:
            state.actors = {
                key: actor for key, actor in state.actors.items()
                if not key.startswith("enc_") or actor.status not in ("waiting", "disguised")
            }
        if state.outbreak and state.outbreak_at < 0:
            state.outbreak_at = state.elapsed
        if "outbreak" not in payload:
            state.blackout = state.minute >= STOP_MINUTE
            if "playback" in state.observations or state.minute >= SIGNAL_MINUTE:
                state.start_outbreak()
            else:
                for actor in state.actors.values():
                    if actor.status == "hostile":
                        actor.status = "dormant"
        if state.area not in ("campus", *LOCATIONS, *CONSTRUCTION_SITES) or not 0 <= state.selected < len(GEAR):
            raise ValueError("invalid travel state")
        if len(state.position) != 2 or not all(math.isfinite(v) for v in state.position):
            raise ValueError("invalid player position")
        if state.pack.keys() != set(GEAR):
            raise ValueError("invalid inventory")
        return state


class RunStore:
    def __init__(self, directory=None):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_FOLDER
        self.directory = Path(directory) if directory is not None else base / "last-report-baseball-integrated"
        first_launch = not self.directory.exists()
        self.directory.mkdir(parents=True, exist_ok=True)
        if directory is None:
            if first_launch:
                for filename in ("run.json", "profile.json", "outbreak-progression.json"):
                    previous = base / "last-report" / filename
                    if previous.is_file():
                        shutil.copy2(previous, self.directory / filename)
            self.backup_legacy(base)

    def backup_legacy(self, base):
        for name in ("autosave", "slot_1", "slot_2", "slot_3"):
            original = base / f"{name}.json"
            backup = self.directory / f"legacy-{name}.json"
            if original.is_file() and not backup.exists():
                shutil.copy2(original, backup)

    def write(self, name, body):
        target = self.directory / f"{name}.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps({"version": 1, "data": body}, ensure_ascii=False), encoding="utf-8")
        for attempt in range(4):
            try:
                temporary.replace(target)
                return
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(.025 * (attempt + 1))

    def read(self, name, decode):
        target = self.directory / f"{name}.json"
        try:
            envelope = json.loads(target.read_text(encoding="utf-8"))
            if envelope["version"] != 1:
                raise ValueError("unknown format")
            return decode(envelope["data"])
        except FileNotFoundError:
            return None
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            backup = target.with_suffix(f".corrupt-{time.time_ns()}.json")
            if target.exists():
                target.replace(backup)
            return None

    def save(self, run):
        if hasattr(self,"sync"): self.sync(run)
        closed=run.death or (run.ending and not run.event_progress.get("reel"))
        self.write("run", {"closed": run.death or run.ending} if closed else asdict(run))

    def load(self):
        return self.read("run", lambda data: None if data.get("closed") else Run.read(data))

    def profile(self):
        return self.read("profile", lambda data: Profile(**data)) or Profile()


def body(point):
    return pygame.Rect(round(point[0] - 8), round(point[1] - 6), 16, 12)


def move(point, displacement, collides):
    pos = Vector2(point)
    steps = max(1, math.ceil(displacement.length() / 5))
    dx, dy = displacement / steps
    for _ in range(steps):
        if not collides(body((pos.x + dx, pos.y))):
            pos.x += dx
        if not collides(body((pos.x, pos.y + dy))):
            pos.y += dy
    return pos


def visible(a, b, collides):
    start, delta = Vector2(a), Vector2(b) - a
    n = max(1, math.ceil(delta.length() / 10))
    return all(not collides(body(start + delta * (i / n))) for i in range(1, n + 1))


def facing(vector):
    x, y = vector
    if abs(x) > abs(y):
        return "right" if x > 0 else "left"
    return "down" if y > 0 else "up"


def distance(a, b):
    return Vector2(a).distance_to(b)


class CampusSlots:
    """Use the existing collision geometry to find connected, protected spawn cells."""
    def __init__(self, world, rooms):
        self.world = world
        self.rooms = rooms
        self.start = tile_center(SPAWN_TILE)
        self.reachable = self.connected()
        self.doors = {key: Vector2(self.near(world.door(CAMPUS_BUILDINGS[key]))) for key in LOCATIONS}
        self.construction_doors = {key: self.near(world.door(building))
                                   for key, building in CONSTRUCTION_SITES.items()}
        self.stage_host = self.near(Vector2(STAGE_HOST_TILE) * 32)
        self.side_exits = {}
        self.side_entries = {}
        for key in ("general_2", "engineering_1", "engineering_2", "chemistry", "gym",
                    "education", "main_library", "xin_hall", "delta_hall"):
            footprint = pygame.Rect(CAMPUS_BUILDINGS[key]["rect"].pixels())
            approach = (footprint.left - 37, footprint.bottom - 30) if key == "delta_hall" else (footprint.right + 45, footprint.centery)
            self.side_exits[key] = self.near(approach)
            room = rooms[key]
            fixture = next((f.point for f in room.fixtures if f.key == "side_exit"), None)
            if fixture is None:
                cells = self.walkable_cells(room.entry, 20, room.hit)
                reserved = [room.story_point, room.event_point, *(f.point for f in room.fixtures)]
                fixture = max((p for p in cells if all(distance(p, spot) > 55 for spot in reserved)),
                              key=lambda p: p[0] + distance(p, room.entry) * .3)
            self.side_entries[key] = fixture
        self.path_points = [
            Vector2(x * 32, y * 32)
            for road in ROADS + WALKWAYS
            for x, y in road["points"]
        ]
        self.lawn = self.near((122 * 32, 57 * 32))
        self.lake = self.near((95 * 32, 84 * 32))
        self.incidents = {
            key: self.near(Vector2(tile) * 32)
            for key, tile in {
                "lake": (105, 75), "lawn": (125, 55), "clock": (107, 71), "plaza": (106, 64),
            }.items()
        }
        self.outdoor_clues = {key: self.near(Vector2(tile) * 32) for key, tile in OUTDOOR_CLUES.items()}
        passer_tiles = ((139,43), (133,48), (126,54), (117,64), (94,79))
        self.passer_points = [self.near(Vector2(tile) * 32) for tile in passer_tiles]
        self.containers = {key: self.room_containers(room) for key, room in rooms.items()}
        self.start_rooms = sorted(self.containers, key=lambda key: distance(self.doors[key], self.start))[:3]
        self.window_entries, self.window_exits = {}, {}
        self.window_walls, self.window_sills, self.room_window_walls = {}, {}, {}
        self.room_window_axes = {}
        for key in sorted(set(self.side_entries) | {"clinic", "computer_science", "materials_tech"}):
            room = rooms[key]
            reserved = [room.entry, room.story_point, room.event_point, *[f.point for f in room.fixtures],
                        *(point for point, _ in self.containers[key])]
            if key in self.side_entries:
                reserved.append(self.side_entries[key])
            cells = self.walkable_cells(room.entry, 16, room.hit)
            candidates = [p for p in cells if all(distance(p, spot) > 45 for spot in reserved)
                          and not any(section.bounds.inflate(24, 24).collidepoint(p)
                                      for section in room.sections.values())]
            if not candidates:
                continue
            footprint = pygame.Rect(CAMPUS_BUILDINGS[key]["rect"].pixels())
            for fraction in (.24, .76, .17, .83, .32, .68):
                wall = (round(footprint.left + footprint.width * fraction), footprint.bottom - 1)
                sill = world.facade_window_sill(key, wall[0])
                outside = self.near((wall[0], wall[1] + 26))
                if (sill is not None and outside[1] > wall[1] and distance(outside, wall) <= 65
                        and distance(outside, self.doors[key]) >= 38):
                    break
            else:
                continue
            south_edges = [(end[0] + 17, start[0] - 17, start[1])
                           for start, end in zip(room.outline, room.outline[1:] + room.outline[:1])
                           if start[1] == end[1] and start[0] - end[0] > 55]
            wall_candidates = [(point, (point[0], y)) for point in candidates for left, right, y in south_edges
                               if left <= point[0] <= right and 12 <= y - point[1] <= 80]
            axis = (1, 0)
            if not wall_candidates:
                axis = (0, 1)
                side_edges = [(min(start[1], end[1])+17, max(start[1], end[1])-17,
                               start[0], 1 if end[1] < start[1] else -1)
                              for start, end in zip(room.outline, room.outline[1:] + room.outline[:1])
                              if start[0] == end[0] and abs(start[1]-end[1]) > 55]
                wall_candidates = [(point, (x, point[1])) for point in candidates for top, bottom, x, normal in side_edges
                                   if top <= point[1] <= bottom and 12 <= (point[0]-x)*normal <= 80]
                if not wall_candidates:
                    continue
            inside, inside_wall = min(wall_candidates, key=lambda pair: (
                (pair[1][0] < room.entry[0]) != (wall[0] < footprint.centerx),
                abs(pair[0][0] - room.entry[0]) + distance(*pair)*2))
            self.window_walls[key], self.window_sills[key] = wall, sill
            self.room_window_walls[key] = inside_wall
            self.room_window_axes[key] = axis
            self.window_exits[key], self.window_entries[key] = outside, inside
        self.event_points = {}
        self.hidden_spots = {}
        self.quarantine_doors, self.service_entries, self.service_exits = {}, {}, {}
        for key, room in rooms.items():
            reserved = [room.entry, room.story_point, room.event_point, *(f.point for f in room.fixtures)]
            if key in self.side_entries:
                reserved.append(self.side_entries[key])
            walkable = self.walkable_cells(room.entry, 24, room.hit)
            self.hidden_spots[key] = [
                p for p in self.walkable_cells(room.entry, 30, room.hit)
                if all(distance(p, point) >= 112 for point in reserved)
            ]
            if key in self.window_entries:
                reserved.append(self.window_entries[key])
            reserved.extend(point for point, _ in self.containers[key])
            candidates = [p for p in walkable if all(distance(p, point) >= 33 for point in reserved)
                          and not any(section.bounds.inflate(24, 24).collidepoint(p)
                                      for section in room.sections.values())]
            self.quarantine_doors[key] = min(candidates, key=lambda p: abs(distance(p, room.story_point)-158))
            self.service_entries[key] = max(candidates, key=lambda p: min(distance(p, room.entry),
                                                                         distance(p, self.quarantine_doors[key])))
            footprint = pygame.Rect(CAMPUS_BUILDINGS[key]["rect"].pixels())
            approach = (footprint.right + 47, footprint.bottom + 33)
            self.service_exits[key] = self.near(approach)
        for key in ("general_4", "gym", "xin_hall"):
            room = rooms[key]
            cells = self.walkable_cells(room.entry, 16, room.hit)
            occupied = [room.story_point, room.event_point, *(f.point for f in room.fixtures),
                        *(point for point, _ in self.containers[key])]
            choices = [p for p in cells if all(distance(p, spot) >= 48 for spot in occupied)]
            near = min(choices, key=lambda p: distance(p, room.event_point))
            far = max(choices, key=lambda p: distance(p, near))
            self.event_points[key] = (near, far)
        self.enemies = self.enemy_groups()

    def connected(self):
        start = tuple(round(v / 16) * 16 for v in self.start)
        return self.walkable_cells(start, 16, self.world.collides)

    @staticmethod
    def walkable_cells(start, step, collides):
        queue = deque([start])
        seen = {start}
        walkable = []
        while queue:
            x, y = queue.popleft()
            if collides(body((x, y))):
                continue
            walkable.append((x, y))
            for dx, dy in DIRECTIONS:
                neighbor = (x + dx * step, y + dy * step)
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
        return walkable

    def near(self, point):
        closest = min(self.reachable, key=Vector2(point).distance_squared_to)
        if not self.world.collides(body(point)) and visible(closest, point, self.world.collides):
            return tuple(point)
        return closest

    def room_containers(self, room):
        reachable = self.walkable_cells(room.entry, 12, room.hit)
        reserved = [room.story_point, room.event_point, *(fixture.point for fixture in room.fixtures)]
        spots = []
        for furniture, kind in room.storage:
            # Search from beside the furniture, with the player box outside it.
            for point in ((furniture.centerx, furniture.bottom + 14),
                          (furniture.right + 15, furniture.centery),
                          (furniture.left - 15, furniture.centery),
                          (furniture.centerx, furniture.top - 10)):
                if room.hit(body(point)) or any(distance(point, other) < 30 for other in reserved):
                    continue
                near = min(reachable, key=Vector2(point).distance_squared_to)
                if distance(point, near) <= 17 and visible(near, point, room.hit):
                    spots.append((point, kind))
                    reserved.append(point)
                    break
        return spots

    def restore_room_positions(self, run):
        """Keep an older save playable if a rebuilt floor covered a standing point."""
        cells = {}

        if run.area in self.construction_doors:
            change_area(run, "campus", self.construction_doors[run.area], self.world.collides)
        for key, actor in list(run.actors.items()):
            if actor.area in CONSTRUCTION_SITES:
                if key in run.team:
                    actor.area = run.area
                    regroup_companion(actor, run.position, 0, self.world.collides if run.area == "campus"
                                      else self.rooms[run.area].hit, run.facing)
                else:
                    del run.actors[key]
        relocated = [cache for cache in run.caches
                     if cache.area in CONSTRUCTION_SITES and cache.item and not cache.taken]
        run.caches[:] = [cache for cache in run.caches if cache.area not in CONSTRUCTION_SITES]
        vacancies = [cache for cache in run.caches if cache.area in self.rooms and cache.area not in run.locked
                     and not cache.item and not cache.taken]
        for index, cache in enumerate(relocated):
            if index < len(vacancies):
                vacancies[index].item = cache.item
            else:
                run.add_gear(cache.item)

        def safe(area, point):
            if area == "campus":
                return self.near(point) if self.world.collides(body(point)) else point
            room = self.rooms.get(area)
            if room is None or not room.hit(body(point)):
                return point
            if area not in cells:
                cells[area] = self.walkable_cells(room.entry, 8, room.hit)
            return min(cells[area], key=lambda p: distance(point,p))

        new_position = safe(run.area,run.position)
        if new_position != run.position:
            run.position = new_position
            run.trail.clear()
        for cache in run.caches:
            if not cache.taken:
                cache.position = safe(cache.area,cache.position)
        for actor in run.actors.values():
            actor.position = safe(actor.area,actor.position)
            actor.home = safe(actor.area,actor.home)
        self.restore_stage_host(run)
        self.restore_contacts(run)

    def restore_stage_host(self, run):
        host = run.actors.get("stage_host")
        if host is None:
            run.actors["stage_host"] = Actor("stage_host", self.stage_host,
                                             status="waiting" if run.outbreak else "passing")
        elif host.kind == "stage_host" and host.status in ("sheltered", "gone", "passing"):
            host.status = "waiting" if run.outbreak else "passing"

    def restore_contacts(self, run):
        if "contact_0" in run.actors:
            return
        rng = Random(f"disguised-contacts/{run.seed}")
        outdoor = [("campus", point) for point in rng.sample(self.passer_points, 3)]
        indoor = []
        excluded = set(run.locked) | set(run.route.values()) | set(STORY_ROOMS)
        occupied = {actor.area for actor in run.actors.values() if actor.infected and actor.area != "campus"}
        for area, room in sorted(self.rooms.items()):
            if area in excluded or area in occupied:
                continue
            reserved = (self.quarantine_doors[area], self.service_entries[area],
                        *(point for point, _ in self.containers[area]))
            options = [point for point in self.hidden_spots[area]
                       if not any(section.bounds.inflate(24, 24).collidepoint(point)
                                  for section in room.sections.values())
                       and all(distance(point, spot) > 39 for spot in reserved)]
            if options:
                indoor.append((area, rng.choice(options)))
        indoor = rng.sample(indoor, min(3, len(indoor)))
        positions = outdoor + indoor
        disguised = {rng.randrange(len(outdoor))}
        if indoor:
            disguised.add(len(outdoor) + rng.randrange(len(indoor)))
        used = {event.person for event in run.encounters.values()}
        names = rng.sample([index for index in range(len(NAMES)) if index not in used], len(positions))
        for index, (area, point) in enumerate(positions):
            run.actors[f"contact_{index}"] = Actor(
                "student", point, area, "disguised" if index in disguised else "waiting",
                identity=names[index],
            )

    def place_supplies(self, run):
        rng = Random(f"stocked-rooms/{run.seed}")
        starts = self.start_rooms
        early = ["water", "food", "water"]
        rng.shuffle(early)
        rooms = [key for key in self.containers if key not in starts]
        rng.shuffle(rooms)
        staples = ["water", "food"] * math.ceil(len(rooms) / 2)
        rng.shuffle(staples)
        extras = ["water"] * 10 + ["food"] * 10 + ["bike"]
        rng.shuffle(extras)
        caches = []
        for key in [*starts, *rooms]:
            spots = self.containers[key]
            picked = rng.sample(spots, min(3, len(spots)))
            for index, (point, container) in enumerate(picked):
                if key in starts and early:
                    item = early.pop()
                elif index == 0:
                    item = staples.pop() if staples else rng.choice(("water", "food"))
                else:
                    item = ""
                caches.append(Cache(f"{key}/{index}", key, point, item, container=container))
        # Fill a second group of drawers across the campus instead of exhausting the pool
        # in the first few buildings iterated.
        spare = [cache for cache in caches if not cache.item]
        rng.shuffle(spare)
        for cache, item in zip(spare, extras):
            cache.item = item
        return caches

    def restore_supplies(self, run):
        if run.supply_layout >= 2:
            missing = self.containers.keys() - {cache.area for cache in run.caches}
            for area in sorted(missing):
                rng = Random(f"expanded-campus-supplies/{run.seed}/{area}")
                choices = self.containers[area]
                for index, (point, container) in enumerate(rng.sample(choices, min(3, len(choices)))):
                    item = rng.choice(("food","water")) if index == 0 else ""
                    run.caches.append(Cache(f"{area}/{index}",area,point,item,container=container))
            return
        previously_opened = {(cache.area, tuple(cache.position)) for cache in run.caches if cache.taken}
        consumed = Counter(cache.item for cache in run.caches if cache.taken and cache.item)
        run.caches = self.place_supplies(run)
        for cache in sorted(run.caches, key=lambda cache: (cache.area, tuple(cache.position)) not in previously_opened):
            if consumed[cache.item]:
                consumed[cache.item] -= 1
                cache.taken = True
        run.supply_layout = 2

    def stock_new_supplies(self, run):
        if run.supply_layout >= 3:
            return
        rng = Random(f"emergency-supplies/{run.seed}")
        empty = [cache for cache in run.caches if cache.area != "campus" and not cache.taken and not cache.item]
        rng.shuffle(empty)
        early = [cache for cache in empty if cache.area in self.start_rooms]
        preferred = early[:1] or [cache for cache in run.caches if cache.area in self.start_rooms
                                  and cache.item in ("food", "water") and not cache.taken][:1]
        if preferred:
            preferred[0].item = "key"
        copies = [cache for cache in empty if not cache.item and cache.area not in run.locked
                  and cache.area not in self.start_rooms]
        for cache in copies[:2]:
            cache.item = "key"
        remaining = [cache for cache in empty if not cache.item]
        for cache, item in zip(remaining, ("knife", "knife") + ("bandage",) * 11):
            cache.item = item
        run.supply_layout = 3

    def enemy_groups(self):
        protected = [self.start, *self.doors.values(), *self.incidents.values()]
        groups = []
        for x1, y1, x2, y2 in ((82, 42, 136, 69), (78, 65, 140, 98), (76, 93, 138, 127)):
            groups.append([
                point for point in self.reachable
                if x1*32 <= point[0] < x2*32 and y1*32 <= point[1] < y2*32
                and all(distance(point, safe) >= (400 if safe == self.start else 144) for safe in protected)
                and any(Vector2(point).distance_squared_to(node) <= 200**2 for node in self.path_points)
            ])
        return groups

    def restore_infection_phases(self, run):
        if run.phase_layout_ready:
            return
        rng = Random(f"infection-phases/{run.seed}")
        site = self.incidents[run.incident_site]
        outdoor = sorted(((key, actor) for key, actor in run.actors.items() if key.startswith("enemy_")),
                         key=lambda pair: distance(pair[1].home, site))
        for index, (_, actor) in enumerate(outdoor):
            if actor.status == "dormant":
                actor.spawn_delay = (index % 3) * 5 if index < 9 else SPREAD_DELAY
        guarded = set()
        for actor in run.actors.values():
            if actor.guard_door:
                area, _, side = actor.guard_door.partition("/")
                guarded.add(area)
                if actor.status == "dormant":
                    actor.spawn_delay = SPREAD_DELAY
                    point = (self.side_exits if side else self.doors).get(area)
                    if point and distance(point, actor.position) >= 45:
                        actor.position = actor.home = tuple(point)
            elif actor.status == "dormant" and actor.area != "campus":
                actor.spawn_delay = max(actor.spawn_delay, SPREAD_DELAY)
        for area in sorted(self.side_exits.keys() - guarded, key=lambda key: distance(self.doors[key], site))[:max(0, 2-len(guarded))]:
            point = self.doors[area]
            run.actors[f"guard_{area}"] = Actor("stalker", tuple(point), status="dormant",
                                                   spawn_delay=SPREAD_DELAY, guard_door=area)

        # Keep active enemies from older saves, but reschedule their dormant replacements.
        for key in [key for key, actor in run.actors.items()
                    if key.startswith("mutation_") and actor.status == "dormant"]:
            del run.actors[key]
        kind = run.mutation_kind
        if kind == "hidden":
            occupied_rooms = {actor.area for actor in run.actors.values() if actor.infected}
            rooms = [area for area, spots in self.hidden_spots.items()
                     if spots and area not in occupied_rooms and area != run.area]
            rooms.sort(key=lambda key: distance(self.doors[key], site))
            for area in rng.sample(rooms[:8], min(3, len(rooms))):
                run.actors[f"mutation_phase_{area}"] = Actor(
                    kind, rng.choice(self.hidden_spots[area]), area, status="dormant",
                    spawn_delay=MUTATION_DELAY, concealed=True)
        else:
            self.place_trailing_mutations(run, rng, kind)
        run.phase_layout_ready = True

    def place_trailing_mutations(self, run, rng, kind):
        candidates = [*self.enemies[1], *self.enemies[2]]
        rng.shuffle(candidates)
        occupied = [actor.position for actor in run.actors.values() if actor.infected and actor.area == "campus"]
        for index in range(3):
            point = next((point for point in candidates if all(distance(point, other) >= 125 for other in occupied)), None)
            if point is None:
                break
            occupied.append(point)
            run.actors[f"mutation_phase_{index}"] = Actor(kind, point, status="dormant", spawn_delay=MUTATION_DELAY)

    def restore_access(self, run):
        if run.access_ready:
            return
        rng = Random(f"campus-access/{run.seed}")
        lockable = sorted(set(self.doors) - set(self.start_rooms) - {run.area})
        run.locked = rng.sample(lockable, rng.randint(3, 5))
        available = [c for c in run.caches if c.area in self.doors and not c.taken and c.area not in run.locked]
        if available:
            candidate = rng.choice([c for c in available if not c.item] or available)
            displaced = candidate.item
            candidate.item = "key"
            if displaced:
                empty = [c for c in run.caches if c is not candidate and not c.item and not c.taken]
                if empty:
                    rng.choice(empty).item = displaced
        else:
            area = rng.choice(self.start_rooms)
            point, container = self.containers[area][0]
            run.caches.append(Cache("access/key", area, point, "key", container=container))
        if not run.pack["bike"] and not any(c.item == "bike" and not c.taken for c in run.caches):
            area = rng.choice(self.start_rooms)
            point, _ = self.containers[area][0]
            run.caches.append(Cache("access/bike", area, point, "bike", container="bike"))
        carriers = [actor for key, actor in run.actors.items()
                    if key.startswith("enemy_") and actor.status in ("dormant", "hostile")]
        for actor in rng.sample(carriers, min(3, len(carriers))):
            actor.carried_key = True
        for area in rng.sample(sorted(self.side_entries), 5):
            if rng.random() < .55:
                side = rng.choice((False, True))
                gate = area + ("/side" if side else "")
                point = self.side_exits[area] if side else tuple(self.doors[area])
                spot = self.near(Vector2(point) + (0, 32))
                run.actors[f"guard_{area}"] = Actor("stalker", spot, status="dormant",
                                                   spawn_delay=6, guard_door=gate)
        for index, area in enumerate(rng.sample(sorted(self.doors), 7)):
            candidates = self.hidden_spots[area]
            if candidates:
                run.actors[f"indoor_{area}"] = Actor("hidden", rng.choice(candidates), area,
                                                    status="dormant", spawn_delay=3 + index * 2,
                                                    concealed=True)
        run.access_ready = True

    def new(self, seed=None, *, demo_mode=False):
        seed = SystemRandom().getrandbits(63) if seed is None else seed
        rng = Random(seed)
        patient_zero = Random(f"patient-zero/{seed}").randrange(100) < PATIENT_ZERO_CHANCE
        initial_weather = Random(f"weather-start/{seed}").choices(tuple(WEATHER_WEIGHTS),
                                                                  weights=tuple(WEATHER_WEIGHTS.values()))[0]
        run = Run(seed, self.start, encounters=choose_events(seed), patient_zero=patient_zero,
                  weather_kind=initial_weather, route=demo_route() if demo_mode else {})
        self.restore_supplies(run)
        kinds = (["hunter"] * 17 + ["hidden"] * 6 + ["stalker"] * 4 + ["thrower"] * 3)
        rng.shuffle(kinds)
        for group in self.enemies:
            selected = []
            candidates = group.copy()
            rng.shuffle(candidates)
            for point in candidates:
                if all(distance(point, other) >= 125 for other in selected):
                    selected.append(point)
                    enemy_id = f"enemy_{len(run.actors)}"
                    kind = kinds.pop()
                    run.actors[enemy_id] = Actor(kind, point, status="dormant",
                                                 spawn_delay=((len(selected)-1) % 3) * 5,
                                                 concealed=kind == "hidden")
                    if len(selected) == 10:
                        break
        run.actors.update({
            "student": Actor("student", (530, 350), "education"),
            "clerk": Actor("clerk", (1010, 342), "main_library"),
            "stranger": Actor("stranger", self.lake),
        })
        for i, point in enumerate(self.passer_points):
            run.actors[f"passer_{i}"] = Actor("student", point, status="passing", identity=i)
        self.restore_stage_host(run)
        self.restore_access(run)
        self.stock_new_supplies(run)
        self.restore_infection_phases(run)
        self.restore_contacts(run)
        return run


def nearby_targets(run, area):
    return [
        (key, actor) for key, actor in run.actors.items()
        if actor.area == area and actor.status not in ("gone", "dormant", "contained") and actor.entry_delay <= 0
        and (run.outbreak or not key.startswith("contact_"))
    ]


def use_gear(run, item, collides, *, heavy=False, heading=None):
    if not run.pack[item]:
        return "empty"
    if item in ("food", "water"):
        field_name = "hunger" if item == "food" else "thirst"
        need = getattr(run, field_name)
        if need > 94:
            return "full"
        setattr(run, field_name, min(100, need + (38 if item == "food" else 46)))
        run.pack[item] -= 1
    elif item == "key":
        return "key_ready"
    elif item == "bike":
        if run.area != "campus":
            return "bike_outside"
        run.riding = not run.riding
    elif item == "bandage":
        if run.injury_until <= run.elapsed:
            return "no_injury"
        run.injury_until = 0
        run.pack[item] -= 1
    elif item in WEAPON_STATS:
        heavy = heavy and item == "knife"
        reach, effort, damage = HEAVY_KNIFE if heavy else WEAPON_STATS[item]
        if run.stamina < effort:
            return "too_tired"
        run.stamina -= effort
        direction = heading if heading is not None else Vector2(FACING[run.facing])
        targets = sorted(nearby_targets(run, run.area), key=lambda pair: distance(pair[1].position, run.position))
        for key, enemy in targets:
            if not enemy.infected:
                continue
            delta = Vector2(enemy.position) - run.position
            if delta.length_squared() <= reach**2 and delta.dot(direction) >= -5 and visible(run.position, enemy.position, collides):
                enemy.weapon_damage += damage
                defeated = enemy.weapon_damage >= (5 if enemy.kind == "stalker" else 4)
                enemy.windup = 0
                enemy.throw_target = ()
                enemy.stunned = .9 if heavy else .58
                enemy.concealed = False
                enemy.chasing = False
                enemy.moving = False
                if defeated:
                    enemy.status = "gone"
                if enemy.carried_key:
                    enemy.carried_key = False
                    run.caches.append(Cache(f"drop/{key}", run.area, enemy.position, "key", container="dropped_key"))
                break
    return f"used_{item}_heavy" if item == "knife" and heavy else f"used_{item}"


def follow(actor, target, speed, dt, collides):
    start = Vector2(actor.position)
    delta = Vector2(target) - start
    if delta.length_squared() < 1:
        actor.moving = False
        return
    stride = delta.normalize() * min(speed * dt, delta.length())
    direct = move(start, stride, collides)
    travel = direct.distance_to(start)
    actor.moving = travel > .06
    if actor.moving:
        offset = direct - start
        previous = Vector2(FACING[actor.facing])
        if previous.dot(offset) < travel * .48:
            actor.facing = facing(offset)
        actor.stride = (actor.stride + travel) % 4800
    actor.position = tuple(direct)


def regroup_companion(companion, position, index, collides, heading="down"):
    backward = -Vector2(FACING[heading])
    for offset in (backward, backward.rotate(90), backward.rotate(-90), -backward):
        point = Vector2(position) + offset * (31 + index * 22)
        if visible(position, point, collides):
            break
    else:
        point = position
    companion.position = tuple(point)
    companion.moving = False
    companion.follow_stall = 0
    companion.flee_from = ()
    companion.flee_until = 0


def follow_companion(run, actor, index, dt, collides):
    gap = distance(actor.position, run.position)
    direct = visible(actor.position, run.position, collides)
    if direct and gap <= 37 + index * 25:
        actor.moving = False
        actor.follow_stall = 0
        return
    target = run.position
    if not direct:
        target = next((point for point in reversed(run.trail)
                       if distance(actor.position, point) > 17 and visible(actor.position, point, collides)), actor.position)
    speed = (276 if run.riding else 203) + min(75, gap * .30)
    if actor.status == "bitten" or actor.injury_until > run.elapsed:
        speed *= .80
    if run.cure_carrier != "player" and run.actors.get(run.cure_carrier) is actor:
        speed *= .78
    follow(actor, target, speed, dt, collides)
    actor.follow_stall = 0 if direct else actor.follow_stall + dt
    if actor.follow_stall >= 1.4 or gap > 425:
        regroup_companion(actor, run.position, index, collides, run.facing)


def nearby_threats(run, point, collides):
    return [enemy for _, enemy in nearby_targets(run, run.area)
            if enemy.infected and not enemy.concealed and not enemy.stunned
            and distance(enemy.position, point) < 155 and visible(enemy.position, point, collides)]


def stroll(run, key, person, dt, collides, radius):
    """Pick short visible legs around a home point, without consuming story RNG."""
    pos = Vector2(person.position)
    person.moving = False
    if not dt or pos.distance_squared_to(run.position) > 825**2:
        return
    near = Vector2(run.position) - pos
    if near.length_squared() < 43**2 and visible(pos, run.position, collides):
        if near.length_squared() > 4:
            person.facing = facing(near)
        return
    # Brief, staggered orientation on first sight, then keep walking between legs.
    if not person.walk_leg and not person.walk_retry:
        person.walk_retry = run.elapsed + .14 + (person.identity % 5) * .035
    if person.walk_retry > run.elapsed:
        return
    home = Vector2(person.home)
    if not person.walk_to or pos.distance_squared_to(person.walk_to) < 2:
        person.walk_leg += 1
        rng = Random(f"walk/{run.seed}/{key}/{person.walk_leg}")
        angle = rng.random() * 360
        person.walk_to = ()
        # Prefer the usual route. In cramped rooms try a shorter stride.
        for i in range(16):
            reach = radius * rng.uniform(.66, 1.) * (.55 if i >= 8 else 1.)
            dest = home + Vector2(reach, 0).rotate(angle + i * 137.508)
            if pos.distance_to(dest) < max(8, reach * .65):
                continue
            if visible(pos, dest, collides):
                person.walk_to = tuple(dest)
                break
        if not person.walk_to:
            # A fleeing civilian may end up around a corner from home.
            if pos.distance_to(home) > radius:
                for turn in (0, 45, -45, 85, -85):
                    dest = pos + (home-pos).normalize().rotate(turn) * 24
                    if visible(pos, dest, collides):
                        person.walk_to = tuple(dest)
                        break
            if not person.walk_to:
                person.walk_retry = run.elapsed + .38
                return
    speed = 33 + (sum(map(ord,key)) + person.identity * 7) % 19
    if person.status == "bitten" or person.injury_until > run.elapsed:
        speed *= .55
    follow(person, person.walk_to, speed, dt, collides)
    if not person.moving or Vector2(person.position).distance_to(person.walk_to) >= pos.distance_to(person.walk_to):
        person.walk_to = ()


def advance_civilian_flight(run, actor, dt, collides):
    """Move away from the last known danger without walking through obstacles."""
    if not actor.flee_from or actor.flee_until <= run.elapsed:
        if actor.flee_from:
            actor.walk_retry = run.elapsed + .36
        actor.flee_from = ()
        return False

    start = Vector2(actor.position)
    actor.walk_to = ()
    away = start - actor.flee_from
    away = away.normalize() if away else Vector2(FACING[actor.facing])
    speed = 82 if actor.status == "bitten" or actor.injury_until > run.elapsed else 164
    actor.moving = False
    for lookahead in (32, 15):
        for angle in (0, 45, -45, 90, -90):
            shelter = start + away.rotate(angle) * lookahead
            if visible(start, shelter, collides):
                follow(actor, shelter, speed, dt, collides)
                return True
    return True


def flee_from_infected(run, actor, enemies, dt, collides, radius):
    threats = (enemy for enemy in enemies
               if distance(actor.position, enemy.position) < radius
               and visible(actor.position, enemy.position, collides))
    closest = min(threats, key=lambda enemy: distance(actor.position, enemy.position), default=None)
    if closest:
        actor.flee_from = tuple(closest.position)
        actor.flee_until = max(actor.flee_until, run.elapsed + 1.6)
    return advance_civilian_flight(run, actor, dt, collides)


def divert_with_companion(run, key, collides):
    actor = run.actors.get(key)
    if (not run.outbreak or run.infection_until or key not in run.team or actor.status != "joined"
            or actor.area != run.area or distance(actor.position, run.position) > 72
            or not visible(run.position, actor.position, collides)):
        return False
    threats = nearby_threats(run, actor.position, collides)
    if not threats:
        return False
    actor.status, actor.choice, actor.moving = "waiting", "abandoned", False
    actor.bait_until = run.elapsed + 6
    for enemy in threats:
        if enemy.target != key:
            enemy.windup = 0
            enemy.throw_target = ()
        enemy.target = key
    return True


def change_area(run, area, point, collides):
    if run.area == area:
        return
    for i, key in enumerate(run.team):
        companion = run.actors[key]
        companion.area = area
        regroup_companion(companion, point, i, collides, run.facing)
    run.area, run.position = area, tuple(point)
    run.trail.clear()
    run.riding = False


def cross_door(run, area, source, destination, source_clear, destination_clear, door):
    """Move the player and any close pursuers that can see the same doorway."""
    pursuing = []
    if run.outbreak and run.latched.get(door, 0) <= run.elapsed:
        pursuing = sorted(
            (actor for _, actor in nearby_targets(run, run.area)
             if actor.infected and actor.chasing and not actor.stunned and not actor.concealed
             and actor.target in ("", "player")
             and distance(source, actor.position) <= 165 and visible(actor.position, source, source_clear)),
            key=lambda actor: distance(source, actor.position),
        )[:2]
    change_area(run, area, destination, destination_clear)
    remaining = []
    for index, enemy in enumerate(pursuing):
        # Arrive just behind the threshold from the player's point of view.
        angle = 1 if index % 2 else -1
        for offset in ((0, 38+index*18), (0, -38-index*18), (angle*44, 0), (-angle*44, 0)):
            arrival = Vector2(destination) + offset
            if not destination_clear(body(arrival)) and visible(destination, arrival, destination_clear):
                break
        else:
            continue
        enemy.area = area
        enemy.position = enemy.home = tuple(arrival)
        enemy.last_seen = tuple(destination)
        enemy.linger, enemy.alerted = 4., 7.
        enemy.windup, enemy.cooldown = 0., .6
        enemy.target = "player"
        enemy.moving = False
        enemy.entry_delay = 1.32 + index * .72
        enemy.entry_gate = door
        remaining.append(enemy.kind)
    return remaining


def launch_projectile(run, enemy):
    aim = Vector2(enemy.throw_target) - enemy.position
    if not aim.length_squared():
        return
    rolls = Random(f"projectile/{run.seed}/{run.throws}")
    run.throws += 1
    run.projectiles.append(Projectile(run.area, enemy.position, tuple(aim.normalize() * 350),
                                      rolls.random() < .4, rolls.random(), rolls.random()))


def advance_projectiles(run, dt, collides, battle=None):
    notices = []
    active = []
    for projectile in run.projectiles:
        step = min(projectile.remaining, dt)
        projectile.remaining -= dt
        if projectile.area != run.area:
            if projectile.remaining > 0:
                active.append(projectile)
            continue
        velocity = Vector2(projectile.velocity)
        start = Vector2(projectile.position)
        samples = max(1, math.ceil(velocity.length() * step / 6))
        for index in range(1, samples + 1):
            point = start + velocity * step * index / samples
            if collides(pygame.Rect(round(point.x) - 3, round(point.y) - 3, 6, 6)):
                break
            if distance(point, run.position) <= 15:
                if run.creator:
                    break
                if battle:
                    battle.hurt_player(14,6 if projectile.contaminated else 0,source=point-velocity*.2)
                    notices.append("throw_hit")
                    break
                if projectile.injury_roll < .35:
                    run.injury_until = max(run.injury_until, run.elapsed + 10)
                    notices.append("throw_injury")
                    if projectile.contaminated and projectile.infection_roll < .20:
                        if event := run.expose_player("contamination"):
                            notices.append(event)
                else:
                    notices.append("throw_hit")
                break
        else:
            if projectile.remaining > 0:
                projectile.position = tuple(point)
                active.append(projectile)
    run.projectiles = active
    return notices


def simulate(run, dt, direction, sprinting, collides, *, crouching=False, battle=None):
    """Advance only during active gameplay. Output IDs for UI/audio events."""
    if run.death or run.ending:
        return []
    run.elapsed += dt
    run.advance_weather()
    if run.creator:
        run.infection_until = run.injury_until = run.stagger_until = 0
    if run.infection_until:
        if run.elapsed >= run.infection_until:
            run.death = run.infection_cause
            return [run.death]
        return []
    run.release_infected()
    outdoors = run.area == "campus"
    weather = run.climate if outdoors else INDOOR_WEATHER
    if run.stamina < 8:
        run.exhausted = True
    elif run.stamina >= 27:
        run.exhausted = False
    crouching = crouching and not run.riding
    sprinting = sprinting and not crouching and not run.riding and not run.exhausted
    if sprinting and direction:
        run.stamina = max(0, run.stamina - dt * 17 * weather.sprint_cost)
    elif not battle or battle.dodge_wait <= .85:
        run.stamina = min(100, run.stamina + dt * 11 * run.stamina_gain)
    exertion = 1.27 if sprinting and direction else 1
    thirst_modifier = weather.sprint_thirst if sprinting and direction else 1
    run.drain_needs(dt * exertion, thirst_modifier)
    if not run.creator and (not run.hunger or not run.thirst):
        run.death = "hunger" if not run.hunger else "thirst"
        return [run.death]
    footstep = 0
    if direction:
        run.facing = facing(direction)
        speed = 268 if run.riding else CROUCH_SPEED if crouching else 192 if sprinting else 132
        speed *= run.movement_factor * weather.movement * (1.45 if battle and battle.rush>0 else 1)
        if run.elapsed < run.injury_until:
            speed *= .8
        if run.elapsed < run.stagger_until:
            speed *= .5
        if "carrying_parcel" in run.event_progress or run.cure_carrier == "player":
            speed *= .78
        previous = run.position
        run.position = tuple(move(run.position, direction.normalize() * speed * dt, collides))
        if distance(previous, run.position) > .1:
            footstep = 95 if run.riding else 7 if crouching else 65 if sprinting else 30
            if not run.riding and run.elapsed < run.event_progress.get("quiet_until", 0):
                footstep *= .5
    if not run.trail or distance(run.trail[-1], run.position) > 20:
        run.trail.append(run.position)
        del run.trail[:-45]
    notices = advance_projectiles(run, dt, collides, battle)
    if run.infection_until:
        return notices
    for key, actor in run.actors.items():
        if actor.entry_delay > 0:
            actor.entry_delay = max(0., actor.entry_delay - dt)
            if not actor.entry_delay and actor.area == run.area:
                remaining = run.latched.get(actor.entry_gate, 0) - run.elapsed
                if remaining > 0:
                    actor.entry_delay = remaining
                else:
                    if actor.entry_gate in run.closed_gates:
                        run.closed_gates.remove(actor.entry_gate)
                    notices.append("door_breach/" + actor.kind)
        if actor.status not in ("passing", "joined", "bitten") and not actor.infected:
            actor.moving = False
        if actor.status not in ("bitten", "quarantined"):
            continue
        actor.infection -= dt
        if actor.infection <= 0:
            actor.status = "contained" if actor.status == "quarantined" else "turned"
            actor.kind = "hunter"
            actor.cooldown = .75
            notices.append("turned")
    team = run.team
    enemies = [actor for _, actor in nearby_targets(run, run.area)
               if run.outbreak and actor.infected and not actor.concealed and not actor.stunned]
    for i, key in enumerate(team):
        actor = run.actors[key]
        if actor.area != run.area:
            actor.area = run.area
            regroup_companion(actor, run.position, i, collides, run.facing)
        elif not flee_from_infected(run, actor, enemies, dt, collides, 82):
            follow_companion(run, actor, i, dt, collides)
        if (run.outbreak and actor.status == "joined" and not actor.betrayal_checked
                and distance(actor.position, run.position) <= 64
                and visible(actor.position, run.position, collides)):
            risks = {"stranger": .40, "hoarder": .55, "guard": .25, "mimic": .65}
            risk = 1 if actor.carried else risks.get(actor.kind, .08)
            threats = nearby_threats(run, run.position, collides)
            if threats:
                actor.betrayal_checked = True
                if Random(f"companion-betrayal/{run.seed}/{key}").random() < risk:
                    threat = min(threats, key=lambda enemy: distance(enemy.position, run.position))
                    shove = Vector2(threat.position) - run.position
                    if shove.length_squared():
                        run.position = tuple(move(run.position, shove.normalize() * 30, collides))
                    run.stagger_until = run.elapsed + 1.4
                    actor.status, actor.choice = "gone", "traitor"
                    notices.append("companion_betrayal/" + key)
                    break

    active = nearby_targets(run, run.area)
    mission = run.event_progress.get("mission") or {}
    waiting_for_rescue = mission.get("actor") if mission.get("kind") in ("rescue_bat", "rescue_detour", "care") else None

    for key, person in active:
        if person.infected or key in team or person.status not in ("passing","waiting","bitten","disguised"):
            continue
        if key == waiting_for_rescue or person.choice in ("abandoned","ward"):
            continue
        if run.outbreak and person.status != "disguised" and distance(person.position,run.position) < 825:
            if flee_from_infected(run, person, enemies, dt, collides, 205):
                continue
        if person.status == "disguised" and not key.startswith("contact_"):
            continue
        radius = 82 if key.startswith("passer_") else 48 if outdoors else 32
        if person.kind == "stage_host" or key.startswith("enc_"):
            radius = 28
        stroll(run, key, person, dt, collides, radius)

    actors={"player":run.position}
    actors.update({key:a.position for key,a in active
                   if a.status in ("joined","waiting","bitten","holding") and not a.infected})
    speed_factor=run.factor("speed")
    hearing=run.factor("hearing")*weather.noise_range
    vision=run.factor("vision")
    for enemy_id, enemy in active:
        if not enemy.infected:
            continue
        if distance(enemy.position, run.position) > 680:
            continue
        speed, sight, windup, _ = KINDS.get(enemy.kind, KINDS["hunter"])
        speed*=speed_factor
        if battle:
            sight*=battle.rules.hearing
            if enemy.slow: speed*=.46
        if enemy.stunned > 0:
            enemy.stunned = max(0., enemy.stunned - dt)
            enemy.moving = False
            continue
        gap_to_player = distance(enemy.position, run.position)
        if (enemy_id.startswith("wave_trial_") and gap_to_player<126 and
                not enemy.windup and not run.event_progress.get("hesitated")):
            run.event_progress["hesitated"]=True
            enemy.stunned=.86
            enemy.moving=False
            continue
        if enemy.concealed:
            enemy.moving = False
            if gap_to_player <= 99 * vision and visible(enemy.position, run.position, collides):
                enemy.concealed = False
                enemy.reveal = .72
                notices.append("hidden_reveal")
            continue
        if enemy.reveal > 0:
            enemy.reveal = max(0., enemy.reveal - dt)
            continue
        enemy.cooldown = max(0, enemy.cooldown - dt)
        enemy.alerted = max(0, enemy.alerted - dt)
        if enemy.windup > 0:
            enemy.windup = max(0, enemy.windup-dt)
            if not enemy.windup:
                if enemy.throw_target:
                    launch_projectile(run, enemy)
                    enemy.throw_target = ()
                    enemy.cooldown = 3.2
                    continue
                target = actors.get(enemy.target)
                if target is not None and distance(enemy.position, target) < 45 and visible(enemy.position, target, collides):
                    if enemy.target == "player":
                        if run.creator:
                            enemy.cooldown = 1.1
                            continue
                        if battle:
                            battle.hurt_player(23 if enemy.elite else 16,9,source=enemy.position)
                            if run.patient_zero and not run.immunity_seen:
                                run.immunity_seen=True
                                notices.append("immunity_seen")
                        elif event := run.expose_player("bite"):
                            notices.append(event)
                        if run.infection_until:
                            return notices
                    else:
                        victim = run.actors[enemy.target]
                        if victim.status != "bitten":
                            victim.status, victim.infection = "bitten", INFECTION_SECONDS
                            victim.flee_from, victim.flee_until = tuple(enemy.position), run.elapsed + 1.2
                            notices.append("infected")
                enemy.cooldown = 1.1
            continue
        if (run.lure_area == run.area and run.elapsed < run.lure_until and
                distance(enemy.position, run.lure_point) < 255 and distance(enemy.position, run.position) > 57):
            enemy.target = ""
            enemy.chasing = False
            follow(enemy, run.lure_point, speed * ENEMY_SPEED, dt, collides)
            continue
        bait = [key for key, actor in active if key in actors and actor.bait_until > run.elapsed
                and distance(enemy.position, actor.position) <= 155 and visible(enemy.position, actor.position, collides)]
        radius = sight * vision * weather.infected_vision + (120 if enemy.alerted else 0)
        player_radius = max(radius, (sight + footstep) * hearing) if footstep else radius
        target_id = ""
        candidates = ((distance(enemy.position, actors[key]), key) for key in (bait or actors))
        for gap, key in sorted(candidates, key=lambda candidate: candidate[0]):
            if gap < (player_radius if key == "player" else radius) and visible(enemy.position, actors[key], collides):
                target_id, target = key, actors[key]
                break
        enemy.chasing = bool(target_id)
        if enemy.chasing:
            enemy.target = target_id
            enemy.last_seen = target
            enemy.linger = 3.8 if enemy.kind == "stalker" else 2.8
        elif footstep and gap_to_player < footstep * 1.35 * hearing:
            enemy.target = "player"
            enemy.last_seen = run.position
            enemy.linger = 2.8
        enemy.moving = False
        attack_range = 37
        if enemy.chasing and gap < attack_range and enemy.cooldown <= 0:
            enemy.target, enemy.windup = target_id, windup
            enemy.facing = facing(Vector2(target) - enemy.position)
            notices.append("warning")
        elif (enemy.kind == "thrower" and enemy.chasing and target_id == "player"
              and 95 < gap < 235 and enemy.cooldown <= 0):
            enemy.throw_target = tuple(target)
            enemy.windup = .76
            enemy.facing = facing(Vector2(target) - enemy.position)
            notices.append("throw_warning")
        elif enemy.chasing and enemy.cooldown <= 0:
            if enemy.kind == "stalker" and 83 < gap < 123 and run.elapsed % 3 < 2:
                continue
            burst = 1.33 if enemy.kind == "hunter" and 46 < gap < 122 else 1
            follow(enemy, target, speed * weather.infected_movement * burst * ENEMY_SPEED, dt, collides)
        elif not enemy.chasing and not enemy.cooldown:
            if (enemy_id.startswith("mutation_phase_") and enemy.kind == "stalker"
                    and outdoors and run.infection_phase == 3 and enemy.linger > 0):
                trail_limit = min(340, gap_to_player + 60)
                route = next((point for point in reversed(run.trail)
                              if 24 < distance(enemy.position, point) < trail_limit
                              and visible(enemy.position, point, collides)), None)
                if route is not None:
                    enemy.linger = max(0, enemy.linger - dt)
                    follow(enemy, route, speed * ENEMY_SPEED, dt, collides)
                    continue
            if enemy.linger > 0:
                enemy.linger = max(0, enemy.linger - dt)
                if enemy.last_seen and distance(enemy.position, enemy.last_seen) > 26:
                    follow(enemy, enemy.last_seen, speed * .65 * ENEMY_SPEED, dt, collides)
                continue
            if enemy.guard_door:
                follow(enemy, enemy.home, 35*speed_factor, dt, collides)
                continue
            phase = run.elapsed * .46 + enemy.home[0] * .063
            patrol = Vector2(enemy.home) + Vector2(math.cos(phase), math.sin(phase)) * 39
            follow(enemy, patrol, 29 * speed_factor * ENEMY_SPEED, dt, collides)
    return notices
