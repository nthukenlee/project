import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from pygame import Vector2

from nthu_adventure.outbreak_content import ARENAS, ROUTES, SKILLS, SLOTS, TOOLS, WEAPONS
from nthu_adventure.game_theme import ambient_color, contact_shadow
from nthu_adventure.outbreak_run import FIELD, LIGHT_CONTROL, MEDICAL_EXIT, OutbreakRun, Progress, Shot
from nthu_adventure.survival_game import Game


class OutbreakRunTests(unittest.TestCase):
    def new(self, external=False, seed=41):
        run = OutbreakRun(seed, Progress(), external, "bat")
        run.begin()
        return run

    def test_outbreak_still_starts_with_its_fixed_bat(self):
        run = OutbreakRun(41, Progress())
        self.assertEqual(run.weapon, "bat")
        self.assertIn("bat", run.weapons)

    def clear_combat(self, run, bosses):
        for _ in range(2000):
            if run.status == "upgrade":
                run.choose(0)
            if run.status != "battle":
                return
            for ally in run.rescues:
                ally.active = True
            if run.arena_key == "clinic" and run.boss_defeated and not run.case_delivered:
                run.position = Vector2(run.case_point)
                self.assertTrue(run.interact())
                self.assertFalse(run.start_attack((400,300), True))
                run.position = Vector2(MEDICAL_EXIT)
                self.assertTrue(run.interact())
            for enemy in run.enemies:
                if enemy.boss:
                    if enemy.boss not in bosses:
                        bosses.append(enemy.boss)
                    if enemy.phase == 1:
                        enemy.hp = enemy.max_hp*.49
                        continue
                run.hurt_enemy(enemy, enemy.max_hp+1, Vector2(), (210,220,240))
            run.step(.05, (0,0), (600,200))
        self.fail("combat loop failed to close")

    def test_all_routes_from_initial_horde_to_separate_final_bosses(self):
        for key, final, expected in (("zhe","zhe","zhe_saved"), ("clinic","transfer","clinic"),
                                     ("gate","mimic","gate")):
            with self.subTest(route=key):
                run = self.new()
                bosses = []
                self.clear_combat(run, bosses)
                self.assertEqual(run.status, "route")
                run.take_route(key)
                self.clear_combat(run, bosses)
                self.assertEqual(run.status, "decision")
                run.help_wounded(key == "clinic")
                self.clear_combat(run, bosses)
                if run.status == "boss_choice":
                    run.complete(True)
                self.assertEqual(run.status, "result")
                self.assertEqual(run.result, expected)
                self.assertEqual(bosses[-1], final)
                self.assertGreater(run.kills, 160)
                self.assertGreater(run.level, 3)

    def test_exterior_teacher_reaches_its_own_boss_and_outcome(self):
        run = self.new(external=True)
        bosses = []
        self.clear_combat(run, bosses)
        self.assertEqual(bosses, ["spotlight"])
        self.assertEqual(run.result, "stage_saved")
        self.assertTrue(all(ally.saved for ally in run.rescues))

    def test_first_horde_can_spawn_more_than_forty_and_actions_hit(self):
        run = self.new()
        run.wave = 2
        run.break_time = 0
        run.safe = 60
        for _ in range(53):
            run.step(.05, (0,0), (600,300))
        self.assertEqual(len(run.enemies), ARENAS["lawn"].waves[2])
        run.enemies.clear()
        run.new_enemy("wanderer", run.position + (0,-60))
        run.new_enemy("wanderer", run.position + (0,-83))
        self.assertTrue(run.start_attack(run.position+(0,-110), True))
        for _ in range(8):
            run.step(.045, (0,0), run.position+(0,-110))
        self.assertEqual(run.kills, 2)
        self.assertGreater(run.shake, 0)

    def test_each_skill_and_tool_can_reach_rank_three_and_perform(self):
        self.assertEqual((len(SKILLS), len(TOOLS), len(WEAPONS), len(SLOTS)), (10, 10, 6, 4))
        for name in SKILLS:
            with self.subTest(skill=name):
                run = self.new()
                for _ in range(4):
                    run.learn("skill", name)
                run.skill_order = [name]
                run.position = Vector2(FIELD.centerx, FIELD.bottom-42)
                run.new_enemy("wanderer", run.position+(24,-44))
                run.enemies[-1].stunned = .6
                run.shots.append(Shot(run.position+(30,0), Vector2(-185,0), 12, (250,70,72), 2., friendly=False))
                self.assertEqual(run.skills[name], 3)
                self.assertTrue(run.use_skill(0, run.position+(100,-70)))
                self.assertGreater(run.skill_wait[name], 0)
                run.step(.04, (0,0), (900,300))
        for name in TOOLS:
            with self.subTest(tool=name):
                run = self.new()
                for _ in range(4):
                    run.learn("tool", name)
                run.tool_order = [name]
                run.shots.append(Shot(run.position+(32,-9), Vector2(300,0), 12, (250,70,72), 2.))
                self.assertEqual(run.tools[name], 3)
                self.assertTrue(run.use_tool(0, run.position+(49,-8)))
                self.assertLess(run.charges[name], 6)
                run.step(.04, (0,0), (900,300))

    def test_armor_quality_and_working_stage_light(self):
        run = self.new(True)
        run.spawn_boss()
        run.position = Vector2(LIGHT_CONTROL)
        self.assertTrue(run.interact())
        run.prepare_boss(run.enemies[-1])
        self.assertLess(run.enemies[-1].target.x, FIELD.centerx)
        for slot in SLOTS:
            run.gear[slot] = 0
            low = run.stat(slot)
            run.gear[slot] = 3
            self.assertGreater(run.stat(slot), low)
        infection = run.infection
        run.hurt_player(25, 11)
        self.assertEqual(run.hp, 100)
        self.assertEqual(run.infection, infection)
        run.safe = 0
        run.hurt_player(25, 11)
        self.assertLess(run.hp, 100)
        self.assertGreater(run.infection, infection)


class OutbreakGameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.game = Game(Path(cls.folder.name))
        cls.addClassCleanup(pygame.quit)

    def test_title_launchers_localized_render_and_point_awarded_once(self):
        game = self.game
        game.draw((0,0))
        self.assertIn("customize", {action for _, action, _ in game.buttons})
        game.action("outbreak_start")
        game.action("start")
        self.assertEqual(game.scene, "outbreak")
        for locale in ("zh_TW", "en"):
            game.localizer.set_language(locale)
            game.draw((0,0))
        game.action("outbreak_stage")
        game.draw((0,0))
        game.action("outbreak/begin/2")
        run = game.outbreak.run
        self.assertEqual(run.votes, "2")
        game.draw((0,0))
        point_count = game.outbreak.progress.points
        run.status = "result"
        run.result = "stage_saved"
        game.outbreak.reward()
        game.outbreak.reward()
        self.assertEqual(game.outbreak.progress.points, point_count+1)
        self.assertEqual(game.store.read("outbreak-progression", Progress.read).teacher, "stage_saved")
        game.action("outbreak/tree")
        game.action("outbreak/buy/weapon")
        self.assertEqual(game.store.read("outbreak-progression", Progress.read).tree["weapon"], 1)
        game.draw((0,0))

    def test_route_preview_and_connected_tree_keep_their_original_actions(self):
        game = self.game
        original_progress = game.outbreak.progress
        self.addCleanup(setattr, game.outbreak, "progress", original_progress)
        self.addCleanup(game.outbreak.leave)
        game.outbreak.progress = Progress(points=1)
        game.outbreak.start(seed=73)
        run = game.outbreak.run
        run.status = "route"
        game.draw((883,295))
        for key in ROUTES:
            self.assertTrue(any(action == "outbreak/route/"+key for _,action,_ in game.buttons))
        game.click((980,299), 1)
        self.assertEqual(run.route, "zhe")
        self.assertEqual(run.arena_key, "gym")
        game.outbreak.show_tree()
        game.draw((291,347))
        self.assertTrue(any(rect.collidepoint((291,348)) and action == "outbreak/buy/weapon" and enabled
                            for rect,action,enabled in game.buttons))
        game.click((291,348), 1)
        self.assertEqual(game.outbreak.progress.tree, {"weapon":1})
        self.assertEqual(game.outbreak.progress.points, 0)
        game.draw((291,390))
        self.assertFalse(any(rect.collidepoint((291,390)) and enabled for rect,_,enabled in game.buttons))

    def test_night_rain_palette_and_feathered_shadow(self):
        self.assertEqual(ambient_color("rain", True), (155,175,170))
        self.assertNotEqual(ambient_color("rain", True), ambient_color("fog", True))
        surface = pygame.Surface((70,40),pygame.SRCALPHA)
        contact_shadow(surface,(35,18))
        self.assertGreater(surface.get_at((35,20)).a, surface.get_at((19,20)).a)
        self.assertGreater(surface.get_at((19,20)).a, surface.get_at((13,20)).a)
