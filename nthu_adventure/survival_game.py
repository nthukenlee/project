"""Pygame entry point for Last Report."""
from __future__ import annotations

from dataclasses import asdict
import math
import os
from pathlib import Path
from random import Random
from types import SimpleNamespace

import pygame
from pygame import Vector2

from .audio import AudioManager
from .constants import FPS, TILE, WINDOW_SIZE, WORLD_HEIGHT, WORLD_WIDTH
from .content import WATERS
from .encounter_flow import EncounterFlow
from .expedition import EXTRA_CLUES, MAIN_STEPS, MINUTE_SECONDS, SIGNAL_MINUTE, STOP_MINUTE, STORY_STEPS
from .interiors import create_rooms
from .localization import Localizer
from .oblique import FIRST_FLOORS, FirstFloor, draw_wall_window
from .paperworld import PaperWorld
from .quarantine import Quarantine, WARD_ACTIONS, WARD_PLANS
from .room_use import place_stations, use_station
from .survival import (
    BREACH_ENDING, CAMPUS_BUILDINGS, COMPANION_ENDING, ENDING, EVACUATION_ENDING, FACING, GEAR, KINDS, OBSERVATIONS,
    HEAVY_KNIFE, PATIENT_ZERO_ENDING, RAIN_WEATHER, STOCK_ENDING, STORY_ROOMS, STYLE_LIMITS, WARD_STOCK_ENDING,
    WEAPON_STATS, WEATHER_EFFECTS,
    Actor, CampusSlots, RunStore, body, cross_door, distance, divert_with_companion, facing, follow,
    nearby_targets, nearby_threats, simulate, use_gear, visible,
)
from .ui import FontBook
from .survival_ui import (
    BLUE, DIRECTORY, FIELD_MAP, GOLD, INK, LINE, MUTED, PANEL, PAPER, RED, TRACK,
    InterfaceArt, campus_atlas, cut_panel, icon,
)

SIZE = pygame.Rect((0, 0), WINDOW_SIZE)
NAME_BOX = pygame.Rect(570, 236, 422, 57)
NAME_LIMIT = 12
MAP_PAGE_SIZE = 8
MAP_SHEET = pygame.Rect(36, 91, 838, 564)
MAP_FOCUS = pygame.Rect(26*TILE, 19*TILE, 130*TILE, 126*TILE)
MINIMAP_PANEL = pygame.Rect(993, 70, 267, 139)
CAMPUS_MINIMAP_SCALE = .22
INDOOR_MINIMAP_SCALE = .40
MAP_LANDMARKS = ("delta_hall", "education", "main_library", "general_4", "xin_hall", "gym",
                 "ren_hall", "li_hall", "yi_hall")
SIGHTING_SECONDS = 50
NIGHT_SIGHTING_RANGE = 146
INTRO_BEATS = (0, 8, 16, 25, 33, 40)
TUTORIAL_STEPS = ("movement", "supplies", "navigation")
PASSAGE_LABELS = {
    "room.chem_passage", "room.concourse", "room.eng2_crossing", "room.gen4_passage",
    "room.hallway", "room.workcorridor", "room.floor_museum_2", "room.floor_natural_science_1",
    "room.floor_life_science_2_2", "room.floor_chemical_engineering_1",
    "room.floor_old_incubator_2", "room.floor_mechanical_chemistry_2", "room.floor_materials_tech_2",
    "room.floor_materials_lab_2", "room.floor_faculty_housing_1", "room.floor_alloy_lab_2",
}
TUTORIAL_YARD = pygame.Rect(679, 232, 421, 228)
QUICK_KEYS = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6, pygame.K_7)
PALETTE = ((219,157,111), (106,172,198), (190,139,86), (232,192,105), (150,169,151), (195,201,216), (226,191,172))
MOTORIZED_GATES = {"engineering_2/side": "eng3_status", "general_2/side": "gen2_lamps"}
GATES_BY_STATION = {station: gate for gate, station in MOTORIZED_GATES.items()}
KNIFE_WINDUP = .25
WEAPON_RECOVERY = {"bat": .45, "knife": .29, "knife_heavy": .56}


