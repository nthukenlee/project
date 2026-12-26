from collections import defaultdict, deque
from array import array
from dataclasses import asdict
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame

from nthu_adventure.expedition import Encounter, MINUTE_SECONDS
from nthu_adventure.content import OUTDOOR_STAGE
from nthu_adventure.quarantine import TING_AN
from nthu_adventure.survival import (
    Actor, BREACH_ENDING, CAMPUS_BUILDINGS, COMPANION_ENDING, ENDING, EVACUATION_ENDING, GEAR, INFECTION_SECONDS, KINDS,
    MUTATION_DELAY, MUTATIONS, PATIENT_ZERO_CHANCE, PATIENT_ZERO_ENDING, SPREAD_DELAY, STOCK_ENDING,
    PREVIOUS_GEAR, WARD_ENDING, WARD_STOCK_ENDING, Cache,
    Projectile, Run, RunStore, body, change_area, move, simulate, use_gear, visible,
)
from nthu_adventure.survival_game import (
    CAMPUS_MINIMAP_SCALE, INDOOR_MINIMAP_SCALE, MAP_PAGE_SIZE, MINIMAP_PANEL, SIGHTING_SECONDS, Game,
)
from nthu_adventure.survival_ui import BLUE, GOLD, icon
from nthu_adventure.ui import FontBook


class FontResolutionTests(unittest.TestCase):
    def test_portable_cjk_font_is_preferred_when_available(self):
        matches = {
            "Noto Sans CJK TC": "/fonts/noto-cjk-tc.ttf",
            "Microsoft JhengHei": "/fonts/microsoft-jhenghei.ttf",
        }
        with patch("pygame.font.match_font", side_effect=lambda family: matches.get(family)):
            self.assertEqual(FontBook().name, matches["Noto Sans CJK TC"])


def walkable_steps(start, goal, collision, step=5):
    """Find a route using the same player collision box as real movement."""
    start = tuple(round(x) for x in start)
    queue = deque([start])
    seen = {start}
    while queue:
        x, y = queue.popleft()
        if pygame.Vector2(x, y).distance_to(goal) < 9:
            return True
        for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step)):
            neighbor = x+dx, y+dy
            if neighbor not in seen and not collision(body(neighbor)):
                queue.append(neighbor)
                seen.add(neighbor)
    return False


class LastReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.game = Game(Path(cls.temp.name))
        cls.addClassCleanup(cls.temp.cleanup)
        cls.addClassCleanup(pygame.quit)

    def setUp(self):
        self.game.profile.demo_mode = False
        self.game.begin(400)
        self.game.finish_intro()
        self.game.localizer.set_language("zh_TW")

        # These tests isolate the pre-existing dialogue and evacuation rules.
        # test_integrated_campaign covers battles and transitions through the same rules.
        combat = patch.object(self.game.combat, "start", return_value=False)
        combat.start()
        self.addCleanup(combat.stop)

    def test_demo_mode_ends_after_interacting_with_three_buildings(self):
        from nthu_adventure.expedition import DEMO_ROOMS, DEMO_STEPS

        game = self.game
        game.profile.demo_mode = True
        game.begin(735)
        game.finish_intro()
        run = game.run_state
        self.assertEqual(tuple(run.route), DEMO_STEPS)
        self.assertEqual(tuple(run.route.values()), DEMO_ROOMS)
        run.start_outbreak()

        for step, area in run.route.items():
            run.area = area
            run.position = game.rooms[area].story_point
            self.assertTrue(game.fixture_is_available(step))
            game.read_story(step)
            if step == "manifest":
                self.assertEqual(game.scene, "card")
                game.resolve("story_keep_bandage")
                self.assertIn(step, run.observations)
            elif step == "echo_log":
                self.assertEqual(game.scene, "card")
                self.assertIn(step, run.observations)
                game.key(pygame.K_RETURN)
            else:
                self.assertEqual(game.scene, "ending")

        self.assertEqual(run.ending, ENDING)

    def test_demo_mode_toggle_is_visible_and_saved_from_settings(self):
        game = self.game
        game.previous = "title"
        game.scene = "settings"
        game.draw((0, 0))
        positions = {action: rect.y for rect, action, _ in game.buttons}
        self.assertLess(positions["screen"], positions["demo_mode"])
        self.assertLess(positions["demo_mode"], positions["sound"])
        game.action("demo_mode")
        self.assertTrue(game.profile.demo_mode)
        self.assertTrue(game.store.profile().demo_mode)

    def test_food_court_stage_vote_and_construction_closure(self):
        game = self.game
        run = game.run_state
        stage = pygame.Rect(OUTDOOR_STAGE.pixels())
        self.assertTrue(stage.collidepoint(game.slots.stage_host))
        self.assertIn("outdoor_stage", game.map_points)
        self.assertIn("auditorium", game.map_points)
        self.assertNotIn("auditorium", run.encounters)
        self.assertNotIn("auditorium", run.route.values())

        run.position = game.slots.stage_host
        game.key(pygame.K_f)
        self.assertEqual(game.card_speaker, "方便麵老師")
        self.assertEqual(game.options[:2], ("vote_1", "vote_2"))
        game.key(pygame.K_2)
        self.assertEqual(game.store.load().event_progress["campus_vote"], 2)
        game.key(pygame.K_RETURN)
        game.key(pygame.K_f)
        self.assertEqual(game.card[1], "vote.recorded")
        self.assertFalse(game.options)
        game.key(pygame.K_RETURN)
        run.start_outbreak()
        self.assertEqual(run.actors["stage_host"].status, "waiting")
        game.key(pygame.K_f)
        self.assertEqual(game.card[1], "vote.recorded")
        game.key(pygame.K_RETURN)

        run.actors["stage_host"].status = "gone"
        run.event_progress.pop("campus_vote")
        game.slots.restore_stage_host(run)
        game.key(pygame.K_f)
        self.assertEqual(game.card[1], "vote.after_outbreak")
        game.key(pygame.K_1)
        self.assertEqual(game.store.load().event_progress["campus_vote"], 1)
        game.key(pygame.K_RETURN)

        run.position = game.slots.construction_doors["auditorium"]
        run.add_gear("key")
        game.draw((0, 0))
        game.key(pygame.K_f)
        self.assertEqual(game.card[1], "read.construction")
        self.assertEqual(run.area, "campus")
        self.assertEqual(run.pack["key"], 1)

    def test_stage_host_can_turn_and_stays_infected_after_loading(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        host = run.actors["stage_host"]
        run.position = tuple(pygame.Vector2(host.position) + (100, 0))
        attacker = Actor("hunter", tuple(pygame.Vector2(host.position) + (16, 0)),
                         status="hostile", target="stage_host", windup=.01)
        run.actors = {"stage_host": host, "attacker": attacker}
        self.assertIn("infected", simulate(run, .02, pygame.Vector2(), False, game.collides))
        self.assertEqual(host.status, "bitten")
        bite_position = host.position
        simulate(run, .1, pygame.Vector2(), False, game.collides)
        self.assertTrue(host.moving)
        self.assertGreater(pygame.Vector2(host.position).distance_to(attacker.position),
                           pygame.Vector2(bite_position).distance_to(attacker.position))
        run.position = host.position
        self.assertNotIn("stage_host", {key for kind, key, _ in game.interactions() if kind == "actor"})
        game.draw((0, 0))
        game.store.save(run)
        restored = game.store.load()
        game.slots.restore_stage_host(restored)
        host = restored.actors["stage_host"]
        self.assertEqual(host.status, "bitten")
        self.assertAlmostEqual(host.infection, INFECTION_SECONDS - .1)
        restored.actors.pop("attacker")
        restored.position = run.position
        self.assertIn("turned", simulate(restored, INFECTION_SECONDS+.01, pygame.Vector2(), False, game.collides))
        self.assertTrue(host.infected)
        host.status = "gone"
        game.store.save(restored)
        restored = game.store.load()
        game.slots.restore_stage_host(restored)
        self.assertEqual(restored.actors["stage_host"].status, "gone")

    def test_survivor_flees_visible_infection_around_a_barrier(self):
        wall = pygame.Rect(137, 90, 20, 20)
        run = Run(63, (250, 80), area="education")
        survivor = Actor("student", (113, 100), "education")
        enemy = Actor("hunter", (55, 100), "education", status="hostile")
        run.actors = {"survivor": survivor, "enemy": enemy}
        simulate(run, .12, pygame.Vector2(), False, wall.colliderect)
        self.assertFalse(survivor.moving)
        run.start_outbreak()
        simulate(run, .12, pygame.Vector2(), False, wall.colliderect)
        self.assertTrue(survivor.moving)
        self.assertGreater(survivor.position[0], 113)
        self.assertNotEqual(survivor.position[1], 100)
        self.assertFalse(wall.colliderect(body(survivor.position)))

        enemy.concealed = True
        run.elapsed = survivor.flee_until
        simulate(run, .08, pygame.Vector2(), False, wall.colliderect)
        self.assertFalse(survivor.moving)

    def test_disguised_contacts_reveal_by_talking_indoors_and_outdoors(self):
        game = self.game
        run = game.run_state
        hidden = {actor.area: (key, actor) for key, actor in run.actors.items() if actor.status == "disguised"}
        self.assertEqual(len(hidden), 2)
        self.assertIn("campus", hidden)
        self.assertNotIn(hidden["campus"][0], {key for _, key, _ in game.interactions()})
        for _, actor in hidden.values():
            self.assertFalse(actor.infected)
        run.start_outbreak()

        for area, (key, actor) in hidden.items():
            with self.subTest(area=area):
                run.area, run.position = area, actor.position
                game.key(pygame.K_f)
                self.assertEqual(game.scene, "play")
                self.assertEqual((actor.kind, actor.status, actor.target), ("hidden", "hostile", "player"))
                self.assertGreater(actor.reveal, 1)
                self.assertFalse(run.infection_until)
                self.assertNotIn(key, {found for _, found, _ in game.interactions()})
                self.assertTrue(game.store.load().actors[key].infected)

        key, actor = next((key, actor) for key, actor in run.actors.items()
                          if key.startswith("contact_") and actor.status == "waiting")
        run.area, run.position = actor.area, actor.position
        game.key(pygame.K_f)
        self.assertEqual(game.card[0], "contact.title")
        self.assertFalse(actor.infected)

    def test_tree_trunks_block_movement_and_sight_but_allow_flanking(self):
        game = self.game
        world = game.world
        for trunks in world.tree_cells.values():
            trunk = trunks[0]
            left, right = (trunk.left-20, trunk.centery), (trunk.right+20, trunk.centery)
            above_left, above_right = (left[0], trunk.top-33), (right[0], trunk.top-33)
            route = (left, above_left, above_right, right)
            if all(visible(a, b, world.collides) for a, b in zip(route, route[1:])):
                break
        else:
            self.fail("The campus has no accessible tree trunk to circle")
        self.assertTrue(world.collides(body(trunk.center)))
        self.assertFalse(visible(left, right, world.collides))
        self.assertLess(move(left, pygame.Vector2(right)-left, world.collides).x, trunk.left)
        pos = pygame.Vector2(left)
        for point in route[1:]:
            pos = move(pos, pygame.Vector2(point) - pos, world.collides)
        self.assertAlmostEqual(pos.x, right[0])
        self.assertAlmostEqual(pos.y, right[1])

        run = Run(81, above_left)
        infected = Actor("hunter", left, status="hostile")
        run.actors["test_infected"] = infected
        run.start_outbreak()
        simulate(run, .01, pygame.Vector2(), False, world.collides, crouching=True)
        self.assertTrue(infected.chasing)
        run.position = right
        simulate(run, .01, pygame.Vector2(), False, world.collides, crouching=True)
        self.assertFalse(infected.chasing)
        self.assertEqual(infected.last_seen, above_left)
        run.position = above_left
        simulate(run, .01, pygame.Vector2(), False, world.collides, crouching=True)
        self.assertTrue(infected.chasing)

        run.position = trunk.center
        game.slots.restore_room_positions(run)
        self.assertFalse(world.collides(body(run.position)))

    def test_older_auditorium_save_moves_to_an_open_route(self):
        from dataclasses import asdict

        game = self.game
        run = game.run_state
        run.area = "auditorium"
        run.position = (620, 300)
        run.route["sealed"] = "auditorium"
        run.cure_encounter_started = True
        run.cure_plan = "stock"
        run.cure_carrier = "player"
        state = Run.read(asdict(run))
        game.slots.restore_room_positions(state)
        self.assertEqual(state.area, "campus")
        self.assertFalse(game.world.collides(body(state.position)))
        self.assertNotIn("auditorium", state.route.values())
        self.assertFalse(state.cure_encounter_started)
        self.assertEqual(state.cure_carrier, "")

    def test_generation_has_all_types_and_randomized_accessible_caches(self):
        g = self.game
        first = g.slots.new(111)
        other = g.slots.new(222)
        repeat = g.slots.new(111)
        self.assertEqual([c.position for c in first.caches], [c.position for c in repeat.caches])
        self.assertNotEqual([c.position for c in first.caches], [c.position for c in other.caches])
        self.assertNotEqual(first.actors["enemy_0"].position, other.actors["enemy_0"].position)
        self.assertNotIn("bat", {cache.item for cache in first.caches})
        self.assertEqual({a.kind for a in first.actors.values() if a.infected}, set(KINDS))
        self.assertGreater(sum(a.infected for a in first.actors.values()), 33)
        g.run_state.position = next(a.position for a in g.run_state.actors.values() if a.infected)
        g.draw((0, 0))
        self.assertEqual({cache.area for cache in first.caches}, set(g.rooms))
        self.assertGreaterEqual(sum(bool(cache.item) for cache in first.caches), 40)
        self.assertEqual({cache.area for cache in first.caches if cache.item}, set(g.rooms))
        self.assertTrue(any(not cache.item for cache in first.caches))
        for area, room in g.rooms.items():
            cache = next(cache for cache in first.caches if cache.area == area)
            self.assertFalse(room.hit(body(cache.position)))
            self.assertTrue(walkable_steps(room.entry, cache.position, room.hit))
        for point in [*g.slots.doors.values(), *g.slots.incidents.values(), *g.slots.outdoor_clues.values()]:
            self.assertFalse(g.world.collides(body(point)))
            self.assertLess(min(pygame.Vector2(point).distance_to(cell) for cell in g.slots.reachable), 20)

    def test_interiors_and_interactions_reachable_through_actual_controls(self):
        g = self.game
        for room in g.rooms.values():
            points = {fixture.key: fixture.point for fixture in room.fixtures}
            points.update(story=room.story_point, event=room.event_point)
            for key, point in points.items():
                with self.subTest(area=room.key, fixture=key):
                    self.assertFalse(room.hit(body(point)))
                    self.assertTrue(walkable_steps(room.entry, point, room.hit))

    def test_complete_both_languages_solo_and_companion(self):
        g = self.game
        routes = []
        for seed, language in ((512, "zh_TW"), (735, "en")):
            with self.subTest(language=language):
                g.begin(seed)
                g.finish_intro()
                g.localizer.set_language(language)
                run = g.run_state
                run.start_outbreak()
                key_cache = next(c for c in run.caches if c.item == "key")
                self.assertNotIn(key_cache.area, run.locked)
                run.position = g.slots.doors[key_cache.area]
                g.interact()
                run.position = key_cache.position
                g.interact()
                self.assertEqual(run.pack["key"], 1)
                run.position = g.rooms[key_cache.area].entry
                g.interact()
                routes.append(dict(run.route))
                if language == "en":
                    run.position = g.slots.doors["education"]
                    g.interact()
                    run.position = run.actors["student"].position
                    g.interact()
                    g.action("choice/join/student")
                    self.assertEqual(run.team, ["student"])
                    run.position = g.rooms["education"].entry
                    g.interact()
                for step in run.route:
                    area = run.route[step]
                    self.assertEqual(run.goal, step)
                    self.assertIn(g.campus_name(area), g.route_hint())
                    if area in g.slots.outdoor_clues:
                        self.assertEqual(run.area, "campus")
                        run.position = g.slots.outdoor_clues[area]
                    else:
                        run.position = g.slots.doors[area]
                        g.key(pygame.K_f)
                        self.assertEqual(run.area, area)
                        run.position = g.rooms[area].story_point
                    g.key(pygame.K_f)
                    self.assertEqual(g.scene, "card")
                    self.assertNotIn("[survival.", g.tr(g.card[1], **g.card_values))
                    self.assertNotIn("{place}", g.tr(g.card[1], **g.card_values))
                    self.assertNotIn("{identity}", g.tr(g.card[1], **g.card_values))
                    for choice in g.options:
                        self.assertFalse(g.tr("choice." + choice).startswith("["))
                    if step != "sealed":
                        if g.options:
                            text = g.tr(g.card[1], **g.card_values)
                            next_index = tuple(run.route).index(step) + 1
                            for future in tuple(run.route)[next_index:]:
                                self.assertNotIn(g.campus_name(run.route[future]), text)
                            original_route = run.route.copy()
                            g.key(pygame.K_2 if language == "en" and len(g.options) > 1 else pygame.K_1)
                            if step=="manifest":
                                self.assertEqual(g.field.run.status,"upgrade")
                                g.key(pygame.K_1)
                                g.key(pygame.K_RETURN)
                                g.update(.3)
                            if language == "en" and step == "echo_log":
                                self.assertNotEqual(run.route, original_route)
                        else:
                            g.key(pygame.K_RETURN)
                        self.assertIn(step, run.observations)
                        if area in g.rooms:
                            run.position = g.rooms[area].entry
                            g.interact()
                        self.assertEqual(run.area, "campus")
                        continue
                    g.key(pygame.K_2)
                    self.assertIsNone(run.ending)
                    self.assertEqual(g.scene, "play")
                    g.key(pygame.K_f)
                    g.key(pygame.K_1)
                    if run.cure_plan:
                        run.position = (g.slots.side_entries[run.area] if g.cure_exit() == "side_exit"
                                        else g.rooms[run.area].entry)
                        g.key(pygame.K_f)
                    self.assertEqual(run.ending, STOCK_ENDING if run.exit_prepared or run.patient_zero else ENDING)
                    self.assertEqual(g.scene, "ending")
                    g.draw((0, 0))
                    g.update(6)
                    g.draw((0, 0))
                    self.finish_last_night(g)
                    self.assertIsNone(g.store.load())
        self.assertNotEqual(routes[0], routes[1])

    def finish_last_night(self, game):
        if not game.reel.active:
            return
        self.assertIsNotNone(game.store.load())
        game.key(pygame.K_RETURN)
        game.key(pygame.K_RETURN)
        game.key(pygame.K_SPACE)
        game.update(2)
        self.assertEqual(game.reel.data["page"], "reverse")
        game.action("reel/listen")
        game.update(1.1)
        game.key(pygame.K_RETURN)
        game.key(pygame.K_RETURN)
        game.key(pygame.K_3)
        game.key(pygame.K_RETURN)
        self.assertEqual(game.run_state.event_progress["fate"],"stay")

    def test_final_choices_set_all_endings_through_controls(self):
        game = self.game
        cases = (
            ("story_risk_stock", ENDING, False, False, False),
            ("story_deliver_sample", EVACUATION_ENDING, False, True, False),
            ("story_take_stock", STOCK_ENDING, True, True, False),
            ("story_team_stock", STOCK_ENDING, True, True, False),
            ("story_give_dose", COMPANION_ENDING, False, True, False),
            ("story_zero_stock", STOCK_ENDING, False, False, True),
            ("story_zero_rescue", COMPANION_ENDING, False, True, True),
            ("story_patient_zero", PATIENT_ZERO_ENDING, False, False, True),
        )
        for choice, ending, prepare, companion, patient_zero in cases:
            with self.subTest(choice=choice):
                game.begin(103)
                game.finish_intro()
                run = game.run_state
                run.patient_zero = patient_zero
                run.start_outbreak()
                for step in tuple(run.route)[:-2]:
                    run.observe(step)
                area = run.goal_area
                run.area = "campus" if area in game.slots.outdoor_clues else area
                run.position = (game.slots.outdoor_clues[area] if run.area == "campus"
                                else game.rooms[area].story_point)
                game.key(pygame.K_f)
                self.assertEqual(game.scene, "card")
                game.key(pygame.K_1 if prepare else pygame.K_2)
                self.assertEqual(run.exit_prepared, prepare)
                self.assertEqual(game.store.load().exit_prepared, prepare)
                run.area = run.goal_area
                run.position = game.rooms[run.area].story_point
                if companion:
                    run.actors["student"] = Actor("student", run.position, run.area, status="joined",
                                                  choice="join")
                game.key(pygame.K_f)
                self.assertEqual("story_patient_zero" in game.options, patient_zero)
                if patient_zero:
                    self.assertNotIn("story_risk_stock", game.options)
                    game.resolve_cure_ending("story_risk_stock")
                    self.assertIsNone(run.ending)
                self.assertEqual("story_give_dose" in game.options, companion)
                if companion:
                    self.assertEqual(game.store.load().cure_candidate, "student")
                if choice == "story_zero_rescue":
                    self.choose_quarantine_option("story_ward_options")
                game.key(getattr(pygame, "K_" + str(1 + game.options.index(choice))))
                if run.cure_plan:
                    self.assertIsNone(run.ending)
                    self.assertEqual(game.store.load().cure_plan, run.cure_plan)
                    if run.cure_carrier == "player":
                        game.key(pygame.K_g)
                        self.assertFalse(run.cure_carrier)
                        game.key(pygame.K_f)
                        self.assertEqual(run.cure_carrier, "player")
                    run.position = (game.slots.side_entries[run.area] if game.cure_exit() == "side_exit"
                                    else game.rooms[run.area].entry)
                    if companion:
                        run.actors["student"].position = run.position
                    game.key(pygame.K_f)
                self.assertEqual(run.ending, ending)
                self.assertEqual(game.scene, "ending")
                if companion and ending in (STOCK_ENDING, COMPANION_ENDING):
                    self.assertEqual(run.actors["student"].status, "joined")
                    self.assertEqual(run.actors["student"].infection, 0)
                for language in ("zh_TW", "en"):
                    game.localizer.set_language(language)
                    prefix = "ending" if ending == ENDING else "ending." + ending
                    for field in ("arrival", "echo", "title", "text", "solo", "with_team"):
                        self.assertFalse(game.tr(prefix + "." + field, name="Player", person="Ally").startswith("["))
                    game.end_time = 0
                    game.draw((0, 0))
                    game.update(6)
                    game.draw((0, 0))
                self.finish_last_night(game)
                self.assertIsNone(game.store.load())

    def test_patient_zero_is_rare_and_survives_infection_exposure(self):
        from random import Random

        game = self.game
        rare_seed = next(seed for seed in range(300)
                         if Random(f"patient-zero/{seed}").randrange(100) < PATIENT_ZERO_CHANCE)
        game.begin(rare_seed)
        game.finish_intro()
        run = game.run_state
        self.assertTrue(run.patient_zero)
        run.position = (100, 100)
        run.actors = {"attacker": Actor("hunter", (112, 100), status="hostile", windup=.01, target="player")}
        self.assertEqual(simulate(run, .02, pygame.Vector2(), False, lambda _: False), ["immunity_seen"])
        self.assertEqual(run.infection_until, 0)
        game.store.save(run)
        saved = game.store.load()
        self.assertTrue(saved.patient_zero)
        self.assertTrue(saved.immunity_seen)
        saved.actors.clear()
        saved.projectiles.append(Projectile("campus", (85, 100), (350, 0), True, .1, .1))
        self.assertEqual(simulate(saved, .045, pygame.Vector2(), False, lambda _: False), ["throw_injury"])
        self.assertEqual(saved.infection_until, 0)
        self.assertIsNone(saved.death)
        saved.thirst = .001
        self.assertEqual(simulate(saved, .02, pygame.Vector2(), False, lambda _: False), ["thirst"])

    def test_damageable_bat_is_removed_from_exploration_and_old_saves(self):
        game = self.game
        run = game.run_state
        self.assertNotIn("bat", GEAR)
        self.assertNotIn("bat", run.pack)
        self.assertTrue(all(cache.item != "bat" for cache in run.caches))

        payload = asdict(run)
        payload["selected"] = PREVIOUS_GEAR.index("knife")
        payload["pack"]["bat"] = 1
        payload["bat_uses"] = 3
        payload["caches"].append(asdict(Cache("old_bat", "campus", (100, 100), "bat", container="ground")))
        restored = Run.read(payload)
        self.assertEqual(restored.selected, GEAR.index("knife"))
        self.assertNotIn("bat", restored.pack)
        self.assertTrue(all(cache.item != "bat" for cache in restored.caches))
        self.assertNotIn("old_bat", {cache.id for cache in restored.caches})

        run.position = (100, 100)
        run.facing = "right"
        enemy = Actor("hunter", (150, 100), status="hostile", carried_key=True)
        run.actors = {"target": enemy}
        run.add_gear("knife")
        self.assertEqual(use_gear(run, "knife", lambda _: False), "used_knife")
        self.assertEqual(enemy.weapon_damage, 0)
        enemy.position = (141, 100)
        self.assertEqual(use_gear(run, "knife", lambda _: False), "used_knife")
        self.assertGreater(enemy.weapon_damage, 0)
        self.assertEqual(len([cache for cache in run.caches if cache.id == "drop/target"]), 1)

    def test_quickbar_draws_without_removed_bat_inventory_slot(self):
        game = self.game
        self.assertNotIn("bat", game.run_state.pack)
        game.draw((0, 0))

    def test_indoor_bandages_keys_and_daytime_npc_conversation(self):
        game = self.game
        run = game.run_state
        other = game.slots.new(401)
        bandages = {c.id for c in run.caches if c.item == "bandage"}
        self.assertTrue(bandages)
        self.assertNotEqual(bandages, {c.id for c in other.caches if c.item == "bandage"})
        self.assertTrue(all(c.area != "campus" for c in run.caches if c.item == "bandage"))
        keys = {c.area for c in run.caches if c.item == "key" and c.area not in run.locked}
        self.assertGreaterEqual(len(keys), 3)
        self.assertTrue(keys.intersection(game.slots.start_rooms))
        for language, hint_name, chat_name, unknown_name in (
            ("zh_TW", "林以安", "江子謙", "不認識的人"),
            ("en", "Yi-An Lin", "Tzu-Chien Chiang", "Unfamiliar person"),
        ):
            with self.subTest(language=language):
                game.localizer.set_language(language)
                for key, name, content in (
                    ("passer_0", hint_name, "day.chat_0"),
                    ("passer_1", chat_name, "day.chat_1"),
                ):
                    run.position = run.actors[key].position
                    self.assertEqual(game.label("actor", key), name)
                    game.key(pygame.K_f)
                    self.assertEqual(game.card[1], content)
                    self.assertEqual(game.card_speaker, name)
                    game.key(pygame.K_RETURN)
                self.assertEqual(game.actor_name("unknown_npc"), unknown_name)
        game.localizer.set_language("zh_TW")
        self.assertFalse(run.outbreak)
        cache = next(c for c in run.caches if c.item == "bandage")
        run.area, run.position = cache.area, cache.position
        game.key(pygame.K_f)
        self.assertEqual(run.pack["bandage"], 1)
        run.injury_until = run.elapsed + 14
        run.selected = GEAR.index("bandage")
        game.key(pygame.K_SPACE)
        self.assertEqual(run.injury_until, 0)
        self.assertEqual(run.pack["bandage"], 0)
        run.start_outbreak()
        run.add_gear("bandage")
        ally = Actor("student", run.position, run.area, status="joined", choice="join",
                     injury_until=run.elapsed + 12)
        run.actors["student"] = ally
        game.key(pygame.K_f)
        self.assertIn("bandage_ally/student", game.options)
        game.key(pygame.K_1)
        self.assertEqual(ally.injury_until, 0)
        self.assertEqual(run.pack["bandage"], 0)

    def test_window_stages_and_exterior_door_toggle_through_controls(self):
        game = self.game
        run = game.run_state
        area = "gym"
        self.assertFalse(game.world.collides(body(game.slots.window_exits[area])))
        run.position = game.slots.window_exits[area]
        game.key(pygame.K_f)
        self.assertIn("window_toggle", game.options)
        game.key(pygame.K_1)
        self.assertEqual(run.windows[area], "open")
        game.key(pygame.K_1)
        self.assertEqual(run.windows[area], "closed")
        game.key(pygame.K_2)
        self.assertEqual(run.windows[area], "broken")
        game.key(pygame.K_1)
        self.assertEqual(run.area, area)
        self.assertEqual(run.position, game.slots.window_entries[area])
        self.assertEqual(run.window_crossings, 1)
        self.assertEqual(game.store.load().windows[area], "broken")
        run.position = game.rooms[area].entry
        game.key(pygame.K_r)
        self.assertIn(area, run.closed_gates)
        game.key(pygame.K_f)
        self.assertNotIn(area, run.closed_gates)
        self.assertEqual(run.area, area)
        game.key(pygame.K_f)
        self.assertEqual(run.area, "campus")
        game.draw((0, 0))

    def test_gate_leaves_change_only_on_the_indoor_side_of_an_entrance(self):
        game = self.game
        run = game.run_state
        area = "gym"
        for side, at, location in (
            ("campus", game.slots.doors[area], area),
            (area, game.rooms[area].entry, area),
            ("campus", game.slots.side_exits[area], area + "/side"),
            (area, game.slots.side_entries[area], area + "/side"),
        ):
            with self.subTest(side=side, location=location):
                run.area, run.position = side, tuple(at)
                run.locked = []
                run.closed_gates = []
                with patch("pygame.time.get_ticks", return_value=1200):
                    game.draw_play((0, 0), False)
                    before = pygame.image.tobytes(game.canvas, "RGB")
                    game.key(pygame.K_r)
                    self.assertIn(location, run.closed_gates)
                    game.draw_play((0, 0), False)
                    after = pygame.image.tobytes(game.canvas, "RGB")
                    self.assertEqual(after != before, side != "campus")
                    game.key(pygame.K_r)
                    game.draw_play((0, 0), False)
                    self.assertEqual(pygame.image.tobytes(game.canvas, "RGB"), before)

    def test_window_art_and_minimap_use_wall_anchors_with_walkable_approaches(self):
        game = self.game
        run = game.run_state
        slots = game.slots
        self.assertEqual(set(slots.window_entries), set(slots.side_entries) | {"clinic", "computer_science", "materials_tech"})
        for area, outside in slots.window_exits.items():
            with self.subTest(area=area):
                wall = slots.window_walls[area]
                footprint = pygame.Rect(CAMPUS_BUILDINGS[area]["rect"].pixels())
                self.assertEqual(wall[1], footprint.bottom - 1)
                self.assertEqual(slots.window_sills[area], game.world.facade_window_sill(area, wall[0]))
                run.area, run.position = "campus", outside
                self.assertFalse(game.collides(body(outside)))
                self.assertEqual(game.nearest(), ("window", area, outside))
                run.area, run.position = area, slots.window_entries[area]
                self.assertFalse(game.collides(body(run.position)))
                self.assertEqual(game.nearest(), ("window", area, run.position))
                x, y = slots.room_window_walls[area]
                outline = game.rooms[area].outline
                self.assertTrue(any((a[0] == b[0] == x and min(a[1], b[1]) <= y <= max(a[1], b[1]))
                                    or (a[1] == b[1] == y and min(a[0], b[0]) <= x <= max(a[0], b[0]))
                                    for a, b in zip(outline, outline[1:] + outline[:1])))
        run.area, run.position = "campus", slots.window_exits["gym"]
        local_player = pygame.Vector2(run.position) * CAMPUS_MINIMAP_SCALE
        origin = pygame.Vector2(MINIMAP_PANEL.center) - (round(local_player.x), round(local_player.y))
        wall = origin + pygame.Vector2(slots.window_walls["gym"]) * CAMPUS_MINIMAP_SCALE
        pin = pygame.Vector2(round(wall.x), round(wall.y - 8))
        with patch.object(game, "map_window_icon", wraps=game.map_window_icon) as marker:
            game.draw_minimap()
        marker.assert_any_call(pin, "closed")
        self.assertLess(pin.y + 4, wall.y)
        run.windows["gym"] = "broken"
        game.open_map()
        game.map_zoom = True
        _, bounds, atlas, scale = game.map_layer()
        building = pygame.Rect(CAMPUS_BUILDINGS["gym"]["rect"].pixels())
        corner = (pygame.Vector2(building.topleft) - bounds.topleft)*scale + atlas.topleft
        footprint = pygame.Rect(corner, (building.width*scale, building.height*scale))
        with patch.object(game, "map_window_icon", wraps=game.map_window_icon) as marker:
            game.draw((0, 0))
        point = next(call.args[0] for call in marker.call_args_list if call.args[1] == "broken")
        badge = pygame.Rect(0, 0, 11, 9)
        badge.center = tuple(map(round, point))
        self.assertTrue(footprint.contains(badge))

    def test_power_can_prioritize_side_gate_or_interior_lights(self):
        game = self.game
        run = game.run_state
        run.area = "engineering_2"
        run.blackout = True
        station = game.stations[run.area]["eng3_status"]
        run.position = station.point
        gate = "engineering_2/side"
        self.assertTrue(game.gate_needs_power(gate))
        game.key(pygame.K_f)
        self.assertIn("station_gate/eng3_status", game.options)
        game.key(pygame.K_2)
        self.assertFalse(game.gate_needs_power(gate))
        self.assertNotIn(station.key, run.station_uses)
        self.assertGreater(run.lure_until, run.elapsed)
        game.key(pygame.K_RETURN)
        game.key(pygame.K_f)
        game.key(pygame.K_1)
        self.assertTrue(game.gate_needs_power(gate))
        self.assertIn(station.key, run.station_uses)
        game.draw((0, 0))

    def test_bite_event_isolates_in_place_without_creating_an_escort(self):
        from nthu_adventure.expedition import Encounter

        game = self.game
        run = game.run_state
        run.start_outbreak()
        run.area = "xin_hall"
        run.position = game.rooms[run.area].event_point
        event = Encounter("hidden_bite", "resident", 0, clock=run.minute)
        run.encounters[run.area] = event
        game.key(pygame.K_f)
        game.key(pygame.K_2)
        person = run.actors[event.actor_id]
        self.assertEqual(person.status, "quarantined")
        self.assertNotIn("mission", run.event_progress)
        simulate(run, INFECTION_SECONDS + .01, pygame.Vector2(), False, game.collides)
        self.assertEqual(person.status, "contained")
        self.assertEqual(event.outcome, "bite_settled")

    def choose_quarantine_option(self, action):
        game = self.game
        self.assertIn(action, game.options)
        game.key(getattr(pygame, "K_" + str(1 + game.options.index(action))))

    def enter_quarantine_finale(self, run, *, service):
        game = self.game
        for step in tuple(run.route)[:-1]:
            run.observe(step)
        area = run.goal_area
        if service:
            run.area, run.position = "campus", game.slots.service_exits[area]
            game.key(pygame.K_f)
            self.assertFalse(run.service_exit_open)
            run.add_gear("key")
            game.key(pygame.K_f)
            self.assertTrue(run.service_exit_open)
            game.key(pygame.K_r)
            self.assertFalse(run.service_exit_open)
            game.key(pygame.K_r)
            self.assertTrue(run.service_exit_open)
            game.key(pygame.K_f)
            self.assertEqual(run.area, area)
        else:
            run.area = area
        run.position = game.rooms[area].story_point
        for key in run.team:
            run.actors[key].area, run.actors[key].position = area, run.position
        game.key(pygame.K_f)
        self.choose_quarantine_option("story_ward_options")
        return area

    def visit_current_clue(self):
        game, run = self.game, self.game.run_state
        area = run.goal_area
        if area in game.slots.outdoor_clues:
            run.area, run.position = "campus", game.slots.outdoor_clues[area]
        else:
            run.area, run.position = area, game.rooms[area].story_point
        game.key(pygame.K_f)
        self.assertEqual(game.card[0], "fixture." + run.goal)
        game.draw((0, 0))

    def test_last_roll_changes_who_walks_out_without_help(self):
        game = self.game
        for send in (True, False):
            with self.subTest(send=send):
                game.begin(103)
                game.finish_intro()
                run = game.run_state
                run.patient_zero = False
                run.start_outbreak()
                before = run.pack["bandage"]
                self.visit_current_clue()
                self.choose_quarantine_option("story_send_bandage" if send else "story_keep_bandage")
                self.assertEqual(run.pack["bandage"], before + int(not send))
                self.assertIs(game.store.load().event_progress["bandage_sent"], send)
                self.assertEqual(game.field.run.status,"upgrade")
                game.key(pygame.K_1)
                game.key(pygame.K_RETURN)
                game.update(.3)
                area = self.enter_quarantine_finale(run, service=True)
                game.draw((0, 0))
                self.choose_quarantine_option("story_service_rescue")
                run.position = game.slots.quarantine_doors[area]
                game.key(pygame.K_f)
                self.assertEqual("ward_injured" in run.ward_survivors, send)
                run.position = game.slots.service_entries[area]
                for key in run.ward_survivors:
                    run.actors[key].position = run.position
                game.key(pygame.K_f)
                self.assertEqual(run.ending, WARD_ENDING)
                self.assertEqual("ward_injured" in run.ward_rescued, send)
                game.end_time = 6
                game.draw((0, 0))

    def test_questioning_and_delivery_open_a_joint_escape_without_key(self):
        game, run = self.game, self.game.run_state
        run.start_outbreak()
        run.patient_zero = False
        game.localizer.set_language("en")
        for step in tuple(run.route)[:-2]:
            run.observe(step)
        self.visit_current_clue()
        self.assertNotIn("story_confront", game.options)
        game.key(pygame.K_ESCAPE)
        game.talk("stranger")
        self.choose_quarantine_option("ask_stranger")
        game.key(pygame.K_RETURN)
        self.visit_current_clue()
        before = run.elapsed
        self.choose_quarantine_option("story_confront")
        self.assertAlmostEqual(run.elapsed - before, 2 * MINUTE_SECONDS)
        self.assertEqual(run.goal, "sealed")
        self.assertTrue(game.store.load().service_exit_open)
        self.assertTrue(game.store.load().event_progress["confession"])
        self.assertEqual(run.pack["key"], 0)
        game.draw((0, 0))
        game.key(pygame.K_RETURN)
        run.encounters["general_4"] = Encounter("parcel_shift", "worker", 2, "resolved", outcome="parcel_delivered")
        area = self.enter_quarantine_finale(run, service=False)
        game.draw((0, 0))
        self.choose_quarantine_option("story_full_evacuation")
        run.position = game.slots.quarantine_doors[area]
        game.key(pygame.K_f)
        run.position = game.slots.service_entries[area]
        for key in run.ward_survivors:
            run.actors[key].position = run.position
        game.key(pygame.K_f)
        self.assertEqual(run.ending, WARD_STOCK_ENDING)

    def test_student_can_answer_after_joining_and_clerk_trades_once(self):
        game, run = self.game, self.game.run_state
        run.start_outbreak()
        game.talk("clerk")
        self.choose_quarantine_option("trade")
        self.assertFalse(game.handoff_witness())
        run.add_gear("food")
        game.talk("clerk")
        self.choose_quarantine_option("trade")
        self.assertEqual(game.handoff_witness(), "clerk")
        game.talk("clerk")
        self.assertNotIn("trade", game.options)
        game.read_fixture("exhibit")
        self.assertEqual(game.card[1], "read.exhibit")
        game.talk("student")
        self.choose_quarantine_option("join/student")
        game.talk("student")
        self.choose_quarantine_option("tell_student")
        self.assertEqual(game.handoff_witness(), "student")
        self.assertNotIn("join/student", game.options)

    def test_gym_lookout_must_be_present_and_healthy(self):
        game, run = self.game, self.game.run_state
        run.start_outbreak()
        rescue = Encounter("trapped_stands", "student", 2, "resolved", outcome="rescue_done")
        run.encounters["gym"] = rescue
        actor = Actor("student", run.position, "gym", status="joined", choice="join")
        run.actors[rescue.actor_id] = actor
        self.assertFalse(game.quarantine.gym_helper)
        actor.area = run.area
        self.assertEqual(game.quarantine.gym_helper, rescue.actor_id)
        self.assertFalse(run.start_cure_encounter(game.quarantine.gym_helper))
        self.assertEqual(actor.status, "joined")
        actor.status = "bitten"
        self.assertFalse(game.quarantine.gym_helper)

    def test_clue_pages_retain_testimony_and_only_reveal_learned_details(self):
        game, run = self.game, self.game.run_state
        self.assertFalse(game.fixture_is_available("exhibit"))
        run.start_outbreak()
        self.assertTrue(game.fixture_is_available("exhibit"))
        for step in tuple(run.route)[:-1]:
            run.observe(step)
        run.event_progress.update(bandage_sent=False, stranger_answer=True)
        for language in ("zh_TW", "en"):
            game.localizer.set_language(language)
            entries = dict(game.clue_entries())
            self.assertEqual(entries[game.tr("clue.manifest.title")], game.tr("clue.roll_kept"))
            self.assertNotIn(game.tr("clue.confession"), entries.values())
            self.assertIn(game.actor_name("stranger"), entries)
            self.assertNotIn(game.actor_name("student"), entries)
            game.action("clue_log")
            game.action("event_next")
            game.draw((0, 0))
            self.assertEqual(game.event_page, 1)
        run.event_progress["confession"] = True
        self.assertIn(game.tr("clue.confession"), dict(game.clue_entries()).values())

    def test_ting_an_choice_determines_who_reaches_the_service_exit(self):
        game = self.game
        for save_ting_an in (True, False):
            with self.subTest(save_ting_an=save_ting_an):
                game.begin(103)
                game.finish_intro()
                run = game.run_state
                run.patient_zero = False
                run.start_outbreak()
                run.elapsed = 9 * MINUTE_SECONDS
                run.area, run.position = "xin_hall", game.rooms["xin_hall"].event_point
                game.key(pygame.K_f)
                self.choose_quarantine_option("event_3/xin_hall" if save_ting_an else "event_2/xin_hall")
                self.assertEqual(game.quarantine.ting_an_lives, save_ting_an)
                game.key(pygame.K_RETURN)
                area = self.enter_quarantine_finale(run, service=True)
                self.assertNotIn("story_full_evacuation", game.options)
                self.choose_quarantine_option("story_service_rescue")
                run.position = game.slots.service_entries[area]
                game.key(pygame.K_f)
                self.assertIsNone(run.ending)
                run.position = game.slots.quarantine_doors[area]
                game.key(pygame.K_f)
                self.assertTrue(game.store.load().ward_open)
                self.assertEqual(TING_AN in run.ward_survivors, save_ting_an)
                self.assertEqual("ward_injured" in run.ward_survivors, save_ting_an)
                run.position = game.slots.service_entries[area]
                for key in run.ward_survivors:
                    run.actors[key].position = run.position
                game.key(pygame.K_f)
                self.assertEqual(run.ending, WARD_ENDING)
                self.assertEqual(run.ward_rescued, run.ward_survivors)
                game.end_time = 3
                game.draw((0, 0))
                game.end_time = 6
                game.draw((0, 0))

    def test_saved_emergency_dose_can_rescue_your_companion_before_evacuation(self):
        game = self.game
        run = game.run_state
        run.patient_zero = False
        run.start_outbreak()
        run.elapsed = 9 * MINUTE_SECONDS
        run.area, run.position = "xin_hall", game.rooms["xin_hall"].event_point
        game.key(pygame.K_f)
        self.choose_quarantine_option("event_1/xin_hall")
        self.assertTrue(game.store.load().reserved_dose)
        self.assertFalse(game.quarantine.ting_an_lives)
        game.key(pygame.K_RETURN)
        run.actors["student"] = Actor("student", run.position, run.area, status="joined", choice="join")
        area = self.enter_quarantine_finale(run, service=False)
        self.choose_quarantine_option("story_back_to_cure")
        self.choose_quarantine_option("story_use_reserved_dose")
        self.assertEqual(run.actors["student"].status, "joined")
        self.assertFalse(run.reserved_dose)
        self.choose_quarantine_option("story_deliver_sample")
        run.position = game.rooms[area].entry
        run.actors["student"].position = run.position
        game.key(pygame.K_f)
        self.assertEqual(run.ending, EVACUATION_ENDING)
        game.end_time = 6
        with patch.object(game, "tr", wraps=game.tr) as translate:
            game.draw((0, 0))
        translate.assert_any_call("ending.evacuation.with_team", person="許瑜")
        game.localizer.set_language("en")
        self.assertEqual(game.story_name("student"), "Yu Hsu")

    def test_returning_for_the_guard_unlocks_full_evacuation(self):
        game = self.game
        for return_for_guard in (True, False):
            with self.subTest(return_for_guard=return_for_guard):
                game.begin(103)
                game.finish_intro()
                run = game.run_state
                run.patient_zero = False
                run.start_outbreak()
                run.actors.clear()
                run.locked.clear()
                room = game.rooms["education"]
                run.area, run.position = "education", room.entry
                occupied = tuple(point for _, _, point in game.area_interactions())
                point = next(p for p in game.slots.walkable_cells(room.entry, 12, game.collides)
                             if 52 < pygame.Vector2(p).distance_to(room.entry) < 104
                             and all(pygame.Vector2(p).distance_to(other) > 20 for other in occupied))
                run.position = point
                run.actors["student"] = Actor("student", point, "education", status="joined", choice="join")
                game.key(pygame.K_f)
                self.choose_quarantine_option("guard_wait/student")
                run.position = room.entry
                game.key(pygame.K_f)
                self.assertEqual(run.area, "campus")
                self.assertEqual(run.guard_state, "away")
                if return_for_guard:
                    game.key(pygame.K_f)
                    self.assertEqual(run.area, "education")
                    run.position = point
                    game.key(pygame.K_f)
                    self.choose_quarantine_option("guard_return/student")
                    self.assertEqual(game.store.load().guard_state, "kept")
                area = self.enter_quarantine_finale(run, service=True)
                self.assertEqual("story_full_evacuation" in game.options, return_for_guard)
                self.choose_quarantine_option("story_full_evacuation" if return_for_guard else "story_service_rescue")
                run.position = game.slots.quarantine_doors[area]
                game.key(pygame.K_f)
                self.assertEqual("ward_injured" in run.ward_survivors, return_for_guard)
                run.position = game.slots.service_entries[area]
                for key in run.team:
                    run.actors[key].position = run.position
                game.key(pygame.K_f)
                self.assertEqual(run.ending, WARD_STOCK_ENDING if return_for_guard else WARD_ENDING)
                if not return_for_guard:
                    self.assertEqual(run.guard_state, "left")

    def test_front_breach_and_immune_rescue_are_different_playable_routes(self):
        game = self.game
        for patient_zero, ending in ((False, BREACH_ENDING), (True, WARD_ENDING)):
            with self.subTest(patient_zero=patient_zero):
                game.begin(103)
                game.finish_intro()
                run = game.run_state
                run.patient_zero = patient_zero
                run.start_outbreak()
                area = self.enter_quarantine_finale(run, service=False)
                self.assertEqual("story_open_front" in game.options, not patient_zero)
                choice = "story_zero_ward" if patient_zero else "story_open_front"
                self.choose_quarantine_option(choice)
                run.position = game.slots.quarantine_doors[area]
                game.key(pygame.K_f)
                prefix = "cure_corridor_infected" if patient_zero else "ward_chase_"
                self.assertTrue(any(key.startswith(prefix) for key in run.actors))
                exit_key = game.cure_exit()
                run.position = (game.slots.side_entries[area] if exit_key == "side_exit" else game.rooms[area].entry)
                for key in run.ward_survivors:
                    run.actors[key].position = run.position
                game.key(pygame.K_f)
                self.assertEqual(run.ending, ending)
                game.end_time = 4.7
                game.draw((0, 0))

    def test_bite_transmission_and_full_restart(self):
        g = self.game
        run = g.run_state
        base = run.position
        run.actors = {
            "student": Actor("student", (base[0]+34, base[1]), status="joined", choice="join"),
            "attacker": Actor("hunter", (base[0]+37, base[1]), status="hostile", windup=.01, target="student"),
        }
        simulate(run, .02, pygame.Vector2(), False, lambda rect: False)
        self.assertEqual(run.actors["student"].status, "bitten")
        g.store.save(run)
        round_trip = g.store.load()
        self.assertEqual(round_trip.actors["student"].infection, INFECTION_SECONDS)
        run.actors["attacker"].area = "main_library"
        run.actors["student"].infection = .01
        simulate(run, .02, pygame.Vector2(), False, lambda rect: False)
        self.assertEqual(run.actors["student"].status, "turned")
        self.assertFalse(run.team)
        run.actors["student"].windup = .01
        run.actors["student"].target = "player"
        run.actors["student"].position = base
        g.update(.02)
        self.assertIsNone(run.death)
        self.assertGreater(run.infection_until, run.elapsed)
        g.update(1.36)
        self.assertEqual(run.death, "bite")
        self.assertEqual(g.scene, "death")
        self.assertIsNone(g.store.load())
        g.key(pygame.K_RETURN)
        self.assertEqual(g.scene,"setup")
        g.key(pygame.K_RETURN)
        self.assertNotEqual(run.seed, g.run_state.seed)
        self.assertEqual(g.run_state.position, g.slots.start)
        self.assertFalse(g.run_state.observations)
        self.assertTrue(g.run_state.intro)
        self.assertEqual(g.run_state.pack, dict.fromkeys(GEAR, 0))

    def test_weather_effects_apply_to_outdoor_movement_needs_and_detection(self):
        step = .1
        direction = pygame.Vector2(1, 0)
        runs = {
            kind: Run(2, (100, 100), weather_kind=kind)
            for kind in ("clear", "cloud", "rain", "storm", "fog")
        }
        for run in runs.values():
            simulate(run, step, direction, True, lambda _: False)
        clear_distance = runs["clear"].position[0] - 100
        self.assertAlmostEqual(runs["rain"].position[0] - 100, clear_distance * .9)
        self.assertAlmostEqual(runs["storm"].position[0] - 100, clear_distance * .8)
        self.assertGreater(runs["cloud"].stamina, runs["clear"].stamina)
        self.assertLess(runs["clear"].thirst, runs["cloud"].thirst)
        indoors = Run(2, (100, 100), area="education", weather_kind="storm")
        simulate(indoors, step, direction, True, lambda _: False)
        self.assertAlmostEqual(indoors.position[0] - 100, clear_distance)
        for kind, detected in (("clear", True), ("fog", False)):
            run = Run(2, (100, 100), weather_kind=kind)
            run.actors["observer"] = Actor("hunter", (270, 100), status="hostile")
            simulate(run, step, pygame.Vector2(), False, lambda _: False)
            self.assertEqual(run.actors["observer"].chasing, detected)
        for kind, detected in (("clear", True), ("rain", False)):
            run = Run(2, (100, 100), weather_kind=kind)
            run.actors["listener"] = Actor("hunter", (375, 100), status="hostile")
            simulate(run, step, direction, True, lambda _: False)
            self.assertEqual(run.actors["listener"].chasing, detected)

    def test_ctrl_crouching_and_running_change_footstep_detection(self):
        step = .1
        direction = pygame.Vector2(1, 0)
        modes = ((False, True, 335, False), (False, False, 335, True), (True, False, 365, True))
        positions = []
        for sprinting, crouching, enemy_x, detected in modes:
            run = Run(2, (100, 100), weather_kind="clear")
            listener = Actor("hunter", (enemy_x, 100), status="hostile")
            run.actors["listener"] = listener
            simulate(run, step, direction, sprinting, lambda _: False, crouching=crouching)
            positions.append(run.position[0])
            self.assertEqual(listener.chasing, detected)
        self.assertEqual(positions, sorted(positions))
        self.assertGreater(positions[1] - positions[0], 4)

        game = self.game
        pressed = {pygame.K_d, pygame.K_RCTRL, pygame.K_LSHIFT}
        with patch("pygame.key.get_pressed", return_value=type("Keys", (), {"__getitem__": lambda _, key: key in pressed})()):
            _, sprinting, crouching = game.movement_input()
        self.assertTrue(crouching)
        self.assertFalse(sprinting)

    def test_crouching_uses_bent_legs_indoors_and_outdoors(self):
        game = self.game
        run = game.run_state
        characters = game.world.characters
        appearance = game.profile.appearance
        tall = characters.sprite("right", 0, appearance)
        crouched = characters.sprite("right", 0, appearance, crouching=True)
        self.assertEqual(crouched.get_size(), tall.get_size())
        self.assertGreater(crouched.get_bounding_rect().top, tall.get_bounding_rect().top + 8)
        self.assertGreater(crouched.get_bounding_rect().width, tall.get_bounding_rect().width)
        walking = characters.sprite("right", 3, appearance, crouching=True)
        self.assertNotEqual(pygame.image.tobytes(walking, "RGBA"), pygame.image.tobytes(crouched, "RGBA"))
        keys = defaultdict(bool, {pygame.K_RCTRL: True})
        with patch("pygame.key.get_pressed", return_value=keys):
            for area, position in (("campus", game.slots.start), ("gym", game.rooms["gym"].entry)):
                with self.subTest(area=area):
                    run.area, run.position = area, position
                    game.update(.01)
                    self.assertTrue(game.crouching)
                    with patch.object(characters, "sprite", wraps=characters.sprite) as sprites:
                        game.draw_play((0, 0), False)
                        self.assertTrue(any(call.kwargs.get("crouching") for call in sprites.call_args_list))

    def test_weather_forecast_matches_saved_weather_and_next_transition(self):
        game = self.game
        run = game.run_state
        original = run.weather_kind
        self.assertIn(run.weather_until / MINUTE_SECONDS, range(6, 11))
        run.elapsed = run.weather_until - 5
        expected = run.next_weather()
        self.assertNotEqual(expected, original)
        game.store.save(run)
        restored = game.store.load()
        self.assertEqual((restored.weather, restored.weather_until, restored.next_weather()),
                         (original, run.weather_until, expected))
        with patch.object(game, "tr", wraps=game.tr) as translate:
            game.draw((0, 0))
        translate.assert_any_call("ui.weather_forecast", weather=game.tr("weather." + expected), seconds=5)
        restored.spend_time(5)
        self.assertEqual(restored.weather, expected)
        self.assertEqual(restored.weather_cycle, 1)
        self.assertIn((restored.weather_until - restored.elapsed) / MINUTE_SECONDS, range(6, 11))

    def test_pausing_protects_resource_countdown(self):
        g = self.game
        for need in ("hunger", "thirst"):
            g.begin(711)
            g.finish_intro()
            run = g.run_state
            setattr(run, need, .001)
            g.scene = "map"
            g.update(1)
            self.assertIsNone(run.death)
            g.scene = "play"
            g.update(.02)
            self.assertEqual(run.death, need)
            self.assertIsNone(g.store.load())

    def test_backpack_lists_every_item_and_quickbar_limits_visible_slots(self):
        game = self.game
        run = game.run_state
        for item in GEAR:
            run.add_gear(item)
        game.draw((0, 0))
        self.assertEqual(len(game.hotbar), 5)
        self.assertIn(GEAR.index("key"), game.hotbar)
        backpack = next(rect for rect, action, _ in game.buttons if action == "backpack")
        game.click(backpack.center, 1)
        self.assertEqual(game.scene, "backpack")
        game.draw((0, 0))
        slots = {action: rect for rect, action, _ in game.buttons if action.startswith("backpack_slot/")}
        self.assertEqual(set(slots), {f"backpack_slot/{index}" for index in range(len(GEAR))})
        elapsed = run.elapsed
        game.update(.1)
        self.assertEqual(run.elapsed, elapsed)

        game.key(pygame.K_b)
        self.assertEqual(game.scene, "play")
        game.draw((0, 0))
        self.assertEqual(len(game.hotbar), 5)
        self.assertIn(run.selected, game.hotbar)
        game.key(pygame.K_2)
        game.key(pygame.K_b)
        run.thirst = 45
        game.draw((0, 0))
        use_button = next(rect for rect, action, enabled in game.buttons if action == "backpack_use" and enabled)
        game.click(use_button.center, 1)
        self.assertEqual(game.scene, "play")
        self.assertEqual(run.pack["water"], 0)
        self.assertGreater(run.thirst, 45)

    def test_clicking_an_item_explains_it_without_using_it(self):
        game = self.game
        run = game.run_state
        run.add_gear("bandage")
        game.draw((0, 0))
        game.click(game.hotbar[GEAR.index("bandage")].center, 1)
        for language in ("zh_TW", "en"):
            game.localizer.set_language(language)
            tip = game.tr("gear_tip.bandage")
            with patch.object(game, "lines", wraps=game.lines) as lines:
                game.draw((0, 0))
            self.assertTrue(any(call.args[0] == tip for call in lines.call_args_list))
        self.assertEqual(run.pack["bandage"], 1)
        self.assertEqual(game.scene, "play")

    def test_knife_mouse_attacks_respect_hud_windup_and_recovery(self):
        game = self.game
        run = game.run_state
        run.selected = GEAR.index("knife")
        run.add_gear("knife")
        ray = pygame.Vector2(35, 0)
        camera = game.world.camera_for(*run.position)
        click = pygame.Vector2(run.position) - camera.topleft + ray
        enemy = Actor("hunter", tuple(pygame.Vector2(run.position) + ray), status="hostile", stunned=5)
        run.actors = {"target": enemy}
        game.draw((0, 0))

        def click_button(button, point):
            game.event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button), point)

        with patch.object(game, "collides", return_value=False):
            click_button(1, game.hotbar[run.selected].center)
            click_button(3, (1138, 111))
            self.assertEqual(enemy.weapon_damage, 0)
            self.assertIsNone(game.knife_windup)
            click_button(1, click)
            self.assertEqual(enemy.weapon_damage, 1)
            self.assertEqual(run.stamina, 89)
            click_button(3, click)
            self.assertIsNone(game.knife_windup)
            game.update(.30)
            click_button(3, click)
            self.assertIsNotNone(game.knife_windup)
            game.update(.20)
            self.assertEqual(enemy.weapon_damage, 1)
            game.update(.06)
            self.assertEqual(enemy.weapon_damage, 4)
            self.assertEqual(enemy.status, "gone")
            self.assertGreater(game.attack_ready - run.elapsed, .5)

    def test_thrown_debris_causes_injury_and_contamination(self):
        direction = pygame.Vector2(1, 0)
        healthy = Run(1, (100, 100))
        injured = Run(1, (100, 100))
        injured.projectiles.append(Projectile("campus", (85, 100), (350, 0), False, .1, .1))
        self.assertIn("throw_injury", simulate(injured, .045, pygame.Vector2(), False, lambda _: False))
        self.assertEqual(injured.infection_until, 0)
        after = injured.position[0]
        simulate(injured, .1, direction, False, lambda _: False)
        simulate(healthy, .1, direction, False, lambda _: False)
        self.assertAlmostEqual(injured.position[0]-after, (healthy.position[0]-100)*.8)

        infected = Run(2, (100, 100))
        infected.projectiles.append(Projectile("campus", (85, 100), (350, 0), True, .1, .1))
        self.assertIn("throw_infected", simulate(infected, .045, pygame.Vector2(), False, lambda _: False))
        self.assertIsNone(infected.death)
        simulate(infected, 1.4, pygame.Vector2(), False, lambda _: False)
        self.assertEqual(infected.death, "contamination")

    def test_bicycle_is_absent_and_blocked_side_exit_remains_distinct(self):
        game = self.game
        run = game.run_state
        self.assertNotIn("bike", GEAR)
        self.assertNotIn("bike", run.pack)
        self.assertFalse(any(cache.item == "bike" for cache in run.caches))

        building = "gym"
        run.area, run.position = building, game.slots.side_entries[building]
        gate = building + "/side"
        run.start_outbreak()
        run.actors = {"blocker": Actor("stalker", game.slots.side_exits[building], status="hostile", guard_door=gate)}
        self.assertTrue(game.blocked_door(gate))
        game.interact()
        self.assertEqual(run.area, building)
        run.position = game.rooms[building].entry
        game.interact()
        self.assertEqual(run.area, "campus")

    def test_side_entrances_connect_to_distinct_walkable_interiors(self):
        game = self.game
        for area, point in game.slots.side_entries.items():
            with self.subTest(area=area):
                room = game.rooms[area]
                outside = game.slots.side_exits[area]
                self.assertNotEqual(room.entry, point)
                self.assertFalse(room.hit(body(point)))
                self.assertTrue(walkable_steps(room.entry, point, room.hit))
                self.assertFalse(game.world.collides(body(outside)))
                self.assertLess(min(pygame.Vector2(outside).distance_to(cell)
                                    for cell in game.slots.reachable), 20)

    def test_thrower_telegraphs_and_takes_aim_before_projectile_flight(self):
        run = Run(3, (160, 100), area="gym")
        enemy = Actor("thrower", (20, 100), "gym", "hostile")
        run.actors["thrower"] = enemy
        notices = simulate(run, .05, pygame.Vector2(), False, lambda _: False)
        self.assertIn("throw_warning", notices)
        self.assertEqual(enemy.throw_target, (160, 100))
        self.assertFalse(run.projectiles)
        run.position = (160, 135)
        simulate(run, .8, pygame.Vector2(), False, lambda _: False)
        self.assertEqual(len(run.projectiles), 1)
        self.assertEqual(run.projectiles[0].velocity, (350, 0))
        for _ in range(40):
            simulate(run, .03, pygame.Vector2(), False, lambda _: False)
        self.assertEqual(run.injury_until, 0)

    def test_old_save_removes_light_items_and_converts_old_infected(self):
        from dataclasses import asdict
        payload = asdict(self.game.run_state)
        payload["pack"] = {"food": 1, "water": 0, "bat": 1, "lamp": 1, "cell": 3, "bike": 1}
        payload["selected"] = 5
        payload["riding"] = True
        payload["caches"].append(asdict(Cache("access/bike", "campus", (10, 10), "bike", container="bike")))
        payload["battery"], payload["lamp_on"] = 63, True
        payload["access_ready"] = False
        payload["actors"]["enemy_0"]["kind"] = "wanderer"
        payload["actors"]["enemy_0"]["health"] = 2
        old = Run.read(payload)
        self.game.slots.restore_access(old)
        self.assertEqual(old.actors["enemy_0"].kind, "hunter")
        self.assertEqual(tuple(old.pack), GEAR)
        self.assertEqual(GEAR[old.selected], "food")
        self.assertFalse(hasattr(old, "riding"))
        self.assertFalse(any(cache.item == "bike" for cache in old.caches))
        self.assertTrue(any(cache.item == "key" and cache.area not in old.locked for cache in old.caches))

    def test_old_bike_selection_resets_when_reading_current_gear_save(self):
        from dataclasses import asdict
        payload = asdict(self.game.run_state)
        payload["pack"] = {"food": 1, "water": 1, "key": 1, "bike": 1, "knife": 1, "bandage": 1}
        payload["selected"] = 3
        self.assertEqual(GEAR[Run.read(payload).selected], "food")

        payload["selected"] = 4
        self.assertEqual(GEAR[Run.read(payload).selected], "knife")

    def test_save_roundtrip_and_corrupt_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(directory)
            run = self.game.run_state
            run.area = "education"
            run.observe("evacuation")
            run.position = self.game.rooms["education"].entry
            run.caches[0].taken = True
            run.add_gear("food")
            store.save(run)
            loaded = store.load()
            self.assertEqual(loaded.seed, run.seed)
            self.assertEqual(loaded.area, "education")
            self.assertEqual(loaded.observations, ["evacuation"])
            self.assertTrue(loaded.caches[0].taken)
            self.assertEqual(loaded.pack, run.pack)
            (Path(directory) / "run.json").write_text("partial", encoding="utf-8")
            self.assertIsNone(store.load())
            self.assertEqual(len(list(Path(directory).glob("run.corrupt-*.json"))), 1)

    def test_resume_relocates_old_position_inside_restored_guest_house(self):
        g = self.game
        old_position = pygame.Rect(CAMPUS_BUILDINGS["faculty_housing"]["rect"].pixels()).center
        g.run_state.position = old_position
        g.run_state.trail = [old_position]
        g.run_state.observe("evacuation")
        g.store.save(g.run_state)
        g.resume_run = g.store.load()
        g.resume()
        self.assertFalse(g.world.collides(body(g.run_state.position)))
        self.assertLess(pygame.Vector2(old_position).distance_to(g.run_state.position), 130)
        self.assertFalse(g.run_state.trail)
        self.assertIn("evacuation", g.run_state.observations)

    def test_chinese_composition_enter_and_profile_save(self):
        g = self.game
        g.profile.tutorial_seen = False
        g.profile.name = "林"
        g.scene = "title"
        g.action("customize")
        g.action("confirm")
        self.assertTrue(g.name_focused)

        g.event(pygame.event.Event(pygame.TEXTEDITING, text="ㄑㄧㄥ", start=3, length=0), (0, 0))
        g.key(pygame.K_BACKSPACE)
        g.key(pygame.K_RETURN)
        self.assertEqual(g.scene, "profile")
        self.assertEqual(g.profile.name, "林")
        self.assertEqual(g.name_composition, "ㄑㄧㄥ")
        g.draw((0, 0))

        # The native Windows backend can queue an empty preedit and commit before Enter.
        g.event(pygame.event.Event(pygame.TEXTEDITING, text="", start=0, length=0), (0, 0))
        g.event(pygame.event.Event(pygame.TEXTINPUT, text="清華"), (0, 0))
        g.key(pygame.K_RETURN)
        self.assertEqual(g.profile.name, "林清華")
        self.assertEqual(g.scene, "profile")
        g.key(pygame.K_TAB)
        g.key(pygame.K_RETURN)
        self.assertEqual(g.scene,"setup")
        g.key(pygame.K_RETURN)
        self.assertEqual(g.scene, "tutorial")
        g.key(pygame.K_ESCAPE)
        self.assertEqual(g.scene, "intro")
        self.assertFalse(g.name_focused)
        self.assertEqual(g.store.profile().name, "林清華")
        self.assertTrue(g.store.profile().tutorial_seen)

    def test_tutorial_practice_is_isolated_and_can_be_replayed(self):
        g = self.game
        run = g.run_state
        before = run.elapsed, run.position, run.pack.copy()
        g.scene = "pause"
        g.action("tutorial")
        self.assertEqual(g.scene, "tutorial")
        start = g.tutorial_position.copy()
        with patch.object(g, "movement_input", return_value=(pygame.Vector2(1, 0), True, False)):
            g.update(.25)
        self.assertGreater(g.tutorial_position.x, start.x)
        self.assertEqual(g.tutorial_checks, {"move", "sprint"})
        g.key(pygame.K_RETURN)
        g.key(pygame.K_f)
        g.key(pygame.K_2)
        g.key(pygame.K_SPACE)
        self.assertTrue({"search", "use"} <= g.tutorial_checks)
        g.key(pygame.K_RETURN)
        g.key(pygame.K_m)
        g.key(pygame.K_j)
        self.assertTrue({"map", "journal"} <= g.tutorial_checks)
        g.key(pygame.K_RETURN)
        self.assertEqual(g.manual.page,"strike")
        g.key(pygame.K_ESCAPE)
        self.assertEqual(g.scene, "pause")
        self.assertEqual((run.elapsed, run.position, run.pack), before)

    def test_training_combat_is_isolated(self):
        g=self.game
        g.scene="pause"
        original=asdict(g.run_state)
        learned=set(g.unlocks.available)
        g.action("tutorial")
        def advance(frames):
            for _ in range(frames):g.update(1/60)
        def click(action):
            g.draw((0,0))
            box=next(rect for rect,key,on in g.buttons if on and key==action)
            g.click(box.center,1)
        click("lesson/3")
        g.click((805,370),1)
        self.assertNotIn("light",g.tutorial_checks)
        advance(25)
        g.click((805,370),3)
        advance(25)
        self.assertTrue(g.manual.complete("strike"))
        g.key(pygame.K_RETURN)
        r=g.manual.battle
        g.key(pygame.K_z)
        self.assertEqual((r.hp,r.infection),(85,10))
        advance(44)
        with patch.object(g,"mouse",return_value=(858,371)):
            g.key(pygame.K_x)
        self.assertGreater(r.enemies[0].marked,0)
        g.click((805,370),1)
        advance(10)
        self.assertTrue(g.manual.complete("tools"))
        g.key(pygame.K_RETURN)
        g.key(pygame.K_RETURN)
        self.assertEqual(g.manual.page,"draft")
        click("lesson/pick/2")
        self.assertFalse(g.manual.chosen)
        click("lesson/confirm")
        self.assertEqual(g.manual.chosen,"fire")
        g.key(pygame.K_RETURN)
        self.assertEqual(g.manual.battle.skill_order,["fire","arc","frost"])
        for key in (pygame.K_q,pygame.K_e,pygame.K_c):
            g.key(key)
            g.draw((0,0))
            advance(40)
        self.assertTrue(g.manual.complete("skills"))
        g.key(pygame.K_r)
        self.assertFalse(g.manual.complete("skills"))
        self.assertFalse(g.manual.battle.skill_wait)
        g.key(pygame.K_RETURN)
        advance(48)
        g.draw((0,0))
        g.key(pygame.K_SPACE)
        advance(95)
        self.assertTrue(g.manual.complete("dodge"))
        g.key(pygame.K_RETURN)
        self.assertEqual(g.scene,"pause")
        self.assertEqual(asdict(g.run_state),original)
        self.assertEqual(set(g.unlocks.available),learned)

    def test_task_list_identifies_progress_and_timed_events(self):
        g = self.game
        run = g.run_state
        g.key(pygame.K_j)
        self.assertEqual(g.scene, "journal")
        first, second, *_ = run.route
        story_titles = {"fixture." + step for step in run.route}

        def drawn_story_titles(translate):
            return [call.args[0] for call in translate.call_args_list
                    if call.args and call.args[0] in story_titles]

        with patch.object(g, "tr", wraps=g.tr) as translate:
            g.draw((0, 0))
        self.assertEqual(drawn_story_titles(translate), [])
        self.assertIsNone(g.map_goal_point())
        run.start_outbreak()
        with patch.object(g, "tr", wraps=g.tr) as translate:
            g.draw((0, 0))
        self.assertEqual(drawn_story_titles(translate), ["fixture." + first])
        previous_marker = g.map_goal_point()
        run.observe(first)
        self.assertEqual(run.goal, second)
        self.assertNotEqual(g.map_goal_point(), previous_marker)
        run.event_progress["mission"] = {
            "kind": "rescue_bat", "area": "education", "point": g.rooms["education"].entry,
            "until": run.elapsed + 19,
        }
        for language in ("zh_TW", "en"):
            g.localizer.set_language(language)
            with patch.object(g, "tr", wraps=g.tr) as translate:
                g.draw((0, 0))
            translate.assert_any_call("ui.quest_count", done=1, total=len(run.route))
            translate.assert_any_call("ui.quest_done")
            translate.assert_any_call("ui.quest_current")
            self.assertEqual(drawn_story_titles(translate), ["fixture." + first, "fixture." + second])
            translate.assert_any_call("ui.quest_timer", seconds=19)
        g.key(pygame.K_m)
        self.assertEqual(g.scene, "map")
        g.key(pygame.K_ESCAPE)
        self.assertEqual(g.scene, "journal")
        g.action("clue_log")
        self.assertEqual(g.scene, "clue_log")
        g.key(pygame.K_j)
        self.assertEqual(g.scene, "journal")

    def test_name_field_focus_paste_and_character_limit(self):
        g = self.game
        g.profile.name = ""
        self.addCleanup(setattr, g.profile, "name", "")
        g.action("confirm")
        g.key(pygame.K_TAB)
        g.event(pygame.event.Event(pygame.TEXTINPUT, text="略過"), (0, 0))
        self.assertEqual(g.profile.name, "")
        g.event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1), (600, 260))
        self.assertTrue(g.name_focused)
        with patch("pygame.scrap.get_text", return_value="清華大學\n甲乙丙丁戊己庚辛壬"):
            g.event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_v, mod=pygame.KMOD_CTRL), (0, 0))
        self.assertEqual(g.profile.name, "清華大學甲乙丙丁戊己庚辛")
        g.key(pygame.K_BACKSPACE)
        g.event(pygame.event.Event(pygame.TEXTINPUT, text="Z"), (0, 0))
        self.assertEqual(g.profile.name, "清華大學甲乙丙丁戊己庚Z")
        g.action("cancel_profile")
        self.assertFalse(g.name_focused)

    def test_outdoor_facades_have_localized_nameplates(self):
        g = self.game
        for language in ("zh_TW", "en"):
            g.localizer.set_language(language)
            for key in ("delta_hall", "main_library", "education", "general_4", "ren_hall", "faculty_housing"):
                with self.subTest(language=language, building=key):
                    g.run_state.position = g.building_entrances[key]
                    with patch.object(g, "words", wraps=g.words) as render:
                        g.draw((0, 0))
                    self.assertIn(g.campus_name(key), [call.args[0] for call in render.call_args_list])

    def test_oblique_first_floors_keep_controls_aligned_and_delta_reachable(self):
        g = self.game
        run = g.run_state
        self.assertEqual(set(g.first_floors), set(g.rooms))
        for key, floor in g.first_floors.items():
            origin = pygame.Vector2(g.rooms[key].entry)
            for axis in (pygame.Vector2(1, 0), pygame.Vector2(0, -1)):
                screen = floor.point(origin + floor.move_direction(axis)) - floor.point(origin)
                self.assertLess(screen.normalize().distance_to(axis), .001)
        delta = g.rooms["delta_hall"]
        cells = g.slots.walkable_cells(delta.entry, 8, delta.hit)
        for label, point in delta.labels:
            with self.subTest(place=label):
                self.assertLess(min(pygame.Vector2(point).distance_to(cell) for cell in cells), 15)
        run.position = g.slots.doors["delta_hall"]
        run.add_gear("key")
        g.key(pygame.K_f)
        self.assertEqual(run.area, "delta_hall")
        run.position = g.slots.side_entries["delta_hall"]
        g.key(pygame.K_f)
        self.assertEqual(run.area, "campus")
        self.assertTupleEqual(tuple(run.position), tuple(g.slots.side_exits["delta_hall"]))

    def test_every_first_floor_station_is_reachable_and_uses_its_effect_once(self):
        g = self.game
        run = g.run_state
        run.blackout = True
        for area, stations in g.stations.items():
            with self.subTest(building=area):
                self.assertTrue(stations)
            for station in stations.values():
                with self.subTest(station=station.key):
                    self.assertNotEqual(station.effect, "guide")
                    run.area, run.position = area, station.point
                    run.stamina = run.thirst = 45
                    pack_before = run.pack.copy()
                    self.assertFalse(g.rooms[area].hit(body(station.point)))
                    g.scene = "play"
                    g.key(pygame.K_f)
                    self.assertIn("station/"+station.key,g.options)
                    for language in ("zh_TW","en"):
                        g.localizer.set_language(language)
                        for field in ("title","action","result"):
                            self.assertFalse(g.tr(station.text(field)).startswith("["))
                    g.key(pygame.K_1)
                    self.assertEqual(g.card[1],station.text("result"))
                    self.assertIn(station.key,run.station_uses)
                    if station.effect == "gear":
                        self.assertEqual(run.pack[station.value],pack_before[station.value]+1)
                    elif station.effect == "refill":
                        self.assertEqual(run.thirst,83)
                    elif station.effect == "rest":
                        self.assertEqual(run.stamina,85)
                    elif station.effect == "latch":
                        door = area + ("/side" if station.value == "side" else "")
                        self.assertEqual(run.latched[door],run.elapsed+40)
                    pack_after = run.pack.copy()
                    g.resolve("station/"+station.key)
                    self.assertEqual(g.card[1],"station.used")
                    self.assertEqual(run.pack,pack_after)
        self.assertEqual(g.store.load().station_uses,run.station_uses)

    def test_expanded_floor_supplies_are_added_to_an_existing_run_once(self):
        import json
        from nthu_adventure.constants import DATA_DIR

        g = self.game
        run = g.run_state
        new_areas = set(json.loads((DATA_DIR / "additional_floors.json").read_text(encoding="utf-8")))
        run.caches = [cache for cache in run.caches if cache.area not in new_areas]
        original = run.caches.copy()
        original[0].taken = True
        g.slots.restore_supplies(run)
        self.assertEqual({cache.area for cache in run.caches}, set(g.rooms))
        self.assertEqual(run.caches[:len(original)],original)
        count = len(run.caches)
        g.slots.restore_supplies(run)
        self.assertEqual(len(run.caches),count)
        self.assertTrue(run.caches[0].taken)

    def test_map_lists_every_building_and_selects_its_pin(self):
        g = self.game
        g.key(pygame.K_m)
        g.map_zoom = False
        for language in ("zh_TW", "en"):
            g.localizer.set_language(language)
            g.map_page = 0
            listed = set()
            for _ in range((len(g.map_points) + MAP_PAGE_SIZE - 1) // MAP_PAGE_SIZE):
                with patch.object(g, "button", wraps=g.button) as button:
                    g.draw((0, 0))
                for call in button.call_args_list:
                    title, action = call.args[1:3]
                    if action.startswith("map_pin/"):
                        key = action.split("/", 1)[1]
                        self.assertEqual(title, g.landmark_name(key))
                        self.assertFalse(title.startswith("["))
                        listed.add(key)
                g.key(pygame.K_PAGEDOWN)
            self.assertTrue(CAMPUS_BUILDINGS.keys() <= listed)
        _, bounds, rect, scale = g.map_layer()
        pins = g.map_pin_positions(bounds, rect, scale)
        g.event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1), pins["faculty_housing"])
        self.assertEqual(g.map_selected, "faculty_housing")
        self.assertEqual(g.map_page, list(pins).index("faculty_housing") // MAP_PAGE_SIZE)
        g.action("zoom")
        self.assertEqual(g.map_page, 0)
        self.assertEqual(g.scene, "map")
        g.action("zoom")
        g.map_selected = None

    def test_field_map_changes_with_blackout_and_only_tracks_seen_actors(self):
        game = self.game
        state = game.run_state
        day, bounds, rect, scale = game.map_layer()
        x, y = state.position
        state.actors = {
            "seen": Actor("hunter", (x - 32, y), status="hostile"),
            "hidden": Actor("hidden", (x - 52, y), status="hostile", concealed=True),
            "dormant": Actor("hunter", (x - 65, y), status="dormant", spawn_delay=99),
            "far": Actor("hunter", (x - 510, y), status="hostile"),
            "occluded": Actor("hunter", (x - 100, y), status="hostile"),
        }
        game.record_sightings()
        self.assertFalse(game.map_sightings)
        state.start_outbreak()
        field, field_bounds, field_rect, field_scale = game.map_layer()
        self.assertNotEqual(day.get_at((0, 0)), field.get_at((0, 0)))
        self.assertEqual((field_bounds, field_rect, field_scale), (bounds, rect, scale))
        with patch.object(game.world, "collides", side_effect=lambda box: box.centerx < x - 80):
            game.record_sightings()
            self.assertEqual(set(game.map_sightings), {"seen"})
            state.actors["seen"].concealed = True
            state.elapsed += SIGHTING_SECONDS + 1
            game.record_sightings()
            self.assertFalse(game.map_sightings)

    def test_opening_map_shows_landmarks_before_crisis_markers(self):
        game = self.game
        state = game.run_state
        state.locked = ["education"]
        game.map_zoom = True
        game.key(pygame.K_m)
        for phase, crisis in (("normal", False), ("blackout", False), ("outbreak", True)):
            with self.subTest(phase=phase):
                if phase == "blackout":
                    state.blackout = True
                elif phase == "outbreak":
                    state.start_outbreak()
                    game.key(pygame.K_m)
                    game.notify("route.outbreak")
                    game.action("map")
                    self.assertFalse(game.persistent_hint)
                with patch("nthu_adventure.survival_game.icon", wraps=icon) as draw:
                    game.draw((0, 0))
                symbols = {call.args[1] for call in draw.call_args_list}
                self.assertIn("player", symbols)
                self.assertEqual("lock" in symbols, crisis)
                self.assertEqual("waypoint" in symbols, crisis)
                if not crisis:
                    self.assertIn("campus", symbols)
                    rows = {action for _, action, _ in game.buttons}
                    self.assertTrue({"map_pin/gate", "map_pin/lawn", "map_pin/lake"} <= rows)

    def test_removed_boards_do_not_offer_interactions(self):
        for area, removed in (("education", "class_notice"), ("xin_hall", "board")):
            with self.subTest(area=area):
                game = self.game
                game.run_state.area = area
                keys = {key for _, key, _ in game.interactions()}
                self.assertNotIn(removed, keys)
                self.assertIn("exit", keys)
                if area == "education":
                    self.assertNotIn("exhibit", keys)
                    hall = game.rooms[area].sections["room.113"]
                    game.run_state.position = hall.approach
                    game.key(pygame.K_f)
                    self.assertIn("exhibit", {key for _, key, _ in game.interactions()})

    def test_night_lighting_stays_readable_across_the_view(self):
        game = self.game
        run = game.run_state
        game.canvas.fill((180, 180, 180))
        game.weather_fx("clear", True, 1200)
        center = game.canvas.get_at((640, 360))
        self.assertEqual(game.canvas.get_at((0, 0)), center)
        self.assertEqual(game.canvas.get_at((1279, 719)), center)
        self.assertGreater(min(center[:3]), 100)
        self.assertNotIn("lamp", run.pack)
        self.assertNotIn("cell", run.pack)

    def test_weather_changes_outdoor_scenes_and_leaves_indoor_views_dry(self):
        game = self.game
        run = game.run_state
        run.position = game.slots.lake
        run.storm_until = 0
        weather_types = ("clear", "cloud", "rain", "storm", "fog", "snow")
        samples = ((150, 80), (286, 128), (640, 360), (810, 202), (1150, 525))

        def pixels(kind):
            run.weather_kind = kind
            with patch("pygame.time.get_ticks", return_value=1380):
                game.draw_play((0, 0), False)
            return tuple(game.canvas.get_at(point)[:3] for point in samples)

        outdoor = {kind: pixels(kind) for kind in weather_types}
        self.assertEqual(len(set(outdoor.values())), len(weather_types))
        self.assertGreater(sum(outdoor["clear"][0]), sum(outdoor["cloud"][0]))
        self.assertLess(sum(outdoor["storm"][0]), sum(outdoor["rain"][0]))
        run.area = "education"
        run.position = game.rooms[run.area].entry
        with patch.object(game.weather_art, "draw", wraps=game.weather_art.draw) as airborne_weather:
            self.assertNotEqual(pixels("clear"), pixels("storm"))
            airborne_weather.assert_not_called()

        game.canvas.fill((66, 75, 71))
        focus = (275, 360)
        game.weather_fx("fog", True, 1380, focus=focus)
        near = game.canvas.get_at(focus)
        far = game.canvas.get_at((1160, 360))
        self.assertGreater(sum(far[:3]), sum(near[:3]) + 20)
        self.assertGreater(min(near[:3]), 40)

    def test_snow_slows_movement_and_night_forecast_excludes_clear(self):
        run = Run(21, (100, 100), weather_kind="snow")
        clear = Run(21, (100, 100), weather_kind="clear")
        for state in (run, clear):
            simulate(state, .25, pygame.Vector2(1, 0), False, lambda _: False)
        self.assertLess(run.position[0], clear.position[0])
        clear.start_outbreak()
        self.assertEqual(clear.weather, "cloud")
        for cycle in range(30):
            clear.weather_cycle = cycle
            self.assertNotEqual(clear.next_weather(), "clear")
        self.assertEqual(run.weather, "snow")

    def test_blackout_dims_indoor_walkways_until_backup_power_is_on(self):
        game = self.game
        run = game.run_state
        run.area = "materials_tech"
        room = game.rooms[run.area]
        run.position = room.event_point
        floor = game.first_floors[run.area]
        points = [tuple(map(round, floor.point(point))) for point in (room.entry, room.story_point)]

        def walkway_pixels():
            game.draw_interior(floor, 1200, game.closed_sections())
            return [game.canvas.get_at(point)[:3] for point in points]

        lit = walkway_pixels()
        run.blackout = True
        dim = walkway_pixels()
        for ambient, blackout in zip(lit, dim, strict=True):
            self.assertLess(sum(blackout), sum(ambient) * .73)
            self.assertGreater(min(blackout), 58)
        run.station_uses.append("mt_foyer")
        for ambient, blackout, restored in zip(lit, dim, walkway_pixels(), strict=True):
            self.assertGreater(sum(restored), sum(blackout))
            self.assertGreater(sum(restored), sum(ambient) * .92)

    def test_indoor_actor_and_interaction_remain_visible_behind_a_wall(self):
        game = self.game
        run = game.run_state
        run.area = "materials_tech"
        run.position = game.rooms[run.area].entry
        station = game.stations[run.area]["mt_foyer"]
        self.assertFalse(visible(run.position, station.point, game.collides))
        enemy = Actor("hunter", station.point, area=run.area, status="hostile")
        run.actors["behind_wall"] = enemy
        projected = game.first_floors[run.area].point(station.point)
        with patch.object(game.world.characters, "draw_zombie") as draw_zombie:
            with patch("pygame.draw.polygon", wraps=pygame.draw.polygon) as draw_polygon:
                game.draw_play((0, 0), hud=True)
        self.assertTrue(any(call.args[2] is enemy for call in draw_zombie.call_args_list))
        self.assertTrue(any(call.args[1] == BLUE and call.args[2][0] == (projected.x, projected.y-8)
                            for call in draw_polygon.call_args_list))
        self.assertNotIn(game.nearest(), [("station", station.key, station.point)])

    def test_classroom_door_hides_contents_until_opened_and_saves_its_state(self):
        game = self.game
        run = game.run_state
        run.area = "delta_hall"
        room = game.rooms[run.area]
        section = room.sections["room.delta_105"]
        run.position = section.approach
        target = section.bounds.center
        enemy = Actor("hunter", target, area=run.area, status="hostile")
        run.actors["inside_105"] = enemy
        self.assertTrue(game.collides(body(target)))
        self.assertEqual(game.nearest(), ("room_door", section.label, section.approach))
        floor = game.first_floors[run.area]
        center = floor.point(run.position) * INDOOR_MINIMAP_SCALE
        offset = pygame.Vector2(MINIMAP_PANEL.center) - (round(center.x), round(center.y))
        point = tuple(map(round, offset + floor.point(target)*INDOOR_MINIMAP_SCALE))
        self.assertTrue(MINIMAP_PANEL.inflate(-12, -12).collidepoint(point))
        with patch.object(game.world.characters, "draw_zombie") as draw_enemy:
            game.draw_play((0, 0), hud=True)
            draw_enemy.assert_not_called()
            self.assertEqual(game.canvas.get_at(point)[:3], (29, 39, 41))
            game.key(pygame.K_f)
            game.draw_play((0, 0), hud=True)
            self.assertTrue(any(call.args[2] is enemy for call in draw_enemy.call_args_list))
            self.assertNotEqual(game.canvas.get_at(point)[:3], (29, 39, 41))
        self.assertFalse(game.collides(body((398, 138))))
        self.assertIn(room.sections["room.delta_106"], game.closed_sections())
        self.assertEqual(game.store.load().open_rooms[run.area], [section.label])

    def test_minimap_pans_around_the_player_in_campus_and_inside(self):
        game = self.game
        run = game.run_state
        frame = MINIMAP_PANEL.inflate(-12, -12)
        for area, positions in (
            ("campus", (game.slots.start, game.slots.lawn)),
            ("delta_hall", (game.rooms["delta_hall"].entry, game.rooms["delta_hall"].story_point)),
        ):
            with self.subTest(area=area):
                run.area = area
                rendered = []
                for point in positions:
                    run.position = point
                    game.draw_minimap()
                    self.assertEqual(game.canvas.get_at(frame.center)[:3], GOLD)
                    self.assertEqual(game.canvas.get_clip(), game.canvas.get_rect())
                    rendered.append(pygame.image.tobytes(game.canvas.subsurface(frame), "RGB"))
                self.assertNotEqual(*rendered)

    def test_minimap_points_to_an_evacuation_exit_outside_the_local_view(self):
        game = self.game
        run = game.run_state
        run.area = "delta_hall"
        for step in tuple(run.route)[:-1]:
            run.observe(step)
        run.route["sealed"] = run.area
        run.cure_plan = "stock"
        room = game.rooms[run.area]
        floor = game.first_floors[run.area]
        frame = MINIMAP_PANEL.inflate(-12, -12)
        exit_point = floor.point(room.entry)
        run.position = next(point for point in game.slots.walkable_cells(room.entry, 32, room.hit)
                            if abs((floor.point(point) - exit_point).x * INDOOR_MINIMAP_SCALE) > frame.width / 2)
        with patch("pygame.draw.polygon", wraps=pygame.draw.polygon) as polygon:
            game.draw_minimap()
        arrow = next(call.args[2] for call in polygon.call_args_list
                     if len(call.args) == 4 and call.args[1] == GOLD and call.args[3] == 1)
        self.assertTrue(all(frame.collidepoint(point) for point in arrow))

    def test_minimap_shows_revealed_main_and_event_targets_in_both_areas(self):
        game = self.game
        run = game.run_state
        frame = MINIMAP_PANEL.inflate(-12, -12)
        for step, place in run.route.items():
            if place in game.rooms:
                break
            run.observe(step)
        area = run.goal_area
        room = game.rooms[area]
        run.position = game.slots.doors[area]
        with patch.object(game, "draw_minimap_target", wraps=game.draw_minimap_target) as targets:
            game.draw_minimap()
            targets.assert_not_called()
            run.start_outbreak()
            distant = max(game.slots.doors.values(), key=pygame.Vector2(run.position).distance_to)
            run.event_progress["mission"] = {"area": "campus", "point": distant}
            game.draw_minimap()
            main, event = targets.call_args_list
            self.assertEqual(main.args[2:], (GOLD, "goal"))
            self.assertEqual(event.args[2:], (BLUE, "waypoint"))
            self.assertLess(main.args[1].distance_to(frame.center), 2)
            self.assertFalse(frame.collidepoint(event.args[1]))

            targets.reset_mock()
            run.area, run.position = area, room.story_point
            run.event_progress["mission"] = {"area": area, "point": room.entry}
            game.draw_minimap()
            main, event = targets.call_args_list
            self.assertLess(main.args[1].distance_to(frame.center), 2)
            self.assertNotEqual(main.args[1], event.args[1])

    def test_companion_regroups_around_a_wall_and_crosses_distant_escort(self):
        wall = pygame.Rect(110, 0, 25, 260)
        run = Run(11, (220, 120))
        actor = Actor("student", (44, 120), status="joined", choice="escort")
        run.actors["escort"] = actor
        for _ in range(18):
            simulate(run, .1, pygame.Vector2(), False, wall.colliderect)
        self.assertLess(pygame.Vector2(actor.position).distance_to(run.position), 65)
        self.assertFalse(wall.colliderect(body(actor.position)))
        actor.position = (900, 900)
        change_area(run, "education", (176, 394), self.game.rooms["education"].hit)
        self.assertEqual(actor.area, run.area)
        self.assertLess(pygame.Vector2(actor.position).distance_to(run.position), 65)

    def test_companion_can_betray_player_or_be_left_as_a_decoy(self):
        run = Run(11, (110, 100), outbreak=True, outbreak_at=0)
        traitor = Actor("stranger", (99, 100), status="joined", choice="trust", carried=True)
        enemy = Actor("hunter", (180, 100), status="hostile")
        run.actors = {"stranger": traitor, "enemy": enemy}
        notices = simulate(run, .1, pygame.Vector2(), False, lambda rect: False)
        self.assertIn("companion_betrayal/stranger", notices)
        self.assertGreater(run.position[0], 110)
        self.assertGreater(run.stagger_until, run.elapsed)
        self.assertFalse(run.team)

        game = self.game
        run = game.run_state
        run.start_outbreak()
        x, y = run.position
        companion = Actor("student", (x-27, y), status="joined", choice="join")
        enemy = Actor("hunter", (x-68, y), status="hostile", target="player", windup=.4)
        run.actors = {"student": companion, "enemy": enemy}
        with patch.object(game, "collides", return_value=False):
            game.key(pygame.K_h)
            self.assertIn("divert_companion/student", game.options)
            game.key(pygame.K_1)
            simulate(run, .05, pygame.Vector2(), False, game.collides)
        self.assertFalse(run.team)
        self.assertEqual(companion.choice, "abandoned")
        self.assertEqual(enemy.target, "student")
        self.assertEqual(game.store.load().actors["student"].choice, "abandoned")

    def test_title_rain_moves_and_waiting_indoor_npc_stays_still(self):
        game = self.game
        game.scene = "title"
        with patch("pygame.time.get_ticks", return_value=100):
            game.draw((0, 0))
        first = game.canvas.copy()
        with patch("pygame.time.get_ticks", return_value=400):
            game.draw((0, 0))
        self.assertNotEqual(pygame.image.tobytes(first, "RGB"), pygame.image.tobytes(game.canvas, "RGB"))
        game.scene = "play"
        state = game.run_state
        state.area = "education"
        state.position = game.rooms[state.area].entry
        state.actors["student"].moving = True
        with patch("pygame.time.get_ticks", return_value=150):
            game.draw_play((0, 0), False)
        first = game.canvas.copy()
        with patch("pygame.time.get_ticks", return_value=460):
            game.draw_play((0, 0), False)
        self.assertEqual(pygame.image.tobytes(first, "RGB"), pygame.image.tobytes(game.canvas, "RGB"))

    def test_audio_stays_active_across_transitions_and_recovers_dropped_loop(self):
        game = self.game
        game.profile.sound = True
        game.scene = "title"
        game.update_audio(.3)
        self.assertGreater(game.audio.levels["dusk"], 0)
        game.run_state.blackout = True
        game.scene = "incident"
        game.update_audio(.05)
        self.assertGreater(game.audio.levels["dusk"], 0)
        self.assertGreater(game.audio.levels["night"], 0)
        game.audio.channels["night"].stop()
        game.update_audio(.05)
        self.assertTrue(game.audio.channels["night"].get_busy())
        game.scene = "ending"
        game.update_audio(.05)
        self.assertGreater(game.audio.levels["arrival"], 0)
        self.assertFalse(hasattr(game.audio, "speak"))

    def test_score_is_audible_without_clipping_or_boosting_rain(self):
        game = self.game
        for name in ("dusk", "night", "pursuit", "arrival"):
            with self.subTest(track=name):
                samples = array("h", game.audio.tracks[name].get_raw())
                rms = math.sqrt(sum(value * value for value in samples) / len(samples)) / 32768
                self.assertGreater(rms, .09)
                self.assertLess(max(map(abs, samples)), 26000)
        rain = array("h", game.audio.tracks["rain"].get_raw())
        self.assertLess(max(map(abs, rain)), 1000)

    def test_character_options_and_late_distinct_mutations(self):
        game = self.game
        game.action("style/gender/0")
        male = game.world.characters.sprite("down", 0, game.profile.appearance)
        game.action("style/gender/1")
        female = game.world.characters.sprite("down", 0, game.profile.appearance)
        self.assertNotEqual(pygame.image.tobytes(male, "RGBA"), pygame.image.tobytes(female, "RGBA"))
        game.settings_save()
        self.assertEqual(game.store.profile().appearance["gender"], 1)
        run = game.run_state
        seeds = {Run(seed, (0, 0)).mutation_kind: seed for seed in range(20)}
        self.assertEqual(seeds.keys(), set(MUTATIONS))
        self.assertEqual(game.slots.new(run.seed).mutation_kind, run.mutation_kind)
        for kind, seed in seeds.items():
            with self.subTest(mutation=kind):
                run = game.slots.new(seed)
                variants = [actor for key, actor in run.actors.items() if key.startswith("mutation_phase_")]
                self.assertEqual(len(variants), 3)
                self.assertEqual({actor.kind for actor in variants}, {kind})
                self.assertEqual(run.infection_phase, 0)
                run.start_outbreak()
                self.assertEqual(run.infection_phase, 1)
                run.elapsed = SPREAD_DELAY
                run.release_infected()
                self.assertEqual(run.infection_phase, 2)
                self.assertTrue(all(actor.status == "dormant" for actor in variants))
                if kind == "hidden":
                    run.area = variants[0].area
                run.elapsed = MUTATION_DELAY
                self.assertEqual(run.infection_phase, 3)
                run.release_infected()
                if kind == "hidden":
                    self.assertEqual(variants[0].status, "dormant")
                    self.assertTrue(all(actor.concealed for actor in variants))
                    run.area = "campus"
                    run.release_infected()
                self.assertTrue(all(actor.status == "hostile" for actor in variants))
        art = game.world.characters
        self.assertLess(art.zombie_sprite("hidden", "down", 0, False).get_height(),
                        art.zombie_sprite("thrower", "down", 0, False).get_height())

    def test_trail_mutation_tracks_a_turn_after_losing_sight(self):
        wall = pygame.Rect(170, 70, 22, 60)
        run = Run(1, (230, 100))
        run.start_outbreak()
        run.elapsed = MUTATION_DELAY
        run.trail = [(100, 100), (132, 150), (172, 157), (210, 160), run.position]
        for key in ("base_stalker", "mutation_phase_0"):
            run.actors[key] = Actor("stalker", (100, 100), status="hostile",
                                    last_seen=(145, 100), linger=3)
        simulate(run, .25, pygame.Vector2(), False, wall.colliderect)
        self.assertEqual(run.actors["base_stalker"].position[1], 100)
        self.assertGreater(run.actors["mutation_phase_0"].position[1], 100)

    def test_map_warns_before_guards_occupy_entrances(self):
        g = self.game
        run = g.run_state
        guards = [actor.guard_door for actor in run.actors.values() if actor.guard_door]
        self.assertGreaterEqual(len(guards), 2)
        self.assertTrue(all(door.partition("/")[0] in g.slots.side_exits for door in guards))
        run.start_outbreak()
        g.open_map()
        with patch("nthu_adventure.survival_game.icon", wraps=icon) as paint:
            g.draw((0, 0))
        self.assertTrue(any(args[1] == "gate_watch" for args, _ in paint.call_args_list))
        self.assertFalse(any(g.blocked_door(door) for door in guards))
        run.elapsed = run.outbreak_at + SPREAD_DELAY
        run.release_infected()
        self.assertTrue(all(g.blocked_door(door) for door in guards))
        with patch("nthu_adventure.survival_game.icon", wraps=icon) as paint:
            g.draw((0, 0))
        self.assertTrue(any(args[1] == "gate_blocked" for args, _ in paint.call_args_list))

    def test_supply_interaction_reveals_contents_only_once(self):
        game = self.game
        state = game.run_state
        cache = next(cache for cache in state.caches if cache.item == "water")
        self.assertFalse(any(kind == "cache" and key == cache.id for kind, key, _ in game.interactions()))
        state.area, state.position = cache.area, cache.position
        self.assertIn(cache.container, ("drawer", "shelf", "cabinet"))
        self.assertEqual(state.pack["water"], 0)
        game.interact()
        self.assertEqual(state.pack["water"], 1)
        game.interact()
        self.assertEqual(state.pack["water"], 1)
        self.assertTrue(cache.taken)

    def test_pursuers_use_the_same_door_with_a_grace_period(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        building = "education"
        run.add_gear("key")
        door = game.slots.doors[building]
        run.position = door
        start = next(point for point in game.slots.reachable
                     if 55 < pygame.Vector2(door).distance_to(point) < 95
                     and not game.world.collides(body(point)))
        # Put the pursuer at the threshold to make line-of-sight deterministic.
        chasing = Actor("hunter", tuple(door), status="hostile", target="player", chasing=True)
        waiting = Actor("hunter", start, status="hostile")
        run.actors = {"first": chasing, "second": waiting}
        game.profile.scares = True
        game.interact()
        self.assertEqual(run.area, building)
        self.assertEqual(chasing.area, building)
        self.assertEqual(waiting.area, "campus")
        self.assertGreater(chasing.entry_delay, 1)
        self.assertFalse(game.rooms[building].hit(body(chasing.position)))
        for _ in range(28):
            game.update(.05)
        self.assertIsNone(run.death)
        self.assertEqual(chasing.entry_delay, 0)
        self.assertGreater(game.scare_time, 0)
        game.draw((0, 0))
        game.action("scares")
        self.assertEqual(game.scare_time, 0)
        game.profile.scares = True

    def test_latched_door_excludes_pursuer_and_is_saved(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        building = "education"
        run.add_gear("key")
        door = game.slots.doors[building]
        run.position = door
        run.latched[building] = run.elapsed + 20
        enemy = Actor("hunter", tuple(door), status="hostile", target="player", chasing=True)
        run.actors = {"first": enemy}
        game.interact()
        self.assertEqual(run.area, building)
        self.assertEqual(enemy.area, "campus")
        self.assertEqual(game.store.load().latched, run.latched)

    def test_run_catalogs_match(self):
        catalogs = self.game.localizer.catalogs
        keys = [{key for key in catalog if key.startswith("survival.")} for catalog in catalogs.values()]
        self.assertEqual(*keys)
        self.assertGreater(len(keys[0]), 100)


if __name__ == "__main__":
    unittest.main()
