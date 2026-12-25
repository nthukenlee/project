import os
from collections import Counter
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame

from nthu_adventure.expedition import (
    DARK_MINUTE, DECISIONS, DEMO_ROOMS, DEMO_STEPS, ENEMY_SPEED, EVENTS, EXTRA_CLUES, MAIN_STEPS, MAX_OUTDOOR_EVENTS, MAX_ROUTE_STOPS,
    MIN_OUTDOOR_EVENTS, MIN_ROUTE_STOPS, MINUTE_SECONDS, OUTBREAK_SITES, OUTDOOR_CLUES,
    OUTDOOR_POINTS, ROOM_EVENTS, SIGNAL_MINUTE, START_MINUTE, STOP_MINUTE,
    Encounter, choose_events, demo_route, main_route, outbreak_site, valid_route,
)
from nthu_adventure.survival import Run, body, nearby_targets, simulate, Actor
from nthu_adventure.survival_game import Game, INCIDENT_LENGTH, INTRO_LENGTH, INTRO_WEATHER_AT, MAP_FOCUS


class ExpeditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.game = Game(Path(cls.temp.name))
        cls.addClassCleanup(cls.temp.cleanup)
        cls.addClassCleanup(pygame.quit)
        cls.addClassCleanup(cls.game.audio.close)

    def setUp(self):
        self.game.begin(103)
        self.game.finish_intro()

    def test_seeded_events_use_every_variant_and_compatible_distinct_people(self):
        seen, casts, counts = set(), set(), set()
        for seed in range(100):
            plan = choose_events(seed)
            seen.update(event.event for event in plan.values())
            casts.add(tuple(event.person for event in plan.values()))
            self.assertEqual(len(set(event.person for event in plan.values())), len(plan))
            self.assertEqual(len({event.actor_id for event in plan.values()}), len(plan))
            indoor_choices = Counter(
                tuple(sorted(choice["operation"] for choice in EVENTS[plan[area].event]["choices"].values()))
                for area in ROOM_EVENTS
            )
            self.assertGreaterEqual(len(indoor_choices), 27)
            outdoors = sum(key in OUTDOOR_POINTS for key in plan)
            counts.add(outdoors)
            self.assertEqual(len(plan), len(ROOM_EVENTS) + outdoors)
            for event in plan.values():
                self.assertIn(event.role, EVENTS[event.event]["roles"])
        self.assertEqual(seen, {event for options in ROOM_EVENTS.values() for event in options} | OUTDOOR_POINTS.keys())
        self.assertEqual(len(casts), 100)
        self.assertEqual(counts, set(range(MIN_OUTDOOR_EVENTS, MAX_OUTDOOR_EVENTS + 1)))
        self.assertEqual(choose_events(41), choose_events(41))

    def test_old_unseen_delta_event_is_replaced_without_rewriting_a_resolved_event(self):
        previous = {
            "delta_hall": Encounter("classroom_route", "student", 1),
            "general_2": Encounter("classroom_route", "student", 2, "resolved", 1072, "route_marked"),
        }
        plan = choose_events(41, previous)
        self.assertIn(plan["delta_hall"].event, ROOM_EVENTS["delta_hall"])
        self.assertEqual(plan["general_2"], previous["general_2"])

    def test_indoor_event_options_have_playable_and_localized_results(self):
        game = self.game
        self.addCleanup(game.localizer.set_language, game.localizer.language)
        state = game.run_state
        state.start_outbreak()
        state.blackout = True
        state.elapsed = 95
        state.hunger = state.thirst = 45
        state.injury_until = state.elapsed + 35
        state.pack["food"] = state.pack["water"] = 2
        state.add_gear("knife")  # The bat belongs to the combat loadout.
        baseline = deepcopy(state)
        for area, events in ROOM_EVENTS.items():
            for event_id in events:
                for option, choice in EVENTS[event_id]["choices"].items():
                    with self.subTest(area=area, event=event_id, option=option):
                        run = game.run_state = deepcopy(baseline)
                        run.area, run.position = area, game.rooms[area].event_point
                        event = Encounter(event_id, EVENTS[event_id]["roles"][0], 0, clock=run.minute)
                        run.encounters[area] = event
                        game.scene = "play"
                        game.key(pygame.K_f)
                        action = f"event_{option}/{area}"
                        self.assertIn(action, game.options)
                        for locale in ("zh_TW", "en"):
                            game.localizer.set_language(locale)
                            self.assertFalse(game.encounters.option_label(action).startswith("["))
                        game.key(getattr(pygame, "K_" + option))
                        self.assertTrue(event.outcome)
                        for locale in ("zh_TW", "en"):
                            game.localizer.set_language(locale)
                            self.assertFalse(game.tr(game.encounters.result_key(event)).startswith("["))
                            if event_id == "mt_aisle_report":
                                game.draw((0, 0))
                        arg = choice.get("arg", "")
                        operation = choice["operation"]
                        if operation == "open_room":
                            self.assertIn(arg, game.rooms[area].sections)
                            self.assertIn(arg, game.store.load().open_rooms[area])
                        elif operation == "restore_lights":
                            self.assertEqual(game.stations[area][arg].effect, "power")
                            self.assertIn(arg, run.station_uses)
                        elif operation == "seal_door":
                            gate = area + ("/side" if arg.startswith("side:") else "")
                            if gate.endswith("/side"):
                                self.assertIn(area, game.slots.side_entries)
                            self.assertGreater(run.latched[gate], run.elapsed)
                        elif operation == "sound_decoy":
                            self.assertEqual(run.lure_area, area)
                            self.assertFalse(game.collides(body(run.lure_point)))
                            self.assertGreater(run.lure_until, run.elapsed)
                        elif operation == "first_aid":
                            self.assertEqual(run.injury_until, 0)
                        elif operation == "recover_need":
                            self.assertGreater(getattr(run, arg.split(":")[0]), 45)
                        elif operation == "get_key":
                            self.assertEqual(run.pack["key"], 1)
        legacy = Encounter("mt_aisle_report", "aide", 0, "resolved", 1072, "route_verified")
        for locale in ("zh_TW", "en"):
            game.localizer.set_language(locale)
            self.assertFalse(game.tr(game.encounters.result_key(legacy)).startswith("["))

    def test_new_classroom_event_verifies_the_side_door_only_if_chosen(self):
        game = self.game
        for option, outcome, prepared in ((pygame.K_1, "route_verified", True), (pygame.K_2, "evacuated", False)):
            with self.subTest(outcome=outcome):
                game.begin(103)
                game.finish_intro()
                state = game.run_state
                state.start_outbreak()
                state.area = "general_2"
                state.position = game.rooms[state.area].event_point
                event = Encounter("classroom_roll_call", "student", 0)
                state.encounters[state.area] = event
                game.key(pygame.K_f)
                self.assertEqual(game.scene, "card")
                game.key(option)
                self.assertEqual(event.outcome, outcome)
                self.assertEqual(state.exit_prepared, prepared)
                self.assertEqual(game.store.load().exit_prepared, prepared)
                self.assertIsNone(game.card_waypoint)

    def test_legacy_marker_options_now_change_play(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        actor = Actor("worker", run.position)
        for event in DECISIONS["events"].values():
            operations = {choice["operation"] for choice in event["choices"].values()}
            self.assertFalse(operations & {"mark", "mark_cost", "effort_mark"})
        for key, choice, outcome in (
            ("sport_path", "1", "quiet_steps"),
            ("service_load", "2", "key_found"),
            ("gate_partner", "2", "divert"),
        ):
            run.position = game.encounters.outdoors[key]
            actor.position = run.position
            entry = EVENTS[key]["choices"][choice]
            event = Encounter(key, "worker", 0)
            self.assertEqual(game.encounters.apply(key, event, actor, entry["operation"], entry["arg"]), outcome)
        self.assertGreater(run.event_progress["quiet_until"], run.elapsed)
        self.assertEqual(run.pack["key"], 1)
        self.assertGreater(run.lure_until, run.elapsed)
        self.assertNotEqual(run.lure_point, run.position)
        self.assertIsNone(game.encounters.waypoint())

    def test_opening_follows_the_player_at_the_north_gate_in_both_languages(self):
        game = self.game
        for language, place, family_message in (
            ("zh_TW", "北校門／17:38", "家人傳來訊息：「你今晚回來吃飯嗎？」"),
            ("en", "North Gate / 17:38", "Will you be back for dinner tonight?"),
        ):
            with self.subTest(language=language):
                game.localizer.set_language(language)
                game.begin(415)
                with patch.object(game, "cinematic_caption", wraps=game.cinematic_caption) as caption:
                    game.draw((0, 0))
                    self.assertEqual(caption.call_args.args[0], place)
                    self.assertIn(family_message, caption.call_args.args[1])
                    game.update(INTRO_WEATHER_AT + 1)
                    game.draw((0, 0))
                    self.assertEqual(caption.call_args.args[:2], (place, game.tr("intro.1.text")))
                game.update(INTRO_LENGTH)
                self.assertEqual(game.scene, "play")
                self.assertFalse(game.run_state.outbreak)
                self.assertEqual(game.run_state.observations, ["storm"])

    def test_clock_blackout_and_two_outbreak_triggers(self):
        combat = patch.object(self.game.combat, "start", return_value=False)
        combat.start()
        self.addCleanup(combat.stop)
        g = self.game
        r = g.run_state
        self.assertEqual(r.clock, "17:42")
        self.assertTrue(any(a.status == "passing" for _, a in nearby_targets(r, "campus")))
        self.assertFalse(any(a.infected for _, a in nearby_targets(r, "campus")))
        r.elapsed = (STOP_MINUTE - START_MINUTE) * MINUTE_SECONDS
        g.advance_crisis()
        self.assertTrue(r.blackout)
        self.assertFalse(r.outbreak)
        self.assertEqual(r.clock, "17:45")
        self.assertTrue(r.night)
        r.position = g.slots.incidents[r.incident_site]
        g.advance_crisis()
        self.assertTrue(r.outbreak)
        self.assertEqual(g.scene, "incident")
        g.draw((0, 0))
        g.update(INCIDENT_LENGTH)
        self.assertEqual(g.scene, "play")
        wave_one = sum(a.status == "hostile" for a in r.actors.values())
        self.assertGreater(wave_one, 0)
        self.assertLess(wave_one, 30)
        r.elapsed += 21
        r.release_infected()
        self.assertEqual(sum(key.startswith("enemy_") and actor.status == "hostile" for key, actor in r.actors.items()), 30)

        g.begin(202)
        g.finish_intro()
        r = g.run_state
        student = r.actors["student"]
        r.area, r.position = student.area, student.position
        r.elapsed = (SIGNAL_MINUTE - START_MINUTE) * MINUTE_SECONDS
        g.advance_crisis()
        self.assertEqual(g.scene, "play")
        self.assertTrue(r.outbreak)
        g.update(.10)
        self.assertTrue(student.moving)
        self.assertNotEqual(student.position, r.position)
        r.elapsed = (DARK_MINUTE - START_MINUTE) * MINUTE_SECONDS
        self.assertTrue(r.night)
        g.scene = "map"
        g.update(18)
        self.assertEqual(r.clock, "18:00")

    def test_all_interiors_open_and_their_encounters_accept_input(self):
        g = self.game
        r = g.run_state
        r.start_outbreak()
        r.elapsed = (DARK_MINUTE + 10 - START_MINUTE) * MINUTE_SECONDS
        self.assertEqual(len(g.rooms), 35)
        r.add_gear("key")
        for key, room in g.rooms.items():
            with self.subTest(building=key):
                r.position = g.slots.doors[key]
                g.key(pygame.K_f)
                self.assertEqual(r.area, key)
                r.position = room.event_point
                self.assertFalse(room.hit(body(r.position)))
                g.key(pygame.K_f)
                self.assertEqual(g.scene, "card")
                self.assertGreaterEqual(len(g.options), 2)
                self.assertEqual(r.encounters[key].status, "heard")
                self.assertNotIn("[survival.", g.card_quote)
                g.draw((0, 0))
                g.key(pygame.K_ESCAPE)
                r.position = room.entry
                g.key(pygame.K_f)
                self.assertEqual(r.area, "campus")
        g.key(pygame.K_j)
        g.action("event_log")
        self.assertEqual(g.scene, "event_log")
        g.draw((0, 0))
        g.action("event_next")
        g.draw((0, 0))
        self.assertEqual(g.event_page, 1)
        restored = g.store.load()
        self.assertEqual(restored.encounters, r.encounters)
        self.assertEqual(restored.clock, r.clock)
        self.assertTrue(restored.outbreak)

    def test_hidden_infected_reveals_before_chasing_in_both_areas(self):
        for area in ("campus", "dining_hall"):
            run = Run(2, (100, 100), area=area)
            infected = Actor("hidden", (150, 100), area, "hostile", concealed=True)
            run.actors["test"] = infected
            notices = simulate(run, .05, pygame.Vector2(), False, lambda _: False)
            self.assertIn("hidden_reveal", notices)
            self.assertFalse(infected.concealed)
            self.assertEqual(infected.position, (150, 100))
            self.assertGreater(infected.reveal, 0)
            simulate(run, .75, pygame.Vector2(), False, lambda _: False)
            simulate(run, .1, pygame.Vector2(), False, lambda _: False)
            self.assertTrue(infected.chasing)

    def test_locked_main_and_side_doors_share_key_and_separate_destinations(self):
        game = self.game
        run = game.run_state
        run.locked = ["gym"]
        run.position = game.slots.side_exits["gym"]
        game.interact()
        self.assertEqual(run.area, "campus")
        run.add_gear("key")
        game.interact()
        self.assertEqual(run.area, "gym")
        self.assertEqual(run.position, game.slots.side_entries["gym"])
        self.assertNotEqual(run.position, game.rooms["gym"].entry)
        self.assertNotIn("gym", run.locked)
        game.interact()
        self.assertEqual(run.area, "campus")
        self.assertEqual(run.position, game.slots.side_exits["gym"])
        self.assertEqual(run.pack["key"], 1)

    def test_incident_witnesses_run_during_the_scene_and_keep_running_in_play(self):
        combat = patch.object(self.game.combat, "start", return_value=False)
        combat.start()
        self.addCleanup(combat.stop)
        game = self.game
        for site, point in game.slots.incidents.items():
            with self.subTest(site=site):
                game.begin(103)
                game.finish_intro()
                run = game.run_state
                run.incident_site = site
                run.position = point
                run.elapsed = (STOP_MINUTE - START_MINUTE) * MINUTE_SECONDS
                game.advance_crisis()
                witnesses = [actor for key, actor in run.actors.items() if key.startswith("passer_incident_")]
                self.assertEqual(len(witnesses), 2)
                starting_positions = [actor.position for actor in witnesses]
                game.update(INCIDENT_LENGTH * .54)
                self.assertEqual([actor.position for actor in witnesses], starting_positions)
                for _ in range(30):
                    game.update(.035)
                self.assertTrue(all(actor.moving and actor.stride > 18 for actor in witnesses))
                self.assertTrue(all(not game.collides(body(actor.position)) for actor in witnesses))
                game.draw((0, 0))
                game.finish_incident()
                previous = [actor.stride for actor in witnesses]
                game.update(.05)
                self.assertTrue(all(actor.stride > stride for actor, stride in zip(witnesses, previous)))

    def test_agile_chase_and_stalker_holds_back(self):
        run = Run(1, (100, 100))
        actor = Actor("hunter", (185, 100), status="hostile")
        run.actors["test"] = actor
        simulate(run, .1, pygame.Vector2(), False, lambda _: False)
        self.assertAlmostEqual(actor.position[0], 185 - 110 * 1.33 * ENEMY_SPEED * .1, places=2)
        actor.kind = "stalker"
        actor.position = (196, 100)
        simulate(run, .1, pygame.Vector2(), False, lambda _: False)
        self.assertEqual(actor.position, (196, 100))

    def test_every_random_encounter_stays_hidden_until_outbreak(self):
        combat = patch.object(self.game.combat, "start", return_value=False)
        combat.start()
        self.addCleanup(combat.stop)
        g = self.game
        r = g.run_state
        r.elapsed = (STOP_MINUTE - START_MINUTE) * MINUTE_SECONDS
        g.advance_crisis()
        self.assertFalse(r.outbreak)
        self.assertFalse(any(event.available(r) for event in r.encounters.values()))
        r.add_gear("key")
        r.position = g.slots.doors["gym"]
        g.interact()
        g.encounters.sync()
        self.assertEqual(r.area, "gym")
        self.assertFalse(any(item[0] == "encounter" for item in g.interactions()))
        self.assertFalse(any(key.startswith("enc_") for key in r.actors))
        r.position = g.rooms["gym"].story_point
        g.read_story(r.goal)
        self.assertNotIn(r.goal, r.observations)
        r.start_outbreak()
        r.elapsed = (DARK_MINUTE + 10 - START_MINUTE) * MINUTE_SECONDS
        self.assertTrue(r.encounters["gym"].available(r))
        g.encounters.sync()
        self.assertTrue(any(item[0] == "encounter" for item in g.interactions()))

    def test_story_routes_reach_all_rooms_and_persist_without_reshuffle(self):
        g = self.game
        seen_places, seen_clues, counts, sites = set(), set(), set(), set()
        for seed in range(250):
            route = main_route(seed)
            self.assertTrue(valid_route(route))
            self.assertEqual(len(set(route.values())), len(route))
            self.assertIn(route["sealed"], ROOM_EVENTS)
            self.assertTrue(set(route.values()) & OUTDOOR_CLUES.keys())
            seen_places.update(route.values())
            seen_clues.update(route)
            counts.add(len(route))
            sites.add(outbreak_site(seed))
        self.assertEqual(seen_places, ROOM_EVENTS.keys() | OUTDOOR_CLUES.keys())
        self.assertEqual(seen_clues, set(MAIN_STEPS + EXTRA_CLUES))
        self.assertEqual(counts, set(range(MIN_ROUTE_STOPS, MAX_ROUTE_STOPS + 1)))
        self.assertEqual(sites, set(OUTBREAK_SITES))
        r = g.run_state
        r.start_outbreak()
        for clue in tuple(r.route)[:3]:
            r.observe(clue)
        g.store.save(r)
        saved = g.store.load()
        self.assertEqual(saved.route, r.route)
        self.assertEqual(saved.incident_site, r.incident_site)
        self.assertEqual(saved.goal, tuple(r.route)[3])
        self.assertEqual(tuple(saved.route), tuple(r.route))

    def test_demo_route_has_three_unique_building_stops(self):
        route = demo_route()
        self.assertEqual(tuple(route), DEMO_STEPS)
        self.assertEqual(tuple(route.values()), DEMO_ROOMS)
        self.assertTrue(valid_route(route))
        self.assertIsNone(Run(1, (0, 0), route=route).alternate_clue_site())

    def test_expanding_old_roster_keeps_resolved_events_and_outdoor_choices(self):
        from dataclasses import asdict
        g = self.game
        payload = asdict(g.run_state)
        added_rooms = ("admin_hall", "engineering_2", "computer_science", "student_center", "humanities_building")
        for key in added_rooms:
            payload["encounters"].pop(key)
        payload["encounters"]["education"].update(status="resolved", clock=1100, outcome="information")
        old = payload["encounters"].copy()
        payload.pop("route")
        payload.pop("incident_site")
        loaded = Run.read(payload)
        self.assertEqual(len(loaded.encounters), len(choose_events(loaded.seed)))
        self.assertEqual(len(set(event.person for event in loaded.encounters.values())), len(loaded.encounters))
        self.assertEqual({key: asdict(loaded.encounters[key]) for key in old}, old)
        self.assertEqual(loaded.encounters["education"].outcome, "information")
        self.assertEqual(loaded.route, main_route(loaded.seed))

    def test_four_stop_save_retains_its_progress_while_gaining_events(self):
        from dataclasses import asdict

        payload = asdict(self.game.run_state)
        route = dict(zip(MAIN_STEPS, tuple(ROOM_EVENTS)[:4], strict=True))
        payload["route"] = route
        payload["observations"] = ["manifest", "echo_log"]
        payload.pop("exit_prepared")
        payload["encounters"]["general_2"].update(status="resolved", outcome="route_verified")
        outdoor = [key for key in payload["encounters"] if key in OUTDOOR_POINTS]
        for key in outdoor[4:]:
            payload["encounters"].pop(key)
        old = payload["encounters"].copy()
        loaded = Run.read(payload)
        self.assertEqual(loaded.route, route)
        self.assertEqual(loaded.goal, "lock_log")
        self.assertTrue(loaded.exit_prepared)
        self.assertGreater(len(loaded.encounters), len(old))
        self.assertEqual({key: asdict(loaded.encounters[key]) for key in old}, old)

    def test_new_events_have_distinct_time_windows(self):
        run = Run(1, (0, 0))
        early = Encounter("lawn_split", "worker", 0)
        later = Encounter("hidden_bite", "resident", 1)
        self.assertFalse(early.available(run))
        run.start_outbreak()
        self.assertTrue(early.available(run))
        self.assertFalse(later.available(run))
        run.elapsed = (18*60 + 13 - START_MINUTE)*MINUTE_SECONDS
        self.assertFalse(early.available(run))
        self.assertTrue(later.available(run))

    def test_plaza_trade_requires_a_resource_and_gives_the_selected_return(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        point = game.encounters.outdoors["plaza_exchange"]
        run.position = point
        event = Encounter("plaza_exchange", "worker", 0)
        run.encounters = {"plaza_exchange": event}
        game.interact()
        game.resolve("event_1/plaza_exchange")
        self.assertEqual(run.pack["food"], 0)
        self.assertNotEqual(event.status, "resolved")
        run.add_gear("water")
        game.resolve("event_1/plaza_exchange")
        self.assertEqual(run.pack["water"], 0)
        self.assertEqual(run.pack["food"], 1)
        self.assertEqual(event.outcome, "exchange_food")

    def test_all_outdoor_events_accept_interaction_and_translate(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        run.elapsed = (DARK_MINUTE + 10 - START_MINUTE) * MINUTE_SECONDS
        for key, point in game.encounters.outdoors.items():
            with self.subTest(event=key):
                self.assertFalse(game.world.collides(body(point)))
                self.assertLess(min(pygame.Vector2(point).distance_to(cell) for cell in game.slots.reachable), 20)
                event = Encounter(key, EVENTS[key]["roles"][0], 0)
                run.encounters = {key: event}
                run.position = point
                self.assertTrue(event.available(run), key)
                game.interact()
                self.assertEqual(game.scene, "card")
                self.assertGreaterEqual(len(game.options), 2)
                for lang in ("zh_TW", "en"):
                    game.localizer.set_language(lang)
                    self.assertNotIn("[survival.", game.tr(game.card[0]))
                    self.assertNotIn("[survival.", game.tr(game.card[1]))
                    labels = [game.encounters.option_label(action) for action in game.options]
                    self.assertEqual(len(set(labels)), len(labels))
                    self.assertTrue(all("[survival." not in label for label in labels))
                game.key(pygame.K_ESCAPE)

    def test_parcel_choice_creates_work_and_pays_only_after_delivery(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        run.area = "general_4"
        run.position = game.rooms[run.area].event_point
        event = Encounter("parcel_shift", "worker", 0)
        run.encounters = {run.area: event}
        game.interact()
        game.resolve("event_2/general_4")
        self.assertEqual(event.outcome, "task_parcel")
        self.assertFalse(game.quarantine.has_trolley)
        self.assertEqual(run.pack["food"], 0)
        self.assertTrue(run.event_progress["carrying_parcel"])
        self.assertTrue(game.card_event)
        game.key(pygame.K_m)
        self.assertEqual(game.scene, "map")
        self.assertEqual(run.event_progress["mission"]["area"], "general_4")
        self.assertEqual(game.map_selected, "general_4")
        self.assertEqual(game.map_waypoint(), ("general_4", run.event_progress["mission"]["point"]))
        game.key(pygame.K_m)
        self.assertEqual(game.scene, "card")
        game.key(pygame.K_ESCAPE)
        game.key(pygame.K_g)
        self.assertNotIn("carrying_parcel", run.event_progress)
        game.interact()
        self.assertTrue(run.event_progress["carrying_parcel"])
        run.position = run.event_progress["mission"]["point"]
        game.interact()
        self.assertNotIn("mission", run.event_progress)
        self.assertEqual(run.pack["food"], 1)
        self.assertEqual(event.outcome, "parcel_delivered")
        self.assertTrue(game.quarantine.has_trolley)

    def test_event_result_map_ignores_an_unrelated_waypoint(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        run.area = "general_4"
        run.position = game.rooms[run.area].event_point
        run.encounters = {run.area: Encounter("parcel_shift", "worker", 0)}
        run.add_gear("food")
        prior = "campus", game.slots.lake
        run.event_progress["waypoint"] = prior
        game.interact()
        game.resolve("event_1/general_4")
        self.assertEqual(run.encounters[run.area].outcome, "exchange_water")
        game.key(pygame.K_m)
        self.assertEqual(game.scene, "map")
        self.assertIsNone(game.map_waypoint())
        self.assertIsNone(game.map_selected)
        game.action("map_back")
        self.assertEqual(game.scene, "card")
        game.key(pygame.K_ESCAPE)
        game.key(pygame.K_m)
        self.assertIsNone(game.map_waypoint())

    def test_event_map_uses_whole_campus_for_a_distant_waypoint(self):
        game = self.game
        game.run_state.start_outbreak()
        target = next(point for point in game.map_points.values() if not MAP_FOCUS.collidepoint(point))
        game.map_zoom = True
        game.show("encounter.parcel_shift.title", "encounter.parcel_shift.text",
                  encounter=True, waypoint=("campus", target))
        game.key(pygame.K_m)
        self.assertEqual(game.scene, "map")
        self.assertFalse(game.map_zoom)
        self.assertTrue(game.map_layer()[1].collidepoint(target))
        game.key(pygame.K_ESCAPE)
        self.assertEqual(game.scene, "card")

    def test_bad_list_sends_player_to_wrong_site_then_updates_marker(self):
        game = self.game
        run = game.run_state
        run.start_outbreak()
        run.elapsed = (18*60 - START_MINUTE)*MINUTE_SECONDS
        run.area = "main_library"
        run.position = game.rooms[run.area].event_point
        event = Encounter("evacuation_list", "worker", 0)
        run.encounters = {run.area: event}
        game.interact()
        game.resolve("event_2/main_library")
        self.assertEqual(event.outcome, "task_wrong_list")
        _, position = game.encounters.waypoint()
        run.area, run.position = "campus", position
        game.key(pygame.K_ESCAPE)
        game.interact()
        self.assertEqual(event.outcome, "list_wrong")
        _, position = game.encounters.waypoint()
        run.position = position
        game.interact()
        self.assertEqual(event.outcome, "list_confirmed")
        self.assertTrue(game.handoff_witness())
        self.assertNotIn("mission", run.event_progress)
        self.assertTrue(run.exit_prepared)

    def test_old_save_initializes_seeded_roster_and_hides_early_enemies(self):
        g = self.game
        from dataclasses import asdict
        old = asdict(g.run_state)
        for key in ("encounters","outbreak","outbreak_at","blackout","storm_until","shortcuts","heard_event","heard_voice"):
            old.pop(key)
        old["actors"]["enemy_0"]["status"] = "hostile"
        loaded = Run.read(old)
        self.assertEqual(len(loaded.encounters), len(choose_events(loaded.seed)))
        self.assertEqual(loaded.actors["enemy_0"].status, "dormant")
        self.assertFalse(loaded.outbreak)


if __name__ == "__main__":
    unittest.main()
