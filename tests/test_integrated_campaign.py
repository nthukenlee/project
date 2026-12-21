import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame
from pygame import Vector2

from nthu_adventure.expedition import MINUTE_SECONDS, SIGNAL_MINUTE, START_MINUTE
from nthu_adventure.outbreak_content import SKILLS
from nthu_adventure.outbreak_run import FIELD, Shot
from nthu_adventure.story_combat import CampusBattle
from nthu_adventure.survival_game import Game


class IntegratedCampaignTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.addClassCleanup(pygame.quit)
        cls.game = Game(Path(temp.name))

    def setUp(self):
        self.game.begin(735)
        self.game.finish_intro()

    def finish_fight(self, key):
        game = self.game
        self.assertEqual(game.scene, "combat")
        self.assertEqual(game.run_state.pending_fight, key)
        battle = game.combat.run
        self.assertGreater(len(battle.nodes), 4)
        for _ in range(230):
            if battle.status == "upgrade":
                battle.choose(0)
            for enemy in battle.enemies:
                battle.hurt_enemy(enemy, 2000, Vector2(), (255, 220, 180))
            battle.step(.5, (0, 0), battle.position)
            if battle.status == "cleared":
                break
        self.assertEqual(battle.status, "cleared")
        self.assertEqual(battle.boss_defeated, key in ("echo_log", "lock_log", "sealed"))
        game.combat.finish()
        self.assertIn(key, game.run_state.cleared_fights)

    def test_original_story_runs_through_opening_choices_and_quarantine(self):
        game = self.game
        state = game.run_state
        route = dict(state.route)
        state.elapsed = (SIGNAL_MINUTE - START_MINUTE) * MINUTE_SECONDS
        game.advance_crisis()
        self.assertEqual(game.scene,"play")
        self.assertIsNone(game.combat.run)
        self.assertIn("opening",state.cleared_fights)
        self.assertTrue(game.field.run.enemies)
        self.assertEqual(state.route, route)
        self.assertEqual(game.scene, "play")
        self.assertGreater(state.combat_build["hp"], 0)

        for step in tuple(state.route):
            area = state.goal_area
            state.area = area if area in game.rooms else "campus"
            state.position = (game.rooms[area].story_point if state.area != "campus"
                              else game.slots.outdoor_clues[area])
            game.key(pygame.K_f)
            if game.scene == "combat":
                self.finish_fight(step)
            self.assertEqual(game.scene, "card")
            if step == "sealed":
                self.assertTrue(state.cure_encounter_started)
                self.assertIn("story_deliver_sample", game.options)
                game.resolve("story_deliver_sample")
                self.assertEqual(state.cure_plan, "sample")
                game.dispatch_cure_box(game.cure_exit())
                self.assertEqual(game.scene, "ending")
                self.assertEqual(game.outbreak.progress.completed_campaigns.count(state.seed), 1)
                break
            if game.options:
                game.key(pygame.K_1)
                if step=="manifest":
                    self.assertEqual(game.field.run.status,"upgrade")
                    game.key(pygame.K_1)
                    game.key(pygame.K_RETURN)
                    game.update(.3)
                    self.assertEqual(len(game.field.run.skills),1)
                if game.scene == "combat":
                    if step == "echo_log":
                        game.action("combat/title")
                        game.resume_run = game.store.load()
                        game.action("continue")
                        state = game.run_state
                        self.assertEqual(state.fight_action, game.options[0])
                    self.finish_fight(step)
            elif game.scene == "card":
                game.key(pygame.K_RETURN)
            self.assertIn(step, state.observations)

    def test_all_skill_casts_select_their_own_animation(self):
        game = self.game
        game.combat.start("opening")
        atlas = game.combat.animation
        for key in SKILLS:
            with self.subTest(skill=key):
                battle = CampusBattle(game.run_state, "opening", game.outbreak.progress,
                                     lambda _: False, Vector2(FIELD.left+90, FIELD.centery))
                battle.skill_order = [key]
                battle.skills = {key: 1}
                aim = battle.position + (105, 0)
                if key == "relay":
                    battle.new_enemy("wanderer", aim)
                    battle.enemies[0].stunned = 1
                elif key == "return":
                    battle.shots.append(Shot(aim, Vector2(-100, 0), 12, (255, 0, 0), 1,
                                             friendly=False))
                self.assertTrue(battle.use_skill(0, aim))
                name = "skill_"+key
                self.assertEqual(battle.effects[-1].kind, name)
                self.assertTrue(atlas.frames(name)[9].get_bounding_rect().width > 0)