class Game:
    def __init__(self, save_dir: Path | None = None):
        os.environ.setdefault("SDL_IME_SHOW_UI", "1")
        pygame.init()
        self.name_focused = False
        self.name_composition = ""
        self.store = RunStore(save_dir)
        self.profile = self.store.profile()
        self.resume_run = self.store.load()
        self.localizer = Localizer(self.profile.language)
        pygame.display.set_caption("清華拾光：感染源")
        self.set_fullscreen(False if save_dir else self.profile.fullscreen)
        pygame.key.stop_text_input()
        self.canvas = pygame.Surface(WINDOW_SIZE)
        self.overlay = pygame.Surface(WINDOW_SIZE, pygame.SRCALPHA)
        self.pending_scare = None
        self.scare_kind = None
        self.scare_time = 0.
        self.scare_ready = 0.
        self.clock = pygame.time.Clock()
        self.fonts = FontBook()
        self.interface = InterfaceArt()
        self.audio = AudioManager()
        self.world = PaperWorld()
        self.rooms = create_rooms()
        self.first_floors = {key: FirstFloor(self.rooms[key]) for key in FIRST_FLOORS}
        self.slots = CampusSlots(self.world, self.rooms)
        self.stations = place_stations(self.rooms, self.slots)
        if self.resume_run:
            self.slots.restore_supplies(self.resume_run)
            self.slots.restore_access(self.resume_run)
            self.slots.stock_new_supplies(self.resume_run)
            self.slots.restore_infection_phases(self.resume_run)
            self.slots.restore_room_positions(self.resume_run)
        self.encounters = EncounterFlow(self)
        self.quarantine = Quarantine(self)
        self.world_map_bounds = pygame.Rect(0, 0, WORLD_WIDTH, WORLD_HEIGHT)
        self.building_entrances = dict(self.slots.doors)
        self.map_points = {
            "gate": self.slots.start,
            "lawn": self.slots.lawn,
            "lake": self.slots.lake,
            **{key: self.building_entrances[key] for key in MAP_LANDMARKS},
            **self.building_entrances,
        }
        self.maps = {}
        self.minimaps = {}
        self.map_page = 0
        self.map_return = "play"
        self.map_sightings = {}
        self.sighting_check = 0.
        self.event_page = 0
        self.map_selected = None
        self.scene = "title"
        self.previous = "title"
        self.active = True
        self.run_state = None
        self.buttons = []
        self.hotbar = []
        self.attack_blockers = []
        self.intro_time = 0
        self.end_time = 0
        self.moving = self.running = False
        self.toast = ""
        self.toast_until = self.autosave_at = 0
        self.reset_attack()
        self.persistent_hint = ""
        self.card = ()
        self.card_values = {}
        self.card_speaker = self.card_quote = ""
        self.card_event = False
        self.card_waypoint = None
        self.incident_time = 0
        self.outbreak_cue_until = 0
        self.pursuit_until = 0
        self.options = ()
        self.map_zoom = True
        self.debug_grid = False
        self.announced_phase = 0
        self.tutorial_return = "title"
        self.tutorial_page = 0
        self.tutorial_checks = set()
        self.tutorial_position = Vector2(TUTORIAL_YARD.center)
        self.tutorial_facing = "down"
        self.tutorial_moving = False
        self.tutorial_item = 0

    def tr(self, key, **values):
        return self.localizer.t("survival." + key, **values)

    def set_fullscreen(self, enabled):
        self.fullscreen = enabled
        self.screen = pygame.display.set_mode((0, 0) if enabled else WINDOW_SIZE, pygame.FULLSCREEN if enabled else pygame.RESIZABLE)
        if self.name_focused:
            pygame.key.start_text_input()
            self.position_name_input()

    def position_name_input(self):
        view = self.viewport()
        scale_x, scale_y = view.width / SIZE.width, view.height / SIZE.height
        pygame.key.set_text_input_rect(pygame.Rect(
            round(view.x + NAME_BOX.x * scale_x), round(view.y + NAME_BOX.y * scale_y),
            round(NAME_BOX.width * scale_x), round(NAME_BOX.height * scale_y),
        ))

    def focus_name(self, focused):
        self.name_focused = focused
        self.name_composition = ""
        if focused:
            pygame.key.start_text_input()
            self.position_name_input()
        else:
            pygame.key.stop_text_input()

    def append_name(self, text):
        printable = "".join(char for char in text if char.isprintable())
        self.profile.name = (self.profile.name + printable)[:NAME_LIMIT]

    def settings_save(self):
        self.profile.fullscreen = self.fullscreen
        self.store.write("profile", asdict(self.profile))

    def run(self):
        try:
            while self.active:
                dt = min(.05, self.clock.tick(FPS) / 1000)
                mouse = self.mouse()
                for event in pygame.event.get():
                    self.event(event, mouse)
                self.update(dt)
                self.update_audio(dt)
                self.draw(mouse)
                self.present()
        finally:
            if self.run_state:
                self.store.save(self.run_state)
            self.settings_save()
            self.audio.close()
            pygame.quit()

    def viewport(self):
        w, h = self.screen.get_size()
        scale = min(w / SIZE.width, h / SIZE.height)
        return pygame.Rect((w-SIZE.width*scale)/2, (h-SIZE.height*scale)/2, SIZE.width*scale, SIZE.height*scale)

    def mouse(self):
        view = self.viewport()
        x, y = pygame.mouse.get_pos()
        return ((x-view.x)*SIZE.width/view.width, (y-view.y)*SIZE.height/view.height)

    def present(self):
        self.screen.fill(INK)
        view = self.viewport()
        source = self.canvas if view.size == SIZE.size else pygame.transform.smoothscale(self.canvas, view.size)
        self.screen.blit(source, view)
        pygame.display.flip()

    def sound(self, key):
        if self.profile.sound:
            self.audio.play(key)

    def begin(self, seed=None):
        self.pending_scare = self.scare_kind = None
        self.scare_time = self.scare_ready = 0.
        self.run_state = self.slots.new(seed)
        self.resume_run = self.run_state
        self.scene = "intro"
        self.intro_time = 0
        self.end_time = 0
        self.autosave_at = 0
        self.reset_attack()
        self.moving = self.running = False
        self.toast_until = 0
        self.incident_time = self.outbreak_cue_until = self.event_page = 0
        self.toast = ""
        self.persistent_hint = ""
        self.pursuit_until = 0
        self.announced_phase = 0
        self.reset_surveys()
        self.store.save(self.run_state)
        self.focus_name(False)

    def resume(self):
        if self.resume_run is None:
            return
        self.run_state = self.resume_run
        self.reset_attack()
        self.pending_scare = self.scare_kind = None
        self.scare_time = self.scare_ready = 0.
        if self.run_state.area == "campus" and self.world.collides(body(self.run_state.position)):
            self.run_state.position = self.slots.near(self.run_state.position)
            self.run_state.trail.clear()
        elif self.run_state.area in self.rooms:
            for section in self.rooms[self.run_state.area].sections.values():
                if section.bounds.collidepoint(self.run_state.position):
                    opened = self.run_state.open_rooms.setdefault(self.run_state.area, [])
                    if section.label not in opened:
                        opened.append(section.label)
        self.scene = "intro" if self.run_state.intro else "play"
        self.intro_time = 0
        self.autosave_at = self.run_state.elapsed
        self.announced_phase = self.run_state.infection_phase
        self.reset_surveys()
        self.encounters.sync()

    def reset_surveys(self):
        self.map_page = 0
        self.map_selected = None
        self.map_return = "play"
        self.map_sightings.clear()
        self.sighting_check = 0.

    def finish_intro(self):
        self.run_state.intro = False
        if self.intro_time >= 8:
            self.run_state.observe("storm")
        self.scene = "play"
        self.store.save(self.run_state)

    def notify(self, key, **values):
        message = self.tr(key, **values)
        if key == "route.outbreak":
            self.persistent_hint = message
            self.toast = ""
            self.toast_until = 0
            return
        self.toast = message
        self.toast_until = pygame.time.get_ticks() + 2800

    def event(self, event, mouse):
        if event.type == pygame.QUIT:
            self.active = False
        elif event.type == pygame.TEXTEDITING and self.name_focused:
            self.name_composition = event.text
        elif event.type == pygame.TEXTINPUT and self.name_focused:
            self.name_composition = ""
            self.append_name(event.text)
        elif event.type in (pygame.WINDOWSIZECHANGED, pygame.WINDOWFOCUSGAINED) and self.name_focused:
            self.position_name_input()
        elif event.type == pygame.MOUSEWHEEL and self.scene == "map":
            self.change_map_page(-event.y)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
            self.click(mouse, event.button)
        elif event.type == pygame.KEYDOWN:
            self.key(event.key, getattr(event, "mod", 0))

    def click(self, mouse, button):
        if button == 1 and self.scene == "profile" and NAME_BOX.collidepoint(mouse):
            if not self.name_focused:
                self.focus_name(True)
            return
        for rect, action, enabled in self.buttons:
            if rect.collidepoint(mouse) and (self.scene == "play" or enabled and button == 1):
                if enabled and button == 1:
                    self.action(action)
                return
        if self.scene == "map" and button == 1:
            self.pick_map_marker(mouse)
        if self.scene != "play":
            return
        state = self.run_state
        for i, rect in enumerate(self.hotbar):
            if rect.collidepoint(mouse):
                if button == 1:
                    state.selected = i
                    self.sound("select")
                return
        if (GEAR[state.selected] != "knife" or not SIZE.collidepoint(mouse)
                or any(rect.collidepoint(mouse) for rect in self.attack_blockers)):
            return
        floor = self.first_floors.get(state.area)
        if floor:
            aim = floor.move_direction(Vector2(mouse) - floor.point(state.position))
        else:
            camera = self.world.camera_for(*state.position)
            aim = Vector2(mouse) + camera.topleft - state.position
        self.use(state.selected, heavy=button == 3, aim=facing(aim) if aim else state.facing)

    def key(self, key, modifiers=0):
        scene = self.scene
        if key == pygame.K_F3:
            self.debug_grid = not self.debug_grid
            return
        if key == pygame.K_F11:
            self.set_fullscreen(not self.fullscreen)
            return
        if scene == "profile":
            self.profile_key(key, modifiers)
            return
        if scene == "tutorial":
            self.tutorial_key(key)
            return
        if scene == "intro" and key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.finish_intro()
        elif scene == "incident" and key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.finish_incident()
        elif scene == "play":
            if key in (pygame.K_e, pygame.K_RETURN):
                self.interact()
            elif key == pygame.K_r and not self.run_state.infection_until:
                self.toggle_near_gate()
            elif key in QUICK_KEYS[:len(GEAR)]:
                self.run_state.selected = QUICK_KEYS.index(key)
            elif key == pygame.K_SPACE:
                self.use(self.run_state.selected)
            elif key == pygame.K_b:
                self.use(GEAR.index("bike"))
            elif key == pygame.K_f:
                self.offer_companion_diversion()
            elif key == pygame.K_g and not self.run_state.infection_until:
                if self.drop_cure_box() or self.encounters.drop_parcel():
                    self.store.save(self.run_state)
            elif key in (pygame.K_q, pygame.K_m, pygame.K_ESCAPE):
                if key == pygame.K_m:
                    self.open_map()
                else:
                    self.scene = "journal" if key == pygame.K_q else "pause"
        elif scene == "card":
            if key in QUICK_KEYS and QUICK_KEYS.index(key) < len(self.options):
                self.resolve(self.options[QUICK_KEYS.index(key)])
            elif key == pygame.K_m and self.card_event and not self.options:
                self.open_map("card")
            elif key == pygame.K_ESCAPE or (not self.options and key in (pygame.K_e, pygame.K_RETURN, pygame.K_SPACE)):
                self.scene = "play"
        elif scene in ("event_log", "clue_log") and key in (pygame.K_ESCAPE, pygame.K_q):
            self.scene = "journal"
        elif scene == "map" and key in (pygame.K_ESCAPE, pygame.K_m):
            self.scene = self.map_return
        elif key == pygame.K_ESCAPE and scene in ("settings", "journal", "pause", "confirm"):
            self.scene = self.previous if scene == "settings" else "title" if scene == "confirm" else "play"
        elif scene == "map" and key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            self.change_map_page(1 if key == pygame.K_PAGEDOWN else -1)
        elif scene == "journal" and key == pygame.K_q:
            self.scene = "play"
        elif scene == "journal" and key == pygame.K_m:
            self.open_map("journal")
        elif scene == "death" and key == pygame.K_RETURN:
            self.begin()

    def profile_key(self, key, modifiers):
        if key == pygame.K_TAB and not self.name_composition:
            self.focus_name(not self.name_focused)
        elif not self.name_focused:
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.action("start")
            elif key == pygame.K_ESCAPE:
                self.action("cancel_profile")
        elif not self.name_composition:
            if key == pygame.K_BACKSPACE:
                self.profile.name = self.profile.name[:-1]
            elif key == pygame.K_v and modifiers & pygame.KMOD_CTRL:
                try:
                    self.append_name(pygame.scrap.get_text() or "")
                except pygame.error:
                    pass
        # Enter and Escape at the field belong to the IME even after TEXTINPUT.

    @staticmethod
    def movement_input():
        keys = pygame.key.get_pressed()
        direction = Vector2(int(keys[pygame.K_d] or keys[pygame.K_RIGHT])-int(keys[pygame.K_a] or keys[pygame.K_LEFT]),
                            int(keys[pygame.K_s] or keys[pygame.K_DOWN])-int(keys[pygame.K_w] or keys[pygame.K_UP]))
        return direction, bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])

    def open_tutorial(self, return_to):
        self.tutorial_return = return_to
        self.tutorial_page = 0
        self.tutorial_checks.clear()
        self.tutorial_position.update(TUTORIAL_YARD.center)
        self.tutorial_facing = "down"
        self.tutorial_moving = False
        self.tutorial_item = 0
        self.scene = "tutorial"

    def close_tutorial(self):
        if not self.profile.tutorial_seen:
            self.profile.tutorial_seen = True
            self.settings_save()
        self.scene = self.tutorial_return

    def next_tutorial_page(self):
        if self.tutorial_page == len(TUTORIAL_STEPS) - 1:
            self.close_tutorial()
        else:
            self.tutorial_page += 1

    def tutorial_key(self, key):
        if key == pygame.K_ESCAPE:
            self.close_tutorial()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.next_tutorial_page()
        elif TUTORIAL_STEPS[self.tutorial_page] == "supplies":
            if key == pygame.K_e:
                self.tutorial_checks.add("search")
            elif key in (pygame.K_1, pygame.K_2):
                self.tutorial_item = QUICK_KEYS.index(key)
            elif key == pygame.K_SPACE and self.tutorial_item == 1 and "search" in self.tutorial_checks:
                self.tutorial_checks.add("use")
        elif TUTORIAL_STEPS[self.tutorial_page] == "navigation":
            if key == pygame.K_m:
                self.tutorial_checks.add("map")
            elif key == pygame.K_q:
                self.tutorial_checks.add("journal")

    def update_tutorial(self, dt):
        if TUTORIAL_STEPS[self.tutorial_page] != "movement":
            return
        direction, sprinting = self.movement_input()
        self.tutorial_moving = bool(direction)
        if not direction:
            return
        self.tutorial_facing = facing(direction)
        point = self.tutorial_position + direction.normalize() * dt * (192 if sprinting else 132)
        self.tutorial_position.update(
            max(TUTORIAL_YARD.left+22, min(point.x, TUTORIAL_YARD.right-22)),
            max(TUTORIAL_YARD.top+52, min(point.y, TUTORIAL_YARD.bottom-14)),
        )
        self.tutorial_checks.add("move")
        if sprinting:
            self.tutorial_checks.add("sprint")

    def action(self, action):
        self.sound("select")
        if action == "customize":
            self.scene = "confirm" if self.resume_run else "profile"
            if self.scene == "profile":
                self.focus_name(True)
        elif action == "confirm":
            self.scene = "profile"
            self.focus_name(True)
        elif action == "cancel_profile":
            self.focus_name(False)
            self.scene = "title"
        elif action == "start":
            if self.name_composition:
                return
            self.settings_save()
            self.begin()
            if not self.profile.tutorial_seen:
                self.open_tutorial("intro")
        elif action == "continue":
            self.resume()
        elif action == "skip":
            self.finish_intro()
        elif action == "skip_incident":
            self.finish_incident()
        elif action == "tutorial":
            self.open_tutorial(self.scene)
        elif action == "tutorial_next":
            self.next_tutorial_page()
        elif action == "tutorial_previous":
            self.tutorial_page = max(0, self.tutorial_page - 1)
        elif action == "tutorial_close":
            self.close_tutorial()
        elif action == "quit":
            self.active = False
        elif action == "title":
            if self.run_state:
                self.store.save(self.run_state)
                if self.run_state.death or self.run_state.ending:
                    self.resume_run = None
            self.run_state = None
            self.scene = "title"
        elif action == "again":
            self.begin()
        elif action == "settings":
            self.previous, self.scene = self.scene, "settings"
        elif action == "settings_back":
            self.settings_save()
            self.scene = self.previous
        elif action == "language":
            self.profile.language = "zh_TW" if self.profile.language == "en" else "en"
            self.localizer.set_language(self.profile.language)
        elif action == "screen":
            self.set_fullscreen(not self.fullscreen)
        elif action == "sound":
            self.profile.sound = not self.profile.sound
        elif action == "scares":
            self.profile.scares = not self.profile.scares
            self.pending_scare = self.scare_kind = None
            self.scare_time = 0.
        elif action.startswith("style/"):
            parts = action.split("/")
            part = parts[1]
            current = self.profile.appearance[part]
            value = int(parts[2]) if len(parts) == 3 else current + 1
            self.profile.appearance[part] = value % STYLE_LIMITS[part]
        elif action.startswith("choice/"):
            self.resolve(action.split("/",1)[1])
        elif action == "zoom":
            self.map_zoom = not self.map_zoom
            self.map_page = 0
        elif action == "map":
            self.open_map()
        elif action == "companion_diversion":
            self.offer_companion_diversion()
        elif action == "event_map":
            self.open_map("card")
        elif action == "map_back":
            self.scene = self.map_return
        elif action in ("map_previous", "map_next"):
            self.change_map_page(1 if action == "map_next" else -1)
        elif action in ("event_previous", "event_next"):
            self.event_page += 1 if action == "event_next" else -1
        elif action == "event_log":
            self.event_page = 0
            self.scene = action
        elif action == "clue_log":
            self.scene = action
        elif action == "journal_map":
            self.open_map("journal")
        elif action.startswith("map_pin/"):
            self.map_selected = action.split("/", 1)[1]
        elif action in ("play", "journal"):
            self.scene = action

    def collides(self, rect):
        state = self.run_state
        if state.area == "campus":
            return self.world.collides(rect)
        return self.rooms[state.area].hit(rect) or any(
            section.bounds.colliderect(rect) for section in self.closed_sections()
        )

    def closed_sections(self):
        state = self.run_state
        room = self.rooms.get(state.area)
        if room is None:
            return ()
        opened = state.open_rooms.get(state.area, ())
        return tuple(section for label, section in room.sections.items()
                     if label not in opened and not section.bounds.collidepoint(state.position))

    def update(self, dt):
        state = self.run_state
        if self.scene == "tutorial":
            self.update_tutorial(dt)
            return
        if self.scene == "intro":
            self.intro_time += dt
            if self.intro_time >= INTRO_BEATS[-1]:
                self.finish_intro()
            return
        if self.scene == "incident":
            self.incident_time += dt
            if self.incident_time >= 5.5:
                self.finish_incident()
            return
        if self.scene == "ending":
            self.end_time += dt
            return
        if self.scene != "play":
            return
        self.scare_time = max(0., self.scare_time - dt)
        self.encounters.sync()
        direction, self.running = self.movement_input()
        if self.knife_windup and (GEAR[state.selected] != "knife" or state.cure_carrier == "player"):
            self.knife_windup = None
        if self.knife_windup:
            direction, self.running = Vector2(), False
        floor = self.first_floors.get(state.area)
        if floor:
            direction = floor.move_direction(direction)
        before = state.position
        for event in simulate(state, dt, direction, self.running, self.collides):
            if event.startswith("door_breach/"):
                self.notify("event.door_breach")
                self.cue_scare(event.split("/", 1)[1])
            elif event.startswith("companion_betrayal/"):
                self.notify("event.companion_betrayal", person=self.actor_name(event.split("/", 1)[1]))
                self.sound("warning")
                self.store.save(state)
            elif event == "immunity_seen":
                self.notify("event.immunity_seen")
                self.store.save(state)
            elif event in ("warning", "call"):
                self.sound(event)
            else:
                self.notify("event." + event)
        if self.knife_windup and (state.death or state.infection_until):
            self.knife_windup = None
        if self.knife_windup and state.elapsed >= self.knife_windup[0]:
            _, state.facing = self.knife_windup
            self.knife_windup = None
            self.apply_item("knife", heavy=True)
        carrier = state.actors.get(state.cure_carrier)
        if carrier and carrier.status not in ("joined", "bitten"):
            state.cure_carrier, state.cure_box_point = "", tuple(carrier.position)
            self.notify("event.cure_box_dropped")
            self.store.save(state)
        if not state.infection_until and self.encounters.advance():
            self.store.save(state)
        if self.pending_scare and self.profile.scares and state.elapsed >= self.scare_ready:
            self.scare_kind, self.pending_scare = self.pending_scare, None
            self.scare_time, self.scare_ready = .70, state.elapsed + 14.
            self.sound("scare")
        self.moving = distance(before, state.position) > .12
        if state.death:
            self.store.save(state)
            self.resume_run = None
            self.scene = "death"
        else:
            self.advance_crisis()
            if self.scene == "play":
                self.announce_infection_phase()
            self.record_sightings()
            if state.elapsed - self.autosave_at >= 18:
                self.store.save(state)
                self.autosave_at = state.elapsed

    def record_sightings(self):
        state = self.run_state
        if not state.outbreak or state.area != "campus" or state.elapsed < self.sighting_check:
            return
        self.sighting_check = state.elapsed + .45
        self.map_sightings = {key: (point, time) for key, (point, time) in self.map_sightings.items()
                              if state.elapsed - time <= SIGHTING_SECONDS}
        sight_range = (NIGHT_SIGHTING_RANGE if state.night else 360) * WEATHER_EFFECTS[state.weather].sighting_range
        for key, actor in nearby_targets(state, "campus"):
            if (actor.infected and not actor.concealed and
                    distance(actor.position, state.position) <= sight_range and
                    visible(state.position, actor.position, self.world.collides)):
                self.map_sightings[key] = tuple(actor.position), state.elapsed

    def update_audio(self, dt):
        state = self.run_state
        if not self.profile.sound:
            self.audio.mix(None, False, dt)
            return
        cue = "dusk"
        if self.scene in ("ending", "death"):
            cue = "arrival"
        elif self.scene == "incident" or state and not state.intro and state.blackout:
            cue = "night"
            tick = pygame.time.get_ticks()
            if (self.scene == "play" and any(
                actor.infected and (actor.chasing or actor.windup) and distance(actor.position, state.position) < 255
                for _, actor in nearby_targets(state, state.area)
            )):
                self.pursuit_until = tick + 1800
            if tick < self.pursuit_until:
                cue = "pursuit"
        raining = self.scene in ("title", "profile", "confirm", "intro", "incident") or (
            state is not None and state.area == "campus" and state.weather in RAIN_WEATHER
        )
        self.audio.mix(cue, raining, dt)

    def advance_crisis(self):
        state = self.run_state
        if not state.blackout and state.minute >= STOP_MINUTE:
            state.blackout = True
            self.sound("power")
            self.notify("exp.blackout")
        if state.outbreak or not state.blackout:
            return
        point = self.slots.incidents[state.incident_site]
        close = state.area == "campus" and distance(state.position, point) < 150
        if close or state.minute >= SIGNAL_MINUTE:
            state.start_outbreak()
            if close:
                self.scene, self.incident_time = "incident", 0
            else:
                self.notify("route.outbreak")
            self.store.save(state)

    def finish_incident(self):
        self.scene = "play"
        self.notify("route.outbreak")
        self.announce_infection_phase()

    def phase_text(self):
        state = self.run_state
        if state.infection_phase == 3:
            return self.tr("phase.3." + state.mutation_kind)
        return self.tr(f"phase.{state.infection_phase}") if state.infection_phase else self.tr(
            "ui.status_blackout" if state.blackout else "ui.status_clock")

    def announce_infection_phase(self):
        state = self.run_state
        phase = state.infection_phase
        if phase <= self.announced_phase:
            return
        self.announced_phase = phase
        message = "phase.notice." + (state.mutation_kind if phase == 3 else str(phase))
        self.notify(message)
        self.toast_until = pygame.time.get_ticks() + 5600

    def cue_scare(self, kind):
        if self.profile.scares and self.run_state.elapsed >= self.scare_ready:
            self.pending_scare = kind if kind in KINDS else "wanderer"

    def travel(self, area, source, destination, destination_clear, door):
        state = self.run_state
        origin = state.area
        self.quarantine.crossing(origin, area)
        self.knife_windup = None
        group = cross_door(state, area, source, destination, self.collides, destination_clear, door)
        if area == "campus" and origin != area:
            for key in state.team:
                actor = state.actors[key]
                if actor.area == area and actor.status == "joined" and actor.choice == "escort":
                    actor.status = "gone"
                    event = self.encounters.encounter_for_actor(key)
                    if event:
                        event.outcome = "escort_complete"
        if group:
            self.notify("event.door_rattle")
            self.sound("warning")
        self.encounters.sync()

    def reset_attack(self):
        self.attack_ready = 0.
        self.attack_visual = None
        self.knife_windup = None

    def use(self, index, *, heavy=False, aim=None):
        state = self.run_state
        if state.infection_until:
            return
        item = GEAR[index]
        if item in WEAPON_STATS and state.cure_carrier == "player":
            self.notify("event.drop_cure_first")
            return
        if item in WEAPON_STATS and (state.elapsed < self.attack_ready or self.knife_windup):
            return
        if aim:
            state.facing = aim
        if heavy and item == "knife" and state.pack["knife"]:
            if state.stamina < HEAVY_KNIFE[1]:
                self.notify("event.too_tired")
                return
            self.knife_windup = (state.elapsed + KNIFE_WINDUP, state.facing)
            return
        self.apply_item(item)

    def apply_item(self, item, *, heavy=False):
        state = self.run_state
        feedback = use_gear(state, item, self.collides, heavy=heavy)
        if item in WEAPON_STATS and (feedback.startswith("used_") or feedback == "bat_broken"):
            attack = "knife_heavy" if heavy else item
            self.attack_ready = state.elapsed + WEAPON_RECOVERY[attack]
            self.attack_visual = (attack, state.elapsed, state.facing)
            self.sound("bat" if attack == "bat" else "select")
        else:
            self.sound("select")
        self.notify("event.empty_bat" if item == "bat" and feedback == "empty" else "event." + feedback)
        if feedback.startswith("used_") or feedback == "bat_broken":
            self.store.save(state)

    def fixture_is_available(self, key):
        state = self.run_state
        if key in STORY_STEPS:
            goal_area = "campus" if state.goal_area in self.slots.outdoor_clues else state.goal_area
            return state.outbreak and state.area == goal_area and key == state.goal and not state.ending
        if key == "mimic":
            return state.outbreak
        if key in ("room_detail", "lawn"):
            return False
        if key == "exhibit":
            return key not in state.observations
        return True

    def interactions(self):
        closed = self.closed_sections()
        room = self.rooms.get(self.run_state.area)
        for section in room.sections.values() if room else ():
            yield "room_door", section.label, section.approach
        for kind, key, point in self.area_interactions():
            if not any(section.bounds.collidepoint(point) for section in closed):
                yield kind, key, point

    def area_interactions(self):
        run = self.run_state
        if run.area == "campus":
            for key, coord in self.slots.doors.items():
                yield "door", key, coord
            for key, coord in self.slots.side_exits.items():
                yield "door", key + "/side", coord
            for area, point in self.slots.window_exits.items():
                yield "window", area, point
            if run.goal_area in self.slots.outdoor_clues and self.fixture_is_available(run.goal):
                yield "fixture", run.goal, self.slots.outdoor_clues[run.goal_area]
        else:
            room = self.rooms[run.area]
            for fixture in room.fixtures:
                yield "fixture", fixture.key, fixture.point
            if run.area in self.slots.side_entries and not any(f.key == "side_exit" for f in room.fixtures):
                yield "fixture", "side_exit", self.slots.side_entries[run.area]
            if self.fixture_is_available(run.goal) and not run.cure_plan:
                yield "fixture", run.goal, room.story_point
            for station in self.stations[run.area].values():
                yield "station", station.key, station.point
            if run.area in self.slots.window_entries:
                yield "window", run.area, self.slots.window_entries[run.area]
            if run.cure_box_point and run.area == run.goal_area:
                yield "fixture", "cure_box", run.cure_box_point
        yield from self.quarantine.targets()
        yield from self.encounters.targets()
        yield from self.encounters.followups()
        for cache in run.caches:
            if cache.area == run.area and not cache.taken:
                yield "cache", cache.id, cache.position
        for key, npc in nearby_targets(run, run.area):
            if (npc.status in ("contained", "quarantined", "sheltered") or npc.choice == "ward"
                    or (not run.outbreak and npc.status not in ("passing", "waiting"))
                    or npc.choice == "abandoned"
                    or (key.startswith("enc_") and npc.status in ("waiting", "disguised"))):
                continue
            if not npc.infected:
                yield "actor", key, npc.position

    def blocked_door(self, gate):
        area, _, side = gate.partition("/")
        outdoors = self.slots.side_exits[area] if side else self.slots.doors[area]
        return any(actor.guard_door == gate and actor.status == "hostile" and not actor.stunned
                   and actor.area == "campus" and distance(outdoors, actor.position) < 51
                   for actor in self.run_state.actors.values())

    def gate_needs_power(self, gate):
        state = self.run_state
        if state.goal == "sealed" and state.exit_prepared and gate == f"{state.goal_area}/side":
            return False
        return state.blackout and gate in MOTORIZED_GATES and gate not in state.powered_side_gates

    def toggle_near_gate(self):
        state = self.run_state
        if self.quarantine.toggle_service_door():
            self.store.save(state)
            return
        gates = [(key if kind == "door" else state.area + ("/side" if key == "side_exit" else ""), point)
                 for kind, key, point in self.area_interactions()
                 if (kind == "door" or kind == "fixture" and key in ("exit", "side_exit"))
                 and distance(state.position, point) <= 64 and visible(state.position, point, self.collides)]
        if not gates:
            return
        gate, _ = min(gates, key=lambda pair: distance(state.position, pair[1]))
        if self.gate_needs_power(gate) or self.blocked_door(gate) or (state.area == "campus" and
                                                                    gate.split("/")[0] in state.locked):
            self.notify("event.gate_unavailable")
            return
        if gate in state.closed_gates:
            state.closed_gates.remove(gate)
            self.notify("event.gate_opened")
        else:
            state.closed_gates.append(gate)
            state.latched[gate] = max(state.latched.get(gate, 0), state.elapsed + 4)
            for actor in state.actors.values():
                if actor.entry_gate == gate and actor.entry_delay > 0:
                    actor.entry_delay += 4
            self.notify("event.gate_closed")
        self.store.save(state)

    def gate_access(self, gate):
        state = self.run_state
        if self.gate_needs_power(gate):
            self.notify("event.no_gate_power")
            return False
        if self.blocked_door(gate):
            self.notify("event.door_blocked")
            return False
        if gate in state.closed_gates:
            state.closed_gates.remove(gate)
            self.notify("event.gate_opened")
            self.store.save(state)
            return False
        return True

    def nearest(self):
        current = self.run_state.position
        return min(
            (candidate for candidate in self.interactions()
             if self.fixture_is_available(candidate[1])
             and distance(current, candidate[2]) <= (143 if candidate[1].startswith("lure-") else 63 if candidate[0] == "door" else 46)
             and visible(current, candidate[2], self.collides)),
            key=lambda candidate: (distance(current, candidate[2]),
                                   candidate[0] != "event_point" and candidate[1] not in
                                   ("cure_box", "service_hatch", "service_escape", "ward_release")),
            default=None,
        )

    def label(self, kind, key):
        if kind == "room_door":
            opened = key in self.run_state.open_rooms.get(self.run_state.area, ())
            return self.tr("ui.close_indoor_door" if opened else "ui.open_indoor_door", room=self.tr(key))
        if kind == "window":
            return self.tr("window." + self.run_state.windows.get(key, "closed"))
        if kind == "door":
            area, _, side = key.partition("/")
            place = self.campus_name(area)
            if self.gate_needs_power(key):
                return self.tr("event.no_gate_power")
            if self.blocked_door(key):
                return self.tr("event.door_blocked")
            if area in self.run_state.locked:
                return self.tr("fixture.locked_door", place=place)
            return self.tr("fixture.side_door", place=place) if side else place
        if kind == "event_point":
            return self.tr("fixture." + key)
        if kind == "encounter":
            return self.tr(self.encounters.title(self.run_state.encounters[key]))
        if kind == "actor":
            return self.actor_name(key)
        if kind == "station":
            return self.tr(self.stations[self.run_state.area][key].text("title"))
        if key.startswith("lure-"):
            key = "mimic"
        if kind == "cache":
            cache = next(cache for cache in self.run_state.caches if cache.id == key)
            if cache.item == "bike":
                return self.tr("fixture.unlock_bike")
            return self.tr("fixture.search_" + cache.container)
        if key in ("exit", "side_exit"):
            gate = self.run_state.area + ("/side" if key == "side_exit" else "")
            if self.gate_needs_power(gate):
                return self.tr("event.no_gate_power")
            if self.blocked_door(gate):
                return self.tr("event.door_blocked")
        return self.tr(f"{kind}.{key}")

    def show(self, title, text, options=(), *, speaker="", quote=None, encounter=False, waypoint=None,
             **values):
        self.card = title, text
        self.card_values = values
        self.card_speaker = speaker
        self.card_quote = self.tr(quote) if quote else ""
        self.card_event = encounter
        self.card_waypoint = waypoint
        self.options = options
        self.scene = "card"

    def actor_name(self, key):
        event = self.encounters.encounter_for_actor(key) if key.startswith("enc_") else None
        return self.encounters.person_name(key, event) if event else self.tr("actor." + key)

    def interact(self):
        if self.run_state.infection_until:
            return
        match = self.nearest()
        if not match:
            return
        kind, key, spot = match
        state = self.run_state
        if kind == "room_door":
            opened = state.open_rooms.setdefault(state.area, [])
            if key in opened:
                section = self.rooms[state.area].sections[key]
                if section.bounds.colliderect(body(state.position)):
                    self.notify("event.stand_clear")
                    return
                opened.remove(key)
            else:
                opened.append(key)
            self.sound("select")
        elif kind == "window":
            self.open_window_card(key)
        elif kind == "door":
            area, _, side = key.partition("/")
            if not self.gate_access(key):
                return
            if area in state.locked:
                if not state.pack["key"]:
                    self.notify("event.need_key")
                    return
                state.locked.remove(area)
                self.notify("event.unlocked_door")
            room = self.rooms[area]
            destination = self.slots.side_entries[area] if side else room.entry
            self.travel(area, spot, destination, room.hit, key)
        elif kind == "encounter":
            self.encounters.open(key)
        elif kind == "event_point":
            self.encounters.complete(key)
        elif kind == "cache":
            cache = next(cache for cache in state.caches if cache.id == key)
            if cache.item == "bike" and not state.pack["key"]:
                self.notify("event.need_key")
                return
            cache.taken = True
            if cache.item:
                state.add_gear(cache.item)
                self.notify("event.found", item=self.tr("gear." + cache.item))
                self.sound("quest")
            else:
                self.notify("event.empty_container")
        elif kind == "actor":
            self.talk(key)
        elif kind == "station":
            station = self.stations[state.area][key]
            if state.blackout and key in GATES_BY_STATION:
                self.show(station.text("title"), "station.prompt.split_power",
                          ("station/"+key, "station_gate/"+key, "leave"))
            else:
                self.show(station.text("title"), "station.prompt."+station.effect, ("station/"+key,"leave"))
        elif key in ("exit", "side_exit"):
            outside = self.slots.side_exits[state.area] if key == "side_exit" else self.slots.doors[state.area]
            gate = state.area + ("/side" if key == "side_exit" else "")
            if self.dispatch_cure_box(key):
                self.store.save(state)
                return
            if not self.gate_access(gate):
                return
            self.travel("campus", match[2], outside, self.world.collides,
                        gate)
        elif key == "cure_box":
            if "carrying_parcel" in state.event_progress:
                self.notify("event.drop_parcel_first")
                return
            state.cure_carrier, state.cure_box_point = "player", ()
            self.notify("event.cure_box_carried")
        elif key == "service_hatch":
            self.quarantine.service_hatch(spot)
        elif key == "service_escape":
            if not state.service_exit_open:
                state.service_exit_open = True
                self.notify("event.gate_opened")
            elif not self.dispatch_cure_box(key):
                self.travel("campus", spot, self.slots.service_exits[state.area],
                            self.world.collides, state.area + "/service")
        elif key == "ward_release":
            self.quarantine.open_ward(spot)
        else:
            self.read_fixture(key)
        self.store.save(state)

    def open_window_card(self, area):
        status = self.run_state.windows.get(area, "closed")
        options = ("window_climb", "leave") if status == "broken" else ("window_toggle", "window_smash", "leave")
        self.show("window." + status, "window.read_" + status, options)

    def resolve_window(self, action):
        state = self.run_state
        match = self.nearest()
        if not match or match[0] != "window":
            return
        _, area, point = match
        status = state.windows.get(area, "closed")
        if action == "window_toggle" and status != "broken":
            state.windows[area] = "closed" if status == "open" else "open"
            self.open_window_card(area)
        elif action == "window_smash" and status != "broken":
            state.windows[area] = "broken"
            state.lure_area, state.lure_point, state.lure_until = state.area, tuple(point), state.elapsed + 18
            self.sound("bat")
            self.open_window_card(area)
        elif action == "window_climb" and status == "broken":
            if state.cure_carrier:
                self.notify("event.box_window")
                return
            outside = state.area == "campus"
            if not outside and state.cure_plan in ("sample", "rescue", "ward") and self.dispatch_cure_box("window"):
                if state.ending:
                    self.apply_glass_risk()
                return
            destination = self.slots.window_entries[area] if outside else self.slots.window_exits[area]
            clear = self.rooms[area].hit if outside else self.world.collides
            self.travel(area if outside else "campus", point, destination, clear, "window/" + area)
            self.apply_glass_risk()

    def apply_glass_risk(self):
        state = self.run_state
        rng = Random(f"glass/{state.seed}/{state.window_crossings}")
        state.window_crossings += 1
        if rng.random() < .30:
            state.injury_until = max(state.injury_until, state.elapsed + 14)
            self.notify("event.glass_injury")
        for key in state.team:
            ally = state.actors[key]
            if rng.random() < .20:
                ally.injury_until = max(ally.injury_until, state.elapsed + 14)

    def read_fixture(self, key):
        state = self.run_state
        if key in STORY_STEPS:
            self.read_story(key)
            return
        title = "fixture." + key
        text = "room_desc." + state.area if key == "room_detail" else "read." + key
        if key in ("lawn", "exhibit"):
            state.observe(key)
        if key == "exhibit":
            hint = next((cache.area for cache in state.caches if cache.item == "key" and not cache.taken
                         and cache.area not in state.locked and cache.area in self.slots.doors), "")
            if hint:
                state.event_progress["waypoint"] = ("campus", tuple(self.slots.doors[hint]))
                self.show(title, "day.key_hint", place=self.campus_name(hint))
                return
        if key.startswith("lure-"):
            line = state.heard_event or "plead.0"
            self.show("fixture.mimic", "read.mimic", ("test_voice", "leave"),
                      quote="exp.voice." + line)
            return
        self.show(title, text)

    def read_story(self, step):
        state = self.run_state
        if not self.fixture_is_available(step):
            return
        title = "fixture." + step
        if step == "sealed":
            if state.cure_plan:
                self.notify("event.cure_exit_ready")
                return
            candidate = state.start_cure_encounter()
            safe_exit = state.exit_prepared or state.service_exit_open
            stock = ("story_take_stock" if safe_exit else
                     "story_zero_stock" if state.patient_zero else "story_risk_stock")
            options = [stock, "leave", "story_deliver_sample"]
            if candidate:
                options.append("story_use_reserved_dose" if state.reserved_dose else "story_give_dose")
            if safe_exit and state.team:
                options.append("story_team_stock")
            if state.patient_zero:
                options.append("story_patient_zero")
            options.append("story_ward_options")
            note = self.tr("route.sealed.bitten", person=self.actor_name(candidate)) if candidate else ""
            text = "route.sealed.prepared" if safe_exit else "route.sealed.text"
            self.show(title, text, tuple(options), note=note)
        elif step == "echo_log" and state.alternate_clue_site():
            backup = "story_backup_team" if state.team else "story_backup_alone"
            self.show(title, "route.echo_log.choice", ("story_primary", backup))
        elif step == "lock_log":
            identity = self.tr("route.lock_log.patient_zero") if state.patient_zero else ""
            options = ("story_skip_exit",) if state.exit_prepared else ("story_prepare_exit", "story_skip_exit")
            text = "route.lock_log.ready" if state.exit_prepared else "route.lock_log.text"
            self.show(title, text, options, identity=identity)
        elif step in EXTRA_CLUES:
            self.show(title, "route." + step + ".text", ("story_assist_" + step,))
        else:
            state.observe(step)
            self.show(title, "route." + step + ".text", place=self.campus_name(state.goal_area))

    def resolve_story(self, action):
        state = self.run_state
        if action in ("story_primary", "story_backup_team", "story_backup_alone"):
            if not self.fixture_is_available("echo_log") or not (alternate := state.alternate_clue_site()):
                return
            if action != "story_primary":
                state.route[tuple(state.route)[2]] = alternate
                if not state.team:
                    state.spend_time(MINUTE_SECONDS * 2)
            state.observe("echo_log")
            self.notify("route.marked", place=self.campus_name(state.goal_area))
        elif action in ("story_prepare_exit", "story_skip_exit") and self.fixture_is_available("lock_log"):
            if action == "story_prepare_exit":
                state.spend_time(MINUTE_SECONDS)
                state.exit_prepared = True
            state.observe("lock_log")
            message = "event.exit_prepared" if action == "story_prepare_exit" else "route.marked"
            self.notify(message, place=self.campus_name(state.goal_area))
        elif action.startswith("story_assist_"):
            step = action.removeprefix("story_assist_")
            if step not in EXTRA_CLUES or not self.fixture_is_available(step):
                return
            if step == "marked_map":
                state.add_gear("key")
            elif step == "arrival_times":
                state.add_gear("water")
            elif step == "relay_tags":
                state.spend_time(4)
                state.lure_area, state.lure_point = state.area, tuple(state.position)
                state.lure_until = state.elapsed + 20
            elif step == "empty_case":
                state.spend_time(6)
                state.injury_until = state.stagger_until = 0
            elif step == "torn_route":
                state.stamina = min(100, state.stamina + 30)
            elif step == "return_tally":
                state.exit_prepared = True
            state.observe(step)
            self.notify("route.marked", place=self.campus_name(state.goal_area))
        elif self.fixture_is_available("sealed") and state.cure_encounter_started:
            if action == "story_ward_options" and not state.cure_plan:
                witness = (self.tr("route.ward.ting_an") if self.quarantine.ting_an_lives else "")
                self.show("fixture.ward_release", "route.ward.choice", self.quarantine.options(), witness=witness)
            elif action == "story_back_to_cure":
                self.read_story("sealed")
            elif action == "story_force_ward" and state.cure_plan == "ward":
                door = self.slots.quarantine_doors[state.area]
                if distance(door, state.position) <= 46:
                    self.quarantine.open_ward(door, force=True)
            elif action in WARD_ACTIONS:
                self.quarantine.start(action)
            else:
                self.resolve_cure_ending(action)

    def resolve_cure_ending(self, action):
        state = self.run_state
        if (action == "story_use_reserved_dose" and not state.cure_plan
                and state.reserved_dose and state.use_cure()):
            state.reserved_dose = False
            self.notify("event.reserved_dose_used")
            self.read_story("sealed")
            return
        if action == "story_give_dose" and not state.cure_plan and state.use_cure():
            state.cure_plan = "rescue"
            self.start_cure_evacuation()
            return
        elif action == "story_deliver_sample" and not state.cure_plan:
            state.cure_plan = "sample"
            self.start_cure_evacuation()
            return
        elif (not state.cure_plan and
              ((action in ("story_take_stock", "story_team_stock") and (state.exit_prepared or state.service_exit_open))
               or (action == "story_zero_stock" and state.patient_zero))):
            if "carrying_parcel" in state.event_progress:
                self.notify("event.drop_parcel_first")
                return
            state.use_cure()
            state.cure_plan = "stock"
            state.cure_protected_route = action == "story_zero_stock"
            state.cure_carrier = next(iter(state.team), "player") if action == "story_team_stock" else "player"
            self.start_cure_evacuation()
            return
        elif action == "story_zero_rescue" and state.patient_zero and not state.cure_plan and state.use_cure():
            state.cure_plan, state.cure_protected_route = "rescue", True
            self.start_cure_evacuation()
            return
        elif action == "story_risk_stock" and not (state.exit_prepared or state.service_exit_open or state.patient_zero):
            ending = ENDING
        elif action == "story_patient_zero" and state.patient_zero and not state.cure_plan:
            ending = PATIENT_ZERO_ENDING
        else:
            return
        self.finish_cure_ending(ending)

    def cure_exit(self):
        state = self.run_state
        if state.cure_plan in WARD_PLANS and state.ward_route == "service":
            return "service_escape"
        if state.cure_plan not in WARD_PLANS and state.service_exit_open and not state.cure_protected_route:
            return "service_escape"
        return ("side_exit" if state.exit_prepared and not state.cure_protected_route
                and state.goal_area in self.slots.side_entries else "exit")

    def start_cure_evacuation(self):
        state = self.run_state
        if state.cure_protected_route:
            room = self.rooms[state.area]
            near_exit = next((p for p in self.slots.walkable_cells(room.entry, 18, self.collides)
                              if 55 < distance(p, room.entry) < 118), None)
            if near_exit:
                state.actors["cure_corridor_infected"] = Actor("hunter", near_exit, state.area, status="hostile")
        self.notify("event.cure_exit_ready")

    def drop_cure_box(self):
        state = self.run_state
        if state.cure_carrier != "player":
            return False
        state.cure_carrier, state.cure_box_point = "", tuple(state.position)
        self.notify("event.cure_box_dropped")
        return True

    def dispatch_cure_box(self, exit_key):
        state = self.run_state
        if not state.cure_plan or state.area != state.goal_area:
            return False
        if exit_key != self.cure_exit() and not (exit_key == "window" and state.cure_plan in ("sample", "rescue", "ward")):
            self.notify("event.cure_exit_ready")
            return True
        if state.cure_plan in WARD_PLANS:
            ending = self.quarantine.ending_at_exit()
            if ending is None:
                return True
        elif state.cure_plan == "sample":
            ending = EVACUATION_ENDING
        elif state.cure_plan == "rescue":
            ally = state.actors.get(state.cured_companion)
            if ally and ally.status == "joined":
                if ally.area != state.area or distance(ally.position, state.position) > 120:
                    self.notify("event.wait_for_carrier")
                    return True
                ending = COMPANION_ENDING
            else:
                ending = EVACUATION_ENDING
        elif state.cure_carrier:
            carrier = state.actors.get(state.cure_carrier)
            if carrier and (carrier.status != "joined" or carrier.area != state.area
                            or distance(carrier.position, state.position) > 120):
                self.notify("event.wait_for_carrier")
                return True
            ending = STOCK_ENDING
        else:
            self.notify("event.need_cure_box")
            return True
        self.finish_cure_ending(ending)
        return True

    def finish_cure_ending(self, ending):
        state = self.run_state
        if state.guard_state in ("waiting", "away"):
            guard = state.actors.get(state.guard_companion)
            if guard and guard.status == "holding":
                guard.status = "gone"
                state.guard_state = "left"
        state.observe("sealed")
        state.ending = ending
        self.scene = "ending"
        self.end_time = 0
        self.resume_run = None
        self.sound("power")

    def route_hint(self):
        state = self.run_state
        if not state.outbreak:
            return self.tr("route.wait")
        if state.cure_plan:
            if state.cure_plan in WARD_PLANS and not state.ward_open:
                return self.tr("route.find_ward_gate")
            gate = self.tr("fixture." + self.cure_exit())
            return self.tr("route.carry_" + state.cure_plan, gate=gate)
        return self.tr("route." + state.goal + ".goal", place=self.campus_name(state.goal_area))

    def offer_companion_diversion(self):
        state = self.run_state
        candidates = sorted(
            (key for key in state.team if state.actors[key].status == "joined"
             and state.actors[key].area == state.area
             and distance(state.actors[key].position, state.position) <= 72
             and visible(state.position, state.actors[key].position, self.collides)),
            key=lambda key: distance(state.actors[key].position, state.position),
        )
        if not state.infection_until and state.outbreak:
            for key in candidates:
                if nearby_threats(state, state.actors[key].position, self.collides):
                    self.show("ui.companion_diversion", "read.companion_diversion",
                              ("divert_companion/"+key, "leave"), person=self.actor_name(key))
                    return
        self.notify("event.companion_diversion_unavailable")

    def talk(self, key):
        state = self.run_state
        npc = state.actors[key]
        if not state.outbreak:
            if key in ("passer_0", "passer_2", "student"):
                hint = next((c.area for c in state.caches if c.item == "key" and not c.taken
                             and c.area in self.slots.start_rooms), "")
                if hint:
                    self.show("day.title", "day.key_hint", place=self.campus_name(hint))
                    return
            line = (npc.identity if npc.identity >= 0 else sum(map(ord, key))) % 3
            self.show("day.title", f"day.chat_{line}")
            return
        if npc.status == "holding":
            hint = "route.guard.return" if state.guard_state == "away" else "route.guard.wait"
            self.show("fixture.guard_return", hint, (*self.quarantine.guard_option(key), "leave"),
                      speaker=self.actor_name(key))
            return
        aid = ("bandage_ally/"+key,) if npc.injury_until > state.elapsed and state.pack["bandage"] else ()
        medicine = ("dose_ally/"+key,) if npc.status == "bitten" and state.reserved_dose and key in state.team else ()
        companion_options = (*aid, *self.quarantine.guard_option(key))
        if key.startswith("enc_"):
            event = self.encounters.encounter_for_actor(key)
            options = ("separate/"+key, "leave") if npc.status == "bitten" else ("share/"+key, "leave")
            self.show("exp.companion", "read.bitten" if npc.status == "bitten" else "read.joined",
                      (*medicine, *companion_options, *options),
                      speaker=self.encounters.person_name(key, event))
            return
        if npc.status == "bitten":
            self.show("actor."+key, "read.bitten", (*medicine, *aid, "separate/"+key, "leave"))
            return
        if npc.status == "joined":
            options = (*companion_options, "share/"+key, "leave")
            self.show("actor."+key, "read.joined", options)
            return
        if key == "student":
            options = ("join/student", "student_search", "leave")
            if "exhibit" in self.run_state.observations:
                self.show("actor.student", "read.student_update", options)
                return
        elif key == "clerk":
            options = ("trade", "join/clerk", "leave")
        else:
            options = ("ask_stranger", "trust/stranger", "join/stranger", "leave")
        self.show("actor."+key, "read."+key, options)

    def resolve(self, action):
        state = self.run_state
        self.scene = "play"
        if action.startswith(("station/", "station_gate/")):
            operation, key = action.split("/", 1)
            station = self.stations.get(state.area,{}).get(key)
            if not station or state.infection_until or distance(state.position,station.point) > 46:
                return
            gate = GATES_BY_STATION.get(key)
            if operation == "station_gate":
                if not gate or not state.blackout:
                    return
                if gate not in state.powered_side_gates:
                    state.powered_side_gates.append(gate)
                    if key in state.station_uses:
                        state.station_uses.remove(key)
                    self.power_cycle_noise(station.point)
                self.show(station.text("title"), "station.gate_powered")
                self.store.save(state)
                return
            if gate in state.powered_side_gates:
                state.powered_side_gates.remove(gate)
            result = use_station(state, station)
            if result == "result":
                if gate:
                    self.power_cycle_noise(station.point)
                else:
                    self.sound("power" if station.effect == "power" else "quest")
            message = station.text(result) if result == "result" else "station." + result
            self.show(station.text("title"), message)
            self.store.save(state)
            return
        if action.startswith("event_"):
            verb, key = action.removeprefix("event_").split("/", 1)
            self.encounters.resolve(verb, key)
            self.store.save(state)
            return
        if action.startswith("window_"):
            self.resolve_window(action)
        elif action.startswith("story_"):
            self.resolve_story(action)
        elif "/" in action:
            verb, key = action.split("/", 1)
            npc = state.actors[key]
            if verb in ("guard_wait", "guard_return"):
                self.quarantine.assign_guard(verb, key)
            elif verb == "dose_ally":
                if (state.reserved_dose and npc.area == state.area
                        and distance(npc.position, state.position) <= 64 and state.treat_companion(key)):
                    state.reserved_dose = False
                    self.notify("event.reserved_dose_used")
            elif verb == "bandage_ally":
                if (state.pack["bandage"] and key in state.team and npc.area == state.area
                        and npc.injury_until > state.elapsed and distance(npc.position, state.position) <= 64):
                    state.pack["bandage"] -= 1
                    npc.injury_until = 0
                    self.notify("event.bandaged_ally", person=self.actor_name(key))
            elif verb == "divert_companion":
                if divert_with_companion(state, key, self.collides):
                    self.encounters.advance()
                    self.notify("event.companion_left_as_bait", person=self.actor_name(key))
                else:
                    self.notify("event.companion_diversion_unavailable")
            elif verb == "separate":
                npc.choice = "separate"
            elif verb == "share":
                if state.pack["water"]:
                    state.pack["water"] -= 1
                    npc.choice = "join"
                    npc.carried = False
                    self.notify("event.shared")
                else:
                    self.notify("event.no_water")
            elif len(state.team) >= 2:
                self.notify("event.team_full")
            elif verb == "trust" or key == "clerk":
                if not state.pack["water"]:
                    self.notify("event.no_water")
                else:
                    state.pack["water"] -= 1
                    npc.choice, npc.status = verb, "joined"
                    npc.carried = verb == "trust"
                    self.notify("event.joined")
            else:
                npc.choice, npc.status = verb, "joined"
                self.notify("event.joined")
        elif action == "student_search":
            self.show("actor.student", "read.student_search")
        elif action == "ask_stranger":
            self.show("actor.stranger", "read.ask_stranger")
        elif action == "trade":
            clerk = state.actors["clerk"]
            if clerk.choice == "traded":
                self.notify("event.traded_already")
            elif not state.pack["food"]:
                self.notify("exp.missing", item=self.tr("gear.food"))
            else:
                state.pack["food"] -= 1
                state.add_gear("water")
                clerk.choice = "traded"
                self.notify("event.traded")
        elif action == "test_voice":
            self.show("fixture.mimic", "read.test_voice")
        self.store.save(state)

    def power_cycle_noise(self, point):
        state = self.run_state
        self.sound("power")
        state.lure_area, state.lure_point = state.area, tuple(point)
        state.lure_until = state.elapsed + 12

    def words(self, text, point, size=18, color=PAPER, bold=False, anchor="topleft"):
        return self.fonts.draw(self.canvas, text, point, size, color, bold, anchor)

    def fit_words(self, text, point, size, width, color=PAPER, bold=False, anchor="topleft"):
        while size > 11 and self.fonts.get(size, bold).size(text)[0] > width:
            size -= 1
        return self.words(text, point, size, color, bold, anchor)

    def lines(self, text, point, size, width, color=PAPER):
        x, y = point
        for line in self.fonts.wrapped(text, size, width):
            self.words(line, (x, y), size, color)
            y += size + 8
        return y

    def panel(self, rect, color=PANEL, border=LINE, radius=10):
        cut_panel(self.canvas, rect, color, border, radius//2)

    def frame(self, rect, title, *, accent=GOLD, title_size=30):
        rect = pygame.Rect(rect)
        self.panel(rect.move(0, 6), (7, 12, 19), (7, 12, 19))
        self.panel(rect, INK)
        pygame.draw.rect(self.canvas, accent, (rect.x+19, rect.y, 48, 3))
        pygame.draw.line(self.canvas, LINE, (rect.x+22, rect.y+63), (rect.right-22,rect.y+63))
        self.fit_words(title, (rect.x+24,rect.y+32), title_size, rect.width-48, PAPER, True, "midleft")
        return rect

    def shade(self, color=(12, 19, 22, 192)):
        self.overlay.fill(color)
        self.canvas.blit(self.overlay, (0, 0))

    def button(self, rect, label, action, mouse, *, accent=False, enabled=True, glyph=None, keycap=None):
        rect = pygame.Rect(rect)
        hover = enabled and rect.collidepoint(mouse)
        fill = ((255, 204, 145) if hover else GOLD) if accent else (
            (38, 55, 48) if hover else (25, 39, 36) if enabled else (18, 28, 27))
        border = GOLD if accent else (108,139,126) if hover else LINE
        self.panel(rect, fill, border)
        color = INK if accent else PAPER if enabled else (115, 132, 123)
        if glyph:
            icon(self.canvas, glyph, (rect.x+26, rect.centery), color)
            self.fit_words(label, (rect.x+50, rect.centery), 20, rect.width-68, color, accent, "midleft")
            if hover and not accent:
                pygame.draw.rect(self.canvas, BLUE, (rect.x, rect.y+11, 2, rect.height-22))
        elif keycap:
            key_width = 23 if len(keycap)==1 else len(keycap)*8+13
            self.interface.keycap(self.canvas, keycap, (rect.x+8, rect.centery-11,key_width,22))
            self.fit_words(label, (rect.x+17+key_width, rect.centery), 16,
                           rect.width-key_width-24, color, accent, "midleft")
        else:
            self.fit_words(label, rect.center, 18, rect.width-18, color, accent, "center")
        self.buttons.append((rect, action, enabled))

    def button_key(self, rect, key, action, mouse, **flags):
        self.button(rect, self.tr("ui."+key), action, mouse, **flags)

    def paper_actor(self, point, direction="down"):
        return SimpleNamespace(player_x=point[0], player_y=point[1], facing=direction,
                               appearance=self.profile.appearance, running=self.running)

    def draw(self, mouse):
        self.buttons.clear()
        self.hotbar.clear()
        self.attack_blockers.clear()
        if self.scene == "tutorial":
            self.draw_tutorial(mouse)
        elif self.scene == "intro":
            self.draw_intro(mouse)
        elif self.scene == "incident":
            self.draw_incident(mouse)
        elif self.scene in ("title", "profile", "confirm"):
            self.draw_menu(mouse)
        elif self.scene in ("play", "card", "pause", "map", "journal", "event_log", "clue_log", "death", "ending"):
            self.draw_play(mouse, hud=self.scene == "play")
            if self.scene == "pause":
                self.draw_pause(mouse)
            elif self.scene == "card":
                self.draw_card(mouse)
            elif self.scene == "map":
                self.draw_map(mouse)
            elif self.scene == "journal":
                self.draw_journal(mouse)
            elif self.scene == "event_log":
                self.draw_event_log(mouse)
            elif self.scene == "clue_log":
                self.draw_clue_log(mouse)
            elif self.scene in ("death", "ending"):
                self.draw_final(mouse)
        elif self.scene == "settings":
            self.draw_settings(mouse)

    def draw_tutorial(self, mouse):
        tick = pygame.time.get_ticks()
        self.draw_menu_backdrop(tick)
        self.shade((9,17,16,153))
        self.frame((140, 106, 1000, 506), self.tr("ui.tutorial"))
        page = TUTORIAL_STEPS[self.tutorial_page]
        prefix = "tutorial." + page
        self.words(self.tr(prefix+".title"),(176,205),29,GOLD,True)
        self.lines(self.tr(prefix+".text"),(176,259),19,451,MUTED)
        self.panel(TUTORIAL_YARD,PANEL)
        if page == "movement":
            for x in range(TUTORIAL_YARD.left+20,TUTORIAL_YARD.right,27):
                pygame.draw.line(self.canvas,LINE,(x,TUTORIAL_YARD.top+17),(x,TUTORIAL_YARD.bottom-17))
            for y in range(TUTORIAL_YARD.top+17,TUTORIAL_YARD.bottom,27):
                pygame.draw.line(self.canvas,LINE,(TUTORIAL_YARD.left+15,y),(TUTORIAL_YARD.right-15,y))
            self.world.characters.draw(self.canvas, self.tutorial_position, self.tutorial_facing,
                                       self.tutorial_moving, self.profile.appearance, tick)
            exercises = (("WASD","move"),("Shift","sprint"))
        elif page == "supplies":
            for i, item in enumerate(("food","water")):
                rect = pygame.Rect(724+i*169,287,148,94)
                selected = self.tutorial_item == i
                self.panel(rect,INK,GOLD if selected else LINE)
                self.interface.keycap(self.canvas,str(i+1),(rect.x+9,rect.y+8,24,23),selected=selected)
                self.gear_icon(item,(rect.centerx,rect.y+39),BLUE if i else GOLD)
                self.fit_words(self.tr("gear."+item),rect.move(0,31).center,17,136,anchor="center")
            supply_status = "used" if "use" in self.tutorial_checks else "found" if "search" in self.tutorial_checks else "closed"
            self.fit_words(self.tr("tutorial.supplies."+supply_status),(889,417),17,374,MUTED,anchor="center")
            exercises = (("E","search"),("Space","use"))
        else:
            for i, (key, look) in enumerate((("M","map"),("Q","journal"))):
                y = 261 + i*88
                self.interface.keycap(self.canvas,key,(705,y,31,31),selected=look in self.tutorial_checks)
                self.fit_words(self.tr("tutorial."+look+".label"),(746,y-1),20,318,PAPER,True)
                self.lines(self.tr("tutorial."+look+".detail"),(746,y+33),15,315,MUTED)
            exercises = (("M","map"),("Q","journal"))
        for i,(key,check) in enumerate(exercises):
            y = 382+i*47
            self.interface.keycap(self.canvas,key,(177,y,58,29),selected=check in self.tutorial_checks)
            self.fit_words(self.tr("tutorial.practice."+check),(249,y+14),17,394,
                           GOLD if check in self.tutorial_checks else PAPER,anchor="midleft")
        self.button_key((175,534,145,41),"back","tutorial_previous",mouse,enabled=self.tutorial_page>0)
        self.button_key((336,534,172,41),"tutorial_skip","tutorial_close",mouse,keycap="Esc")
        self.words(f"{self.tutorial_page+1} / {len(TUTORIAL_STEPS)}",(625,556),16,MUTED,anchor="center")
        self.button_key((860,534,242,41),"tutorial_done" if self.tutorial_page==len(TUTORIAL_STEPS)-1 else
                        "tutorial_next","tutorial_next",mouse,accent=True,keycap="Enter")

    def draw_menu(self, mouse):
        tick = pygame.time.get_ticks()
        self.draw_menu_backdrop(tick)
        self.draw_rain(tick, heavy=True)
        if self.scene == "title":
            self.panel((0,0,1280,57), (16,25,24), LINE, radius=0)
            pygame.draw.rect(self.canvas,GOLD,(41,12,32,32),1,border_radius=2)
            icon(self.canvas,"campus",(57,28),GOLD,23)
            self.fit_words(self.tr("ui.brand"),(85,28),18,350,PAPER,True,"midleft")
            self.words(self.tr("ui.setting_campus"), (48, 187), 16, GOLD, True)
            self.interface.heading(self.canvas,self.tr("ui.brand"),(43,213),111,665,self.localizer.language)
            self.fit_words(self.tr("ui.title"), (48, 343), 35, 580, GOLD, True)
            self.lines(self.tr("ui.title_hook"), (49, 403), 18, 406, PAPER)
            for i, (label, action, glyph) in enumerate((("new", "customize", "start"),
                    ("continue", "continue", "resume"), ("settings","settings","settings"), ("quit","quit","quit"))):
                self.button_key((48+236*(i%2), 494+58*(i//2), 227, 47), label, action, mouse, glyph=glyph,
                                accent=i==0, enabled=action!="continue" or self.resume_run is not None)
            self.button_key((1005,12,234,32),"tutorial","tutorial",mouse)
            pygame.draw.line(self.canvas,(90,107,96),(42,653),(1238,653))
            icon(self.canvas,"rain",(53,678),GOLD,17)
            self.fit_words(self.tr("ui.title_weather"), (69, 678), 15, 370, PAPER, anchor="midleft")
            self.fit_words(self.tr("ui.unofficial"), (1238, 678), 15, 590, MUTED, anchor="midright")
        elif self.scene == "confirm":
            self.shade()
            self.frame((332, 208, 616, 298), self.tr("ui.new"))
            self.lines(self.tr("ui.replace"), (374, 314), 21, 530)
            self.button_key((374, 425, 240, 48), "back", "cancel_profile", mouse)
            self.button_key((661, 425, 239, 48), "new", "confirm", mouse, accent=True)
        else:
            self.shade()
            self.frame((220, 88, 840, 545), self.tr("ui.profile"))
            self.panel((257, 171, 257, 403), PANEL)
            for y in range(196, 555, 27):
                pygame.draw.line(self.canvas, (37,53,64), (270,y), (500,y))
            pygame.draw.line(self.canvas, (46,65,77), (385,188), (385,557))
            portrait = self.world.characters.sprite("down", 0, self.profile.appearance, preview=True)
            portrait = pygame.transform.smoothscale_by(portrait,1.48)
            pygame.draw.ellipse(self.canvas, (13, 23, 31), (322, 521, 125, 19))
            self.canvas.blit(portrait, portrait.get_rect(midbottom=(385, 528)))
            self.words(self.tr("ui.name"), (572, 201), 19, MUTED)
            self.draw_name_input(tick)
            for i, gender in enumerate(("male", "female")):
                self.button_key((570+i*211, 325, 200, 41), gender, f"style/gender/{i}", mouse,
                                accent=self.profile.appearance["gender"] == i)
            for i, part in enumerate(("shirt", "hair_style", "hair_color", "skin")):
                x, y = 570+i%2*211, 379+i//2*50
                style = self.profile.appearance[part]
                value = self.tr(f"hair.{style}") if part == "hair_style" else f"{style + 1}/{STYLE_LIMITS[part]}"
                label = f'{self.tr("ui."+part)}  {value}'
                self.button((x, y, 200, 41), label, "style/"+part, mouse)
            self.button_key((570, 497, 422, 56), "depart", "start", mouse, accent=True)
            self.button_key((570, 564, 422, 42), "back", "cancel_profile", mouse)

    def draw_menu_backdrop(self, tick):
        if self.interface.backdrop is not None:
            self.canvas.blit(self.interface.backdrop, (0, 0))
        else:
            point = self.slots.lake
            camera = self.world.camera_for(point[0]+180, point[1]-38)
            self.world.draw_view(self.canvas,camera,(),self.paper_actor(point,"right"),False,tick)
        self.canvas.blit(self.interface.title_shade, (0, 0))

    def draw_name_input(self, tick):
        self.panel(NAME_BOX, INK, GOLD if self.name_focused else (78, 100, 94))
        saved_clip = self.canvas.get_clip()
        self.canvas.set_clip(NAME_BOX.inflate(-26, -8))
        name = self.words(self.profile.name, (NAME_BOX.x + 16, 250), 22)
        if self.name_composition:
            preedit = self.words(self.name_composition, name.topright, 22, GOLD)
            pygame.draw.line(self.canvas, GOLD, preedit.bottomleft, preedit.bottomright)
        elif self.name_focused and tick // 500 % 2:
            self.words("│", name.topright, 22)
        self.canvas.set_clip(saved_clip)
        self.words(self.tr("ui.name_input"), (NAME_BOX.x, 300), 14, MUTED)

    def draw_intro(self, mouse):
        beats = INTRO_BEATS
        i = next((i for i in range(5) if self.intro_time < beats[i+1]), 4)
        fraction = (self.intro_time-beats[i])/(beats[i+1]-beats[i])
        north = self.slots.start
        lake = self.slots.lake
        lawn = self.slots.lawn
        shots = (
            (north, (114, -12), (30,44)),
            (lake, (96, 24), (-65,-10)),
            (lake, (-56,13), (96,0)),
            (lawn, (18,35), (-50,-26)),
            (north, (45,20), (0, 0)),
        )
        pos, start, end = shots[i]
        drift = Vector2(start).lerp(end, fraction)
        tick = pygame.time.get_ticks()
        if i in (0, 1) and int(self.intro_time*13) % 3 == 0:
            drift.x += math.sin(self.intro_time*44)*3
        camera = self.world.camera_for(pos[0]+drift.x, pos[1]+drift.y)
        silhouette = (Actor("intro_student", Vector2(pos)+(-38,24)),) if i in (2,3) else ()
        self.world.draw_view(self.canvas, camera, (), self.paper_actor(Vector2(pos)+(38,57), "left"),
                             i==4, tick, survivors=silhouette)
        focus = Vector2(pos) - camera.topleft
        self.weather_fx("rain", i in (1, 2), tick, intro=True)
        if i <= 1 and .43 < fraction < .50:
            self.shade((180, 207, 201, 106))
        if i in (1,2):
            self.overlay.fill((0,0,0,0))
            for j in range(10):
                x = int(focus.x - 510 + j*105 + fraction*140)
                y = int(focus.y - 44 + 26*math.sin(j))
                pygame.draw.ellipse(self.overlay,(143,171,168,38+j%3*10),(x,y,380,87))
            self.canvas.blit(self.overlay,(0,0))
        pygame.draw.rect(self.canvas, (17, 25, 27), (0, 0, 1280, 65))
        pygame.draw.rect(self.canvas, (17, 25, 27), (0, 535, 1280, 185))
        self.words(self.tr(f"intro.{i}.place"), (54, 22), 20, GOLD, True)
        self.lines(self.tr(f"intro.{i}.text"), (55, 581), 24, 1100)
        pygame.draw.line(self.canvas, GOLD, (0, 535), (1280*min(1,self.intro_time/40), 535), 2)
        self.button_key((1004, 654, 220, 43), "skip", "skip", mouse)

    def draw_incident(self, mouse):
        point = Vector2(self.slots.incidents[self.run_state.incident_site])
        camera = self.world.camera_for(*point)
        progress = min(1, self.incident_time / 5.5)
        victim = Actor("student", point.lerp(point + (61, 20), min(1, progress*1.5)), moving=progress<.65)
        technician = Actor("technician", tuple(point + (-84+104*progress, -14)), identity=12, moving=progress<.88)
        attacker = Actor("mimic", (point + (-66, 15)).lerp(point + (42, 20), progress),
                         moving=progress < .88, windup=.7 if progress > .7 else 0)
        tick = pygame.time.get_ticks()
        self.world.draw_view(self.canvas, camera, (), self.paper_actor(self.run_state.position), False, tick,
                             enemies=(attacker,), survivors=(victim, technician))
        self.weather_fx("rain", True, tick, intro=True)
        self.panel((41, 562, 1198, 126), INK)
        place = self.tr("route.place." + self.run_state.incident_site)
        self.words(self.run_state.clock + "  ·  " + place, (66, 580), 22, GOLD, True)
        self.lines(self.tr("exp.incident_text"), (67, 619), 19, 880)
        self.button_key((1018, 632, 190, 40), "skip", "skip_incident", mouse)

    def draw_coordinate_grid(self, camera):
        start_x = (camera.left // TILE) * TILE
        start_y = (camera.top // TILE) * TILE
        grid_color = (180, 190, 177, 105)
        grid = pygame.Surface(WINDOW_SIZE, pygame.SRCALPHA)
        for x in range(start_x, camera.right + TILE, TILE):
            pygame.draw.line(grid, grid_color, (x - camera.left, 0), (x - camera.left, WINDOW_SIZE[1]), 1)
            tile_x = x // TILE
            if tile_x % 5 == 0:
                self.words(str(tile_x), (x - camera.left + 2, 2), 12, (230, 120, 100), True)
        for y in range(start_y, camera.bottom + TILE, TILE):
            pygame.draw.line(grid, grid_color, (0, y - camera.top), (WINDOW_SIZE[0], y - camera.top), 1)
            tile_y = y // TILE
            if tile_y % 5 == 0:
                self.words(str(tile_y), (2, y - camera.top + 2), 12, (230, 120, 100), True)
        self.canvas.blit(grid, (0, 0))

    def draw_play(self, mouse, hud):
        state = self.run_state
        tick = pygame.time.get_ticks()
        outdoor = state.area == "campus"
        floor = self.first_floors.get(state.area)
        closed = self.closed_sections()
        contact = self.story_contact(closed)
        if outdoor:
            camera = self.world.camera_for(*state.position)
            offset = Vector2(camera.topleft)
            actors = [actor for _, actor in nearby_targets(state, state.area)]
            enemies = [actor for actor in actors if actor.infected]
            humans = [actor for actor in actors if not actor.infected]
            if contact:
                humans.append(contact)
            windows = {key: (sill, state.windows.get(key, "closed"))
                       for key, sill in self.slots.window_sills.items()}
            self.world.draw_view(self.canvas, camera, (), self.paper_actor(state.position, state.facing),
                                 self.moving, tick, state.riding, enemies, humans, clear_view=True, windows=windows)
            for enemy in enemies:
                x, y = Vector2(enemy.position)-offset
                if SIZE.collidepoint(x,y):
                    self.enemy_mark(enemy, (x,y))
            self.weather_fx(state.weather, state.night, tick)
            if self.debug_grid:
                self.draw_coordinate_grid(camera)
        else:
            offset = Vector2()
            self.draw_interior(floor, tick, closed, contact)
        project = floor.point if floor else lambda point: Vector2(point) - offset
        if not outdoor and state.area == state.goal_area and state.cure_encounter_started and not state.ward_open:
            self.draw_quarantine_window(project(self.slots.quarantine_doors[state.area]))
        for projectile in state.projectiles:
            if projectile.area == state.area and not any(
                section.bounds.collidepoint(projectile.position) for section in closed
            ):
                pos = project(projectile.position) - (0, 16)
                trail = Vector2(projectile.position) - Vector2(projectile.velocity).normalize()*14
                pygame.draw.line(self.canvas, RED if projectile.contaminated else GOLD,
                                 project(trail)-(0, 16), pos, 2)
                pygame.draw.circle(self.canvas, PAPER, pos, 4)
        if not hud:
            return
        if outdoor:
            self.draw_building_names(camera)
        current = self.nearest()
        for kind, key, point in self.interactions():
            if kind == "window":
                continue
            position = project(point)
            if not SIZE.inflate(-20, -125).collidepoint(position) or not self.fixture_is_available(key):
                continue
            if kind == "cache":
                cache = next((cache for cache in state.caches if cache.id == key), None)
                if cache and cache.item == "bat":
                    pygame.draw.line(self.canvas, GOLD, position+(8,-10), position+(-8,10), 5)
                elif cache and cache.container == "dropped_key":
                    self.gear_icon("key", (position.x, position.y-4), GOLD)
            elif kind == "event_point":
                pygame.draw.circle(self.canvas, BLUE, position, 10, 2)
            elif kind == "station":
                x,y = position
                color = MUTED if key in state.station_uses else BLUE
                pygame.draw.polygon(self.canvas, INK, ((x,y-8),(x+8,y),(x,y+8),(x-8,y)))
                pygame.draw.polygon(self.canvas, color, ((x,y-8),(x+8,y),(x,y+8),(x-8,y)),2)
            elif key in ("cure_box", "ward_release") or (state.cure_plan and key == self.cure_exit()):
                self.medical_icon(position, GOLD)
            elif key in ("service_hatch", "service_escape"):
                self.service_door_icon(position, state.service_exit_open)
            elif key in STORY_STEPS:
                x, y = round(position.x), round(position.y)
                if key == "sealed":
                    pygame.draw.rect(self.canvas, INK, (x-12, y-9, 24, 18), border_radius=3)
                    pygame.draw.rect(self.canvas, GOLD, (x-12, y-9, 24, 18), 2, border_radius=3)
                    pygame.draw.line(self.canvas, PAPER, (x-4, y), (x+4, y), 2)
                    pygame.draw.line(self.canvas, PAPER, (x, y-4), (x, y+4), 2)
                else:
                    pygame.draw.polygon(self.canvas, INK, ((x,y-11),(x+11,y),(x,y+11),(x-11,y)))
                    pygame.draw.polygon(self.canvas, GOLD, ((x,y-10),(x+10,y),(x,y+10),(x-10,y)), 2)
            elif kind not in ("actor", "room_door"):
                color = GOLD if current and current[1] == key else (218, 219, 190)
                pygame.draw.circle(self.canvas, color, position, 6, 2)
        if current:
            label = self.label(*current[:2])
            width = min(650, self.fonts.get(18, True).size(label)[0]+68)
            left = 640-width//2
            self.attack_blockers.append(pygame.Rect(left, 568, width, 42))
            self.panel((left, 568, width, 42), INK, LINE)
            self.interface.keycap(self.canvas, "E", (left+9,576,26,26), selected=True)
            self.fit_words(label, (left+49,589), 18, width-60, PAPER, True, "midleft")
        if state.cure_carrier:
            carrier = state.actors.get(state.cure_carrier)
            self.medical_icon(project(carrier.position if carrier else state.position) - (0, 48), GOLD)
        for key in state.isolated_residents:
            actor = state.actors.get(key)
            if actor and actor.area == state.area:
                x, y = project(actor.position)
                pygame.draw.rect(self.canvas, INK, (x-11, y-10, 22, 20), border_radius=3)
                pygame.draw.rect(self.canvas, GOLD, (x-8, y-4, 16, 10), 2, border_radius=2)
                pygame.draw.arc(self.canvas, GOLD, (x-5, y-9, 10, 11), 0, math.pi, 2)
        self.draw_attack(project)
        if state.infection_until:
            remaining = max(0, state.infection_until - state.elapsed)
            self.shade((67, 22, 31, min(180, round((1.35 - remaining) * 140))))
        if self.scare_time > 0 and self.profile.scares:
            self.draw_scare()
        self.draw_hud(mouse)

    def draw_attack(self, project):
        state = self.run_state
        start = Vector2(state.position)
        if self.knife_windup:
            ends, aim = self.knife_windup
            point = project(start + Vector2(FACING[aim]) * 18) - (0, 16)
            progress = max(0., min(1., 1 - (ends - state.elapsed) / KNIFE_WINDUP))
            pygame.draw.arc(self.canvas, GOLD, (point.x-9, point.y-9, 18, 18), 0, progress*math.tau, 2)
        elif self.attack_visual:
            attack, started, aim = self.attack_visual
            duration = .18 if attack == "knife" else .25
            progress = (state.elapsed - started) / duration
            if progress >= 1:
                return
            reach = {"bat": 57, "knife": 38, "knife_heavy": 49}[attack]
            sweep = 55 if attack != "knife" else 29
            direction = Vector2(FACING[aim]).rotate(sweep * (2*progress - 1))
            pygame.draw.line(self.canvas, GOLD if attack != "knife" else PAPER,
                             project(start+direction*18)-(0,15), project(start+direction*reach)-(0,15),
                             3 if attack == "knife" else 5)

    def draw_quarantine_window(self, point):
        x, y = map(round, point)
        frame = pygame.Rect(x-29, y-51, 58, 31)
        pygame.draw.rect(self.canvas, (67, 74, 70), frame, border_radius=3)
        pygame.draw.rect(self.canvas, (152, 159, 144), frame, 2, border_radius=3)
        for offset in (-14, 10):
            pygame.draw.circle(self.canvas, (25, 36, 34), (x+offset, y-41), 5)
            pygame.draw.rect(self.canvas, (25, 36, 34), (x+offset-6, y-36, 12, 11), border_radius=2)
        pygame.draw.line(self.canvas, (189, 180, 134), (x-24, y-24), (x+24, y-24), 2)

    def story_contact(self, closed):
        state = self.run_state
        contacts = {"manifest": "witness", "echo_log": "technician", "marked_map": "worker",
                    "arrival_times": "witness", "return_tally": "worker"}
        kind = contacts.get(state.goal)
        if not kind or not self.fixture_is_available(state.goal):
            return None
        point = (self.slots.outdoor_clues[state.goal_area] if state.area == "campus"
                 else self.rooms[state.area].story_point)
        if not any(section.bounds.collidepoint(point) for section in closed):
            return Actor(kind, point, state.area, identity=12 if kind == "technician" else -1)
        return None

    def draw_interior(self, floor, tick, closed, contact=None):
        state = self.run_state
        room = self.rooms[state.area]
        project = floor.point if floor else Vector2
        self.canvas.blit(floor.base if floor else room.surface, (0, 0))
        sprites = [(state.position, None), *((actor.position, actor)
                   for _, actor in nearby_targets(state, state.area)
                   if not any(section.bounds.collidepoint(actor.position) for section in closed))]
        if contact:
            sprites.append((contact.position, contact))

        def draw_actor(actor):
            raw_point = state.position if actor is None else actor.position
            point = project(raw_point)
            direction = state.facing if actor is None else actor.facing
            if floor:
                direction = facing(project(Vector2(raw_point)+FACING[direction])-point)
            if actor is None:
                self.world.characters.draw(self.canvas, point, direction, self.moving,
                                           self.profile.appearance, tick, .97, running=self.running)
            elif actor.infected:
                self.world.characters.draw_zombie(self.canvas, point, actor, tick, direction=direction)
                self.enemy_mark(actor, point)
            else:
                variant = actor.identity + 17 if actor.identity >= 0 else sum(map(ord,actor.kind))
                active = state.outbreak and actor.moving and actor.status in ("joined", "bitten")
                appearance = {"shirt": variant % 6, "hair_color": variant % 5, "gender": variant % 2}
                self.world.characters.draw(self.canvas, point, direction, active, appearance, tick, .95,
                                           stride=actor.stride)
                if actor.status == "bitten":
                    pygame.draw.circle(self.canvas, RED, point-(0,58), 4)

        if floor:
            floor.draw_layers(self.canvas, sprites, draw_actor, room.sections.values(), closed)
        else:
            for _, actor in sorted(sprites, key=lambda sprite: sprite[0][1]):
                draw_actor(actor)
        if state.area in self.slots.room_window_walls:
            point = Vector2(self.slots.room_window_walls[state.area])
            axis = Vector2(self.slots.room_window_axes[state.area])
            foot_left, foot_right = project(point-axis*16), project(point+axis*16)
            top = Vector2(0, -32)
            pygame.draw.polygon(self.canvas, (121, 129, 121),
                                (foot_left, foot_right, foot_right+top, foot_left+top))
            pygame.draw.line(self.canvas, (168, 169, 149), foot_left+top, foot_right+top, 2)
            left = project(point-axis*12) - (0, 12)
            right = project(point+axis*12) - (0, 12)
            draw_wall_window(self.canvas, left, right, state.windows.get(state.area, "closed"), height=16)
        for key, position in room.labels:
            if key in PASSAGE_LABELS or any(section.bounds.collidepoint(position) for section in closed):
                continue
            point = project(position)
            if floor:
                self.words(self.tr(key), point+(0,1), 13, (37,46,42), True, "center")
                self.words(self.tr(key), point, 13, (225,222,196), True, "center")
            else:
                self.words(self.tr(key), point, 15, (43,54,49), True, "center")
        powered = any(s.effect == "power" and s.key in state.station_uses
                      for s in self.stations[state.area].values())
        if state.blackout and not powered:
            self.shade((18, 27, 38, 120))

    def draw_scare(self):
        hold = min(1., self.scare_time / .42)
        self.overlay.fill((0, 0, 0, 0))
        alpha = round(105 * hold)
        pygame.draw.rect(self.overlay, (97, 33, 40, alpha), SIZE, round(50 - 21 * hold))
        pygame.draw.rect(self.overlay, (20, 18, 22, alpha // 2), SIZE, 12)
        self.canvas.blit(self.overlay, (0, 0))
        # A brief peripheral close-up leaves the player and doorway visible.
        sprite = self.world.characters.zombie_sprite(self.scare_kind, "down", 0, True)
        top = sprite.subsurface((0, 0, sprite.get_width(), max(12, sprite.get_height() // 2)))
        size = (round(top.get_width() * (4.1 - .7 * hold)), round(top.get_height() * (4.1 - .7 * hold)))
        portrait = pygame.transform.smoothscale(top, size)
        portrait.set_alpha(round(240 * hold))
        self.canvas.blit(portrait, portrait.get_rect(midleft=(2, 354)))

    def campus_name(self, key):
        building = CAMPUS_BUILDINGS.get(key)
        return self.localizer.t(building["label"]) if building else self.tr("location." + key)

    def draw_building_names(self, camera):
        region = pygame.Rect(18, 126, 1244, 440)
        player = Vector2(self.run_state.position) - camera.topleft
        occupied = [pygame.Rect(round(player.x)-25, round(player.y)-63, 50, 77)]
        candidates = [
            (key, point) for key, point in self.building_entrances.items()
            if camera.collidepoint(point)
        ]
        for key, entrance in sorted(candidates, key=lambda item: distance(item[1], self.run_state.position)):
            name = self.campus_name(key)
            width = self.fonts.get(16, True).size(name)[0] + 20
            anchor = entrance - camera.topleft
            label = pygame.Rect(0, 0, width, 25)
            for offset in (24, -24, 51, -51):
                label.center = (round(anchor.x), round(anchor.y + offset))
                label.clamp_ip(region)
                if label.inflate(8, 6).collidelist(occupied) == -1:
                    self.panel(label, INK, (104, 123, 107), radius=6)
                    self.words(name, label.center, 16, PAPER, True, "center")
                    occupied.append(label)
                    break

    def enemy_mark(self, enemy, point):
        x, y = map(round, point)
        if enemy.concealed:
            return
        if enemy.stunned:
            self.words('✦', (x, y-44), 19, GOLD, True, 'center')
        elif enemy.reveal or enemy.windup:
            pygame.draw.arc(self.canvas, RED, (x-24, y-15, 48, 27), 0, math.tau, 4)
            self.words('!' if not enemy.throw_target else '»', (x, y-79), 21, RED, True, 'center')
        elif enemy.chasing and distance(enemy.position, self.run_state.position) <= 182:
            kind = enemy.kind if enemy.kind in KINDS else 'hunter'
            self.words(self.tr('infected.' + kind), (x, y-76), 13, KINDS[kind][-1], True, 'midbottom')

    def draw_rain(self, tick, *, heavy=False):
        self.overlay.fill((0, 0, 0, 0))
        for i in range(180 if heavy else 86):
            layer = i % 3
            x = (i * 377 - int(tick * (.06 + layer * .03))) % (SIZE.width+44)
            y = (i * 137 + int(tick * (.38 + layer * .20))) % (SIZE.height+36) - 22
            length = 8 + layer * 9
            pygame.draw.aaline(self.overlay, (188, 216, 213, 57 + layer * 42),
                               (x, y), (x - length * .15, y + length))
        self.canvas.blit(self.overlay, (0, 0))

    def weather_fx(self, weather, night, tick, intro=False):
        tint = {"cloud": 21, "rain": 32, "storm": 43}.get(weather, 0)
        if night or tint:
            self.shade((16, 29, 44, (119 if intro else 79 + tint//2) if night else tint))
        if weather in RAIN_WEATHER:
            self.draw_rain(tick, heavy=intro or weather == "storm")
        if weather == "fog":
            self.shade((126, 153, 164, 30 if night else 52))

    def draw_hud(self, mouse):
        state = self.run_state
        self.panel((20, 19, 290, 170), INK)
        if state.area in STORY_ROOMS:
            place = self.tr("location." + state.area)
        elif state.area != "campus":
            place = self.campus_name(state.area)
        else:
            place = self.tr("ui.setting_campus")
        if state.area in self.first_floors and state.area not in STORY_ROOMS:
            place = self.tr("ui.first_floor", place=place)
        phase = "outbreak" if state.outbreak else "blackout" if state.blackout else "clock"
        phase_color = RED if state.outbreak else GOLD if state.blackout else BLUE
        pygame.draw.rect(self.canvas, phase_color, (32,19,40,2))
        pygame.draw.circle(self.canvas, phase_color, (37,44), 3)
        self.fit_words(self.phase_text(), (48,44), 14, 153, phase_color, True, "midleft")
        self.interface.mono(self.canvas, state.clock, (288,46), 31, PAPER, "midright")
        self.fit_words(place, (35,70), 17, 250, PAPER, True, "midleft")
        pygame.draw.line(self.canvas,LINE,(33,89),(297,89))
        for y, key, value, color in ((104,"hunger",state.hunger,GOLD), (131,"thirst",state.thirst,BLUE),
                                     (158,"stamina",state.stamina,(171,207,154))):
            self.fit_words(self.tr("ui."+key), (35,y+5), 14, 84, MUTED, anchor="midleft")
            pygame.draw.rect(self.canvas,TRACK,(122,y,131,9))
            pixels = round(131*max(0,min(100,value))/100)
            fill = RED if value < 23 else color
            if pixels:
                pygame.draw.rect(self.canvas,fill,(122,y,pixels,9))
            for mark in (148,174,201,227):
                pygame.draw.line(self.canvas, INK, (mark,y), (mark,y+8))
            self.interface.mono(self.canvas,math.ceil(value),(288,y+5),14,PAPER,"midright")
        self.button_key((993, 19, 122, 40), "map_short", "map", mouse, keycap="M")
        self.button_key((1125, 19, 135, 40), "journal_short", "journal", mouse, keycap="Q")
        self.draw_minimap()
        if state.team:
            team_top = 218
            self.attack_blockers.append(pygame.Rect(993, team_top, 267, 73+27*len(state.team)))
            self.panel((993, team_top, 267, 73+27*len(state.team)), INK)
            self.words(self.tr("ui.team"), (1009, team_top+10), 13, MUTED, True)
            for i, key in enumerate(state.team):
                actor = state.actors[key]
                label = self.actor_name(key)
                if actor.status == "bitten":
                    label += f"  ·  {self.tr('ui.infected')} {math.ceil(actor.infection)}"
                elif key == state.cure_carrier:
                    label += f"  ·  {self.tr('ui.carrying_cure')}"
                elif actor.injury_until > state.elapsed:
                    label += "  ·  " + self.tr("ui.ally_injury")
                elif actor.area != state.area or distance(actor.position, state.position) > 110:
                    label += f"  ·  {self.tr('ui.companion_catching_up')}"
                color = RED if actor.status=="bitten" else PAPER
                pygame.draw.circle(self.canvas, color, (1013,team_top+44+27*i), 3)
                self.fit_words(label, (1025, team_top+44+27*i), 15, 223, color, anchor="midleft")
            self.button_key((1007,team_top+30+27*len(state.team),238,32), "companion_diversion",
                            "companion_diversion", mouse, keycap="F")
        top = 19
        if self.persistent_hint:
            top = self.hud_notice(self.persistent_hint, top, GOLD)
        if self.toast and pygame.time.get_ticks() < self.toast_until:
            self.hud_notice(self.toast, top, BLUE)
        effect_top = self.draw_weather_status()
        effects = [(key, math.ceil(until - state.elapsed)) for key, until in (
            ("injury", state.injury_until), ("stagger_status", state.stagger_until),
            ("infection_status", state.infection_until)) if until > state.elapsed]
        if state.exhausted:
            effects.append(("exhausted_status", 0))
        if state.cure_carrier == "player":
            effects.append(("carrying_cure", 0))
        for index, (key, seconds) in enumerate(effects):
            y = effect_top + index*28
            self.panel((20,y,290,25), INK, (135,72,63))
            pygame.draw.circle(self.canvas, RED, (35, y+12), 3)
            self.fit_words(self.tr("ui."+key, seconds=seconds), (44,y+12), 14, 246, PAPER, True, "midleft")
        left = (1280 - (len(GEAR)*112+17)) // 2
        self.attack_blockers.append(pygame.Rect(left, 616, len(GEAR)*112+17, 98))
        self.panel((left, 616, len(GEAR)*112+17, 98), INK)
        for i, item in enumerate(GEAR):
            rect = pygame.Rect(left+9+112*i, 624, 104, 60)
            self.hotbar.append(rect)
            select = i == state.selected
            self.panel(rect, (57,44,33) if select else (37,53,46) if rect.collidepoint(mouse) else PANEL,
                       GOLD if select else LINE)
            if select:
                pygame.draw.rect(self.canvas,GOLD,(rect.x+8,rect.y,rect.width-16,2))
            self.interface.keycap(self.canvas,str(i+1),(rect.x+5,rect.y+5,19,18),selected=select)
            color = PALETTE[i] if state.pack[item] else (111,135,147)
            self.gear_icon(item, (rect.centerx, rect.y+24), color)
            self.fit_words(self.tr("gear."+item), (rect.centerx,rect.bottom-5), 14, 92,
                           PAPER if state.pack[item] or select else MUTED, anchor="midbottom")
            amount = str(state.bat_uses if item == "bat" and state.pack[item] else state.pack[item])
            self.interface.mono(self.canvas,amount,(rect.right-8,rect.y+13),14,color,"midright")
        self.fit_words(self.tr("gear_tip." + GEAR[state.selected]), (640,699), 14, 510, PAPER, anchor="center")
        if state.area == "campus" and state.night:
            y = effect_top + len(effects)*28
            self.panel((20,y,290,30),INK)
            self.fit_words(self.tr("ui.night_map"), (34,y+15), 14,262, MUTED, anchor="midleft")
        self.attack_blockers.append(pygame.Rect(20, 19, 290, effect_top - 19 + len(effects)*28
                                                + (30 if state.area == "campus" and state.night else 0)))

    def draw_weather_status(self):
        state = self.run_state
        kind = state.weather
        remaining = math.ceil(state.weather_until - state.elapsed)
        forecast = state.elapsed >= state.storm_until and 0 < remaining <= 12
        height = 75 if forecast else 57
        self.panel((20,199,290,height), INK)
        self.fit_words(self.tr("weather."+kind), (34,213), 16, 258, GOLD, True, "midleft")
        self.fit_words(self.tr("weather_effect."+kind), (34,235), 14, 258, PAPER, anchor="midleft")
        if forecast:
            self.fit_words(self.tr("ui.weather_forecast", weather=self.tr("weather."+state.next_weather()),
                                   seconds=remaining), (34,255), 13, 258, BLUE, anchor="midleft")
        return 205 + height

    def draw_minimap(self):
        state = self.run_state
        self.attack_blockers.append(MINIMAP_PANEL)
        self.panel(MINIMAP_PANEL, INK)
        frame = MINIMAP_PANEL.inflate(-12, -12)
        area = state.area
        floor = self.first_floors.get(area)
        project = floor.point if floor else Vector2
        projected = project(state.position)
        objective = None
        if area == "campus":
            bounds = self.world_map_bounds
            colors = self.map_colors()
            cache_key = (area, colors)
            scale = CAMPUS_MINIMAP_SCALE
        else:
            room = self.rooms[area]
            base = floor.base if floor else room.surface
            bounds = base.get_rect()
            cache_key = area
            scale = INDOOR_MINIMAP_SCALE
            markers = [(project(room.entry), PAPER)]
            if area in self.slots.side_entries:
                gate = area + "/side"
                color = RED if self.gate_needs_power(gate) or gate in state.closed_gates else PAPER
                markers.append((project(self.slots.side_entries[area]), color))
            if area == state.goal_area and state.service_exit_open:
                markers.append((project(self.slots.service_entries[area]), BLUE))
            if area == state.goal_area and state.cure_plan:
                if state.cure_plan in WARD_PLANS and not state.ward_open:
                    objective = project(self.slots.quarantine_doors[area])
                else:
                    exits = {"exit": room.entry, "side_exit": self.slots.side_entries.get(area),
                             "service_escape": self.slots.service_entries[area]}
                    objective = project(exits[self.cure_exit()])
        if cache_key not in self.minimaps:
            size = round(bounds.width*scale), round(bounds.height*scale)
            self.minimaps[cache_key] = (campus_atlas(bounds, size, scale, colors) if area == "campus"
                                        else pygame.transform.smoothscale(base, size))
        atlas = self.minimaps[cache_key]
        view = pygame.Rect((0, 0), frame.size)
        view.center = round(projected.x*scale), round(projected.y*scale)
        region = view.clip(atlas.get_rect())
        origin = Vector2(frame.topleft) - view.topleft
        previous_clip = self.canvas.get_clip()
        self.canvas.set_clip(previous_clip.clip(frame))
        self.canvas.blit(atlas, origin + region.topleft, region)
        if area == "campus":
            markers = []
            for entrances, side in ((self.building_entrances, ""), (self.slots.side_exits, "/side")):
                for location, point in entrances.items():
                    if not frame.collidepoint(origin + Vector2(point)*scale):
                        continue
                    gate = location + side
                    blocked = location in state.locked or self.gate_needs_power(gate) or self.blocked_door(gate)
                    color = RED if blocked else MUTED if gate in state.closed_gates else PAPER
                    markers.append((Vector2(point), color))
            if self.quarantine.finale_available and state.service_verified:
                point = self.slots.service_exits[state.goal_area]
                markers.append((Vector2(point), BLUE if state.service_exit_open else MUTED))
        for section in self.closed_sections():
            rect = section.bounds
            corners = (rect.topleft, rect.topright, rect.bottomright, rect.bottomleft)
            outline = [origin + project(corner)*scale for corner in corners]
            pygame.draw.polygon(self.canvas, (29, 39, 41), outline)
            pygame.draw.polygon(self.canvas, LINE, outline, 1)
        for point, color in markers:
            center = origin + point*scale
            pygame.draw.circle(self.canvas, INK, center, 4)
            pygame.draw.circle(self.canvas, color, center, 2)
        if area == "campus":
            self.draw_campus_map_windows(lambda point: origin + Vector2(point)*scale)
        elif area in self.slots.room_window_walls:
            wall = Vector2(self.slots.room_window_walls[area])
            inner = project(self.slots.window_entries[area]) - project(wall)
            tangent = project(wall + self.slots.room_window_axes[area]) - project(wall)
            inward = tangent.rotate(90).normalize()
            if inward.dot(inner) < 0:
                inward = -inward
            self.map_wall_window(origin + project(wall)*scale, state.windows.get(area, "closed"), inward)
        if objective is not None:
            self.draw_minimap_target(frame, origin + objective*scale)
        point = Vector2(frame.center)
        direction = Vector2(FACING[state.facing])
        if floor:
            direction = (floor.point(Vector2(state.position) + direction) - projected).normalize()
        pygame.draw.circle(self.canvas, INK, point, 7)
        pygame.draw.polygon(self.canvas, GOLD, (point+direction*7, point+direction.rotate(132)*5,
                                                point+direction.rotate(-132)*5))
        self.canvas.set_clip(previous_clip)

    def draw_minimap_target(self, frame, target):
        margin = frame.inflate(-16, -16)
        if margin.collidepoint(target):
            pygame.draw.circle(self.canvas, INK, target, 5)
            pygame.draw.circle(self.canvas, GOLD, target, 3)
            return
        center = Vector2(frame.center)
        delta = target - center
        edge = max(abs(delta.x)/(margin.width / 2), abs(delta.y)/(margin.height / 2))
        tip = center + delta / edge
        backwards = -delta.normalize()
        triangle = (tip, tip + backwards.rotate(28)*9, tip + backwards.rotate(-28)*9)
        pygame.draw.polygon(self.canvas, INK, triangle)
        pygame.draw.polygon(self.canvas, GOLD, triangle, 1)

    def medical_icon(self, point, color):
        x, y = point
        pygame.draw.rect(self.canvas, INK, (x-11,y-8,22,16), border_radius=3)
        pygame.draw.rect(self.canvas, color, (x-11,y-8,22,16), 2, border_radius=3)
        pygame.draw.line(self.canvas, color, (x-4,y), (x+4,y), 2)
        pygame.draw.line(self.canvas, color, (x,y-4), (x,y+4), 2)

    def map_window_icon(self, point, status):
        x, y = map(round, point)
        color = BLUE if status == "broken" else PAPER
        pygame.draw.rect(self.canvas, INK, (x-5, y-4, 11, 9), border_radius=2)
        pygame.draw.rect(self.canvas, color, (x-3, y-2, 7, 5), 1)
        if status == "closed":
            pygame.draw.line(self.canvas, color, (x, y-1), (x, y+1))
        elif status == "broken":
            pygame.draw.line(self.canvas, color, (x-2, y+1), (x+2, y-1))

    def map_wall_window(self, wall, status, inward, footprint=None):
        center = wall + Vector2(inward)*8
        if footprint is not None:
            badge = pygame.Rect(0, 0, 11, 9)
            badge.center = tuple(map(round, center))
            badge.clamp_ip(footprint)
            center = Vector2(badge.center)
        pygame.draw.line(self.canvas, INK, wall, center)
        self.map_window_icon(center, status)

    def draw_campus_map_windows(self, project):
        state = self.run_state
        clip = self.canvas.get_clip()
        for key, wall in self.slots.window_walls.items():
            point = project(wall)
            if not clip.inflate(20, 20).collidepoint(point):
                continue
            building = pygame.Rect(CAMPUS_BUILDINGS[key]["rect"].pixels())
            top_left, bottom_right = project(building.topleft), project(building.bottomright)
            footprint = pygame.Rect(top_left, bottom_right - top_left)
            if footprint.width >= 11 and footprint.height >= 9:
                self.map_wall_window(point, state.windows.get(key, "closed"), (0, -1), footprint)

    def service_door_icon(self, point, opened):
        x, y = map(round, point)
        color = BLUE if opened else PAPER
        pygame.draw.rect(self.canvas, INK, (x-7, y-14, 15, 19), border_radius=2)
        pygame.draw.rect(self.canvas, color, (x-5, y-12, 11, 15), 1)
        pygame.draw.circle(self.canvas, color, (x+2, y-4), 1)

    def hud_notice(self, text, y, color):
        lines = self.fonts.wrapped(text, 16, 526)
        height = max(40, 20*len(lines)+15)
        self.attack_blockers.append(pygame.Rect(354, y, 572, height))
        self.panel((354, y, 572, height), INK)
        pygame.draw.rect(self.canvas,color,(355,y+8,2,height-16))
        for i,line in enumerate(lines):
            self.words(line,(372,y+10+20*i),16,PAPER)
        return y+height+7

    def gear_icon(self, item, center, color):
        x,y = center
        if item == "water":
            pygame.draw.rect(self.canvas,color,(x-6,y-8,12,19),border_radius=4)
            pygame.draw.rect(self.canvas,color,(x-3,y-12,6,5),border_radius=2)
            pygame.draw.line(self.canvas,INK,(x-3,y+2),(x+3,y+2),2)
        elif item == "bat":
            pygame.draw.line(self.canvas,color,(x-8,y+8),(x+4,y-3),4)
            pygame.draw.line(self.canvas,color,(x-1,y+1),(x+8,y-7),8)
        elif item == "knife":
            pygame.draw.polygon(self.canvas, color, ((x-4,y+3),(x+4,y-10),(x+10,y-11),(x+7,y-2)))
            pygame.draw.line(self.canvas, color, (x-9,y+10),(x-3,y+3),4)
        elif item == "bandage":
            self.medical_icon(center, color)
        elif item == "bike":
            for move_x in (-10,10):
                pygame.draw.circle(self.canvas,color,(x+move_x,y+4),6,2)
            pygame.draw.lines(self.canvas,color,True,[(x-10,y+4),(x-4,y-5),(x+3,y+4),(x+10,y+4),(x+6,y-7)],2)
        elif item == 'key':
            pygame.draw.circle(self.canvas, color, (x-6,y-3), 5, 3)
            pygame.draw.line(self.canvas, color, (x-2,y), (x+8,y+8), 3)
            pygame.draw.line(self.canvas, color, (x+4,y+4), (x+9,y), 2)
        else:
            pygame.draw.ellipse(self.canvas,color,(x-12,y-7,24,15))
            pygame.draw.line(self.canvas,INK,(x-7,y+2),(x+7,y+2),2)

    def draw_pause(self, mouse):
        self.shade()
        self.frame((424, 132, 432, 465), self.tr("ui.pause"))
        for i,(label,action,glyph) in enumerate((("resume_game","play","start"),("settings","settings","settings"),
                                                   ("save_title","title","resume"),("quit","quit","quit"))):
            self.button_key((466,225+i*73,348,55),label,action,mouse,accent=i==0,glyph=glyph)
        self.button_key((466,514,348,37),"tutorial","tutorial",mouse)
        self.fit_words(self.tr("ui.controls"),(640,575),14,340,MUTED,anchor="center")

    def draw_settings(self, mouse):
        self.draw_menu_backdrop(pygame.time.get_ticks())
        self.shade((9,16,23,133))
        self.frame((310, 111, 660, 488), self.tr("ui.settings"))
        rows = (
            ("setting_language", "繁體中文" if self.localizer.language=="zh_TW" else "English", "language"),
            ("setting_display", self.tr("ui.setting_full" if self.fullscreen else "ui.setting_window"), "screen"),
            ("setting_audio", self.tr("ui.state_on" if self.profile.sound else "ui.state_off"), "sound"),
            ("setting_scares", self.tr("ui.state_on" if self.profile.scares else "ui.state_off"), "scares"),
        )
        for i,(label,value,action) in enumerate(rows):
            y = 194+i*77
            self.panel((338,y,604,64),PANEL)
            self.fit_words(self.tr("ui."+label),(358,y+31),18,221,PAPER,True,"midleft")
            self.button((626,y+9,295,46),value,action,mouse,keycap="F11" if action=="screen" else None)
        self.button_key((626, 522, 295, 47), "back", "settings_back", mouse, accent=True)

    def draw_card(self, mouse):
        if self.card_event:
            self.draw_encounter(mouse)
            return
        self.shade((10, 17, 23, 148))
        title, text = self.card
        self.frame((230, 175, 820, 488), self.tr(title), accent=BLUE)
        content = self.tr(text, **self.card_values)
        text_size = 21 if len(self.fonts.wrapped(content, 21, 732)) <= 4 else 18
        y = self.lines(content, (273,263), text_size, 738)
        speaker = "  ·  ".join(part for part in (self.card_speaker,self.card_quote) if part)
        if speaker:
            y = min(y+9,386)
            pygame.draw.rect(self.canvas, BLUE, (274,y+3,2,18))
            self.fit_words(speaker,(285,y+12),16,718,MUTED,False,"midleft")
        count = len(self.options)
        columns = 1 if count <= 3 else 2
        choice_width = 732 if columns==1 else 359
        for i, action in enumerate(self.options):
            key = action.split("/")[0]
            if key == "station":
                station = self.stations[self.run_state.area][action.split("/",1)[1]]
                label = self.tr(station.text("action"))
            else:
                label = self.encounters.option_label(action) if action.startswith("event_") else self.tr("choice."+key)
            self.button((274+i%columns*373, 426+i//columns*55, choice_width, 46),
                        label, "choice/"+action, mouse, keycap=str(i+1))
        self.button_key((784, 607, 222, 38), "close","play", mouse, accent=not self.options)

    def draw_field_header(self, screen):
        state = self.run_state
        self.panel((0,0,1280,68), (16,25,24), LINE, radius=0)
        self.interface.mono(self.canvas,state.clock,(39,33),31,PAPER,"midleft")
        self.fit_words(self.tr("ui."+screen),(145,33),21,325,PAPER,True,"midleft")
        phase = "outbreak" if state.outbreak else "blackout" if state.blackout else "power"
        phase_color = RED if state.outbreak else GOLD if state.blackout else (165,206,183)
        status = self.phase_text() if state.outbreak else self.tr("ui.status_"+phase)
        self.fit_words(status,(845,33),15,245,phase_color,anchor="midright")
        for x, key, value, color in ((885,"hunger",state.hunger,GOLD),
                                     (1064,"thirst",state.thirst,BLUE)):
            self.fit_words(self.tr("ui."+key),(x,33),14,80,MUTED,anchor="midleft")
            pygame.draw.rect(self.canvas,TRACK,(x+82,30,83,6),border_radius=2)
            fill = round(83 * max(0,min(100,value)) / 100)
            if fill:
                pygame.draw.rect(self.canvas,RED if value < 23 else color,
                                 (x+82,30,fill,6),border_radius=2)

    def draw_encounter(self, mouse):
        state = self.run_state
        art_rect = pygame.Rect(55, 116, 432, 500)
        if state.area == "campus" and self.interface.encounter_art is not None:
            art = self.interface.encounter_art
        else:
            crop = pygame.Rect(0,0,484,560)
            floor = self.first_floors.get(state.area)
            crop.center = floor.point(state.position) if floor else state.position if state.area != "campus" else SIZE.center
            crop.clamp_ip(SIZE)
            art = pygame.transform.smoothscale(self.canvas.subsurface(crop),art_rect.size)
        self.shade((9,17,16,207))
        self.draw_field_header("encounter_screen")
        self.panel((36, 96, 1208, 558), PANEL, LINE, radius=6)
        self.canvas.blit(art,art_rect)
        self.canvas.blit(self.interface.encounter_shade,art_rect)
        place = self.tr("ui.setting_campus") if state.area == "campus" else self.campus_name(state.area)
        pygame.draw.rect(self.canvas,RED,(73,542,2,50))
        self.fit_words(place,(88,546),15,369,GOLD,True)
        if self.card_speaker:
            self.interface.heading(self.canvas,self.card_speaker,(88,569),27,369,self.localizer.language)
        title, text = self.card
        self.words(self.tr("ui.event_choices" if self.options else "ui.event_outcome"),(517,130),15,GOLD,True)
        self.interface.heading(self.canvas,self.tr(title),(517,159),41,686,self.localizer.language)
        content = self.tr(text, **self.card_values)
        size = 20
        while size > 14 and len(self.fonts.wrapped(content,size,676)) * (size+8) > 193:
            size -= 1
        body_bottom = self.lines(content,(519,223),size,676,PAPER)
        choice_top = min(426,max(315,body_bottom+21))
        columns = 2 if len(self.options) > 3 else 1
        for i, action in enumerate(self.options):
            width = 676 if columns == 1 else 332
            x = 518 + (i % columns) * 344
            y = choice_top + (i // columns) * 52
            label = self.encounters.option_label(action)
            self.button((x,y,width,45),label,"choice/"+action,mouse,keycap=str(i+1))
        if not self.options:
            label = "map_show_event_route" if self.card_waypoint else "map_short"
            self.button_key((518,575,246,42),label,"event_map",mouse,keycap="M")
        self.button_key((980,591,214,42),"close","play",mouse,accent=not self.options)

    def draw_journal(self, mouse):
        self.shade()
        self.frame((114, 65, 1052, 590), self.tr("ui.journal_title"))
        state = self.run_state
        self.panel((140,151,470,423),PANEL)
        self.panel((632,151,506,423),PANEL)
        self.words(self.tr("ui.quest_story"),(160,171),22,GOLD,True)
        if state.outbreak:
            completed = set(state.route).intersection(state.observations)
            self.fit_words(self.tr("ui.quest_count",done=len(completed),total=len(state.route)),
                           (585,188),13,154,MUTED,anchor="midright")
            current = state.goal
            revealed = [(step, place) for step, place in state.route.items()
                        if step in completed or step == current]
            for i, (step, place) in enumerate(revealed):
                y = 208+i*42
                active = step not in completed
                status = "quest_current" if active else "quest_done"
                color = GOLD if active else BLUE
                if active:
                    self.panel((152,y,445,38),INK,GOLD,radius=5)
                self.interface.mono(self.canvas,f"{i+1:02}",(163,y+12),13,color,"midleft")
                self.fit_words(self.tr("fixture."+step),(196,y+12),15,299,color,active,"midleft")
                self.fit_words(self.tr("ui."+status),(585,y+12),13,87,color,anchor="midright")
                self.fit_words(self.campus_name(place),(196,y+28),12,328,MUTED,anchor="midleft")
        else:
            self.lines(self.tr("ui.quest_before_outbreak"),(160,218),18,417,MUTED)

        self.words(self.tr("ui.journal_goal"),(652,172),20,GOLD,True)
        objective_end = self.lines(self.route_hint(),(652,207),17,454,PAPER)
        y = max(302, objective_end + 18)
        pygame.draw.line(self.canvas,LINE,(652,y),(1117,y))
        self.words(self.tr("ui.quest_events"),(652,y+14),20,BLUE,True)
        progress = state.event_progress
        side_point, side_task = self.quarantine.waypoint()
        waypoint = (self.encounters.waypoint() or side_point) if state.outbreak else None
        if waypoint:
            mission = progress.get("mission")
            if progress.get("parcel_drop"):
                task = "fixture.task_parcel_pickup"
            elif mission:
                task = "fixture.task_" + mission["kind"]
            elif waypoint == side_point:
                task = side_task
            else:
                task = "ui.map_waypoint"
            self.fit_words(self.tr(task),(652,y+48),18,450,PAPER,True)
            detail_end = self.lines(self.map_waypoint_description(waypoint),(652,y+77),15,450,MUTED)
            if mission and mission["until"] is not None:
                seconds = max(0, math.ceil(mission["until"] - state.elapsed))
                self.fit_words(self.tr("ui.quest_timer",seconds=seconds),(652,detail_end+4),15,445,GOLD,True)
        else:
            self.lines(self.tr("ui.quest_no_event"),(652,y+52),17,450,MUTED)
        self.button_key((140,592,215,42),"journal_clues","clue_log",mouse)
        self.button_key((372,592,215,42),"event_log","event_log",mouse)
        self.button_key((604,592,225,42),"map_short","journal_map",mouse,keycap="M")
        self.button_key((914,592,224,42),"back","play",mouse,accent=True)

    def draw_clue_log(self, mouse):
        self.shade()
        self.frame((213,76,854,567),self.tr("ui.journal_clues"),accent=BLUE)
        keys = [key for key in self.run_state.observations if key in OBSERVATIONS]
        if keys:
            entries = [(self.tr("clue."+key+".title"),self.tr("clue."+key+".text")) for key in keys[-4:]]
            y = 170
            for title,text in entries:
                self.fit_words(title,(254,y),19,760,PAPER,True)
                y = self.lines(text,(254,y+28),17,760,MUTED)+13
        else:
            self.lines(self.tr("ui.empty_journal"),(254,180),18,760,MUTED)
        self.button_key((808,574,215,38),"back","journal",mouse,accent=True)

    def draw_event_log(self, mouse):
        self.shade()
        self.frame((213, 76, 854, 567), self.tr("ui.event_log"), accent=BLUE)
        encounters = self.run_state.encounters.values()
        history = sorted((event for event in encounters if event.clock), key=lambda event: event.clock, reverse=True) if self.run_state.outbreak else []
        page_count = max(1, math.ceil(len(history) / 5))
        self.event_page = max(0, min(self.event_page, page_count - 1))
        if not history:
            self.lines(self.tr("exp.log_empty"), (254, 182), 20, 760, MUTED)
        page = history[self.event_page*5:self.event_page*5+5]
        for i, event in enumerate(page):
            y = 174 + i*76
            h, m = divmod(event.clock % 1440, 60)
            self.interface.mono(self.canvas,f"{h:02d}:{m:02d}",(254,y+11),17,BLUE,"midleft")
            name = self.tr(self.encounters.title(event)) + "  ·  " + event.name(self.localizer.language)
            self.fit_words(name, (323,y),19,701,PAPER,True)
            desc = self.encounters.result_key(event) if event.outcome else "exp.log_" + event.status
            self.lines(self.tr(desc), (323,y+27), 15, 690, MUTED)
            if i < len(page)-1:
                pygame.draw.line(self.canvas,LINE,(253,y+65),(1026,y+65))
        self.button_key((254, 574, 120, 38), "map_previous", "event_previous", mouse, enabled=self.event_page > 0)
        self.words(f"{self.event_page+1} / {page_count}", (418, 594), 15, MUTED, False, "center")
        self.button_key((463, 574, 120, 38), "map_next", "event_next", mouse, enabled=self.event_page+1 < page_count)
        self.button_key((808, 574, 215, 38), "back", "journal", mouse, accent=True)

    def open_map(self, return_to="play", focus=None):
        if return_to == "play" and self.persistent_hint:
            self.persistent_hint = self.toast = ""
            self.toast_until = 0
        self.map_return = return_to
        waypoint = self.map_waypoint()
        points = [self.map_player_point()]
        if waypoint:
            points.append(self.campus_waypoint(waypoint))
        if (goal := self.map_goal_point()) is not None:
            points.append(goal)
        if any(not MAP_FOCUS.collidepoint(point) for point in points):
            self.map_zoom = False
            self.map_page = 0
        if return_to == "card":
            self.map_selected = focus or (waypoint[0] if waypoint and waypoint[0] != "campus" else None)
            if self.map_selected:
                _, bounds, _, _ = self.map_layer()
                visible_keys = [key for key, point in self.map_points.items() if bounds.collidepoint(point)]
                if self.map_selected in visible_keys:
                    self.map_page = visible_keys.index(self.map_selected) // MAP_PAGE_SIZE
        self.scene = "map"

    def map_player_point(self):
        state = self.run_state
        return state.position if state.area == "campus" else self.slots.doors[state.area]

    def map_waypoint(self):
        if not self.run_state.outbreak:
            return None
        return (self.card_waypoint if self.map_return == "card"
                else self.encounters.waypoint() or self.quarantine.waypoint()[0])

    def map_goal_point(self):
        state = self.run_state
        if state.outbreak and not state.ending:
            return self.slots.outdoor_clues.get(state.goal_area, self.map_points.get(state.goal_area))
        return None

    def campus_waypoint(self, waypoint):
        area, point = waypoint
        return point if area == "campus" else self.slots.doors[area]

    def map_waypoint_description(self, waypoint):
        area, point = waypoint
        if area == "campus":
            nearby = min(self.map_points, key=lambda key: distance(self.map_points[key], point))
            return self.tr("ui.map_event_near", place=self.campus_name(nearby))
        key = "map_event_here" if area == self.run_state.area else "map_event_inside"
        return self.tr("ui."+key, place=self.campus_name(area))

    def map_colors(self):
        state = self.run_state
        return FIELD_MAP if state and (state.blackout or state.outbreak) else DIRECTORY

    def map_layer(self):
        bounds = MAP_FOCUS if self.map_zoom else self.world_map_bounds
        scale = min((MAP_SHEET.width - 8) / bounds.width, (MAP_SHEET.height - 24) / bounds.height)
        size = round(bounds.width * scale), round(bounds.height * scale)
        rect = pygame.Rect((0,0), size)
        rect.center = MAP_SHEET.center
        colors = self.map_colors()
        cache_key = (self.map_zoom, colors)
        if cache_key not in self.maps:
            self.maps[cache_key] = campus_atlas(bounds, size, scale, colors)
        return self.maps[cache_key], bounds, rect, scale

    def map_pin_positions(self, bounds, rect, scale):
        return {
            key: (Vector2(point) - bounds.topleft) * scale + rect.topleft
            for key, point in self.map_points.items()
            if bounds.collidepoint(point)
        }

    @staticmethod
    def map_pin_at(mouse, pins):
        nearest = min(pins, key=lambda key: pins[key].distance_squared_to(mouse), default=None)
        return nearest if nearest is not None and pins[nearest].distance_squared_to(mouse) <= 9**2 else None

    def map_marker_at(self, mouse, pins, bounds, rect, scale):
        pin = self.map_pin_at(mouse, pins)
        if pin is not None or not rect.collidepoint(mouse):
            return pin
        point = (Vector2(mouse) - rect.topleft) / scale + bounds.topleft
        return next((key for key, building in CAMPUS_BUILDINGS.items()
                     if key in pins and pygame.Rect(building["rect"].pixels()).collidepoint(point)), None)

    def change_map_page(self, delta):
        _, bounds, _, _ = self.map_layer()
        count = sum(bounds.collidepoint(point) for point in self.map_points.values())
        last_page = max(0, (count - 1) // MAP_PAGE_SIZE)
        self.map_page = max(0, min(self.map_page + delta, last_page))

    def pick_map_marker(self, mouse):
        _, bounds, rect, scale = self.map_layer()
        pins = self.map_pin_positions(bounds, rect, scale)
        key = self.map_marker_at(mouse, pins, bounds, rect, scale)
        if key is not None:
            self.map_selected = key
            self.map_page = list(pins).index(key) // MAP_PAGE_SIZE

    def draw_map(self, mouse):
        self.shade((9,17,16,222))
        self.draw_field_header("map_short")
        state = self.run_state
        waypoint = self.map_waypoint()
        colors = self.map_colors()
        image, bounds, map_rect, scale = self.map_layer()
        pygame.draw.rect(self.canvas,colors.paper,MAP_SHEET,border_radius=4)
        self.canvas.blit(image, map_rect)
        pygame.draw.rect(self.canvas,colors.curb,MAP_SHEET,1,border_radius=4)
        self.draw_atlas_labels(bounds,map_rect,scale,colors)
        pins = self.map_pin_positions(bounds, map_rect, scale)
        page_count = max(1, math.ceil(len(pins) / MAP_PAGE_SIZE))
        self.map_page = min(self.map_page, page_count - 1)
        start = self.map_page * MAP_PAGE_SIZE
        page = list(pins)[start:start + MAP_PAGE_SIZE]
        rows = {key: pygame.Rect(904, 166 + 31*i, 322, 27) for i, key in enumerate(page)}
        hovered_row = next((key for key, row in rows.items() if row.collidepoint(mouse)), None)
        highlighted = hovered_row or self.map_marker_at(mouse,pins,bounds,map_rect,scale) or self.map_selected

        def project(point):
            return (Vector2(point) - bounds.topleft) * scale + map_rect.topleft

        if self.map_zoom:
            previous_clip = self.canvas.get_clip()
            self.canvas.set_clip(previous_clip.clip(map_rect))
            self.draw_campus_map_windows(project)
            self.canvas.set_clip(previous_clip)

        for key, pin in pins.items():
            if state.outbreak and key in state.locked:
                pygame.draw.circle(self.canvas,colors.paper,pin,9)
                pygame.draw.circle(self.canvas,colors.alert,pin,9,1)
                icon(self.canvas,"lock",pin,colors.alert,14)
            else:
                pygame.draw.circle(self.canvas,colors.paper,pin,4)
                pygame.draw.circle(self.canvas,colors.ink,pin,2 if key in rows else 1)
        if state.outbreak:
            for actor in state.actors.values():
                gate = actor.guard_door
                if not gate:
                    continue
                area, _, side = gate.partition("/")
                point = (self.slots.side_exits if side else self.slots.doors).get(area)
                if point is None or not bounds.collidepoint(point):
                    continue
                if self.blocked_door(gate):
                    mark = project(point)
                    pygame.draw.circle(self.canvas,INK,mark,10)
                    icon(self.canvas,"gate_blocked",mark,RED,18)
                elif state.infection_phase == 1 and actor.status == "dormant":
                    mark = project(point) + (9, 5)
                    pygame.draw.circle(self.canvas,INK,mark,8)
                    icon(self.canvas,"gate_watch",mark,GOLD,15)
        for point, time in self.map_sightings.values():
            if state.outbreak and state.elapsed - time <= SIGHTING_SECONDS and bounds.collidepoint(point):
                mark = project(point)
                pygame.draw.circle(self.canvas,colors.paper,mark,9)
                icon(self.canvas,"sighting",mark,colors.alert,17)
        if state.outbreak and highlighted in self.slots.side_exits:
            point = self.slots.side_exits[highlighted]
            if bounds.collidepoint(point):
                mark = project(point)
                pygame.draw.circle(self.canvas,colors.paper,mark,9)
                icon(self.canvas,"side",mark,colors.route,16)
        goal = None
        goal_point = self.map_goal_point()
        if goal_point is not None and bounds.collidepoint(goal_point):
            goal = project(goal_point)
            pygame.draw.circle(self.canvas,colors.paper,goal,9)
            icon(self.canvas,"goal",goal,colors.alert,24)
        player_point = self.map_player_point()
        player = project(player_point)
        if bounds.collidepoint(player_point):
            pygame.draw.circle(self.canvas,INK,player,10)
            icon(self.canvas,"player",player,PAPER,23)
        if waypoint:
            point = self.campus_waypoint(waypoint)
            if bounds.collidepoint(point):
                pin = project(point)
                marker = pin
                if pin.distance_squared_to(player) < 20**2 or (
                        goal is not None and pin.distance_squared_to(goal) < 20**2):
                    marker = pin + (-22 if pin.x > map_rect.centerx else 22,
                                    20 if pin.y < map_rect.centery else -20)
                    pygame.draw.line(self.canvas,colors.route,pin,marker,2)
                pygame.draw.circle(self.canvas,INK,marker,10)
                icon(self.canvas,"waypoint",marker,BLUE,24)
        if highlighted in pins:
            pin = pins[highlighted]
            pygame.draw.circle(self.canvas,colors.ink,pin,11,2)
            name = self.campus_name(highlighted)
            if state.outbreak and highlighted in state.locked:
                name = self.tr("fixture.locked_door",place=name)
            width = self.fonts.get(16, True).size(name)[0] + 22
            tag = pygame.Rect(0, 0, width, 27)
            tag.midbottom = (round(pin.x), round(pin.y)-12)
            tag.clamp_ip(MAP_SHEET.inflate(-8,-8))
            self.panel(tag, INK, GOLD, radius=6)
            self.words(name, tag.center, 16, PAPER, True, "center")
        self.panel((889,91,355,564),PANEL,LINE,radius=6)
        phase = "map_after" if state.outbreak else "map_blackout" if state.blackout else "map_before"
        self.fit_words(self.tr("ui."+phase),
                       (905,114),14,315,RED if colors is FIELD_MAP else (165,206,183),True,"midleft")
        self.interface.heading(self.canvas,self.tr("ui.landmarks"),(904,126),27,322,self.localizer.language)
        for key, row in rows.items():
            self.button(row, self.campus_name(key), "map_pin/" + key, mouse, accent=key == highlighted)
        self.button_key((904, 423, 98, 32), "map_previous", "map_previous", mouse, enabled=self.map_page > 0)
        self.words(f"{self.map_page + 1} / {page_count}", (1065, 439), 15, MUTED, False, "center")
        self.button_key((1128, 423, 98, 32), "map_next", "map_next", mouse, enabled=self.map_page + 1 < page_count)
        pygame.draw.line(self.canvas,LINE,(905,468),(1225,468))
        if waypoint:
            self.words(self.tr("ui.map_waypoint"),(905,481),15,BLUE,True)
            self.lines(self.map_waypoint_description(waypoint),(905,508),16,315,PAPER)
        elif state.outbreak and self.map_return == "card":
            self.lines(self.tr("ui.map_event_no_route"),(905,481),15,315,MUTED)
        elif state.outbreak:
            self.lines(self.route_hint(), (905, 481), 15, 315, PAPER)
        else:
            self.lines(self.tr("ui.map_hint"),(905,481),15,315,MUTED)
        if highlighted in pins and (not waypoint or highlighted != waypoint[0]):
            self.fit_words(self.campus_name(highlighted),(905,571),16,315,GOLD,True,"midleft")
        self.button_key((904, 597, 152, 39), "full_map" if self.map_zoom else "route_map", "zoom", mouse)
        self.button_key((1066, 597, 160, 39), "back", "map_back", mouse, accent=True,keycap="M")
        self.draw_map_legend()

    def draw_atlas_labels(self, bounds, rect, scale, colors):
        title = "ui.map_field" if colors is FIELD_MAP else "ui.map_directory"
        pygame.draw.rect(self.canvas,colors.paper,(49,106,209,67),border_radius=3)
        self.words(self.tr("ui.campus_main"),(56,110),13,colors.ink,True)
        self.interface.heading(self.canvas,self.tr(title),(55,131),29,199,self.localizer.language,colors.ink)
        self.interface.mono(self.canvas,"N",(845,110),13,colors.ink,"center")
        pygame.draw.polygon(self.canvas,colors.ink,((845,121),(835,149),(845,144),(855,149)))
        pygame.draw.polygon(self.canvas,colors.paper,((845,127),(845,141),(839,144)))
        lake = next(water for water in WATERS if water["id"] == "success_lake_water")
        shore = [Vector2(point) * TILE for point in lake["points"]]
        center = sum(shore,Vector2()) / len(shore)
        occupied = [pygame.Rect(49,106,209,67), pygame.Rect(822,98,49,55)]
        for label, point, offset in ((self.localizer.t("zone.success_lake"),center,(9,0)),
                                     (self.campus_name("lawn"),self.slots.lawn,(0,-13)),
                                     (self.campus_name("gate"),self.slots.start,(-3,-16))):
            if bounds.collidepoint(point):
                position = (Vector2(point)-bounds.topleft)*scale + rect.topleft + offset
                occupied.append(self.fit_words(label,position,14,139,colors.ink,True,"center").inflate(8,4))
        for key in MAP_LANDMARKS:
            footprint = pygame.Rect(CAMPUS_BUILDINGS[key]["rect"].pixels())
            name = self.campus_name(key)
            label = pygame.Rect((0,0),self.fonts.get(13,True).size(name))
            top = (Vector2(footprint.midtop) - bounds.topleft) * scale + rect.topleft
            bottom = top + (0, footprint.height * scale)
            candidates = ((top+(0,-3),"midbottom"), (bottom+(0,12),"midtop"),
                          (top+(14,-7),"midbottom"), (top+(-14,-7),"midbottom"))
            for position, anchor in candidates:
                setattr(label,anchor,position)
                if rect.contains(label) and label.collidelist(occupied) < 0:
                    pygame.draw.rect(self.canvas,colors.paper,label.inflate(4,1),border_radius=2)
                    self.words(name,label.topleft,13,colors.ink,True)
                    occupied.append(label.inflate(8,4))
                    break

    def draw_map_legend(self):
        self.panel((36,670,1208,35),PANEL)
        keys = [("player","map_you",PAPER)]
        if self.run_state.outbreak:
            keys += [("goal","map_goal",GOLD),("waypoint","map_waypoint",BLUE),("lock","map_locked",RED),
                     ("side","map_side",BLUE),("sighting","map_seen",RED)]
            if self.run_state.infection_phase == 1:
                keys.append(("gate_watch","map_gate_watch",GOLD))
            else:
                keys.append(("gate_blocked","map_gate_blocked",RED))
        else:
            keys += [("campus","map_landmark",GOLD)]
        if self.map_zoom:
            keys.append(("window", "map_window", PAPER))
        spacing = 1180 // len(keys)
        for i,(glyph,label,color) in enumerate(keys):
            x = 55+i*spacing
            if glyph == "window":
                self.map_window_icon((x,687), "closed")
            else:
                icon(self.canvas,glyph,(x,687),color,18)
            self.fit_words(self.tr("ui."+label),(x+15,687),14,spacing-31,MUTED,anchor="midleft")

    def draw_final(self, mouse):
        state = self.run_state
        evacuated = state.ending is not None and state.ending not in (ENDING, BREACH_ENDING, "ward_lost")
        ending_key = "ending." + state.ending if state.ending and state.ending != ENDING else "ending"
        if state.ending == EVACUATION_ENDING and state.cure_plan == "rescue":
            ending_key = "ending.rescue_lost"
        if state.ending and self.end_time < 5.5:
            if state.cure_plan in WARD_PLANS:
                self.draw_ward_epilogue()
                self.panel((230, 617, 820, 66), INK)
                line = ending_key + (".echo" if self.end_time >= 2.8 else ".arrival")
                self.fit_words(self.tr(line), (640, 650), 21, 775, GOLD, True, "center")
                return
            tint = min(247, round(75 + self.end_time * 32))
            self.shade((11, 24, 29, tint) if evacuated else (16, 13, 19, tint))
            x, y = self.rooms[state.area].entry
            door = pygame.Rect(x-32, y-34, 65, 50)
            if evacuated:
                opening = min(door.width - 4, round(self.end_time * 20))
                pygame.draw.rect(self.canvas, GOLD, door, border_radius=3)
                pygame.draw.rect(self.canvas, INK, door.inflate(-opening, -4).move(-opening//2, 0))
            else:
                pygame.draw.rect(self.canvas, (56, 50, 51), door, border_radius=3)
                for line in range(door.x+7, door.right, 8):
                    pygame.draw.line(self.canvas, (91, 77, 80), (line,door.top+3), (line,door.bottom-3), 2)
            self.panel((285, 626, 710, 57), INK)
            hint = ending_key + (".echo" if self.end_time >= 2.8 else ".arrival")
            self.words(self.tr(hint), (640,655), 19, GOLD, True, "center")
            return
        self.shade()
        if state.ending:
            title, description = ending_key + ".title", ending_key + ".text"
        else:
            title, description = "death.title", "death."+state.death
        self.frame((282, 143, 716, 449), self.tr(title), accent=BLUE if evacuated else RED, title_size=34)
        name = self.profile.name or self.tr("ui.default_name")
        y = self.lines(self.tr(description, name=name), (329,252), 21, 615)
        if state.ending:
            team = [key for key in state.team if state.actors[key].status == "joined"]
            if state.cure_plan in WARD_PLANS and state.ward_rescued:
                joiner = "、" if self.localizer.language == "zh_TW" else ", "
                people = joiner.join(self.actor_name(key) for key in state.ward_rescued)
                self.lines(self.tr("ending.ward_names", people=people), (331,y+14), 17, 615, MUTED)
            elif state.guard_state == "left" and state.guard_companion:
                self.lines(self.tr("ending.guard_left", person=self.actor_name(state.guard_companion)),
                           (331,y+14), 17, 615, MUTED)
            elif state.cure_protected_route and state.ending == STOCK_ENDING:
                self.lines(self.tr(ending_key+".immune"), (331,y+14), 17, 615, MUTED)
            elif state.cure_protected_route and state.ending == COMPANION_ENDING and state.cured_companion:
                self.lines(self.tr(ending_key+".immune", person=self.actor_name(state.cured_companion)),
                           (331,y+14), 17, 615, MUTED)
            elif state.ending == STOCK_ENDING and state.cured_companion in team:
                self.lines(self.tr(ending_key+".rescued", person=self.actor_name(state.cured_companion)),
                           (331,y+14), 17, 615, MUTED)
            elif (state.ending == EVACUATION_ENDING and state.cure_plan == "sample"
                  and state.cure_recipient and state.cure_recipient not in team):
                person = self.actor_name(state.cure_recipient)
                self.lines(self.tr(ending_key+".left_behind", person=person), (331,y+14), 17, 615, MUTED)
            elif team:
                person = self.actor_name(team[0])
                self.lines(self.tr(ending_key+".with_team", person=person), (331,y+14), 17, 615, MUTED)
            else:
                self.lines(self.tr(ending_key+".solo"), (331,y+14), 17, 615, MUTED)
        else:
            self.lines(self.tr("death.reset"), (331,y+18), 18, 615, MUTED)
        self.button_key((330, 510, 277, 48), "title_menu","title",mouse)
        self.button_key((668, 510, 277, 48), "again","again",mouse,accent=True)

    def draw_ward_epilogue(self):
        state = self.run_state
        gate = Vector2(self.slots.start)
        camera = self.world.camera_for(*gate)
        progress = min(1., self.end_time / 5.5)
        player = gate + (86*progress-56, 4)
        group = []
        for i, key in enumerate(state.ward_rescued):
            survivor = state.actors[key]
            point = player + (-42-36*i, 19 if i % 2 else -17)
            group.append(Actor(survivor.kind, tuple(point), identity=survivor.identity,
                               moving=progress < .83, facing="right"))
        group.extend(Actor("worker", tuple(gate+(91+34*i, 22*i-25)), identity=13+i,
                           facing="left") for i in range(3))
        enemies = []
        if state.ending == BREACH_ENDING and progress > .43:
            sweep = min(1., (progress-.43)*2.9)
            for i in range(6):
                position = gate + (-221-i*25+sweep*174, (i%3-1)*31)
                enemies.append(Actor("hunter", tuple(position), status="hostile", moving=True, facing="right"))
        self.world.draw_view(self.canvas, camera, (), self.paper_actor(player, "right"),
                             progress < .83, pygame.time.get_ticks(), enemies=enemies,
                             survivors=group, clear_view=True)
        if state.ending == WARD_STOCK_ENDING:
            self.medical_icon(player-camera.topleft+(15,-37), GOLD)
        self.shade((41,17,24,112) if enemies else (12,23,26,69))
