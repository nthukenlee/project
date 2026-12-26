import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import pygame
from pygame import Rect, Vector2 as V
from nthu_adventure.audio import SKILL_SOUNDS
from nthu_adventure.outbreak_run import FIELD, Progress, Shot
from nthu_adventure.story_combat import CampusBattle
from nthu_adventure.survival import Run
from nthu_adventure.survival_game import Game
from nthu_adventure.vfx_and_ui import ALL


class ArenaAndSkillTests(unittest.TestCase):
    def battle(self, collision=lambda rect: False):
        where = V(FIELD.center)
        state = Run(23, tuple(where))
        battle = CampusBattle(state, "opening", Progress(), collision, where)
        battle.position = where
        return battle

    def test_every_skill_casts_into_empty_space_in_four_directions(self):
        for direction in (V(1,0), V(-1,0), V(0,1), V(0,-1)):
            battle = self.battle()
            start = battle.position.copy()
            battle.wall_rebound = lambda origin: None
            battle.latch_door = lambda origin: None
            for name in ALL:
                with self.subTest(direction=direction,name=name):
                    battle.position = start.copy()
                    battle.skills = {name: 1}
                    battle.skill_order = [name]
                    battle.sfx.clear()
                    battle.effects.clear()
                    battle.shots.clear()
                    battle.zones.clear()
                    battle.skill_wait.clear()
                    self.assertTrue(battle.use_skill(0, start + direction * 190))
                    self.assertGreater(battle.skill_wait[name], 0)
                    self.assertTrue(any(fx.kind == "skill_" + name for fx in battle.effects))
                    self.assertEqual(battle.sfx, ["cast_" + name])
                    self.assertIn(name, SKILL_SOUNDS)
                    self.assertFalse(battle.use_skill(0, start + direction * 190))
                    self.assertEqual(len(battle.sfx), 1)

    def test_return_and_arc_have_separate_impact_and_cast_feedback(self):
        b = self.battle()
        start = b.position.copy()
        b.skills = {"return":1, "arc":1}
        b.skill_order = ["return","arc"]
        b.new_enemy("wanderer",start+(124,0))
        enemy = b.enemies[-1]
        b.shots.append(Shot(start+V(46,0),V(-220,0),21,(190,105,255),.9,"hostile",False))
        self.assertTrue(b.use_skill(0,start+(220,0)))
        shot, = b.shots
        self.assertTrue(shot.friendly)
        self.assertEqual(shot.skill,"return")
        self.assertNotIn("impact_return",b.sfx)
        for _ in range(10):
            b.step_shots(1/60)
        self.assertLess(enemy.hp, enemy.max_hp)
        self.assertIn("impact_return",b.sfx)
        b.enemies.clear()
        b.new_enemy("brute",start+(149,0))
        self.assertTrue(b.use_skill(1,start+(220,0)))
        self.assertIn("impact_arc",b.sfx)
        self.assertLess(b.sfx.index("cast_arc"),b.sfx.index("impact_arc"))

    def test_blocked_dodge_cost_and_boss_dash(self):
        b = self.battle()
        start = b.position.copy()
        b.collision = lambda rect: not Rect(int(start.x)-8,int(start.y)-7,16,14).contains(rect)
        self.assertFalse(b.dodge(V(1,0)))
        self.assertEqual((b.state.stamina,b.dodge_wait),(100,0))

        barrier = Rect(int(start.x)+11, int(start.y)-140,30,300)
        b.collision = barrier.colliderect
        self.assertTrue(b.dodge(V(1,0)))
        self.assertGreater(abs(b.position.y-start.y),30)
        self.assertLess(b.position.x,barrier.left)
        self.assertEqual(b.state.stamina,72)

        b.collision = lambda rect: False
        b.position = start+V(150,0)
        b.props[:] = [Rect(int(start.x)+63,int(start.y)-45,36,90)]
        enemy = b.new_enemy("hunter",start)
        # new_enemy mutates the roster in place.
        enemy = b.enemies[-1] if enemy is None else enemy
        enemy.boss, enemy.dash, enemy.dash_direction = "zhe", .41, V(1,0)
        enemy.target = b.position.copy()
        distance = b.clear_distance(start,V(1,0),474*.41,18)
        self.assertGreater(distance,20)
        self.assertLess(distance,63)
        for _ in range(26):
            if not enemy.dash:
                break
            b.step_boss(enemy,1/60)
        self.assertFalse(enemy.dash)
        self.assertLessEqual(enemy.position.x,start.x+distance+5)
        self.assertEqual(b.hp,100)

    def test_indoor_boss_keeps_walls_and_drops_small_furniture_collision(self):
        with TemporaryDirectory() as directory:
            g = Game(Path(directory),gpu=False)
            g.begin(5)
            g.finish_intro()
            state=g.run_state
            state.start_outbreak()
            state.area="engineering_1"
            room=g.rooms[state.area]
            state.position=room.story_point
            self.assertTrue(g.combat.start("echo_log","story_primary"))
            combat=g.combat
            small=next(rect for rect in room.furniture
                       if rect.width<54 and not room.hit(Rect(*rect.center,2,2),combat_cover=()))
            spot=Rect(small.centerx-2,small.centery-2,4,4)
            self.assertTrue(room.hit(spot))
            self.assertFalse(room.hit(spot,combat_cover=combat.battle_cover))
            self.assertTrue(room.hit(Rect(0,0,4,4),combat_cover=combat.battle_cover))
            self.assertLessEqual(len(combat.battle_cover)+len(combat.run.props),1)
            self.assertGreater(len(combat.run.nodes),20)
            g.store.save(state)
            g.resume_run=g.store.load()
            g.resume()
            self.assertEqual(g.run_state.boss_plan["furniture"],state.boss_plan["furniture"])

    def test_indoor_combat_does_not_leave_underfoot_callback_on_shared_world(self):
        with TemporaryDirectory() as directory:
            g = Game(Path(directory),gpu=False)
            self.addCleanup(pygame.quit)
            self.addCleanup(g.audio.close)
            g.begin(5)
            g.finish_intro()
            state=g.run_state
            state.start_outbreak()
            state.area="engineering_1"
            state.position=g.rooms[state.area].story_point
            self.assertTrue(g.combat.start("echo_log","story_primary"))

            g.combat.draw((0,0))

            self.assertIsNone(g.world.underfoot)
